# Agentic Trading — Project Guide

> Canonical source of truth for **all** agents (Antigravity, Claude Code, Codex).  
> Keep this file current; `CLAUDE.md`, `AGENTS.md`, and `.agents/rules/` all point here.

## 1. Overview & Locked Phase 1 Scope
- **Project:** `agentic-trading` (reference spec: `docs/RFC-001.md`)
- **Repository:** Local Git repo at `~/Desktop/agentic-trading`
- **Phase 1 Mode:** **Paper & backtest only** until positive out-of-sample expectancy is proven.
- **Market Scope:** Market-agnostic backtest/paper core running a **head-to-head out-of-sample tournament** between **US Equities** and **Crypto Majors** (no low-liquidity on-chain memecoins in Phase 1).
- **Timeframe:** **Daily bars / multi-day swing** (normalize metrics fairly across 252 equity days vs. 365 crypto days).
- **Agent Boundary:** Deterministic code owns backtest signals, walk-forward scoring, risk, sizing, and execution. AI agents own hypothesis generation, robustness checks, forward paper Bull/Bear falsification, and post-mortems.

## 2. The One Rule (Non-Negotiable)
> **One agent per branch/worktree, and never let the author be the sole reviewer.**

1. **Branch & Worktree Isolation:** Never have two agents edit the same working tree at the same time. Create a dedicated branch/worktree per task:
   ```bash
   git worktree add ../agentic-trading-<agent>-<task> -b <agent>/<task>
   ```
   Examples: `claude/rfc-review`, `codex/contracts-and-uv`, `agy/tournament-harness`.
2. **Mandatory Cross-Review:** Every non-trivial change (architecture RFCs, schemas, backtests, risk code) must be reviewed by a **different** agent/model family before merging into `main`:
   - Inspect `git diff main...HEAD` against `PLAN.md` and `docs/RFC-001.md`.
   - Verify edge cases, PIT / zero-lookahead integrity, numerical/financial correctness, and test coverage.
   - Record the review outcome in `PLAN.md`.
3. **Scoped Ownership:** Only modify files belonging to your assigned task in `PLAN.md`.

## 3. Recommended Role Split
- **Antigravity:** Orchestration, integration, spec/plan alignment (`/plan`, `/grill-me`), first-pass/incremental diff reviews & local test verification, parallel exploration (`/teamwork`), and browser/E2E UI verification (`/browser`).
- **Claude / Claude Code (Main Coder):** Primary implementation (`T-03`, `T-04`, etc.), quant rigor & statistical bar (`T-02a`), security boundaries, strategy/risk logic, and deep RFC design.
- **Codex (Critical Sign-Off Reviewer):** Dependency compatibility (`uv` / Python ≤3.13), Pydantic v2 interface contracts, failure-mode specs (`T-02b`), and one-shot adversarial sign-off on high-risk financial/security diffs (contracts, PIT storage, risk engine, execution/reconciliation).
- **Caveman Always-On (Claude & Codex):** Both Claude (`~/.claude/plugins/cache/caveman/caveman/4.0.1`) and Codex (`~/.codex/plugins/cache/caveman/caveman/4.2.0`) always run in `caveman` mode for session/CLI replies (and `caveman-review` for diff reviews), keeping persisted code, docs, and commits in clear plain prose.
- **Deterministic Pre-Review Gate (Token Conservation):** Before invoking Codex for any critical sign-off, Antigravity verifies `uv sync --locked`, `pytest`, `ruff`, and `git diff --check` locally and passes only scoped diffs (plus `graphify` AST queries once `T-03b` is live).

## 4. Trading & Safety Guardrails
- **Point-in-Time (PIT) Integrity:** Every dataset, feature, and agent tool call must enforce an explicit `as_of_ts` (zero look-ahead bias).
- **Zero-Trust Research Plane:** Research agents are read-only with respect to brokerages and have zero write keys or unsandboxed shell execution.
- **Paper / Dry-Run First:** No live capital or live order execution until Phase 1 tournament + paper HITL exit gates pass and the human explicitly approves.
- **Runtime LLM Setup Cap & Caching:** Deterministic `vectorbt` screening runs at zero LLM cost; only top-ranked setups (capped per day) enter LLM research/Bear falsification, and `langextract` extractions are cached by `(instrument_id, source_revision, extractor_version, prompt_hash)`.
- **No Secrets in Git:** Keep API keys, wallet seeds, and tokens in `.env` (gitignored)—never commit or echo them.

## 5. Architecture & Commands
- **Python Environment:** Managed with `uv 0.11.8` pinned to **CPython `3.12.5`** (root workspace for `packages/contracts` + `apps/paper`; separate `uv.lock` environments for `apps/quant` and `apps/research-mcp` per [RFC-001-codex-spec.md](docs/reviews/RFC-001-codex-spec.md)).
- **Install / Test / Lint:**
  - Root (`packages/contracts` + `apps/paper`): `uv sync --locked --all-packages && uv run --locked pytest -q && uv run --locked ruff check .`
  - Paper-only runtime sync: `uv sync --locked --package trading-paper --no-build --no-install-local && uv sync --locked --package trading-paper`
  - Quant (`apps/quant`): `(cd apps/quant && uv sync --locked && uv run --locked pytest -q)`
  - Research MCP (`apps/research-mcp`): `(cd apps/research-mcp && uv sync --locked && uv run --locked pytest -q)`
