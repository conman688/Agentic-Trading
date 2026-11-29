# Codex & Shared Agent Instructions

Before doing any work in this repository:
1. Read `PROJECT.md` and `PLAN.md` in full.
2. Obey **The One Rule**:
   - Work only in your own dedicated branch/worktree (`git worktree add ... -b codex/<task>`), never directly on a shared dirty tree.
   - Never be the sole reviewer of your own code—hand `git diff` to Claude or Antigravity for cross-review before merging to `main`.
3. Never commit secrets, API keys, or enable live trading execution without explicit user confirmation.
4. Always use the `caveman` skill for terminal/chat output (and `caveman-review` for code reviews). Keep persisted code, comments, commits, and docs in clear plain prose per `caveman` Rule 5.

## graphify

This project has a knowledge graph at graphify-out/ with god nodes, community structure, and cross-file relationships.

When the user types `/graphify`, use the installed graphify skill or instructions before doing anything else.

Rules:
- When graphify-out/graph.json exists, run `graphify query "<question>"` before your first grep, search or source-file read for a codebase question, and put this rule in every subagent prompt that explores code. Read raw files only for lines the graph or an earlier read already located. Use `graphify path "<A>" "<B>"` for relationships and `graphify explain "<concept>"` for focused concepts. These return a scoped subgraph, usually much smaller than GRAPH_REPORT.md or raw grep output.
- Dirty graphify-out/ files are expected after hooks or incremental updates; dirty graph files are not a reason to skip graphify. Only skip graphify if the task is about stale or incorrect graph output, or the user explicitly says not to use it.
- If graphify-out/wiki/index.md exists, use it for broad navigation instead of raw source browsing.
- Read graphify-out/GRAPH_REPORT.md only for broad architecture review or when query/path/explain do not surface enough context.
- After modifying code, run `graphify update .` to keep the graph current (AST-only, no API cost).
- A committed graphify-out/graph.json is rewritten whole on every build, so a large diff to it in a pull request is expected. Do not flag it as churn or suggest skipping the graph rebuild or its hooks.
