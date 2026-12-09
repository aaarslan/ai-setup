"""Tests for scripts/install.py across Antigravity, Claude Code, and Codex."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
INSTALL_SCRIPT = REPO_ROOT / "scripts" / "install.py"


def run_install(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(INSTALL_SCRIPT), *args],
        capture_output=True,
        text=True,
        check=False,
    )


class InstallerTests(unittest.TestCase):
    def test_install_all_symlink_and_idempotency(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)

            # Dry run leaves filesystem untouched
            dry = run_install("--home", str(home), "--dry-run")
            self.assertEqual(dry.returncode, 0, dry.stderr)
            self.assertFalse((home / ".claude").exists())
            self.assertFalse((home / ".codex").exists())
            self.assertFalse((home / ".gemini").exists())

            # Real install
            res = run_install("--home", str(home))
            self.assertEqual(res.returncode, 0, res.stderr)

            # Antigravity layout
            agy_dir = home / ".gemini" / "config"
            self.assertTrue((agy_dir / "AGENTS.md").is_symlink())
            self.assertEqual((agy_dir / "AGENTS.md").resolve(), (REPO_ROOT / "AGENTS.md").resolve())
            delegation_agy = (agy_dir / "rules" / "delegation.md").read_text(encoding="utf-8")
            self.assertIn("trigger: model_decision", delegation_agy)
            self.assertNotIn("\nname:", delegation_agy)
            agy_hooks = json.loads((agy_dir / "hooks.json").read_text(encoding="utf-8"))
            self.assertIn("git-and-ci-safety", agy_hooks)

            # Claude Code layout (directory symlinks for skills)
            claude_dir = home / ".claude"
            self.assertTrue((claude_dir / "CLAUDE.md").is_symlink())
            self.assertEqual((claude_dir / "CLAUDE.md").resolve(), (REPO_ROOT / "AGENTS.md").resolve())
            self.assertTrue((claude_dir / "skills" / "delegation").is_symlink())
            self.assertEqual(
                (claude_dir / "skills" / "delegation").resolve(),
                (REPO_ROOT / "skills" / "delegation").resolve(),
            )
            self.assertTrue((claude_dir / "skills" / "ui-quality" / "SKILL.md").is_file())
            claude_settings = json.loads((claude_dir / "settings.json").read_text(encoding="utf-8"))
            self.assertEqual(len(claude_settings["hooks"]["PreToolUse"]), 1)

            # Codex layout (directory symlinks + strict HooksFile schema)
            codex_dir = home / ".codex"
            self.assertTrue((codex_dir / "AGENTS.md").is_symlink())
            self.assertTrue((codex_dir / "skills" / "delegation").is_symlink())
            self.assertTrue((codex_dir / "skills" / "ui-quality").is_symlink())
            codex_hooks = json.loads((codex_dir / "hooks.json").read_text(encoding="utf-8"))
            self.assertTrue(set(codex_hooks.keys()).issubset({"description", "hooks"}))
            self.assertEqual(len(codex_hooks["hooks"]["PreToolUse"]), 1)

            # Re-running is idempotent and does not duplicate hook entries
            res2 = run_install("--home", str(home))
            self.assertEqual(res2.returncode, 0, res2.stderr)
            claude_settings_2 = json.loads((claude_dir / "settings.json").read_text(encoding="utf-8"))
            self.assertEqual(len(claude_settings_2["hooks"]["PreToolUse"]), 1)
            codex_hooks_2 = json.loads((codex_dir / "hooks.json").read_text(encoding="utf-8"))
            self.assertEqual(len(codex_hooks_2["hooks"]["PreToolUse"]), 1)

    def test_preserves_existing_settings_and_conflicts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            claude_dir = home / ".claude"
            claude_dir.mkdir(parents=True)

            # Pre-existing user CLAUDE.md and settings.json with unrelated keys + custom hook
            (claude_dir / "CLAUDE.md").write_text("# My Existing Rules\n", encoding="utf-8")
            (claude_dir / "settings.json").write_text(
                json.dumps(
                    {
                        "model": "sonnet",
                        "hooks": {
                            "PreToolUse": [
                                {
                                    "matcher": "Bash",
                                    "hooks": [{"type": "command", "command": "echo existing"}],
                                }
                            ]
                        },
                    }
                ),
                encoding="utf-8",
            )

            # Without --force: skips CLAUDE.md, merges hook while keeping existing settings/hooks
            res = run_install("--home", str(home), "--target", "claude")
            self.assertEqual(res.returncode, 0)
            self.assertIn("skip", res.stderr)
            self.assertEqual((claude_dir / "CLAUDE.md").read_text(encoding="utf-8"), "# My Existing Rules\n")
            settings = json.loads((claude_dir / "settings.json").read_text(encoding="utf-8"))
            self.assertEqual(settings["model"], "sonnet")
            self.assertEqual(len(settings["hooks"]["PreToolUse"]), 2)

            # With --force: backs up CLAUDE.md and replaces with symlink
            res_force = run_install("--home", str(home), "--target", "claude", "--force")
            self.assertEqual(res_force.returncode, 0, res_force.stderr)
            self.assertTrue((claude_dir / "CLAUDE.md").is_symlink())
            backups = list(claude_dir.glob("CLAUDE.md.bak.*"))
            self.assertEqual(len(backups), 1)
            self.assertEqual(backups[0].read_text(encoding="utf-8"), "# My Existing Rules\n")

            # Uninstall removes only our files and our hook entry
            res_un = run_install("--home", str(home), "--target", "claude", "--uninstall")
            self.assertEqual(res_un.returncode, 0, res_un.stderr)
            self.assertFalse((claude_dir / "CLAUDE.md").exists())
            self.assertFalse((claude_dir / "skills" / "delegation").exists())
            settings_after = json.loads((claude_dir / "settings.json").read_text(encoding="utf-8"))
            self.assertEqual(settings_after["model"], "sonnet")
            self.assertEqual(len(settings_after["hooks"]["PreToolUse"]), 1)
            self.assertEqual(settings_after["hooks"]["PreToolUse"][0]["hooks"][0]["command"], "echo existing")

    def test_copy_mode_and_uninstall(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            res = run_install("--home", str(home), "--mode", "copy")
            self.assertEqual(res.returncode, 0, res.stderr)

            claude_md = home / ".claude" / "CLAUDE.md"
            self.assertTrue(claude_md.is_file())
            self.assertFalse(claude_md.is_symlink())
            self.assertTrue((home / ".codex" / "skills" / "ui-quality" / "SKILL.md").is_file())
            self.assertFalse((home / ".codex" / "skills" / "ui-quality").is_symlink())

            res_un = run_install("--home", str(home), "--uninstall")
            self.assertEqual(res_un.returncode, 0, res_un.stderr)
            self.assertFalse(claude_md.exists())
            self.assertFalse((home / ".codex" / "AGENTS.md").exists())
            self.assertFalse((home / ".codex" / "skills" / "ui-quality").exists())
            self.assertFalse((home / ".gemini" / "config" / "AGENTS.md").exists())

    def test_reference_configs_are_valid_json(self) -> None:
        for rel in (
            "configs/antigravity/hooks.json",
            "configs/claude/settings.hooks.json",
            "configs/codex/hooks.json",
        ):
            path = REPO_ROOT / rel
            parsed = json.loads(path.read_text(encoding="utf-8"))
            self.assertIsInstance(parsed, dict)
            self.assertNotIn("/Users/", path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
