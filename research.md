# Research Verdict and Implementation Baseline

This file consolidates the source-verified outcomes from the prior research round and is the active baseline for implementation decisions.

## Final Architecture Decision

Use a hybrid architecture for v1:

1. Deterministic risk engine as final execution authority.
2. Multi-agent LLM layer as advisory/research only.
3. Real-time broker connectivity through Moomoo OpenD.
4. Human-in-the-loop approval for all REAL mode executions.

## Source-Verified Findings

1. Moomoo OpenD local gateway is mandatory for SDK operations and is a single operational dependency.
   - Source: https://www.moomoo.com/OpenAPI
   - Source: https://github.com/Litash/moomoo-api-mcp

2. Paper trading (`SIMULATE`) and live (`REAL`) paths differ and must be explicitly separated.
   - Source: https://github.com/Litash/moomoo-api-mcp
   - Source: https://www.moomoo.com/my/paper-trade

3. For real-money systems, deterministic controls must override LLM suggestions.
   - Source: https://github.com/tauricresearch/tradingagents
   - Source: https://github.com/langchain-ai/langgraph
   - Source: https://github.com/quantlib/QuantLib

4. Security posture must include strict secrets handling, redacted logs, and fail-fast startup validation.
   - Source: https://owasp.org/API-Security/
   - Source: https://cheatsheetseries.owasp.org/

## Debate Summary

1. Pure LLM debate systems are explainable but can be slower and non-deterministic.
2. Pure event/rule systems are deterministic and fast but less adaptive.
3. Hybrid model provides stronger operational safety for Bursa retail trading conditions.

## V1 Scope Lock

1. Market: Bursa Malaysia equities only.
2. Broker: Moomoo only.
3. Data: Real data only (no mock feeds).
4. Execution: paper trading first, guarded live mode later.

## Next Implementation Targets

1. Add session health checks and reconnect strategy for OpenD.
2. Add order routing module with idempotency keying and audit ledger.
3. Add Shariah-compliance gate with local cache and fail-safe default deny.
4. Add LangGraph advisory agents wired to live feeds.

## BA Market Research Update (2026-05-29)

### Senior Technical BA Benchmark (Agent + Terminal Stack)

| Tool/Framework | Type | Key Strengths | Weaknesses | Best For | Comparison to Tradey Direction |
| --- | --- | --- | --- | --- | --- |
| TradingAgents | CLI / Multi-Agent (LangGraph) | Role-based agents, firm simulation, research-focused | Limited live execution out of the box | Research and strategy development | Baseline advisory pattern |
| AI-Trader (HKUDS) | Agent-native trading platform | Automated agent trading, community learning | Newer and less mature | Live agent execution | More execution-oriented than TradingAgents |
| CrewAI / AutoGen / LangGraph | General orchestration frameworks | Flexible multi-agent orchestration | Not finance-specific by default | Custom agent systems | Good adapter candidates, not direct core replacement |
| NextTrade | Full platform (UI + algo) | Modern UI and optimization engine | Less agent-heavy | Algo + UI workflows | Strong reference for CLI-to-GUI bridge |

1. Multi-agent strategy layer benchmarks:
   - TradingAgents (LangGraph CLI multi-agent): strongest role-based research baseline and firm-simulation patterns.
   - AI-Trader (HKUDS): more execution-oriented agent-native direction, but lower maturity confidence for immediate v1 dependency.
   - CrewAI/AutoGen/LangGraph (general): orchestration-flexible, but finance controls must be custom-built.
   - NextTrade: closes CLI/GUI gap with modern UI emphasis but less agent-centric by default.

2. Terminal and execution ecosystem benchmarks:
   - FinceptTerminal: strong integrated terminal posture (AI personas, connectors, quant tooling).
   - OpenBB: strong open-source research terminal with extensible integrations.
   - QuantConnect: strong cloud backtest/live quant engine, code-centric workflow.
   - NautilusTrader: strong low-latency performance architecture.
   - Hummingbot/Freqtrade: mature in crypto automation but market-misaligned for Bursa-first scope.

3. MY-market implications from benchmark synthesis:
   - Research depth winner: TradingAgents-style role orchestration.
   - Interactive operator experience winner: Fincept-style integrated panel workflow.
   - Execution/governance fit for current scope: Tradey deterministic core remains the right anchor.

| Tool | Type | Key Features | Pricing | Comparison to Tradey Direction |
| --- | --- | --- | --- | --- |
| FinceptTerminal | Native GUI (C++ / Qt) | AI agents, brokers, node editor, QuantLib, many connectors | Free (AGPL) | Strong GUI/operator baseline |
| OpenBB | CLI + GUI terminal | Open-source research terminal, broad data integrations | Free | Strong research terminal benchmark |
| QuantConnect | Cloud / Lean engine | Backtesting, live trading, algo community | Free tier | Strong quant engine, more code-centric |
| NautilusTrader | High-performance engine (Rust/Python) | Multi-asset, low-latency backtesting/live | Open source | Strong performance reference, lighter GUI/operator ergonomics |
| Hummingbot | Crypto execution bot | Market making and liquidity strategies | Open source | Crypto-specific; out-of-scope for Bursa-first v1 |
| Freqtrade | Crypto execution bot (CLI) | Backtesting and strategy automation | Open source | Crypto-specific; out-of-scope for Bursa-first v1 |

| Aspect | TradingAgents (CLI/Multi-Agent) | FinceptTerminal (GUI) | Winner for MY Market |
| --- | --- | --- | --- |
| Bursa data support | Good via custom data integration patterns | Depends on connector coverage and operator setup | Fincept for immediate GUI usability |
| Agent capabilities | Strong multi-agent research roles | Broad built-in personas with operator UX | TradingAgents for research depth |
| Live execution | Requires tighter execution integration | Stronger broker-integration orientation | Fincept for interactive execution UX |
| Malaysia fit | Highly customizable for local news/sentiment models | Strong interactive terminal feel | Tie when used together in staged architecture |

### Product Benchmark Signals (Source-Verified)

1. Bloomberg Execution Management positioning emphasizes end-to-end workflow, real-time market data access, and auditable/compliant execution workflows across asset classes.
   - Source: https://www.bloomberg.com/professional/product/execution-management/
   - Validation note: public page content may be intermittently challenge-protected; summary is consistent with indexed product snippet captured during this session.

2. TradingView explicitly markets broker-connected chart trading with synchronized order tickets, fast execution paths, and a central trading panel for account monitoring.
   - Source: https://www.tradingview.com/trading/

3. TradingView support docs include recurring broker-connection issues (disconnects, delayed data, auth/2FA edge cases), confirming connectivity resilience is a first-class product requirement.
   - Source: https://www.tradingview.com/support/folders/43000585192-i-ve-got-issues-questions-about-interactive-brokers/

4. Moomoo OpenAPI confirms OpenD as local runtime dependency, cross-platform availability, and SDK path for programmatic trading workflows.
   - Source: https://www.moomoo.com/OpenAPI

### BA Interpretation for Tradey (Bloomberg-Like Goal)

1. End users expect a single pane that combines watchlist/quotes, signals, risk status, account state, and order intent visibility.
2. End users expect uninterrupted runtime behavior; brief broker disconnects should trigger transparent recovery flow, not hard failure.
3. End users expect explicit trading-state safety markers at all times (paper vs live) and auditable action history.
4. End users expect in-context trading controls (order intent and risk envelope) from the same interface used for analysis.
5. End users expect eventual GUI-grade interaction parity even if initial delivery is terminal-first.

### Updated Feature Priorities

1. P0: Connectivity resilience (heartbeat, reconnect supervisor, connectivity event logging).
2. P0: Deterministic and auditable order-intent pipeline (idempotency key, replay-safe ledger).
3. P1: Operator UX expansion toward terminal parity (multi-panel layout: market, signals, risk, positions, account, orders).
4. P1: Integrated news/event panel tied to watched instruments for decision context.
5. P1: Compliance overlays (Shariah gate status and reasons).
6. P1: API boundary for future GUI surface to avoid coupling UX evolution to risk/execution internals.

### Implementation Delta (2026-05-29)

1. P0 connectivity resilience is implemented in runtime watch mode with bounded retry semantics and connectivity lifecycle events.
2. P0 order-intent pipeline is implemented for advisory BUY/SELL outcomes with deterministic idempotency key generation.
3. Duplicate order-intent suppression is now logged as explicit runtime events for audit traceability.
4. Runtime ledger replay validation is implemented to detect orphan duplicate-intent events.
5. Account and positions data path is integrated using Moomoo trade-context queries with explicit demo skip/error events.
6. Execution acknowledgement states are now emitted for newly created intents with replay validation for unacknowledged v2 intents.
7. Immutable operator-state contract boundary is implemented and app-to-dashboard rendering now flows through that contract.
8. Broker reconciliation is now implemented for LIVE auto-approved pending intents, with audit events for matched/missing/stale/orphan classification.
9. Ledger validation now fails on stale reconciliation mismatches while allowing pending keys within configurable grace windows.
10. Operator experience now surfaces broker reconciliation health directly in the dashboard contract and panel, reducing hidden backend-only state.

### Strategy Update (Adopt / Adapt / Avoid)

1. Adopt now:
   - TradingAgents-style role-based advisory decomposition on top of LangGraph contracts.
   - Fincept/OpenBB-inspired operator panel completeness as UX benchmark.

2. Adapt in staged roadmap:
   - NextTrade-like GUI convenience via API-first boundary once core execution reconciliation is complete.
   - General agent frameworks (CrewAI/AutoGen) only behind adapter contract, not as direct core dependency.

3. Avoid for current scope:
   - Crypto-first bot execution stacks as primary runtime path for Bursa-focused v1.
   - Replacing deterministic risk and manual-approval governance with autonomous execution behavior.

### Role Feedback Loop (PO, BA, Dev, QA)

1. PO owns acceptance criteria and release slices tied to end-user outcomes.
2. BA updates this research baseline on every benchmark delta and converts findings into testable product requirements.
3. Dev implements smallest production-safe increment that satisfies SDD gates.
4. QA validates behavior against requirements and feeds defects back to BA for requirement refinement.
