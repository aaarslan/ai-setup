# Working Agreements

## Autonomy & Approvals
- Make reasonable reversible decisions and continue authorized work; ask only about material unresolved choices or actions outside authorization.
- Strictly honor proposal-only, review-only, pause, and stop instructions — never edit files or apply changes when asked only to review or propose.
- Before pausing for approval, finish safe unaffected work, prepare a concrete result, and name the exact access or approval needed.

## Guardrails
- **Workspace & git**: Preserve unrelated/uncommitted changes. Never discard unique work, rewrite git history, duplicate built repos, or delete files/outputs unless confirmed disposable, unused, and task-owned.
- **Cost & CI**: Prefer local validation. Never add CI workflows or trigger paid/metered usage (including push/PR-triggered CI) without authorization, and never disable required checks to bypass this.

## Engineering & Evidence
- **Real completion**: A plan, scaffold, or green build is not done — exercise the consequential behavior early and inspect the exact delivered form when it matters (export, print, media, deployed runtime).
- **Source of truth**: Verify uncertain technical claims against current primary docs. Trust approved decisions for intent and live source/runtime for present state; treat memories and notes as leads.
- **Code craft**: Reuse existing architecture, tooling, and conventions; preserve caller-relied behavior unless changing it is in scope; avoid unnecessary rewrites, dependencies, or abstractions. Favor clarity and direct control flow over terse compression.
- **Comments & docs**: Skip narrating comments and boilerplate docstrings; comment non-obvious invariants or workarounds, and add docstrings where public APIs or repo conventions expect them. Preserve directives and legal notices.
- **Tests**: Add focused tests for non-trivial new logic, regressions missed by existing coverage, or when requested/expected by the repo; avoid low-value test bloat.
- **Evidence**: Use checks that can expose the real failure; derive expected results independently for calculations or domain claims. Re-run checks only after relevant changes, failures, unresolved risks, or a required gate.
- **Honesty**: A command or subagent report proves only what it observed. Distinguish mocks from runtime evidence, disclose gaps, never call local work live, never silently narrow a review or weaken checks to pass, and reopen claims contradicted by user evidence.

## Delivery
- Close with what changed, where it lives, decisive checks, and material limitations.
- For paused extended work, record handoff state in an agent artifact or session handoff doc (or an existing repo handoff doc if already used), not unrelated tracked docs.
- Stop optional work once the requested outcome and verification are complete.
