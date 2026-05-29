# Tradey Spec-Driven Development Artifact

This document is the single source of truth for Spec-Driven Development (SDD) in this repository.
It adapts the github/spec-kit flow into one file for rapid MVP execution.

## 0. Meta

- Project: Tradey (Bursa Malaysia AI Trading Platform)
- Scope Level: MVP to guarded-live
- Primary Market: Bursa Malaysia equities
- Primary Broker for v1: Moomoo OpenD API
- SDD lifecycle: constitution -> specify -> clarify -> plan -> tasks -> analyze -> implement
- Last Updated: 2026-05-29

## 1. Constitution (Project Principles)

1. Real-data only path. Mock market data is not allowed for core trading flows.
2. Deterministic controls are the final authority on execution decisions.
3. Manual approval is mandatory for REAL mode in v1.
4. Every recommendation must carry evidence and timestamp.
5. All decisions and state transitions are written to immutable audit logs.
6. Unknown compliance state defaults to deny.

## 2. Problem Statement

Retail and semi-professional traders in Malaysia need a single platform that combines live market visibility,
multi-agent AI advisory signals, and deterministic risk controls before any trade intent is accepted.
Most available tools either lack local broker integration, lack explainable controls, or do not support
Shariah-aware filtering.

Tradey addresses this by combining:

1. Live Bursa quotes via Moomoo OpenD.
2. Multi-agent advisory pipeline for structured recommendations.
3. Deterministic risk gating plus manual live approval.
4. Terminal-first operator dashboard with explicit trading mode status.

## 3. Goals and Non-Goals

### 3.1 Goals

1. Provide end-to-end quote -> advisory -> risk decision flow using real data.
2. Ensure zero unapproved REAL orders in v1.
3. Expose explicit mode state everywhere: SIMULATING (PAPER TRADE) or LIVE TRADING.
4. Support one-command operator experience for runtime monitoring and review.
5. Maintain an auditable ledger for every decision.
6. Preserve a modular architecture that can bridge terminal-first workflows with future GUI parity.

### 3.2 Non-Goals (v1)

1. Fully autonomous unattended live execution.
2. Multi-broker production execution.
3. Derivatives, options, and futures.
4. Advanced portfolio optimization across asset classes.

## 4. Constraints and Assumptions

1. OpenD must be reachable from the local machine.
2. Credentials and firm configuration are account-specific.
3. Regulatory and broker-policy checks are required before real capital deployment.
4. v1 secrets are currently file-based but must remain git-ignored.
5. Runtime environment is macOS-first for keychain migration path.
6. v1 remains terminal-first while GUI-grade workflow parity is delivered in staged increments.

## 5. System Context and Architecture

### 5.1 High-Level Components

1. Data ingress: Moomoo OpenD quote connector.
2. Advisory layer: multi-agent pipeline (technical + risk advisor, extensible).
3. Deterministic risk gate: pre-trade sanity policy.
4. Human approval gate: mandatory in REAL mode.
5. Operator interface: terminal dashboard.
6. Audit layer: JSONL event ledger.

### 5.2 Runtime Flow

1. Load validated config.
2. Resolve effective mode (config + CLI override).
3. Fetch live quote.
4. Run deterministic risk gate.
5. Run advisory pipeline.
6. Render dashboard and log event trail.
7. Enforce manual gate in REAL mode.

## 6. Domain Model and Contracts

### 6.1 Core Domain Objects

1. QuoteSnapshot:
   - symbol, last_price, open_price, high_price, low_price, prev_close_price.
2. RiskDecision:
   - allowed, reason.
3. AgentSignal:
   - agent_name, direction(BUY/SELL/HOLD), confidence(0..1), reasoning, timestamp.
4. PipelineOutput:
   - signals[], risk_approved, risk_reasoning, final_action(BUY/SELL/HOLD/BLOCKED).
5. AgentRecommendation:
   - direction, confidence, reasoning, risk_approved.

### 6.2 Interface Contracts

1. Quote connector contract:
   - Input: moomoo config + symbol + timeout.
   - Output: QuoteSnapshot.
   - Failure: QuoteConnectorError with actionable message.
2. Pipeline contract:
   - Input: QuoteSnapshot + TradingConfig + mode.
   - Output: PipelineOutput.
3. Risk gate contract:
   - Input: QuoteSnapshot + TradingConfig.
   - Output: RiskDecision.

## 7. Quality Gates (Spec-Kit Style Phase Gates)

### Gate G0: Foundation Ready

Exit criteria:

1. Config validation rejects invalid mode, missing keys, and bad file permissions.
2. Mode label appears explicitly in logs.
3. Quote fetch path works with bounded timeout.

### Gate G1: Advisory Pipeline Online

Exit criteria:

1. Multi-agent pipeline returns structured PipelineOutput.
2. At least one agent signal is emitted for valid quote context.
3. Risk advisor can BLOCKED/BUY/SELL/HOLD outcomes deterministically.

### Gate G2: Operator Dashboard Active

Exit criteria:

1. Terminal dashboard renders mode banner, quote panel, agent panel, and risk panel.
2. Dashboard output includes recent event trail.
3. Non-interactive rendering path does not crash CI/test runs.

### Gate G3: Guarded Live Enforcement

Exit criteria:

1. REAL mode always triggers manual gate when required.
2. No downstream execution proceeds without explicit operator approval path.
3. Ledger records mode and gating decisions.

## 8. Requirements (Testable)

### Functional Requirements

1. System shall fetch live quote data for configured watch symbol from OpenD.
2. System shall reject invalid Bursa symbol formats in deterministic gate.
3. System shall reject non-positive last price.
4. System shall reject quote when single-lot implied value exceeds configured limit.
5. System shall provide pipeline advisory output with structured signals.
6. System shall show explicit mode state in logs and dashboard.
7. System shall append quote, risk, and mode events to runtime ledger.
8. System shall perform periodic OpenD reachability checks in watch mode.
9. System shall treat quote connectivity failures as retryable only for connectivity-related failures.
10. System shall bound consecutive connectivity retries and emit explicit connectivity_lost event before exit.
11. System shall construct immutable order intents for actionable BUY/SELL outcomes only.
12. System shall generate deterministic idempotency keys for order intents and log duplicate suppression outcomes.
13. System shall provide replay validation for order-intent ledger consistency before guarded-live progression.
14. System shall fetch broker account snapshot and positions when account panel is enabled, and emit explicit skipped/error events when unavailable.
15. System shall emit execution acknowledgement states for newly created order intents and fail validation for unacknowledged v2 intents.
16. System shall keep advisory orchestration pluggable (LangGraph-first, framework-agnostic contract) to support TradingAgents-style roles and future alternatives.
17. System shall provide Bloomberg-like workflow parity over time: market context, signals, risk, account, positions, orders, and event/news context.
18. System shall maintain a benchmark-driven architecture decision trail for agent stack, execution stack, and operator experience stack.
19. System shall expose an immutable operator-dashboard state contract between runtime orchestration and presentation surfaces.
20. System shall reconcile live auto-approved broker-pending order intents against broker order history and classify matched, missing, stale-missing, and orphan broker keys.

### Non-Functional Requirements

1. Quote request timeout shall be configurable.
2. Pipeline evaluation shall be deterministic in v1.
3. Mode resolution shall be auditable when CLI override is used.
4. System startup shall fail fast on invalid configuration.

## 9. Task Breakdown (Current Execution Backlog)

### 9.1 In Progress

1. Add Shariah gate cache and policy updater.
2. Define advisory-orchestrator adapter boundary so alternative agent frameworks can be evaluated without breaking runtime contracts.

### 9.2 Next

1. Migrate secrets from file to macOS keychain.
2. Persist broker idempotency-key propagation from execution adapter to broker order remark/client fields.
3. Add market context/event panel to operator dashboard.
4. Expose operator state boundary over HTTP/WS for future GUI integration.

### 9.3 Deferred

1. Multi-broker abstraction for M+ Global and others.
2. Dedicated backtesting integration for Bursa-specific datasets.

## 10. Verification and Acceptance Plan

### 10.1 Mandatory Automated Checks

1. Unit tests for risk policy.
2. Unit tests for mode resolution and labels.
3. Unit tests for manual gate behavior.
4. Unit tests for pipeline output contract.
5. Dashboard smoke tests.

### 10.2 Manual Checks

1. Run SIMULATE mode and verify green mode banner.
2. Run LIVE mode and verify red mode banner plus manual gate warning.
3. Verify event ledger contains run_mode, quote_snapshot, risk_decision, and pipeline output event.

## 11. Traceability Matrix

1. Principle "real-data only" -> quote connector + no mock data path.
2. Principle "deterministic controls final authority" -> risk policy + manual gate.
3. Principle "explicit mode state" -> _mode_label logs + dashboard banner.
4. Principle "auditable decisions" -> runtime/event_ledger.jsonl.

## 12. Decision Log

2026-05-29

1. Locked v1 execution scope to Moomoo.
2. Adopted multi-agent pipeline pattern with deterministic v1 advisory logic.
3. Adopted terminal-first operator UX for MVP speed.
4. Preserved guarded-live rule: manual approval required in REAL mode.
5. Added deterministic watch-mode connectivity supervisor: heartbeat checks, bounded retries, and auditable connectivity lifecycle events.
6. Added immutable OrderIntent pipeline with deterministic idempotency keying and duplicate-intent suppression events.
7. Added runtime ledger replay validator for order-intent event consistency.
8. Added account and positions snapshots with dashboard panels and explicit demo-mode skip semantics.
9. Added execution acknowledgement state transitions with backward-compatible replay validation for v2 order-intent events.
10. Adopted BA benchmark direction: TradingAgents-style research depth plus Fincept/OpenBB-inspired operator parity, with Tradey as deterministic execution spine.
11. Confirmed staged strategy for MY market: terminal-first now, GUI parity via API boundary next.
12. Implemented immutable operator-state API boundary and routed app -> dashboard rendering through contract builder.
13. Implemented broker reconciliation contract and runtime hook for LIVE auto-approved pending intents with stale-mismatch validation.

## 14. Multi-Facet Delivery Contract (PO, BA, Dev, Senior Dev, Tester)

1. Product Owner:
   - Defines end-user value for each increment and approves acceptance criteria before implementation.
   - Requires explicit mapping from each change to SDD sections in this file.

2. Business Analyst:
   - Performs source-backed benchmark research (Bloomberg-like terminal expectations, broker workflow standards).
   - Converts findings into testable requirements and updates Sections 3, 8, and 9.

3. Developer (Implementation):
   - Delivers minimal production-ready increments with deterministic behavior and immutable event logging.
   - Avoids speculative scope that is not traceable to approved requirements.

4. Senior Developer (Spec Conformance):
   - Reviews architecture and implementation against SDD gates.
   - Blocks release if behavior is not deterministic, auditable, or mode-safe.

5. Tester:
   - Verifies functional and non-functional requirements with automated and manual checks.
   - Feeds discovered behavior gaps back to BA for requirement clarification.

## 15. Current Implementation Status Snapshot (2026-05-29)

1. Completed:
   - Runtime watch mode with continuous dashboard rendering.
   - OpenD reachability probe and bounded connectivity retry supervisor in watch mode.
   - Connectivity lifecycle event logging (reconnecting, restored, lost).
   - Immutable OrderIntent generation for actionable BUY/SELL outcomes.
   - Deterministic order-intent idempotency keys with duplicate suppression events.
   - Replay-safe order-intent ledger validation command path.
   - Order Intent panel integrated into dashboard output.
   - Account and Positions panels integrated into dashboard output.
   - Moomoo trade-context account snapshot connector integrated with app cycle under --account-panel.
   - Execution acknowledgement event pipeline integrated for newly created order intents.
   - Ledger validation now checks for unacknowledged v2 order intents while preserving compatibility with legacy ledger entries.
   - Immutable operator dashboard state contract (`OperatorDashboardState`) implemented and used by app/dashboard integration path.
   - Broker reconciliation module integrated: pending-broker acknowledgements are matched against broker order keys with matched/missing/stale/orphan classification.
   - Runtime emits `broker_reconciliation` and `broker_reconciliation_error` events for audit and operations.
   - Ledger replay validation extended with stale reconciliation failure detection while allowing pending (within grace) states.
   - Operator dashboard now includes a dedicated Broker Reconciliation panel surfaced through the immutable operator-state contract.
   - Operator-state event payload rendering now redacts sensitive keys (token/password/secret/api_key) and safely handles non-serializable payloads.
   - Unit tests covering retry semantics, OpenD reachability, and order-intent behavior.
   - Unit tests covering account panel demo fallback and dashboard account/positions rendering.
   - Unit tests covering acknowledgement state derivation and unacknowledged replay detection.
   - Unit tests covering operator-state immutability, validation, and rendering boundary behavior.
   - Unit tests covering reconciliation contract behavior, replay stale/match transitions, and app-level reconciliation emission path.

2. Verified:
   - Test suite passing after resilience implementation.
   - Watch-mode runtime verified in SIMULATE + demo path.

3. Pending for "proper running application" milestone:
   - OpenD live session heartbeat/reconnect validation against real endpoint.
   - Expanded operator panels (orders/news/compliance overlays) for Bloomberg-like terminal experience.

4. Competitive benchmark snapshot (Senior Technical BA, 2026-05-29):
    - Agent stack benchmarks:
       - TradingAgents: strongest research-role orchestration baseline; weaker out-of-box live execution.
       - AI-Trader (HKUDS): stronger agent-native execution direction; lower maturity confidence for current v1 adoption.
       - CrewAI/AutoGen/LangGraph: highly flexible orchestration but finance domain needs custom hardening.
       - NextTrade: stronger UI/optimization posture; weaker agent-native research depth.
    - Terminal/platform benchmarks:
       - FinceptTerminal: strong all-in-one GUI/connectors baseline for operator experience.
       - OpenBB: strong open-source research terminal baseline.
       - QuantConnect/NautilusTrader: strong quant/performance engines, weaker immediate MY retail operator UX.
       - Hummingbot/Freqtrade: execution-focused but crypto-specific and outside primary market scope.
    - Strategic implication for Tradey:
       - Keep Tradey as deterministic MY execution and governance core.
       - Continue LangGraph/TradingAgents-style advisory layering.
       - Add API-first operator boundary to close CLI/GUI parity over staged releases.

## 13. References

1. github/spec-kit: Spec-Driven Development workflow and command model.
2. research.md: project research synthesis and architecture rationale.
3. agents.md: role contracts and safety-first operating model.
