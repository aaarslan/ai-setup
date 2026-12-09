---
name: delegation
description: "Apply when delegating tasks to subagents, running multi-agent workflows, or coordinating parallel workers."
---

# Multi-Agent Delegation

- Delegate bounded, independent work only when parallelism or context isolation genuinely improves the result.
- Brief workers explicitly with relevant decisions, source paths, workspace scope, allowed actions, constraints, and required verification evidence.
- Prevent overlapping writers on the same files; use isolated workspaces or git worktrees when parallel edits are needed.
- As lead, own final integration and end-to-end verification — treat every worker report as evidence only of what that worker actually observed.
