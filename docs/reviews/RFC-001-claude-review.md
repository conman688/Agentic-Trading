# RFC-001 Review: Scope, Statistical Bar, HITL, and Security/Compliance (T-02a)

**Author:** Claude (`claude/rfc-001-review`)
**Reviewers:** Antigravity (first pass), Codex (critical sign-off)
**Inputs:** `docs/RFC-001.md`, `docs/reviews/RFC-001-antigravity-addendum.md`, `docs/reviews/RFC-001-codex-spec.md`
**Verdict:** Approve with required changes. The gates in sections 2 and 3 are the preregistered acceptance rule that `T-04` must freeze into `protocol_hash` before any out-of-sample (OOS) scoring.

This review does not restate the Codex spec. Runtime layout, the 8 Pydantic v2 contracts, the 3-process MCP boundary, the PIT storage rules, the three-ledger mechanics, and bracket reconciliation are owned by `RFC-001-codex-spec.md` §1–§4. This document owns the numbers and the go/no-go rules.

---

## 1. Scope and MVP Minimalism

**Verdict: approve the lean Weeks 1–2 spine.** The spine has three moving parts, which honors "Start with 3":

1. **Data:** direct `alpaca-py` (equities) plus keyless `ccxt` (crypto spot) loaders writing append-only Parquet with DuckDB manifests behind `StorageBackend` / `MarketDataAdapter`.
2. **Backtest:** `vectorbt` in the isolated `apps/quant` lock.
3. **Orders:** the private `alpaca-py` paper adapter in `apps/paper`.

The agent research plane, read MCP, `langextract`, and `mcp-toolbox` must not block `T-04`. Build them only after the deterministic tournament produces a scored verdict. If the tournament returns no winner, the agent plane has nothing to research.

**Required scope changes:**

- **Equity universe defaults to ETFs.** Free PIT single-stock constituent history (including delisted names) is not available from the Weeks 1–2 sources. Use SPY, QQQ, IWM, DIA, and the 11 Select Sector SPDRs. An instrument becomes eligible after 252 listed sessions. A single-stock universe is admissible only with a qualified PIT membership source that includes delisted names.
- **Crypto universe rule.** Use Coinbase USD spot pairs via keyless `ccxt` as the reference venue. At each month-end cutoff, take the top 10 assets by trailing 90-day median USD volume among assets with at least 365 days of listing history. Exclude stablecoins, wrapped or staked derivatives, and exchange tokens. If delisted pairs cannot be fetched, record the survivorship caveat and apply the BTC/ETH robustness check in gate G12.
- **`yfinance` is banned from any scoring manifest.** It may be used only for local exploration, never as tournament input.

**Promotion criteria.** Promote a component only when every listed condition holds. A promotion is its own branch and needs cross-review.

| Component | Promote when all of these hold |
| --- | --- |
| `ArcticDB` | (a) A measured trigger exists: the store exceeds 20 GB, the p95 manifest query in the tournament loop exceeds 2 s, or a second concurrent writer or `s3://` backend is required. (b) A wheel-only `uv sync --locked --no-build` succeeds on CPython 3.12.5 `arm64` in its own lab lock. (c) A full tournament replay from ArcticDB produces a byte-identical `TournamentScorecard` digest to the Parquet replay on the same manifest. (d) Bitemporal reads reproduce `available_at_ts <= as_of_ts` selection on a fixture with late revisions and deletions. |
| `OpenBB` | (a) A required dataset is unavailable from `alpaca-py` / `ccxt`, such as PIT fundamentals or a licensed feed. (b) It resolves in its own lock without changing any pinned version in `apps/quant` or `apps/paper`. (c) On the overlapping instruments and dates, bars match the direct adapter within 1 bp on close and exactly on session dates. (d) The provider's license permits the intended use (personal in Phase 1–2, redistribution in Phase 3). |

---

## 2. Tournament Statistical Bar and Pass/Fail Gates

### 2.1 Preregistration and trial accounting

- **Archetype cap:** at most 3 strategy archetypes per sleeve (for example breakout trend, pullback mean reversion, momentum rotation). Each has at most 3 free parameters on a coarse grid of at most 27 configurations. This caps the tournament at 81 configurations per sleeve and 162 in total.
- **Trial ledger:** every configuration ever evaluated on any data is appended to a hashed trial ledger. The ledger count `N_trials` is never reset, including across reruns after a failed tournament.
- **Freeze:** data manifest, universe rules, archetypes, grids, cost schedule, fold boundaries, and this gate table are hashed into `protocol_hash` before the first OOS evaluation. Any change after the freeze invalidates the run, and the rerun's configurations are added to `N_trials`.
- **Fixed risk for scoring:** score both sleeves at 1.0% NAV risk per trade (the RFC upper bound), long-only, no leverage, idle cash earning 0.

### 2.2 Splits, purging, and embargo

- **Common window:** 2018-01-01 through the last complete calendar month before the freeze, for both sleeves.
- **Holding cap `H_max`:** 20 sessions for equities and 28 calendar days for crypto. Trades still open at `H_max` exit at the next eligible open.
- **Walk-forward:** expanding training window with a minimum of 36 months. Test blocks are 6 calendar months, starting 2021-01-01 and ending at the holdout start. Parameter selection happens only inside each fold's training window. The stitched OOS series measures the selection procedure, not a single hand-picked configuration.
- **Purge:** drop every training label whose outcome window `[entry, entry + H_max]` overlaps the following test block.
- **Embargo:** `H_max` bars after each test block wherever training data follows it (this applies to the CPCV check below).
- **Sealed holdout:** the final 12 calendar months of the common window. It is scored exactly once after the walk-forward gates are computed.
- **Overfitting check:** run combinatorially purged cross-validation (CPCV) with 6 groups and 2 test groups (15 splits) across the preregistered grid. Compute the probability of backtest overfitting (PBO) with CSCV.

### 2.3 Sample size and dependence

- Do inference on **daily sleeve returns**, not on per-trade returns. Overlapping swing trades and correlated instruments make per-trade observations dependent.
- Sharpe standard errors use Newey–West HAC with lag `H_max`.
- Effective sample size: `N_eff = T / (1 + 2 Σ_{k=1}^{H_max} (1 − k/(H_max+1)) ρ_k)` on daily returns.
- Trade-level confidence intervals use a cluster bootstrap that resamples entry-week clusters (10,000 resamples, seed fixed in the protocol).
- Deflated Sharpe uses `N_eff` in place of raw `T`, which is conservative.

### 2.4 Cost, slippage, and gap baseline

Fills follow Codex spec §4: next eligible open for entries, adverse path on ambiguous bars, and `min(stop_trigger, eligible_open)` for already-active gapped stops. Costs are applied on top of those fills.

| Item | Equities baseline | Crypto baseline | 2x stress |
| --- | --- | --- | --- |
| Commission / fee | $0 commission plus SEC Section 31 and FINRA TAF on sells at the PIT-effective published rate | 25 bps taker per side (Alpaca lowest tier; taker assumed whenever maker status is unknown) | Fees doubled |
| Spread plus slippage | 5 bps per side | 10 bps per side for BTC and ETH, 20 bps for other majors | Doubled |
| Gap-through stop | Gap fill formula, then baseline slippage | Stop price or the first valid open after a feed gap, whichever is worse, then slippage | Additional 0.25 × ATR(14) adverse on every stop fill |
| Liquidity cap | Order notional ≤ 1% of 20-day median dollar volume | ≤ 0.5% of 20-day median venue USD volume | Caps halved |
| Benchmark | SPY total return, buy and hold, one entry cost | BTC spot buy and hold on the reference venue, one entry fee | Same |

Annualize each sleeve natively: `sqrt(252)` on equity sessions and `sqrt(365)` on crypto UTC days, using net daily returns in excess of the 3-month T-bill rate known at each date. Sortino uses a 0 daily excess target and downside deviation over all days. For the head-to-head comparison, resample both sleeves to a common Friday-close weekly grid and annualize with `sqrt(52)`. This removes the 252-versus-365 calendar asymmetry.

### 2.5 Gates (each sleeve must pass every gate on the stitched walk-forward OOS series unless noted)

| Gate | Rule |
| --- | --- |
| G1 Sharpe | Net annualized Sharpe ≥ 0.75 at baseline costs and ≥ 0.50 at 2x stress |
| G2 Sortino | Net annualized Sortino ≥ 1.0 at baseline |
| G3 Drawdown | Max drawdown ≤ 20% for equities and ≤ 25% for crypto, and ≤ 0.75 × benchmark max drawdown over the same dates |
| G4 Expectancy | Net expectancy ≥ +0.20R at baseline and ≥ +0.10R at 2x stress. The 95% one-sided cluster-bootstrap lower bound of stressed expectancy must be > 0 |
| G5 Deflated Sharpe | DSR ≥ 0.95 using `N_trials` from the ledger, the cross-trial Sharpe variance, OOS skew and kurtosis, and `N_eff` |
| G6 Overfitting | PBO ≤ 0.25 |
| G7 Benchmark | Net Sharpe ≥ benchmark Sharpe on matched dates, and daily alpha versus the benchmark is > 0 with HAC one-sided p ≤ 0.05 |
| G8 Sample | ≥ 100 closed OOS trades, ≥ 50 distinct entry-week clusters, `N_eff` ≥ 500 daily observations, and time in market ≥ 15% of OOS days |
| G9 Concentration | No single fold supplies > 25% of trades or > 40% of net P&L. No single instrument supplies > 30% of net P&L |
| G10 Stability | ≥ 60% of walk-forward folds have positive net return. No fold breaches the G3 drawdown cap |
| G11 Holdout | On the sealed holdout alone: ≥ 25 closed trades, net Sharpe > 0, stressed expectancy > 0, and drawdown within G3 |
| G12 Data | ≥ 99% of required instrument-session bars present, reproducible PIT universe from the manifest, and no `yfinance` input. Crypto must also show positive stressed expectancy restricted to BTC and ETH only |

### 2.6 Crowning rule and no-winner criteria

1. **Exactly one sleeve passes:** it wins.
2. **Both pass:** compute the weekly common-grid Sharpe difference with a stationary block bootstrap (mean block length 4 weeks, 10,000 resamples, fixed seed). The sleeve with higher stressed Sharpe wins only if `P(ΔSharpe > 0) ≥ 0.90`. Otherwise the result is a tie, and the preregistered tiebreak selects **US Equities**, because it is the only sleeve with a Phase 1 broker paper path.
3. **No winner** is declared, and Phase 1 stays backtest-only, if any of these holds:
   - Neither sleeve passes all of G1–G12.
   - A protocol violation occurs: a hash mismatch, a post-freeze edit, or any OOS or holdout read before the freeze.
   - Data coverage or the PIT universe fails G12 for both sleeves.
   - The only passing sleeve depends on a single instrument (G9) or a single regime fold (G10).

   After a no-winner result, return to hypothesis generation with the same trial ledger.

### 2.7 Gate to ever risk live capital

A tournament win authorizes forward paper trading only. Live capital additionally requires all of the following:

- At least 120 calendar days and at least 40 closed `live_paper` trades on the winning sleeve. If crypto wins, live capital first requires the Phase 2 crypto execution adapter and its own forward paper period, because Phase 1 crypto is `shadow_only`.
- Forward `shadow_det` stressed expectancy > 0, and not below the 5th percentile of bootstrapped 40-trade means from the backtest (a decay check).
- Median realized slippage ≤ the modeled baseline, and 90th percentile ≤ 2x the baseline.
- Zero unresolved reconciliation issues. No `unprotected_alert` lasting longer than one polling cycle.
- Human Alpha not significantly negative under section 3.
- Explicit written user approval. A suggested starting point is ≤ 10% of intended capital at 0.25% NAV risk per trade for the first 60 trades.

---

## 3. HITL Behavioral Failure Modes and Alpha Evaluation

### 3.1 Daily-swing biases and controls

| Bias | How it shows up | Required control |
| --- | --- | --- |
| Automation and narrative bias | LLM Bull prose persuades the approver | Show deterministic metrics and the Bear case first. Collapse the Bull summary by default |
| Recency and hot hand | Approval rate rises after wins and falls after losses | Hide open P&L and the recent streak on the approval screen. Track approval rate against the trailing 10-trade outcome |
| Loss aversion and disposition effect | Early manual exits on winners, held losers | Exits stay deterministic brackets. Phase 1 humans can neither widen stops nor move targets. A manual close is logged as an override with a reason and a counterfactual |
| Size escalation | Upward edits after a run of wins | `EDIT SIZE` may only reduce size in Phase 1 |
| Rubber-stamping and approval fatigue | Approval rate near 100% with sub-10-second decisions | Log decision latency. Flag the human gate as non-informative if approval rate is > 95% over 30 setups |
| Selective attention | Busy days lead to expiries that differ from deliberate rejects | A TTL expiry counts as an abstention and stays in the cohort denominator |
| Overconfidence | Conviction does not predict outcome | Record pre-decision confidence on a 1–5 scale and report its calibration against realized R |

### 3.2 Alpha definitions

Each `setup_id` in the `shadow_det` cohort `i = 1..N` gets:

- `R_i^det`: stressed-cost R outcome simulated under the `shadow_det` rules.
- `a_i`: 1 if the agent passed the setup on time, otherwise 0.
- `R_i^agt`: the same setup simulated from the agent's decision time.
- `h_i`: 1 if the human approved on time and the setup passed preflight. `h_i = 0` whenever `a_i = 0`.
- `s_i ≤ 1`: the approved size as a fraction of the deterministic size.
- `R_i^hum`: the human decision replayed on the agent simulator.
- `R_i^live`: the actual `live_paper` outcome. For crypto, use the forward simulation.

All values share the deterministic initial-risk denominator. A skipped setup contributes 0.

| Effect | Paired per-setup difference |
| --- | --- |
| Agent selection | `a_i·R_i^det − R_i^det` |
| Agent delay | `a_i·(R_i^agt − R_i^det)` |
| Human selection and size | `h_i·s_i·R_i^hum − a_i·R_i^agt` |
| Execution (equities) | `h_i·(R_i^live − s_i·R_i^hum)` |

Agent Alpha is the mean of the selection and delay terms. Human Alpha is the mean of the human selection-and-size term. Execution is reported separately as cost drift, not as alpha.

### 3.3 Test

- **Statistic:** the mean paired difference per cohort setup. Uncertainty comes from a cluster bootstrap by entry week (10,000 resamples, fixed seed).
- **Looks:** three preregistered checkpoints at N = 60, 120, and 200 cohort setups. Each look uses one-sided α = 0.0167 (Bonferroni over 3 looks).
- **Minimum before any conclusion:** at least 20 setups that the gate removed, such as vetoes, rejects, or expiries.
- **Decision:**
  - The lower bound is > 0: alpha is positive and the gate keeps veto power.
  - The upper bound is < 0: alpha is harmful. A harmful agent result switches the Bear Agent to advisory-only and triggers a prompt and strategy review. A harmful human result triggers a ticket redesign and a pause-and-review.
  - Otherwise the result is inconclusive. Keep the gate and claim no alpha.
- **Power:** with SD(R) ≈ 1.2 and N = 120, the standard error is about 0.11R. Only effects of roughly |0.3R| per setup or larger are detectable in Phase 1. Report this power limit with every result.

**Invariant:** no alpha result, positive or negative, removes or bypasses mandatory human confirmation for any Phase 1 broker paper entry.

---

## 4. Security and Phase 3 Compliance Boundaries

### 4.1 Air-gap audit (findings beyond Codex spec §3)

1. **Agent influence must only subtract.** Instrument, side, entry, stop, target, and size come only from the deterministic `QuantSignalPacket` and the risk engine. The dossier can only pass or veto a setup. It cannot create a setup, raise size, or alter levels. Add a property test asserting that the proposal terms are invariant to arbitrary dossier content. This makes injected text unable to change an order.
2. **The human is also an injection target.** Dossier prose rendered in the TUI can carry social-engineering text ("urgent, approve now") and terminal escape sequences. Strip ANSI, control, and bidirectional Unicode characters. Cap prose length. Label the block as untrusted. Render symbol and levels only from the trusted instrument registry.
3. **Tool outputs re-enter model context.** Read MCP responses must be typed numbers, IDs, and enums. Do not expose free-text fields such as corporate-action descriptions or issuer names from providers.
4. **Memory poisoning.** Post-mortem recall must be built from typed trusted fields (setup type, R, exit reason) plus schema-validated agent text. Never store or recall raw external text.
5. **`langextract` boundary.** Run it as a separate extraction worker inside the research plane, never in `apps/paper`. It may hold only a scoped model-gateway identity. The collector fetches source documents from pinned origins (for example SEC EDGAR); the agent never fetches them. Verify every extracted span against the hash of the source bytes. Extend the PROJECT.md cache key to `(instrument_id, source_revision, extractor_version, prompt_hash)`, so a prompt change cannot serve stale or poisoned extractions. Grounded spans prove provenance, not truth: injected text inside a filing is still grounded and must still be treated as untrusted.
6. **`mcp-toolbox` boundary.** Use a static `tools.yaml` with parameterized queries only. Do not enable `execute_sql` or prebuilt generic tools. Every query requires `as_of_ts`. Open published projection copies read-only (`mode=ro&immutable=1`) and never the live journal. Use a stdio or loopback-only transport. Pin the version. Projections exclude approval tokens, nonces, account numbers, and idempotency keys.
7. **Model gateway egress.** The research sandbox needs model API egress. This is an exfiltration channel, so the sandbox must hold no secrets. The model API key lives in the gateway, not in the sandbox.
8. **Accepted residual risk.** A compromised host defeats the air-gap. This is accepted for personal Phase 1 and becomes unacceptable in Phase 3.
9. **Pattern day trader rule.** Alpaca paper enforces the rule below $25k equity, and a same-day bracket stop-out counts as a day trade. Keep paper equity at or above $25k or model the restriction.

### 4.2 Phase 3 regulatory tripwires (each requires US securities counsel before launch)

| Tripwire | Why it triggers | Required response |
| --- | --- | --- |
| Personalized advice for compensation | `TradeProposal` sized to a user's NAV is personalized. The publisher's exclusion (*Lowe v. SEC*) covers only impersonal, general publications | RIA registration (state, or SEC if eligible). Do not rely on the internet-adviser exemption without counsel review of its current amended form |
| Discretionary authority | Auto-execute, approve-all, or agent-initiated orders | Keep per-order user approval, or register and accept discretionary obligations |
| Broker-dealer activity | Routing orders, transaction-based pay (per-trade fees, PFOF, broker revenue share), or handling funds | Flat subscription pricing only. Users execute through their own broker (BYOB) |
| Custody | Stored broker credentials with withdrawal or transfer scope | OAuth scopes limited to trading and reads, never money movement. Review the custody rule (Advisers Act Rule 206(4)-2) |
| Marketing hypothetical performance | Showing backtest or tournament results to the public | Comply with the Marketing Rule (206(4)-1) hypothetical-performance policies, or do not show them |
| AI claims | Claims of "AI alpha" | SEC "AI-washing" enforcement precedent (2024). Every performance claim must be substantiated |
| Crypto | Touching user funds, or offering perpetuals to US retail | Money-transmitter and NY BitLicense analysis. CFTC rules for derivatives. Stay spot-only |
| Data licensing | Redistributing Alpaca or SIP data, or any `yfinance` data | Exchange display agreements and licensed feeds. Hard-remove `yfinance` |
| Privacy and identity | Storing user account data | Reg S-P and Reg S-ID if registered, plus state privacy laws, broker partner security reviews, and SOC 2 |

---

## 5. Required Changes Summary

1. `T-04` freezes sections 2.1–2.6 into `protocol_hash` and implements the trial ledger.
2. Default the equity universe to ETFs and adopt the crypto PIT universe rule in section 1.
3. Make `EDIT SIZE` reduce-only. Make exits deterministic and human-immutable in Phase 1.
4. Add the "agent influence only subtracts" property test and TUI output sanitization.
5. Extend the `langextract` cache key. Lock `mcp-toolbox` to static, `as_of_ts`-scoped, read-only tools.
6. Done in this branch: `docs/RFC-001.md` §4 step 2 (`RESEARCHED`) now reads exposure through the static read interface's sanitized PIT projections, not direct `alpaca-mcp-server` tools.
