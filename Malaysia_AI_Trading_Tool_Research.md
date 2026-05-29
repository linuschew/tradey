# Malaysia AI Live Trading Tool Research & Blueprint

## Project Goal
Build a **personal AI-powered live trading system** focused on **Bursa Malaysia** (equities, possibly derivatives), using **local brokers** (priority: **Moomoo Malaysia**, secondary: M+ Global). 

Combine:
- **Multi-agent LLM reasoning** (inspired by TradingAgents)
- **GUI/terminal interface** (inspired by FinceptTerminal)
- **Live execution** via Moomoo API

**Core Philosophy**: Copy the best parts from existing tools, modify for Malaysia market specifics (Shariah screening, local news, Bursa data quirks).

---

## 1. Tool Comparison Summary

### TradingAgents (https://github.com/tauricresearch/tradingagents)
- Multi-agent framework (LangGraph)
- Roles: Fundamental Analyst, Sentiment Analyst, Technical Analyst, Researcher, Trader, Risk Manager
- Strengths: Deep collaborative reasoning, research-focused
- Weaknesses: CLI-heavy, limited native live execution
- Malaysia Fit: Highly customizable for Bursa news/sentiment

### FinceptTerminal (https://github.com/Fincept-Corporation/FinceptTerminal)
- Native GUI (C++/Qt6 + embedded Python)
- Features: 37+ AI personas, 100+ data connectors, broker integrations, node editor, QuantLib
- Strengths: Bloomberg-like terminal feel + execution
- Malaysia Fit: Good if connectors support Bursa/Yahoo; extend for Moomoo

**Observation**: Use TradingAgents for brain, Fincept-style GUI for interface, Moomoo for execution.

### Best Local Broker for AI Trading

| Broker              | API Quality          | AI Support                     | Bursa Support | Recommendation |
|---------------------|----------------------|--------------------------------|---------------|----------------|
| **Moomoo Malaysia** | Excellent (OpenD + Python SDK) | API Skills (natural language) | Strong       | **Primary Choice** |
| M+ Global           | No public trading API | Limited                       | Good         | Manual/Signals only |

**Moomoo Advantages**:
- Python SDK (`moomoo-api`)
- Real-time data + order placement
- API Skills for agent-friendly natural language execution
- Paper trading mode

---

## 2. Recommended Architecture

### High-Level Design
1. **Research & Decision Layer** (Multi-Agent)
   - Use LangGraph / CrewAI (inspired by TradingAgents)
   - Agents specialized for Malaysia:
     - Bursa Fundamental Analyst
     - Local Sentiment Analyst (The Edge, Bursa announcements)
     - Technical Analyst
     - Shariah Compliance Checker
     - Risk Manager
     - Portfolio Optimizer

2. **Data Layer**
   - Moomoo real-time API
   - Yahoo Finance (for historical)
   - Bursa Malaysia announcements (scraper or official)
   - Malaysian news sources

3. **Execution Layer**
   - Moomoo Python SDK for live orders
   - Paper trading first

4. **Interface Layer**
   - Optional: FinceptTerminal-style GUI or Streamlit/Gradio dashboard
   - CLI fallback

5. **Backtesting Layer**
   - QuantConnect or custom vectorbt/Backtrader with Bursa data

---

## 3. Key Technologies & Inspirations

### Frameworks to Copy From
- **LangGraph** (core of TradingAgents) – for controllable multi-agent workflows
- **CrewAI** – easier role-based agents
- **FinceptTerminal** – node-based workflow inspiration
- **OpenBB** – research terminal patterns
- **Moomoo API** – execution

### Data Sources (Malaysia-specific)
- Moomoo API (real-time)
- yfinance (Bursa tickers like `^KLSE`, individual stocks e.g. `MAYBANK.KL`)
- Bursa Malaysia official site / announcements
- The Edge Malaysia, Business Times
- Shariah-compliant lists (downloadable or API)

### Potential Repos to Study
- https://github.com/tauricresearch/tradingagents
- https://github.com/Fincept-Corporation/FinceptTerminal
- Moomoo official Python SDK examples
- OpenBB Platform
- QuantConnect LEAN engine
- LangGraph financial agent examples

---

## 4. Implementation Roadmap

### Phase 1: Research & Data (Minimal Coding)
- Set up Moomoo account + API access
- Test fetching Bursa quotes and placing paper orders
- Build basic data pipeline

### Phase 2: Multi-Agent System
- Implement core agents using LangGraph
- Add Malaysia-specific tools (Shariah filter, local sentiment)
- Connect agents to Moomoo data feed

### Phase 3: Execution Integration
- Safe signal → order flow with Risk Manager approval
- Implement position sizing, stop-loss logic

### Phase 4: Interface
- Build simple GUI (Streamlit or custom Qt)
- Add monitoring dashboard

### Phase 5: Backtesting & Optimization
- Historical testing on Bursa stocks
- Walk-forward optimization

---

## 5. Sample Agent Roles (Malaysia-Focused)

```markdown
1. **Bursa Fundamental Analyst**
   - Analyze quarterly reports, corporate actions
   - Focus on dividend yields, growth in Malaysian context

2. **Sentiment Analyst**
   - Scrape The Edge, Bursa announcements, social sentiment (if available)

3. **Shariah Compliance Agent**
   - Check business activities, financial ratios against Shariah standards

4. **Technical Analyst**
   - Chart patterns, indicators suitable for Bursa liquidity

5. **Risk & Portfolio Manager**
   - Position sizing, diversification, drawdown limits
```

---

## 6. Risks & Considerations

- **Regulatory**: SC Malaysia rules on automated trading
- **Market**: Bursa has lower liquidity → careful with slippage
- **API Limits**: Respect Moomoo rate limits
- **Capital**: Start small, use paper trading extensively
- **Reliability**: Always have human oversight for live trading

---

## 7. Useful Resources

- Moomoo Developer Portal (search for OpenD API docs)
- Bursa Malaysia API Gateway (institutional)
- r/algotrading, r/MalaysiaFinance
- LangGraph documentation
- FinGPT or other finance LLMs for better domain knowledge

---

**Next Steps Suggestion**:
1. Clone TradingAgents repo and experiment
2. Get Moomoo API keys
3. Start with a simple agent that analyzes one stock and suggests orders
4. Gradually add more agents and GUI

This document is designed to be fed into GitHub Copilot for code generation. Focus on modularity, safety, and Malaysia-specific adaptations.
