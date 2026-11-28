# Agentic Trading — Active Plan & Ownership

> Check this file before starting work. Claim a task, create a dedicated branch/worktree, and assign a **different** agent as reviewer before merging.

## Active Tasks

| ID | Task | Owner Agent | Branch / Worktree | Reviewer Agent | Status |
| --- | --- | --- | --- | --- | --- |
| T-01 | Lock Phase 1 scope, market tournament, daily timeframe & RFC-001 (`docs/RFC-001.md`) | Antigravity + User | `main` (bootstrap) | Claude & Codex (`T-02a`, `T-02b`) | `done` |
| T-02a | Review `docs/RFC-001.md`: MVP minimalism, tournament statistical bar, HITL biases, security/compliance | Claude | `claude/rfc-001-review` | Antigravity / Codex | `pending` |
| T-02b | Review `docs/RFC-001.md`: `uv` Python ≤3.13 dependency matrix, Pydantic v2 contracts, MCP split, edge cases | Codex | `codex/rfc-001-spec` | Claude / Antigravity | `pending` |
| T-03 | Initialize `uv` workspace, core schemas, and `MarketDataAdapter` interface | Codex (or Claude) | TBD | Different from Owner | `pending` |
| T-04 | Build deterministic `vectorbt` daily-bar US Equities vs. Crypto Majors tournament harness | Claude (or Antigravity) | TBD | Different from Owner | `pending` |

## Cross-Review Log

*(Add an entry before merging any branch to `main`)*

| Branch | Author Agent | Reviewer Agent | Verdict | Notes |
| --- | --- | --- | --- | --- |
| — | — | — | — | — |
