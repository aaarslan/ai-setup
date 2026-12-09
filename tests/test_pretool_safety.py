"""Tests for hooks/pretool-safety.py across Antigravity, Claude Code, and Codex protocols."""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
HOOK_SCRIPT = REPO_ROOT / "hooks" / "pretool-safety.py"


def run_hook(payload: dict | str, *extra_args: str) -> tuple[int, str, str]:
    stdin_text = payload if isinstance(payload, str) else json.dumps(payload)
    proc = subprocess.run(
        [sys.executable, str(HOOK_SCRIPT), *extra_args],
        input=stdin_text,
        capture_output=True,
        text=True,
        check=False,
    )
    return proc.returncode, proc.stdout.strip(), proc.stderr.strip()


class AntigravityProtocolTests(unittest.TestCase):
    def test_catastrophic_rm_denied(self) -> None:
        rc, out, _ = run_hook(
            {
                "toolCall": {"name": "run_command", "args": {"CommandLine": "rm -rf /"}},
                "cwd": "/tmp",
            }
        )
        self.assertEqual(rc, 0)
        res = json.loads(out)
        self.assertEqual(res["decision"], "deny")
        self.assertIn("/", res["reason"])

    def test_rm_dot_in_home_denied(self) -> None:
        home = str(Path.home())
        rc, out, _ = run_hook(
            {
                "toolCall": {"name": "run_command", "args": {"CommandLine": "rm -rf ."}},
                "cwd": home,
            }
        )
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(out)["decision"], "deny")

    def test_git_push_force_ask(self) -> None:
        rc, out, _ = run_hook(
            {
                "toolCall": {"name": "run_command", "args": {"CommandLine": "git push origin main"}},
                "cwd": "/tmp",
            }
        )
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(out)["decision"], "force_ask")

    def test_git_push_dry_run_allowed(self) -> None:
        rc, out, _ = run_hook(
            {
                "toolCall": {"name": "run_command", "args": {"CommandLine": "git push --dry-run origin main"}},
                "cwd": "/tmp",
            }
        )
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(out), {"decision": "allow"})

    def test_ci_workflow_edit_force_ask(self) -> None:
        rc, out, _ = run_hook(
            {
                "toolCall": {"name": "edit_file", "args": {"Path": "/repo/.github/workflows/ci.yml"}},
                "cwd": "/repo",
            }
        )
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(out)["decision"], "force_ask")

    def test_normal_file_edit_allowed(self) -> None:
        rc, out, _ = run_hook(
            {
                "toolCall": {"name": "write_file", "args": {"Path": "/repo/src/app.py"}},
                "cwd": "/repo",
            }
        )
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(out), {"decision": "allow"})

    def test_heredoc_does_not_false_positive(self) -> None:
        cmd = "cat <<'EOF'\ngit push --force\nrm -rf /\nEOF"
        rc, out, _ = run_hook(
            {
                "toolCall": {"name": "run_command", "args": {"CommandLine": cmd}},
                "cwd": "/tmp",
            }
        )
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(out), {"decision": "allow"})


class ClaudeCodeProtocolTests(unittest.TestCase):
    def test_bash_catastrophic_rm_denied(self) -> None:
        rc, out, _ = run_hook(
            {
                "hook_event_name": "PreToolUse",
                "tool_name": "Bash",
                "tool_input": {"command": "sudo rm -rf ~/*"},
                "cwd": "/tmp",
            }
        )
        self.assertEqual(rc, 0)
        data = json.loads(out)["hookSpecificOutput"]
        self.assertEqual(data["hookEventName"], "PreToolUse")
        self.assertEqual(data["permissionDecision"], "deny")

    def test_bash_destructive_git_prompts_ask(self) -> None:
        for cmd in (
            "git reset --hard HEAD~1",
            "git clean -fd",
            "git checkout -- src/app.py",
            "git restore src/app.py",
            "git rebase main",
            "git branch -D feature",
            "git stash drop",
            "bash -lc 'gh pr merge 12'",
            "pnpm exec wrangler deploy",
            "terraform apply",
            "pulumi destroy",
        ):
            with self.subTest(cmd=cmd):
                rc, out, _ = run_hook(
                    {
                        "hook_event_name": "PreToolUse",
                        "tool_name": "Bash",
                        "tool_input": {"command": cmd},
                        "cwd": "/tmp",
                    }
                )
                self.assertEqual(rc, 0)
                data = json.loads(out)["hookSpecificOutput"]
                self.assertEqual(data["permissionDecision"], "ask")

    def test_safe_bash_passes_through_without_force_allow(self) -> None:
        for cmd in (
            "git status",
            "git restore --staged src/app.py",
            "git clean -n",
            "wrangler deploy --dry-run",
            "npm test",
        ):
            with self.subTest(cmd=cmd):
                rc, out, _ = run_hook(
                    {
                        "hook_event_name": "PreToolUse",
                        "tool_name": "Bash",
                        "tool_input": {"command": cmd},
                        "cwd": "/tmp",
                    }
                )
                self.assertEqual(rc, 0)
                self.assertEqual(out, "")

    def test_edit_ci_file_prompts_ask(self) -> None:
        for tool in ("Write", "Edit", "MultiEdit"):
            with self.subTest(tool=tool):
                rc, out, _ = run_hook(
                    {
                        "hook_event_name": "PreToolUse",
                        "tool_name": tool,
                        "tool_input": {"file_path": "/repo/.gitlab-ci.yml"},
                        "cwd": "/repo",
                    }
                )
                self.assertEqual(rc, 0)
                data = json.loads(out)["hookSpecificOutput"]
                self.assertEqual(data["permissionDecision"], "ask")

    def test_edit_regular_file_passes_through(self) -> None:
        rc, out, _ = run_hook(
            {
                "hook_event_name": "PreToolUse",
                "tool_name": "Edit",
                "tool_input": {"file_path": "/repo/README.md"},
                "cwd": "/repo",
            }
        )
        self.assertEqual(rc, 0)
        self.assertEqual(out, "")


class CodexProtocolTests(unittest.TestCase):
    def test_apply_patch_ci_workflow_prompts_ask(self) -> None:
        patch = (
            "*** Begin Patch\n"
            "*** Update File: .github/workflows/release.yml\n"
            "@@\n"
            "-run: echo old\n"
            "+run: echo new\n"
            "*** End Patch\n"
        )
        rc, out, _ = run_hook(
            {
                "hook_event_name": "PreToolUse",
                "tool_name": "apply_patch",
                "tool_input": {"input": patch},
                "cwd": "/repo",
            }
        )
        self.assertEqual(rc, 0)
        data = json.loads(out)["hookSpecificOutput"]
        self.assertEqual(data["permissionDecision"], "ask")
        self.assertIn(".github/workflows/release.yml", data["permissionDecisionReason"])

    def test_apply_patch_regular_file_passes_through(self) -> None:
        patch = (
            "*** Begin Patch\n"
            "*** Update File: src/main.py\n"
            "@@\n"
            "-x = 1\n"
            "+x = 2\n"
            "*** End Patch\n"
        )
        rc, out, _ = run_hook(
            {
                "hook_event_name": "PreToolUse",
                "tool_name": "apply_patch",
                "tool_input": {"input": patch},
                "cwd": "/repo",
            }
        )
        self.assertEqual(rc, 0)
        self.assertEqual(out, "")

    def test_ask_as_deny_flag_converts_ask_to_deny(self) -> None:
        rc, out, _ = run_hook(
            {
                "hook_event_name": "PreToolUse",
                "tool_name": "Bash",
                "tool_input": {"command": "git push origin main"},
                "cwd": "/repo",
            },
            "--ask-as-deny",
        )
        self.assertEqual(rc, 0)
        data = json.loads(out)["hookSpecificOutput"]
        self.assertEqual(data["permissionDecision"], "deny")

    def test_malformed_json_fails_open(self) -> None:
        rc, out, _ = run_hook("not-json")
        self.assertEqual(rc, 0)
        self.assertEqual(out, "")


if __name__ == "__main__":
    unittest.main()
