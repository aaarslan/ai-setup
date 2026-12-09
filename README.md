# ai-setup

A tool-agnostic setup for coding agents — one source of truth for working agreements, on-demand skills/rules, and deterministic `PreToolUse` safety hooks across **Claude Code**, **OpenAI Codex CLI**, and **Antigravity**.

## What's Included

```text
ai-setup/
├── AGENTS.md                        # Core working agreements (always-on)
├── PROMPTS.md                       # Shareable high-leverage prompt library
├── skills/                          # On-demand topic guidance (Agent Skills standard)
│   ├── delegation/SKILL.md          # Multi-agent delegation & workspace isolation
│   └── ui-quality/SKILL.md          # UI craft, layout states & real-input verification
├── hooks/
│   └── pretool-safety.py            # Cross-tool PreToolUse safety gate (stdlib Python 3)
├── configs/                         # Reference hook configs for manual setup
│   ├── antigravity/hooks.json
│   ├── claude/settings.hooks.json
│   └── codex/hooks.json
├── scripts/
│   └── install.py                   # Idempotent installer/uninstaller (stdlib Python 3)
└── tests/
    ├── test_pretool_safety.py
    └── test_install.py
```

See [`PROMPTS.md`](PROMPTS.md) for a standalone, copy-paste library of high-leverage prompts to use selectively alongside `AGENTS.md`.

## How It Maps Across Tools

Every piece is maintained once in this repo and mapped into each tool's native global config directory:

| Component | Source in repo | Claude Code (`~/.claude/`) | Codex CLI (`~/.codex/`) | Antigravity (`~/.gemini/config/`) |
| :--- | :--- | :--- | :--- | :--- |
| **Core instructions** (always-on) | `AGENTS.md` | `CLAUDE.md` | `AGENTS.md` | `AGENTS.md` |
| **Topic guidance** (on-demand) | `skills/<name>/SKILL.md` | `skills/<name>/` (symlink) | `skills/<name>/` (symlink) | `rules/<name>.md` (`trigger: model_decision`) |
| **Safety hook script** | `hooks/pretool-safety.py` | `hooks/pretool-safety.py` | `hooks/pretool-safety.py` | `hooks/pretool-safety.py` |
| **Hook config** | `configs/<tool>/...` | `settings.json` (`hooks.PreToolUse`) | `hooks.json` (`hooks.PreToolUse`) | `hooks.json` (`git-and-ci-safety`) |

> **Why `skills/<name>/SKILL.md`?**
> `delegation` and `ui-quality` are meant to load *only when relevant* (progressive disclosure) rather than consuming context on every task:
> - **Claude Code** and **Codex CLI** load `skills/<name>/SKILL.md` progressively based on `name` + `description` frontmatter (and Codex requires symlinking the skill *directory*, not an individual `SKILL.md` file).
> - **Antigravity** loads `rules/<name>.md` progressively as conditional user rules when `trigger: model_decision` is set in frontmatter (`scripts/install.py` renders this automatically).

## Prerequisites

- **Python 3.10+** (standard library only — no `pip install` needed).

## Quickstart (Recommended)

Clone the repository and preview what the installer will do:

```bash
git clone <your-repo-url> ~/Developer/ai-setup
cd ~/Developer/ai-setup

# Preview without changing anything
python3 scripts/install.py --dry-run
```

Install for all supported tools or pick specific ones:

```bash
# Install for all three (Antigravity, Claude Code, Codex)
python3 scripts/install.py

# Or install only for the tool(s) you use
python3 scripts/install.py --target claude
python3 scripts/install.py --target codex
python3 scripts/install.py --target claude codex
python3 scripts/install.py --target antigravity
```

### Installer Behavior & Flags

- **Symlinks by default (`--mode symlink`)**: Pulling updates in this repo updates your installed instructions, skills, and hook script automatically. Pass `--mode copy` if you prefer standalone copies.
- **Safe JSON merging**: Existing keys in `~/.claude/settings.json`, `~/.codex/hooks.json`, and `~/.gemini/config/hooks.json` are preserved; re-running is idempotent.
- **No silent overwrites**: Existing unrelated files (such as an existing `~/.claude/CLAUDE.md`) are skipped unless you pass `--force`, which backs them up (`*.bak.<timestamp>`) before replacing.
- **Selective install**: Use `--skip-skills` (alias `--skip-rules`) or `--skip-hooks` to opt out of either layer.
- **Environment overrides**: Respects `CLAUDE_CONFIG_DIR`, `CODEX_HOME`, and `ANTIGRAVITY_CONFIG_DIR`.
- **Clean uninstall**:
  ```bash
  python3 scripts/install.py --uninstall --target all
  ```
  Only removes symlinks/files and hook entries managed by `ai-setup`.

---

## Manual Setup

If you prefer setting up files yourself instead of running `scripts/install.py`:

### Claude Code

1. **Core instructions:**
   ```bash
   mkdir -p ~/.claude
   ln -s "$(pwd)/AGENTS.md" ~/.claude/CLAUDE.md
   ```
2. **On-demand guidance (Skills):**
   ```bash
   mkdir -p ~/.claude/skills
   ln -s "$(pwd)/skills/delegation" ~/.claude/skills/delegation
   ln -s "$(pwd)/skills/ui-quality" ~/.claude/skills/ui-quality
   ```
   *(If you prefer these rules to load unconditionally in every session instead of on demand, copy the Markdown files into `~/.claude/rules/` instead.)*
3. **Safety hook:**
   ```bash
   mkdir -p ~/.claude/hooks
   ln -s "$(pwd)/hooks/pretool-safety.py" ~/.claude/hooks/pretool-safety.py
   ```
   Merge the `hooks` block from [`configs/claude/settings.hooks.json`](configs/claude/settings.hooks.json) into `~/.claude/settings.json`.
4. **Verify in Claude Code:** Run `/memory` to confirm `CLAUDE.md` is loaded and `/hooks` to confirm the `PreToolUse` hook is registered.

### OpenAI Codex CLI

1. **Core instructions:**
   ```bash
   mkdir -p ~/.codex
   ln -s "$(pwd)/AGENTS.md" ~/.codex/AGENTS.md
   ```
2. **On-demand guidance (Skills):**
   ```bash
   mkdir -p ~/.codex/skills
   ln -s "$(pwd)/skills/delegation" ~/.codex/skills/delegation
   ln -s "$(pwd)/skills/ui-quality" ~/.codex/skills/ui-quality
   ```
   *(Note: Symlink the skill directory itself — Codex skips symlinked `SKILL.md` files inside a plain directory.)*
3. **Safety hook:**
   ```bash
   mkdir -p ~/.codex/hooks
   ln -s "$(pwd)/hooks/pretool-safety.py" ~/.codex/hooks/pretool-safety.py
   cp configs/codex/hooks.json ~/.codex/hooks.json
   ```
   *(If `~/.codex/hooks.json` already exists, merge the `PreToolUse` entry under `"hooks"`. Codex strictly validates top-level keys in `hooks.json` — keep only `"description"` and `"hooks"`.)*
4. **Trust & verify in Codex:** If Codex prompts for hook trust on startup, run `/hooks` to approve the hook. For headless/non-interactive runs (`codex exec`) where interactive `ask` prompts are unavailable, append `--ask-as-deny` to the hook command so confirmation-gated actions fail closed.

### Antigravity

1. **Core instructions:**
   ```bash
   mkdir -p ~/.gemini/config
   ln -s "$(pwd)/AGENTS.md" ~/.gemini/config/AGENTS.md
   ```
2. **Conditional rules:**
   Copy `skills/delegation/SKILL.md` and `skills/ui-quality/SKILL.md` to `~/.gemini/config/rules/delegation.md` and `~/.gemini/config/rules/ui-quality.md`, replacing `name: ...` in frontmatter with `trigger: model_decision` (or run `python3 scripts/install.py --target antigravity` to generate them automatically).
3. **Safety hook:**
   ```bash
   mkdir -p ~/.gemini/config/hooks
   ln -s "$(pwd)/hooks/pretool-safety.py" ~/.gemini/config/hooks/pretool-safety.py
   cp configs/antigravity/hooks.json ~/.gemini/config/hooks.json
   ```
   *(If `~/.gemini/config/hooks.json` already exists, merge the `"git-and-ci-safety"` key into it.)*

### Using Per-Project Instead of Globally

To share these agreements with a team inside a single repository:
- Copy `AGENTS.md` to the repository root (read natively by Codex, Antigravity, and Claude Code).
- Copy `skills/<name>/SKILL.md` into `.agents/skills/<name>/SKILL.md` (discovered at repo scope by Codex and Antigravity) and/or `.claude/skills/<name>/SKILL.md` (for Claude Code).
- Add the matching project hook config (`.claude/settings.json`, `.codex/hooks.json`, or `.agents/hooks.json`) pointing at a repo-relative copy of `pretool-safety.py`.

---

## Safety Hook Reference (`hooks/pretool-safety.py`)

`hooks/pretool-safety.py` auto-detects the caller's `PreToolUse` JSON schema from `stdin` (or accepts `--client antigravity|claude|codex`):

| Category | Triggered patterns | Action |
| :--- | :--- | :--- |
| **Catastrophic deletion** | `rm -rf` on `/`, `/*`, `~`, `$HOME`, or `.`/`..` when `cwd` is `/` or `$HOME` | **Deny** (hard block) |
| **Destructive git** | `git push` (incl. force/mirror/delete), `reset --hard/--merge`, `clean -f`, `checkout --`/`-f`, `restore` (worktree), `rebase`, `branch -D`, `stash drop`/`clear` | **Ask** (`force_ask` / `ask`) |
| **GitHub side effects / CI** | `gh pr create/merge`, `gh workflow run/enable`, `gh release create`, `gh repo delete` | **Ask** |
| **CI workflow edits** | Editing `.github/workflows/*`, `.gitlab-ci.yml`, `.circleci/config.yml`, `.buildkite/*` via file tools or `apply_patch` | **Ask** |
| **Live deploys / infra** | `wrangler deploy/publish/delete`, `cf deploy`, `npm`/`pnpm`/`yarn`/`bun` `deploy` / `run deploy`, `terraform`/`tofu` `apply`/`destroy`, `pulumi up`/`destroy` | **Ask** |
| **Everything else** | Normal commands & file edits (including `--dry-run`, heredoc bodies, staged-only `git restore --staged`) | **Pass through** |

- Nested shells (`sh -c`, `bash -lc`, `zsh -c`) and wrappers (`env`, `sudo`, `npx`, `pnpm exec`, `FOO=1`) are unwrapped and inspected.
- In **Claude Code** and **Codex**, pass-through exits `0` with empty stdout so normal interactive permission policies remain intact (never force-approving unrelated commands). In **Antigravity**, pass-through returns `{"decision": "allow"}`.

## Customization & Verification

- **Add a new skill/rule:** Create `skills/<topic>/SKILL.md` with `name:` and `description:` YAML frontmatter, then re-run `python3 scripts/install.py`.
- **Run the test suite:**
  ```bash
  python3 -m unittest discover -s tests -v
  ```
