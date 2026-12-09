#!/usr/bin/env python3
"""Install or uninstall ai-setup across Antigravity, Claude Code, and OpenAI Codex CLI.

Stdlib-only, idempotent, and safe by default:
  - Preserves existing user settings/hooks when merging JSON files.
  - Never overwrites unrelated existing files unless --force is passed (and backs them up first).
  - Supports --dry-run, --mode symlink|copy, --target antigravity|claude|codex|all, and --uninstall.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
AGENTS_SRC = REPO_ROOT / "AGENTS.md"
SKILLS_DIR = REPO_ROOT / "skills"
HOOK_SCRIPT_SRC = REPO_ROOT / "hooks" / "pretool-safety.py"
ANTIGRAVITY_HOOK_KEY = "git-and-ci-safety"
HOOK_MARKER = "pretool-safety.py"

VALID_TARGETS = ("antigravity", "claude", "codex")


def resolve_targets(raw_targets: list[str]) -> list[str]:
    if not raw_targets or "all" in raw_targets:
        return list(VALID_TARGETS)
    seen: list[str] = []
    for target in raw_targets:
        if target not in seen:
            seen.append(target)
    return seen


def get_tool_dirs(home: Path, *, use_env: bool = True) -> dict[str, Path]:
    if not use_env:
        return {
            "antigravity": home / ".gemini" / "config",
            "claude": home / ".claude",
            "codex": home / ".codex",
        }
    antigravity_dir = Path(os.environ.get("ANTIGRAVITY_CONFIG_DIR", home / ".gemini" / "config")).expanduser()
    claude_dir = Path(os.environ.get("CLAUDE_CONFIG_DIR", home / ".claude")).expanduser()
    codex_dir = Path(os.environ.get("CODEX_HOME", home / ".codex")).expanduser()
    return {
        "antigravity": antigravity_dir,
        "claude": claude_dir,
        "codex": codex_dir,
    }


def list_skill_dirs() -> list[Path]:
    if not SKILLS_DIR.is_dir():
        return []
    return sorted(p for p in SKILLS_DIR.iterdir() if p.is_dir() and (p / "SKILL.md").is_file())


def render_antigravity_rule(skill_md: Path) -> str:
    """Convert Agent Skills frontmatter into Antigravity model_decision rule frontmatter."""
    text = skill_md.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        return text

    end_idx = text.find("\n---\n", 4)
    if end_idx == -1:
        return text

    fm_lines = text[4:end_idx].splitlines()
    body = text[end_idx + 5 :]

    kept_lines: list[str] = []
    has_trigger = False
    for line in fm_lines:
        if line.startswith("name:"):
            continue
        if line.startswith("trigger:"):
            has_trigger = True
        kept_lines.append(line)

    if not has_trigger:
        kept_lines.insert(0, "trigger: model_decision")

    return "---\n" + "\n".join(kept_lines) + "\n---\n" + body


def backup_path(path: Path, dry_run: bool) -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup = path.with_name(f"{path.name}.bak.{stamp}")
    if not dry_run:
        if path.is_symlink():
            path.unlink()
        else:
            shutil.move(str(path), str(backup))
    return backup


def dirs_identical(src: Path, dest: Path) -> bool:
    if not dest.is_dir() or dest.is_symlink():
        return False
    src_files = sorted(p.relative_to(src) for p in src.rglob("*") if p.is_file())
    dest_files = sorted(p.relative_to(dest) for p in dest.rglob("*") if p.is_file())
    if src_files != dest_files:
        return False
    return all((src / rel).read_bytes() == (dest / rel).read_bytes() for rel in src_files)


def install_file(
    src: Path,
    dest: Path,
    *,
    mode: str,
    force: bool,
    dry_run: bool,
    actions: list[str],
    warnings: list[str],
) -> None:
    if dest.is_symlink():
        try:
            current_target = dest.resolve()
        except OSError:
            current_target = None
        if mode == "symlink" and current_target == src.resolve():
            actions.append(f"ok      {dest} -> {src} (already linked)")
            return
        if not force and current_target != src.resolve():
            warnings.append(f"skip    {dest} (existing symlink to {dest.readlink()}; re-run with --force to replace)")
            return
        if not dry_run:
            dest.unlink()
    elif dest.exists():
        if mode == "copy" and dest.is_file() and dest.read_bytes() == src.read_bytes():
            actions.append(f"ok      {dest} (already up to date)")
            return
        if not force:
            warnings.append(f"skip    {dest} (file already exists; re-run with --force to back up and replace)")
            return
        backup = backup_path(dest, dry_run)
        actions.append(f"backup  {dest} -> {backup}")

    if not dry_run:
        dest.parent.mkdir(parents=True, exist_ok=True)
        if mode == "symlink":
            dest.symlink_to(src)
        else:
            shutil.copy2(src, dest)

    verb = "link" if mode == "symlink" else "copy"
    actions.append(f"{verb:<7} {dest} <- {src}")


def install_skill_dir(
    src_dir: Path,
    dest_dir: Path,
    *,
    mode: str,
    force: bool,
    dry_run: bool,
    actions: list[str],
    warnings: list[str],
) -> None:
    """Install a skill directory as a directory symlink (required by Codex) or copied directory."""
    if dest_dir.is_symlink():
        try:
            current_target = dest_dir.resolve()
        except OSError:
            current_target = None
        if mode == "symlink" and current_target == src_dir.resolve():
            actions.append(f"ok      {dest_dir} -> {src_dir} (already linked)")
            return
        if not force and current_target != src_dir.resolve():
            warnings.append(
                f"skip    {dest_dir} (existing symlink to {dest_dir.readlink()}; re-run with --force to replace)"
            )
            return
        if not dry_run:
            dest_dir.unlink()
    elif dest_dir.exists():
        if mode == "copy" and dirs_identical(src_dir, dest_dir):
            actions.append(f"ok      {dest_dir} (already up to date)")
            return
        if not force:
            warnings.append(f"skip    {dest_dir} (already exists; re-run with --force to back up and replace)")
            return
        backup = backup_path(dest_dir, dry_run)
        actions.append(f"backup  {dest_dir} -> {backup}")

    if not dry_run:
        dest_dir.parent.mkdir(parents=True, exist_ok=True)
        if mode == "symlink":
            dest_dir.symlink_to(src_dir, target_is_directory=True)
        else:
            shutil.copytree(src_dir, dest_dir)

    verb = "link" if mode == "symlink" else "copy"
    actions.append(f"{verb:<7} {dest_dir} <- {src_dir}")


def write_rendered_file(
    content: str,
    dest: Path,
    *,
    force: bool,
    dry_run: bool,
    actions: list[str],
    warnings: list[str],
) -> None:
    if dest.is_symlink():
        if not force:
            warnings.append(f"skip    {dest} (existing symlink; re-run with --force to replace)")
            return
        if not dry_run:
            dest.unlink()
    elif dest.exists():
        existing = dest.read_text(encoding="utf-8")
        if existing == content:
            actions.append(f"ok      {dest} (already up to date)")
            return
        if not force:
            warnings.append(f"skip    {dest} (file differs; re-run with --force to back up and replace)")
            return
        backup = backup_path(dest, dry_run)
        actions.append(f"backup  {dest} -> {backup}")

    if not dry_run:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content, encoding="utf-8")
    actions.append(f"write   {dest}")


def load_json_object(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    raw = path.read_text(encoding="utf-8").strip()
    if not raw:
        return {}
    parsed = json.loads(raw)
    if not isinstance(parsed, dict):
        raise ValueError(f"{path} must contain a JSON object at top level")
    return parsed


def save_json_object(path: Path, data: dict[str, Any], *, dry_run: bool) -> None:
    if dry_run:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def entry_uses_our_hook(entry: Any) -> bool:
    if not isinstance(entry, dict):
        return False
    hooks = entry.get("hooks")
    if not isinstance(hooks, list):
        return False
    return any(isinstance(h, dict) and HOOK_MARKER in str(h.get("command", "")) for h in hooks)


def merge_pretool_entry(
    config_path: Path,
    *,
    matcher: str,
    command: str,
    timeout: int,
    description: str | None,
    dry_run: bool,
    actions: list[str],
    warnings: list[str],
) -> None:
    try:
        data = load_json_object(config_path)
    except Exception as exc:
        warnings.append(f"error   {config_path} (could not parse existing JSON: {exc})")
        return

    if description is not None and "description" not in data:
        data["description"] = description

    hooks_obj = data.get("hooks")
    if hooks_obj is None:
        hooks_obj = {}
        data["hooks"] = hooks_obj
    elif not isinstance(hooks_obj, dict):
        warnings.append(f"error   {config_path} ('hooks' field is not a JSON object)")
        return

    pretool_list = hooks_obj.get("PreToolUse")
    if pretool_list is None:
        pretool_list = []
        hooks_obj["PreToolUse"] = pretool_list
    elif not isinstance(pretool_list, list):
        warnings.append(f"error   {config_path} ('hooks.PreToolUse' field is not a JSON array)")
        return

    desired_entry = {
        "matcher": matcher,
        "hooks": [
            {
                "type": "command",
                "command": command,
                "timeout": timeout,
            }
        ],
    }

    for idx, existing in enumerate(pretool_list):
        if entry_uses_our_hook(existing):
            if existing == desired_entry:
                actions.append(f"ok      {config_path} (PreToolUse hook already configured)")
                return
            pretool_list[idx] = desired_entry
            save_json_object(config_path, data, dry_run=dry_run)
            actions.append(f"update  {config_path} (updated PreToolUse safety hook)")
            return

    pretool_list.append(desired_entry)
    save_json_object(config_path, data, dry_run=dry_run)
    actions.append(f"merge   {config_path} (added PreToolUse safety hook)")


def merge_antigravity_hooks(
    hooks_path: Path,
    *,
    command: str,
    timeout: int,
    dry_run: bool,
    actions: list[str],
    warnings: list[str],
) -> None:
    try:
        data = load_json_object(hooks_path)
    except Exception as exc:
        warnings.append(f"error   {hooks_path} (could not parse existing JSON: {exc})")
        return

    desired = {
        "PreToolUse": [
            {
                "matcher": "run_command|write_file|edit_file",
                "hooks": [
                    {
                        "type": "command",
                        "command": command,
                        "timeout": timeout,
                    }
                ],
            }
        ]
    }

    if data.get(ANTIGRAVITY_HOOK_KEY) == desired:
        actions.append(f"ok      {hooks_path} ({ANTIGRAVITY_HOOK_KEY} already configured)")
        return

    verb = "update" if ANTIGRAVITY_HOOK_KEY in data else "merge"
    data[ANTIGRAVITY_HOOK_KEY] = desired
    save_json_object(hooks_path, data, dry_run=dry_run)
    actions.append(f"{verb:<7} {hooks_path} ({ANTIGRAVITY_HOOK_KEY})")


def install_antigravity(
    target_dir: Path,
    *,
    mode: str,
    force: bool,
    dry_run: bool,
    skip_skills: bool,
    skip_hooks: bool,
    actions: list[str],
    warnings: list[str],
) -> None:
    install_file(
        AGENTS_SRC,
        target_dir / "AGENTS.md",
        mode=mode,
        force=force,
        dry_run=dry_run,
        actions=actions,
        warnings=warnings,
    )

    if not skip_skills:
        for skill_dir in list_skill_dirs():
            rendered = render_antigravity_rule(skill_dir / "SKILL.md")
            write_rendered_file(
                rendered,
                target_dir / "rules" / f"{skill_dir.name}.md",
                force=force,
                dry_run=dry_run,
                actions=actions,
                warnings=warnings,
            )

    if not skip_hooks:
        hook_dest = target_dir / "hooks" / "pretool-safety.py"
        install_file(
            HOOK_SCRIPT_SRC,
            hook_dest,
            mode=mode,
            force=force,
            dry_run=dry_run,
            actions=actions,
            warnings=warnings,
        )
        command = f'python3 "{hook_dest}"'
        merge_antigravity_hooks(
            target_dir / "hooks.json",
            command=command,
            timeout=10,
            dry_run=dry_run,
            actions=actions,
            warnings=warnings,
        )


def install_claude(
    target_dir: Path,
    *,
    mode: str,
    force: bool,
    dry_run: bool,
    skip_skills: bool,
    skip_hooks: bool,
    actions: list[str],
    warnings: list[str],
) -> None:
    install_file(
        AGENTS_SRC,
        target_dir / "CLAUDE.md",
        mode=mode,
        force=force,
        dry_run=dry_run,
        actions=actions,
        warnings=warnings,
    )

    if not skip_skills:
        for skill_dir in list_skill_dirs():
            install_skill_dir(
                skill_dir,
                target_dir / "skills" / skill_dir.name,
                mode=mode,
                force=force,
                dry_run=dry_run,
                actions=actions,
                warnings=warnings,
            )

    if not skip_hooks:
        hook_dest = target_dir / "hooks" / "pretool-safety.py"
        install_file(
            HOOK_SCRIPT_SRC,
            hook_dest,
            mode=mode,
            force=force,
            dry_run=dry_run,
            actions=actions,
            warnings=warnings,
        )
        command = f'python3 "{hook_dest}"'
        merge_pretool_entry(
            target_dir / "settings.json",
            matcher="Bash|Write|Edit|MultiEdit|NotebookEdit",
            command=command,
            timeout=10,
            description=None,
            dry_run=dry_run,
            actions=actions,
            warnings=warnings,
        )


def install_codex(
    target_dir: Path,
    *,
    mode: str,
    force: bool,
    dry_run: bool,
    skip_skills: bool,
    skip_hooks: bool,
    actions: list[str],
    warnings: list[str],
) -> None:
    install_file(
        AGENTS_SRC,
        target_dir / "AGENTS.md",
        mode=mode,
        force=force,
        dry_run=dry_run,
        actions=actions,
        warnings=warnings,
    )

    if not skip_skills:
        for skill_dir in list_skill_dirs():
            install_skill_dir(
                skill_dir,
                target_dir / "skills" / skill_dir.name,
                mode=mode,
                force=force,
                dry_run=dry_run,
                actions=actions,
                warnings=warnings,
            )

    if not skip_hooks:
        hook_dest = target_dir / "hooks" / "pretool-safety.py"
        install_file(
            HOOK_SCRIPT_SRC,
            hook_dest,
            mode=mode,
            force=force,
            dry_run=dry_run,
            actions=actions,
            warnings=warnings,
        )
        command = f'python3 "{hook_dest}"'
        merge_pretool_entry(
            target_dir / "hooks.json",
            matcher="Bash|apply_patch",
            command=command,
            timeout=10,
            description="PreToolUse safety gate for destructive git, CI, filesystem, and deploy actions.",
            dry_run=dry_run,
            actions=actions,
            warnings=warnings,
        )


def remove_managed_file(
    dest: Path,
    expected_src: Path | None,
    expected_content: str | None,
    *,
    dry_run: bool,
    actions: list[str],
    warnings: list[str],
) -> None:
    if not dest.exists() and not dest.is_symlink():
        return

    is_ours = False
    if dest.is_symlink() and expected_src is not None:
        try:
            is_ours = dest.resolve() == expected_src.resolve()
        except OSError:
            is_ours = False
    elif dest.is_file():
        if expected_content is not None and dest.read_text(encoding="utf-8") == expected_content:
            is_ours = True
        elif expected_src is not None and dest.read_bytes() == expected_src.read_bytes():
            is_ours = True

    if not is_ours:
        warnings.append(f"keep    {dest} (modified or not managed by ai-setup)")
        return

    if not dry_run:
        dest.unlink()
    actions.append(f"remove  {dest}")


def remove_managed_skill_dir(
    dest_dir: Path,
    expected_src: Path,
    *,
    dry_run: bool,
    actions: list[str],
    warnings: list[str],
) -> None:
    if not dest_dir.exists() and not dest_dir.is_symlink():
        return

    if dest_dir.is_symlink():
        try:
            is_ours = dest_dir.resolve() == expected_src.resolve()
        except OSError:
            is_ours = False
        if not is_ours:
            warnings.append(f"keep    {dest_dir} (symlink points elsewhere)")
            return
        if not dry_run:
            dest_dir.unlink()
        actions.append(f"remove  {dest_dir}")
        return

    if dirs_identical(expected_src, dest_dir):
        if not dry_run:
            shutil.rmtree(dest_dir)
        actions.append(f"remove  {dest_dir}")
        return

    warnings.append(f"keep    {dest_dir} (modified or not managed by ai-setup)")


def remove_pretool_entry(
    config_path: Path,
    *,
    dry_run: bool,
    actions: list[str],
    warnings: list[str],
) -> None:
    if not config_path.exists():
        return
    try:
        data = load_json_object(config_path)
    except Exception as exc:
        warnings.append(f"error   {config_path} (could not parse existing JSON: {exc})")
        return

    hooks_obj = data.get("hooks")
    if not isinstance(hooks_obj, dict):
        return
    pretool_list = hooks_obj.get("PreToolUse")
    if not isinstance(pretool_list, list):
        return

    filtered = [entry for entry in pretool_list if not entry_uses_our_hook(entry)]
    if len(filtered) == len(pretool_list):
        return

    if filtered:
        hooks_obj["PreToolUse"] = filtered
    else:
        hooks_obj.pop("PreToolUse", None)
        if not hooks_obj:
            data.pop("hooks", None)

    save_json_object(config_path, data, dry_run=dry_run)
    actions.append(f"unmerge {config_path} (removed PreToolUse safety hook)")


def uninstall_target(
    target: str,
    target_dir: Path,
    *,
    dry_run: bool,
    actions: list[str],
    warnings: list[str],
) -> None:
    if target == "antigravity":
        remove_managed_file(target_dir / "AGENTS.md", AGENTS_SRC, None, dry_run=dry_run, actions=actions, warnings=warnings)
        for skill_dir in list_skill_dirs():
            remove_managed_file(
                target_dir / "rules" / f"{skill_dir.name}.md",
                None,
                render_antigravity_rule(skill_dir / "SKILL.md"),
                dry_run=dry_run,
                actions=actions,
                warnings=warnings,
            )
        remove_managed_file(
            target_dir / "hooks" / "pretool-safety.py",
            HOOK_SCRIPT_SRC,
            None,
            dry_run=dry_run,
            actions=actions,
            warnings=warnings,
        )
        hooks_path = target_dir / "hooks.json"
        if hooks_path.exists():
            try:
                data = load_json_object(hooks_path)
            except Exception as exc:
                warnings.append(f"error   {hooks_path} (could not parse existing JSON: {exc})")
                return
            if ANTIGRAVITY_HOOK_KEY in data:
                data.pop(ANTIGRAVITY_HOOK_KEY)
                save_json_object(hooks_path, data, dry_run=dry_run)
                actions.append(f"unmerge {hooks_path} (removed {ANTIGRAVITY_HOOK_KEY})")
        return

    if target == "claude":
        remove_managed_file(target_dir / "CLAUDE.md", AGENTS_SRC, None, dry_run=dry_run, actions=actions, warnings=warnings)
        for skill_dir in list_skill_dirs():
            remove_managed_skill_dir(
                target_dir / "skills" / skill_dir.name,
                skill_dir,
                dry_run=dry_run,
                actions=actions,
                warnings=warnings,
            )
        remove_managed_file(
            target_dir / "hooks" / "pretool-safety.py",
            HOOK_SCRIPT_SRC,
            None,
            dry_run=dry_run,
            actions=actions,
            warnings=warnings,
        )
        remove_pretool_entry(target_dir / "settings.json", dry_run=dry_run, actions=actions, warnings=warnings)
        return

    if target == "codex":
        remove_managed_file(target_dir / "AGENTS.md", AGENTS_SRC, None, dry_run=dry_run, actions=actions, warnings=warnings)
        for skill_dir in list_skill_dirs():
            remove_managed_skill_dir(
                target_dir / "skills" / skill_dir.name,
                skill_dir,
                dry_run=dry_run,
                actions=actions,
                warnings=warnings,
            )
        remove_managed_file(
            target_dir / "hooks" / "pretool-safety.py",
            HOOK_SCRIPT_SRC,
            None,
            dry_run=dry_run,
            actions=actions,
            warnings=warnings,
        )
        remove_pretool_entry(target_dir / "hooks.json", dry_run=dry_run, actions=actions, warnings=warnings)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Install or uninstall ai-setup rules, skills, and safety hooks for Antigravity, Claude Code, and Codex."
    )
    parser.add_argument(
        "--target",
        nargs="+",
        choices=("all", *VALID_TARGETS),
        default=["all"],
        help="Target agent tool(s) to configure (default: all).",
    )
    parser.add_argument(
        "--mode",
        choices=("symlink", "copy"),
        default="symlink",
        help="Install via symlink (default, stays synced with git pull) or copy.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Back up and replace existing conflicting files.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview changes without modifying the filesystem.",
    )
    parser.add_argument(
        "--skip-skills",
        "--skip-rules",
        dest="skip_skills",
        action="store_true",
        help="Skip installing topic skills / conditional rules.",
    )
    parser.add_argument(
        "--skip-hooks",
        action="store_true",
        help="Skip installing PreToolUse safety hook and hook config.",
    )
    parser.add_argument(
        "--uninstall",
        action="store_true",
        help="Remove files and hook entries installed by ai-setup.",
    )
    parser.add_argument(
        "--home",
        type=Path,
        default=None,
        help="Override home directory (primarily for testing).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    home = args.home.expanduser() if args.home else Path.home()
    tool_dirs = get_tool_dirs(home, use_env=args.home is None)
    targets = resolve_targets(args.target)

    actions: list[str] = []
    warnings: list[str] = []

    for target in targets:
        target_dir = tool_dirs[target]
        if args.uninstall:
            uninstall_target(
                target,
                target_dir,
                dry_run=args.dry_run,
                actions=actions,
                warnings=warnings,
            )
            continue

        if target == "antigravity":
            install_antigravity(
                target_dir,
                mode=args.mode,
                force=args.force,
                dry_run=args.dry_run,
                skip_skills=args.skip_skills,
                skip_hooks=args.skip_hooks,
                actions=actions,
                warnings=warnings,
            )
        elif target == "claude":
            install_claude(
                target_dir,
                mode=args.mode,
                force=args.force,
                dry_run=args.dry_run,
                skip_skills=args.skip_skills,
                skip_hooks=args.skip_hooks,
                actions=actions,
                warnings=warnings,
            )
        elif target == "codex":
            install_codex(
                target_dir,
                mode=args.mode,
                force=args.force,
                dry_run=args.dry_run,
                skip_skills=args.skip_skills,
                skip_hooks=args.skip_hooks,
                actions=actions,
                warnings=warnings,
            )

    prefix = "[dry-run] " if args.dry_run else ""
    for line in actions:
        print(f"{prefix}{line}")
    for line in warnings:
        print(f"{prefix}{line}", file=sys.stderr)

    if not args.uninstall and not args.skip_hooks and "codex" in targets:
        print(
            "\nNote (Codex): If Codex prompts you to review/trust user hooks on startup, "
            "run /hooks in Codex CLI to approve the PreToolUse hook."
        )

    return 1 if any(w.startswith("error") for w in warnings) else 0


if __name__ == "__main__":
    raise SystemExit(main())
