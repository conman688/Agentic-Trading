# Agentic Trading — Active Plan & Ownership

> Check this file before starting work. Claim a task, create a dedicated branch/worktree, and assign a **different** agent as reviewer before merging.
> Parallel feature/review branches leave `PLAN.md` untouched; update `PLAN.md` once on `main` at merge time after cross-review.

## Review Routing & Quota Policy

- **Main Coder:** **Claude** (`claude/<task>`, `--model opus`, caveman always-on via `CLAUDE.md` / `--plugin-dir ~/.claude/plugins/cache/caveman/caveman/4.0.1` + `--strict-mcp-config --no-chrome`):
  - `--effort high` for architecture, quant statistical design, risk engine, and core backtest/strategy logic (`T-02a`, `T-04`).
  - `--effort medium` (or `low`) for straightforward scaffolding, wiring, and well-specified schema/test implementation (`T-03`).
- **First-Pass & Incremental Reviewer:** **Antigravity** (satisfies cross-model review under The One Rule; runs `uv sync`, `pytest`, `ruff`, `git diff --check`, routine PR reviews, and follow-up blocker checks)
- **Critical One-Shot Sign-Off:** **Codex** (`gpt-6.2-sol`, caveman + `caveman-review` always-on via `AGENTS.md` / `~/.codex/plugins/cache/caveman/caveman/4.2.0`, invoked one-shot after Antigravity pre-checks pass, using scoped incremental diffs):
  - `reasoning effort: high` (`-c model_reasoning_effort="high"`) for high-risk financial/security sign-offs (contracts, PIT storage, deterministic risk engine, order/reconciliation).
  - `reasoning effort: medium` (`-c model_reasoning_effort="medium"`) for easier tasks (docs, hygiene, minor deltas, routine diffs).

## Active Tasks

| ID | Task | Owner Agent | Branch / Worktree | Reviewer Agent | Status |
| --- | --- | --- | --- | --- | --- |
| T-01 | Lock Phase 1 scope, market tournament, daily timeframe & RFC-001 (`docs/RFC-001.md`) | Antigravity + User | `main` (bootstrap) | Claude & Codex (`T-02a`, `T-02b`) | `done` |
| T-01b | Phase 1 hardening addendum, lean Weeks 1–2 alignment, Google triage & split `.env.*.example` | Antigravity | `agy/rfc-001-addendum` | Codex (`task-213`) | `done` |
| T-02a | Review `docs/RFC-001.md`: MVP minimalism, tournament statistical bar, HITL biases, security/compliance | Claude | `claude/rfc-001-review` | Antigravity | `done` |
| T-02b | Review `docs/RFC-001.md`: `uv` Python ≤3.13 dependency matrix, Pydantic v2 contracts, MCP split, edge cases | Codex | `codex/rfc-001-spec` | Antigravity | `done` |
| T-03 | Initialize `uv` workspace (`CPython 3.12`), Pydantic v2 contracts, online wheel-only lock verification & `MarketDataAdapter` | Claude | `claude/t-03-uv-contracts` | Antigravity | `done` |
| T-03b | Enable `graphify` code-only AST graph (`--no-viz`), `graphify hook install` & `CLAUDE.md`/`AGENTS.md` query routing post-`T-03` | Antigravity | `agy/t-03b-graphify` | Claude | `done` |
| T-04 | Build deterministic `vectorbt` daily-bar US Equities vs. Crypto Majors tournament harness | Claude | `claude/t-04-tournament` | Antigravity (Codex when quota resets) | `in_progress` |

## Cross-Review Log

*(Add an entry before merging any branch to `main`)*

| Branch | Author Agent | Reviewer Agent | Verdict | Notes |
| --- | --- | --- | --- | --- |
| `agy/rfc-001-addendum` (`6e1a763`) | Antigravity | Codex (`task-213`) | `Approve` | All blockers resolved (`git diff --check` clean; blank `.env.*.example` templates; private `alpaca-py` sole Phase 1 submission path). Non-blocking note: clarify `docs/RFC-001.md:134` (`RESEARCHED` step) uses sanitized PIT projections via static read interface. |
| `codex/rfc-001-spec` (`b945ade`) | Codex | Antigravity | `Approve` | Verified `uv 0.11.8` / `macOS 15.0.1` `arm64` / `CPython 3.12.5` baseline, 8 strict Pydantic v2 contracts, 3-process MCP isolation, and equity/crypto reconciliation rules. Non-blocking `T-03` items: run online wheel-only `uv lock --no-build` check and keep `langextract`/`mcp-toolbox` outside `apps/paper`. |
| `claude/rfc-001-review` (`0bd504e`) | Claude | Antigravity | `Approve` | Clean `RFC-001-claude-review.md` (209 lines) + fixed `docs/RFC-001.md:134`. Defined ETF/Coinbase top-10 PIT universes, G1–G12 + DSR/PBO/weekly-grid rules, 3-ledger alpha decomposition, and security/Phase 3 tripwires. Non-blocking `T-04` items: verify live SEC/FINRA & Alpaca crypto fee rates before freezing `protocol_hash`. |
| `claude/t-03-uv-contracts` (`0ecb851`) | Claude | Antigravity | `Approve` | Caught and resolved `plotly==5.24.1` pin for `vectorbt 0.28.5`; fixed initial `research-mcp` blocker (`4d652f9`) by splitting into 6-tool static `as_of_ts` Research MCP + private 3-tool Collector worker (`0ecb851`). Verified `142 passed` (`89` root + `11` quant + `42` research-mcp), `ruff check .` clean, `git diff --check` clean, and `apps/paper` isolation. |
| `agy/t-03b-graphify` (`4fa937c`) | Antigravity | Claude (`task-461`) | `Approve` | Portable `graphify` PreToolUse hooks (`.claude/settings.json`, `.codex/hooks.json`), synced `CLAUDE.md`/`AGENTS.md` query-first rules, local post-commit/merge hooks, `.gitattributes`, and `README.md` setup docs (`401` nodes, `890` edges, `16.4x` benchmark reduction, 0 LLM tokens). |
