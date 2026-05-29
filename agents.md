# Agent Contracts (Security-First)

This document defines industry-practice agent contracts for production trading systems.

## Non-Negotiable Principles

1. No agent may place a live order directly.
2. Deterministic risk policy engine is the final authority.
3. Every recommendation must include evidence payload and timestamp.
4. All agent outputs are logged for audit and post-trade review.

## Core Agents

1. Fundamental Analyst Agent
   - Inputs: company filings, earnings, corporate actions.
   - Output: structured thesis with confidence score and invalidation conditions.

2. Sentiment Analyst Agent
   - Inputs: Malaysian financial news and exchange announcements.
   - Output: sentiment regime and event risk flags.

3. Technical Analyst Agent
   - Inputs: live and historical OHLCV from production feeds.
   - Output: signal candidates with explicit entry/exit reasoning.

4. Shariah Compliance Agent
   - Inputs: approved lists and compliance rules.
   - Output: allow/deny/unknown with explainable rule trace.
   - Safety rule: unknown defaults to deny.

5. Risk Manager Agent
   - Inputs: portfolio state, current exposure, drawdown budget.
   - Output: recommended sizing and risk envelope.

6. Portfolio Optimizer Agent
   - Inputs: allowed signals and risk limits.
   - Output: portfolio candidate weights with concentration checks.

## Execution Control Plane

1. Orchestrator
   - Merges agent outputs into a single recommendation packet.

2. Deterministic Risk Engine
   - Evaluates hard rules before any order intent is accepted.

3. Manual Approval Gate
   - Required for all REAL mode order requests in v1.

## Security Controls

1. Secrets must be loaded only from local secrets source for v1.
2. Logs must not include plaintext passwords or tokens.
3. Startup must fail if secrets file is missing or weakly permissioned.
4. Agent prompts must not contain credentials.

## Operational States

1. Observe: collect data and score signals only.
2. Simulate: paper trading with full risk engine.
3. Guarded Live: live mode with mandatory human approval.
