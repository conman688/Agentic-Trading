---
trigger: always_on
---

# Agentic Trading Multi-Agent Workflow Rule

Whenever working in `agentic-trading`:
1. Read `PROJECT.md` and `PLAN.md` before planning or editing code.
2. Enforce **The One Rule**: *One agent per branch/worktree, and never let the author be the sole reviewer.*
   - Parallel edits by different agents must use separate `git worktree` checkouts and branches.
   - Before merging any non-trivial branch to `main`, ensure a different agent/model reviews the diff against `PLAN.md` and logs the review in `PLAN.md`.
3. Never enable live order execution or commit credentials/keys without explicit user approval.
