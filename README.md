# Agentic Trading

Semi-agentic quantitative trading system built around a strict separation of responsibilities: **deterministic code owns math, risk, sizing, and execution; AI agents own hypothesis generation, robustness design, Bear-case falsification, and post-mortems**.

> **Status:** Phase 1 Core Workspace & Contracts Complete (`T-01`, `T-01b`, `T-02a`, `T-02b`, `T-03` done; `T-03b` and `T-04` next).  
> **Operating Mode:** Paper and backtest only until out-of-sample positive expectancy is statistically proven and human-approved.

---

## Phase 1 Scope & Guardrails

- **Head-to-Head Tournament:** Market-agnostic backtest/paper core evaluating **US Equities** vs. **Crypto Majors** on **daily bars / multi-day swing** (no low-liquidity on-chain memecoins).
- **Lean Weeks 1–2 Spine ("Start with 3"):** Local append-only **Parquet + DuckDB** manifests (`available_at_ts <= as_of_ts`), `vectorbt` for vectorized tournament screening, and a private `alpaca-py` Paper adapter for long-only whole-share US equity brackets (crypto majors evaluated in deterministic backtest + `shadow_only` forward simulation).
- **Point-in-Time (PIT) Integrity:** Zero look-ahead bias across datasets, features, universe snapshots, and agent tool calls (`as_of_ts`).
- **Zero-Trust Research Plane:** Research agents hold zero brokerage credentials or shell access and consume only static, `as_of_ts`-bounded read projections.
- **Two-Phase Commit (HITL):** Every broker paper order requires human approval followed by a live preflight staleness/slippage check and single-writer SQLite WAL outbox dispatch.

---

## Repository Layout

| Path | Purpose |
| --- | --- |
| [`packages/contracts/`](packages/contracts/) | Market-agnostic Pydantic v2 contracts, `research_gate`, and PIT protocols (`MarketDataAdapter`, `StorageBackend`) |
| [`apps/paper/`](apps/paper/) | Isolated trusted paper execution workspace (`trading-contracts` + `alpaca-py` only) |
| [`apps/quant/`](apps/quant/) | Standalone quant environment (`ParquetDuckDBStore`, `vectorbt`, `numba`, `ccxt`, `duckdb`, `pyarrow`) |
| [`apps/research-mcp/`](apps/research-mcp/) | Standalone 6-tool `as_of_ts` static Research MCP server + private 3-tool Collector worker |
| [`PROJECT.md`](PROJECT.md) | Canonical project guide, safety guardrails, and **The One Rule** |
| [`PLAN.md`](PLAN.md) | Active task ownership, effort/routing policy, and cross-review log |
| [`docs/RFC-001.md`](docs/RFC-001.md) | System architecture, repo triage, HITL state machine, and phased roadmap |
| [`docs/reviews/RFC-001-antigravity-addendum.md`](docs/reviews/RFC-001-antigravity-addendum.md) | Phase 1 hardening addendum and local host baseline notes |
| [`docs/reviews/RFC-001-codex-spec.md`](docs/reviews/RFC-001-codex-spec.md) | `uv` / CPython 3.12 isolation spec, 8 Pydantic v2 contracts, MCP split, and bracket reconciliation |
| [`docs/reviews/RFC-001-claude-review.md`](docs/reviews/RFC-001-claude-review.md) | Phase 1 statistical bar (G1–G12), HITL alpha evaluation, and security/compliance review |
| [`.env.research.example`](.env.research.example) | Research-plane env template (zero brokerage keys) |
| [`.env.paper.example`](.env.paper.example) | Trusted paper-execution env template (`TRADING_MODE=paper`, `ALLOW_LIVE_TRADING=false`) |
| [`CLAUDE.md`](CLAUDE.md), [`AGENTS.md`](AGENTS.md), [`.agents/rules/`](.agents/rules/multi-agent-workflow.md) | Multi-agent workflow, worktree isolation, and `caveman` rules |

---

## Multi-Agent Workflow ("The One Rule")

1. **One agent per branch/worktree:** Never edit a shared dirty working tree (`git worktree add ../agentic-trading-<agent>-<task> -b <agent>/<task>`).
2. **Mandatory cross-review:** No agent merges its own code to `main`.
   - **Claude (`--model opus`):** Main coder (`T-03`, `T-04`, etc.) and quant rigor review (`T-02a`).
   - **Antigravity:** Orchestration, integration, deterministic pre-review checks (`uv sync`, `pytest`, `ruff`, `git diff --check`), and first-pass/incremental reviews.
   - **Codex (`gpt-6.2-sol`):** Dependency/contract/failure-mode spec (`T-02b`) and one-shot critical sign-offs on financial/security milestones.

---

## Environment Baseline

- **Toolchain:** `uv 0.11.8` + **CPython `3.12.5`** (isolated root workspace for `packages/contracts` + `apps/paper`; standalone lockfiles for `apps/quant` and `apps/research-mcp`).
- **Install / Test / Lint:**
  ```sh
  uv sync --locked --all-packages && uv run --locked pytest -q && uv run --locked ruff check .
  (cd apps/quant && uv sync --locked && uv run --locked pytest -q)
  (cd apps/research-mcp && uv sync --locked && uv run --locked pytest -q)
  ```
- **Code Graph (`graphify`, gitignored in `graphify-out/`):**
  ```sh
  graphify update . --no-cluster && graphify cluster-only . --no-viz --no-label
  graphify hook install   # installs local git hooks and the merge.graphify.driver referenced by .gitattributes
  ```
