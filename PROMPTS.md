# High-Leverage Prompts

Drop-in prompts for coding agents (Claude Code, Codex, Antigravity, etc.). Use them selectively when a task calls for extra rigor — not all at once.

**The common thread:** delegate *responsibility and judgment*, not just steps.

[Orchestration](#orchestration--autonomy) · [Review](#code-review--maintainer-judgment) · [Engineering](#engineering--architecture) · [Verification](#verification--qa) · [Research](#research--decisions) · [Design](#design--product-craft) · [Recovery](#course-correcting-agents) · [Handoffs](#handoffs--finishing) · [Session Starter](#session-starter)

---

## Orchestration & Autonomy

**Multi-model orchestration** *(swap model names for your stack)*
> Act as orchestrator: use Opus for implementation, Sonnet for research, and Haiku for menial tasks. When issues or questions come up, spawn a researcher and decide on my behalf. Use dynamic/parallel workflows when they help, verify delegated work, and don't be lazy in implementation.

**Full ownership**
> Take full ownership of this objective: research, plan, implement, verify, and resolve issues autonomously. Make reasonable decisions on my behalf — don't stop at a plan, scaffold, or recommendation when you can deliver the finished result.

**Adaptive workflow & effort**
> Match your workflow and reasoning effort to the actual difficulty of the task. Parallelize independent work, sequence dependent work, and reserve deep reasoning for consequential decisions — skip coordination overhead that doesn't pay for itself.

---

## Code Review & Maintainer Judgment

**The maintainer test**
> Would you, as both the reviewer and maintainer of this repo, merge this PR? Judge correctness, architectural fit, regression risk, and long-term maintenance cost — give concrete reasons to approve or reject.

**Adversarial review**
> Review this like a skeptical senior engineer trying to break it. Hunt for edge cases, bad assumptions, failure paths, concurrency bugs, and unintended side effects. Separate confirmed defects from speculation.

**Spec compliance**
> Audit this PR against the original requirements. Trace each requirement to its code and verification evidence; call out anything missing, misread, unnecessary, or only superficially satisfied.

**Code is the source of truth**
> Ignore docs, comments, passing tests, and prior agent summaries. Trace actual execution paths, state transitions, and data flow to verify what the code genuinely does.

**Fresh-eyes review**
> Spawn an independent reviewer with only the original requirements and current code — not your conclusions. Reconcile any disagreements against concrete evidence.

---

## Engineering & Architecture

**Principal engineer standard**
> Build this as the principal engineer who has to maintain it for years. Ship the smallest correct, coherent solution — no speculative abstractions, extra dependencies, or accidental complexity.

**Root-cause fix**
> Find the root cause before changing code. Reproduce the issue, trace the execution path, fix the underlying defect instead of masking symptoms, and verify there are no regressions.

**Challenge complexity**
> Question every layer, abstraction, dependency, and config option here. Strip out everything that doesn't earn its existence without weakening behavior, reliability, or maintainability.

**Architectural fit**
> Check whether responsibilities, boundaries, and state ownership live in the right places. Flag misplaced logic, circular dependencies, duplicated ownership, or avoidable coupling, and apply proportionate fixes.

**Production readiness**
> Evaluate this as software real users will depend on. Check failure recovery, invalid inputs, security boundaries, data integrity, concurrency, and performance — prioritize realistic failure modes over theoretical completeness.

---

## Verification & QA

**Prove it works**
> Don't tell me it works — prove it with observable evidence. Exercise the core workflow, key edge cases, and failure paths, and distinguish what was implemented, tested, and directly observed.

**Check again (differently)**
> Check again using a materially different verification approach. Don't repeat the same checks or reasoning — look specifically for what the first pass could have missed.

**Catch false-positive tests**
> Check whether our verification could pass even when the required behavior is broken. Look for stale runs, weak assertions, excessive mocking, bypassed execution paths, and tests that chase coverage without catching real defects.

**Real user walkthrough**
> Use the app like an actual user. Exercise primary flows, navigation, input validation, loading states, errors, and recovery paths — judge the live experience, not just the source or build output.

**Ship gate**
> Independently decide whether this is ready to ship. Verify that evidence matches the current revision, requirements are met, and real defects are fixed — don't sign off based on another agent's completion report.

---

## Research & Decisions

**Challenge my idea**
> Don't assume my approach is best. Understand the outcome I want, challenge my assumptions, compare alternatives, and recommend what you'd choose if you personally owned the consequences.

**First-principles research**
> Research this from primary sources and first principles. Surface consequential risks or requirements I likely missed, and clearly separate verified facts, inferences, and open questions.

**Build vs. reuse**
> Before recommending custom code, check whether existing tools, libraries, native features, or simpler workflows already solve this well enough. Build custom only where it creates real value.

**Devil's advocate**
> Make the strongest credible argument against this recommendation. If it breaks an underlying assumption, revise the recommendation instead of defending your first take.

**Business viability**
> Evaluate this as if you were investing your own time and money. Scrutinize real demand, willingness to pay, alternatives, distribution, unit economics, and downside risk — don't confuse technical feasibility with commercial viability.

---

## Design & Product Craft

**Unslop the UI**
> Audit this for generic AI patterns: visual noise, weak hierarchy, inconsistent spacing, excessive cards, redundant labels, and boilerplate copy. Replace them with purposeful, cohesive product design.

**Compete with great software**
> Critique this as a product competing with the best in its category. Prioritize the highest-leverage improvements across UX, craftsmanship, responsiveness, and architecture — skip cosmetic tweaks and feature bloat.

**Explore distinct directions**
> Explore genuinely different approaches instead of minor variations on the first idea. Push past the obvious solution while keeping practical usability intact.

---

## Course-Correcting Agents

**Break the failure loop**
> Stop repeating this approach. Diagnose why prior attempts failed — including flaws in your research, assumptions, or process — and switch to a materially different strategy backed by evidence.

**Reassess from scratch**
> Treat previous conclusions as hypotheses, not facts. Reconstruct your understanding from primary evidence, revisit the original objective, and pick the best path forward — keep prior work only where justified.

**Cut scope creep**
> Compare the current implementation against the original goal. Remove speculative features, extra infrastructure, and work that doesn't materially serve the outcome.

**Hold your ground**
> Reconcile this recommendation with your earlier conclusion. If your position changed, cite the specific new evidence — don't reverse a decision just because I pushed back.

---

## Handoffs & Finishing

**Write a handoff**
> Write a self-contained handoff for an independent engineer: objective, current state, key decisions, exact paths, verified evidence, open issues, constraints, and done criteria. Separate established facts from assumptions.

**Receive a handoff**
> Treat this handoff as orientation, not proof. Independently verify repo state, claims, and evidence before relying on prior conclusions.

**Final quality pass**
> Before declaring completion, inspect the integrated result, exercise its core functionality, fix consequential defects, and remove temporary artifacts. Finish when acceptance criteria are satisfied, not when the task list is ticked.

---

## Session Starter

A single general-purpose opener for larger engineering sessions (pair with [`AGENTS.md`](AGENTS.md)):

```text
Act as principal engineer and autonomous orchestrator for this objective.

Understand the goal, constraints, existing architecture, and observable acceptance criteria. Inspect the actual code before deciding. Delegate bounded research, implementation, or verification when it genuinely helps, matching effort to complexity, and verify all delegated work yourself.

Challenge weak assumptions — including mine. Ship the smallest correct, maintainable solution without speculative abstractions or scope creep. Resolve routine issues autonomously; if an approach stalls, diagnose why and change strategy rather than repeating it.

Treat code and observed behavior as the source of truth — not comments, passing tests, or agent reports. Exercise the core experience and realistic failure modes, confirm you would personally merge and maintain the result, and close with concise evidence of what you observed.
```
