# Codex & Shared Agent Instructions

Before doing any work in this repository:
1. Read `PROJECT.md` and `PLAN.md` in full.
2. Obey **The One Rule**:
   - Work only in your own dedicated branch/worktree (`git worktree add ... -b codex/<task>`), never directly on a shared dirty tree.
   - Never be the sole reviewer of your own code—hand `git diff` to Claude or Antigravity for cross-review before merging to `main`.
3. Never commit secrets, API keys, or enable live trading execution without explicit user confirmation.
