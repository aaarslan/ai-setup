#!/usr/bin/env python3
"""Cross-tool PreToolUse safety gate for destructive git, CI, filesystem, and deploy actions.

Supports Antigravity, Claude Code, and OpenAI Codex CLI via stdin/stdout JSON auto-detection
(or explicit --client antigravity|claude|codex).

Decisions:
  - Catastrophic recursive deletion: hard deny
  - Destructive git, pushes/PRs/CI edits, live deploys: prompt user (force_ask / ask)
  - Everything else: pass through to the client's default permission policy
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import sys
from pathlib import Path
from typing import Any

CI_PATH_RE = re.compile(
    r"(^|/)\.github/workflows/|"
    r"(^|/)\.gitlab-ci\.ya?ml$|"
    r"(^|/)\.circleci/config\.ya?ml$|"
    r"(^|/)\.buildkite/",
    re.IGNORECASE,
)

APPLY_PATCH_PATH_RE = re.compile(
    r"^\*\*\*\s+(?:Add File|Update File|Delete File|Move to):\s*(.+?)\s*$",
    re.MULTILINE,
)

SHELL_WRAPPERS = {"env", "sudo", "command", "nohup", "time", "exec"}
ENV_ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=.*$")

GIT_GLOBAL_OPTS_WITH_ARG = {
    "-C",
    "-c",
    "--git-dir",
    "--work-tree",
    "--namespace",
    "--super-prefix",
    "--config-env",
    "--exec-path",
}

PKG_MGR_OPTS_WITH_ARG = {"--prefix", "--dir", "-C", "--filter", "-F", "--cwd"}

ANTIGRAVITY_FILE_TOOLS = {
    "write_file",
    "edit_file",
    "write_to_file",
    "replace_file_content",
    "multi_replace_file_content",
}

CLAUDE_CODEX_SHELL_TOOLS = {"Bash", "bash", "shell", "shell_command", "exec_command"}
CLAUDE_CODEX_FILE_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit", "write_file", "edit_file"}


def strip_heredocs(command: str) -> str:
    """Remove heredoc bodies so literal strings inside heredocs don't trigger command rules."""
    lines = command.splitlines()
    out: list[str] = []
    delimiter: str | None = None
    strip_tabs = False

    for line in lines:
        if delimiter is not None:
            candidate = line.lstrip("\t") if strip_tabs else line
            if candidate.strip() == delimiter:
                delimiter = None
                strip_tabs = False
            continue

        out.append(line)
        m = re.search(r"<<(-)?\s*['\"]?([A-Za-z_][A-Za-z0-9_-]*)['\"]?(?:\s|$|;|&&|\|\|)", line)
        if m:
            strip_tabs = bool(m.group(1))
            delimiter = m.group(2)

    return "\n".join(out)


def split_shell_segments(command: str) -> list[str]:
    """Split a shell command into pipeline/list segments outside quotes."""
    segments: list[str] = []
    buf: list[str] = []
    quote: str | None = None
    escape = False
    i = 0
    n = len(command)

    while i < n:
        ch = command[i]
        if escape:
            buf.append(ch)
            escape = False
            i += 1
            continue

        if ch == "\\" and quote != "'":
            buf.append(ch)
            escape = True
            i += 1
            continue

        if quote is not None:
            buf.append(ch)
            if ch == quote:
                quote = None
            i += 1
            continue

        if ch in ("'", '"'):
            quote = ch
            buf.append(ch)
            i += 1
            continue

        if ch in (";", "\n"):
            seg = "".join(buf).strip()
            if seg:
                segments.append(seg)
            buf = []
            i += 1
            continue

        if ch in ("&", "|"):
            seg = "".join(buf).strip()
            if seg:
                segments.append(seg)
            buf = []
            if i + 1 < n and command[i + 1] == ch:
                i += 2
            else:
                i += 1
            continue

        buf.append(ch)
        i += 1

    seg = "".join(buf).strip()
    if seg:
        segments.append(seg)
    return segments


def has_flag(tokens: list[str], *names: str) -> bool:
    for tok in tokens:
        if tok == "--":
            break
        for name in names:
            if name.startswith("--"):
                if tok == name or tok.startswith(name + "="):
                    return True
            elif name.startswith("-") and len(name) == 2:
                if tok == name:
                    return True
                if tok.startswith("-") and not tok.startswith("--") and name[1] in tok[1:]:
                    return True
    return False


def strip_wrappers(tokens: list[str]) -> list[str]:
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if ENV_ASSIGN_RE.match(tok):
            i += 1
            continue
        base = os.path.basename(tok)
        if base in SHELL_WRAPPERS:
            i += 1
            while i < len(tokens) and tokens[i].startswith("-"):
                i += 1
            continue
        break
    return tokens[i:]


def check_rm(args: list[str], cwd: str) -> tuple[str, str] | None:
    recursive = has_flag(args, "-r", "-R", "--recursive")
    if not recursive:
        return None

    home = str(Path.home())
    targets = [a for a in args if a != "--" and not a.startswith("-")]
    for raw in targets:
        cleaned = raw.rstrip("/") or "/"
        if cleaned in ("/", "/*", "~", "~/*", "$HOME", "${HOME}", "$HOME/*", "${HOME}/*"):
            return ("deny", f"Blocked catastrophic recursive deletion target: {raw}")
        expanded = os.path.expanduser(raw)
        if expanded in (home, home + "/*"):
            return ("deny", f"Blocked recursive deletion of home directory: {raw}")
        if cleaned in (".", "..") and cwd in ("/", home):
            return ("deny", f"Blocked recursive deletion in sensitive cwd ({cwd}): {raw}")
    return None


def check_git(args: list[str]) -> tuple[str, str] | None:
    i = 0
    while i < len(args):
        tok = args[i]
        if tok in GIT_GLOBAL_OPTS_WITH_ARG:
            i += 2
            continue
        if any(tok.startswith(opt + "=") for opt in GIT_GLOBAL_OPTS_WITH_ARG if opt.startswith("--")):
            i += 1
            continue
        if tok.startswith("-"):
            i += 1
            continue
        break

    if i >= len(args):
        return None

    subcmd = args[i]
    subargs = args[i + 1 :]

    if subcmd == "push":
        if has_flag(subargs, "-n", "--dry-run"):
            return None
        positionals = [a for a in subargs if not a.startswith("-")]
        force_refspec = any(a.startswith("+") or a.startswith(":") for a in positionals[1:])
        if (
            has_flag(subargs, "-f", "--force", "--force-with-lease", "--force-if-includes", "--mirror", "--delete")
            or force_refspec
        ):
            return ("force_ask", "Destructive git push (force/mirror/delete) requires explicit authorization.")
        return ("force_ask", "git push updates remotes and may trigger metered CI; requires explicit authorization.")

    if subcmd == "reset":
        if has_flag(subargs, "--hard", "--merge"):
            return ("force_ask", "git reset --hard/--merge discards uncommitted work; requires explicit authorization.")
        return None

    if subcmd == "clean":
        if has_flag(subargs, "-n", "--dry-run"):
            return None
        if has_flag(subargs, "-f", "--force"):
            return ("force_ask", "git clean -f permanently removes untracked files; requires explicit authorization.")
        return None

    if subcmd == "checkout":
        if "--" in subargs or has_flag(subargs, "-f", "--force"):
            return ("force_ask", "git checkout (-- / --force) can discard local changes; requires explicit authorization.")
        return None

    if subcmd == "restore":
        staged_only = has_flag(subargs, "-S", "--staged") and not has_flag(subargs, "-W", "--worktree")
        if not staged_only:
            return ("force_ask", "git restore discards working-tree edits; requires explicit authorization.")
        return None

    if subcmd == "rebase":
        return ("force_ask", "git rebase rewrites commit history; requires explicit authorization.")

    if subcmd == "branch":
        if "-D" in subargs:
            return ("force_ask", "git branch -D force-deletes a branch; requires explicit authorization.")
        return None

    if subcmd == "stash":
        sub_positionals = [a for a in subargs if not a.startswith("-")]
        if sub_positionals and sub_positionals[0] in ("drop", "clear"):
            return ("force_ask", f"git stash {sub_positionals[0]} permanently discards stashed work; requires explicit authorization.")
        return None

    return None


def check_gh(args: list[str]) -> tuple[str, str] | None:
    positionals = [a for a in args if not a.startswith("-")]
    if len(positionals) >= 2:
        pair = (positionals[0], positionals[1])
        if pair in {
            ("pr", "create"),
            ("pr", "merge"),
            ("workflow", "run"),
            ("workflow", "enable"),
            ("release", "create"),
            ("repo", "delete"),
        }:
            return ("force_ask", f"gh {pair[0]} {pair[1]} triggers remote side effects or CI; requires explicit authorization.")
    return None


def check_wrangler(args: list[str]) -> tuple[str, str] | None:
    if has_flag(args, "--dry-run"):
        return None
    positionals = [a for a in args if not a.startswith("-")]
    if positionals and positionals[0] in ("deploy", "publish", "delete"):
        return ("force_ask", f"wrangler {positionals[0]} modifies live Cloudflare deployments; requires explicit authorization.")
    return None


def check_pkg_manager(prog: str, args: list[str], cwd: str) -> tuple[str, str] | None:
    i = 0
    while i < len(args):
        tok = args[i]
        if tok in PKG_MGR_OPTS_WITH_ARG:
            i += 2
            continue
        if any(tok.startswith(opt + "=") for opt in PKG_MGR_OPTS_WITH_ARG if opt.startswith("--")):
            i += 1
            continue
        if tok.startswith("-"):
            i += 1
            continue
        break

    rest = args[i:]
    if not rest:
        return None

    first = rest[0]
    if first in ("exec", "dlx") and len(rest) >= 2:
        return check_tokens(rest[1:], cwd=cwd)
    if first == "wrangler":
        return check_wrangler(rest[1:])
    if first == "deploy":
        return ("force_ask", f"{prog} deploy triggers a live deployment; requires explicit authorization.")
    if first == "run" and len(rest) >= 2 and rest[1] == "deploy":
        return ("force_ask", f"{prog} run deploy triggers a live deployment; requires explicit authorization.")
    return None


def check_tokens(tokens: list[str], cwd: str) -> tuple[str, str] | None:
    tokens = strip_wrappers(tokens)
    if not tokens:
        return None

    prog = os.path.basename(tokens[0])
    args = tokens[1:]

    # Inspect nested shell invocations such as `sh -c "..."` / `bash -lc "..."`
    if prog in ("sh", "bash", "zsh", "dash") and args:
        for idx, tok in enumerate(args):
            if tok == "-c" or (tok.startswith("-") and not tok.startswith("--") and "c" in tok[1:]):
                if idx + 1 < len(args):
                    return inspect_command(args[idx + 1], cwd)
                break

    if prog == "rm":
        return check_rm(args, cwd)
    if prog == "git":
        return check_git(args)
    if prog == "gh":
        return check_gh(args)
    if prog == "wrangler":
        return check_wrangler(args)
    if prog == "npx" and args:
        return check_tokens(args, cwd)
    if prog in ("pnpm", "npm", "yarn", "bun"):
        return check_pkg_manager(prog, args, cwd)
    if prog == "cf":
        positionals = [a for a in args if not a.startswith("-")]
        if positionals and positionals[0] == "deploy" and not has_flag(args, "--dry-run"):
            return ("force_ask", "cf deploy modifies live Cloudflare deployments; requires explicit authorization.")
    if prog in ("terraform", "tofu"):
        positionals = [a for a in args if not a.startswith("-")]
        if positionals and positionals[0] in ("apply", "destroy"):
            return ("force_ask", f"{prog} {positionals[0]} modifies cloud infrastructure; requires explicit authorization.")
    if prog == "pulumi":
        positionals = [a for a in args if not a.startswith("-")]
        if positionals and positionals[0] in ("up", "destroy"):
            return ("force_ask", f"pulumi {positionals[0]} modifies cloud infrastructure; requires explicit authorization.")

    return None


def inspect_command(command: str, cwd: str) -> tuple[str, str] | None:
    cleaned = strip_heredocs(command)
    verdict: tuple[str, str] | None = None

    for segment in split_shell_segments(cleaned):
        try:
            tokens = shlex.split(segment, posix=True)
        except ValueError:
            tokens = segment.split()
        res = check_tokens(tokens, cwd)
        if res is None:
            continue
        if res[0] == "deny":
            return res
        if verdict is None:
            verdict = res

    return verdict


def check_ci_paths(paths: list[str]) -> tuple[str, str] | None:
    for target_path in paths:
        if target_path and CI_PATH_RE.search(target_path):
            return ("force_ask", f"Modifying CI workflow ({target_path}) requires explicit authorization.")
    return None


def extract_apply_patch_paths(tool_input: Any) -> list[str]:
    """Extract affected file paths from Codex apply_patch payloads."""
    paths: list[str] = []
    patch_text = ""

    if isinstance(tool_input, str):
        patch_text = tool_input
    elif isinstance(tool_input, dict):
        for key in ("file_path", "path"):
            val = tool_input.get(key)
            if isinstance(val, str) and val:
                paths.append(val)
        for key in ("input", "patch", "raw_input"):
            val = tool_input.get(key)
            if isinstance(val, str) and val:
                patch_text = val
                break

    if patch_text:
        paths.extend(APPLY_PATCH_PATH_RE.findall(patch_text))

    return paths


def detect_client(payload: dict[str, Any], forced_client: str) -> str:
    if forced_client != "auto":
        return forced_client
    if "toolCall" in payload:
        return "antigravity"
    if "tool_name" in payload:
        return "claude_codex"
    return "antigravity"


def evaluate_payload(payload: dict[str, Any], client: str) -> tuple[str, str] | None:
    cwd = str(payload.get("cwd", ""))

    if client == "antigravity":
        tool_call = payload.get("toolCall") or {}
        tool_name = str(tool_call.get("name", ""))
        args = tool_call.get("args") or {}

        if tool_name in ANTIGRAVITY_FILE_TOOLS:
            target = str(args.get("Path") or args.get("TargetFile") or args.get("file_path") or "")
            return check_ci_paths([target])

        if tool_name == "run_command":
            cmd = str(args.get("CommandLine", ""))
            return inspect_command(cmd, cwd)

        return None

    # Claude Code and Codex CLI share snake_case PreToolUse payloads (tool_name + tool_input)
    tool_name = str(payload.get("tool_name", ""))
    tool_input = payload.get("tool_input")

    if tool_name == "apply_patch":
        return check_ci_paths(extract_apply_patch_paths(tool_input))

    if isinstance(tool_input, dict):
        if tool_name in CLAUDE_CODEX_FILE_TOOLS:
            target = str(
                tool_input.get("file_path")
                or tool_input.get("notebook_path")
                or tool_input.get("path")
                or ""
            )
            return check_ci_paths([target])

        if tool_name in CLAUDE_CODEX_SHELL_TOOLS:
            cmd = str(tool_input.get("command") or tool_input.get("cmd") or "")
            return inspect_command(cmd, cwd)

    return None


def format_output(
    verdict: tuple[str, str] | None,
    client: str,
    *,
    ask_as_deny: bool = False,
) -> dict[str, Any] | None:
    if client == "antigravity":
        if verdict is None:
            return {"decision": "allow"}
        return {"decision": verdict[0], "reason": verdict[1]}

    # For Claude Code and Codex CLI, emitting nothing on allow preserves the client's
    # normal permission flow rather than force-approving unrelated commands.
    if verdict is None:
        return None

    action, reason = verdict
    if action == "deny" or ask_as_deny:
        permission_decision = "deny"
    else:
        permission_decision = "ask"

    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": permission_decision,
            "permissionDecisionReason": reason,
        }
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="PreToolUse safety hook for Antigravity, Claude Code, and Codex.")
    parser.add_argument(
        "--client",
        choices=("auto", "antigravity", "claude", "codex"),
        default="auto",
        help="Override hook protocol format (default: auto-detect from stdin JSON).",
    )
    parser.add_argument(
        "--ask-as-deny",
        action="store_true",
        help="Return 'deny' instead of 'ask' for Claude/Codex prompts (useful in non-interactive runs).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    cli_args = parse_args(argv)

    try:
        payload = json.load(sys.stdin)
    except Exception:
        if cli_args.client == "antigravity":
            print(json.dumps({"decision": "allow"}))
        return

    if not isinstance(payload, dict):
        if cli_args.client == "antigravity":
            print(json.dumps({"decision": "allow"}))
        return

    client = detect_client(payload, cli_args.client)
    verdict = evaluate_payload(payload, client)
    output = format_output(verdict, client, ask_as_deny=cli_args.ask_as_deny)
    if output is not None:
        print(json.dumps(output))


if __name__ == "__main__":
    main()
