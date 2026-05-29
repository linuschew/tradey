# Security Implementation Quick Start

**Date**: 2026-05-29  
**Context**: Action items from security assessment

---

## ✅ Approved Tools

1. **LangGraph** (MIT) - Multi-agent orchestration ✅
2. **OpenBB SDK** (MIT/LGPL) - Market data ✅  
3. **AutoGen** (MIT) - Optional, if needed ✅

## ⛔ Rejected Tools

1. **Freqtrade** - GPL-3.0 copyleft 🚫
2. **AI-Trader, NextTrade** - No production security 🚫
3. **FinceptTerminal** - Too complex, Qt licensing risk 🚫
4. **Hummingbot, QuantConnect** - Not applicable to your use case 🚫

---

## 🔒 Security Implementation Checklist

### Phase 1: Immediate (Before Adopting LangGraph)

- [x] Security assessment complete (this document)
- [ ] Install security hardening utilities
- [ ] Add secret scrubbing to existing code
- [ ] Migrate to OS keychain (macOS Keychain)
- [ ] Add rate limiting to Moomoo API calls
- [ ] Implement log sanitization

### Phase 2: LangGraph Integration

- [ ] Install LangGraph: `pip install langgraph`
- [ ] Wrap checkpoint saver with SecureCheckpointSaver
- [ ] Define allowed tools list (read-only only)
- [ ] Implement tool allow-listing
- [ ] Add agent budget limits
- [ ] Test with paper trading mode

### Phase 3: OpenBB SDK Integration

- [ ] Install OpenBB SDK: `pip install openbb`
- [ ] Configure credentials via keychain (not plaintext files)
- [ ] Add rate limiting wrapper
- [ ] Test data feeds (Alpha Vantage, Yahoo Finance)
- [ ] Verify no order execution capabilities enabled

---

## 📦 Installation

```bash
# Security hardening utilities
pip install keyring  # OS keychain integration

# Approved frameworks
pip install langgraph  # Multi-agent orchestration
pip install openbb     # Market data SDK (NOT terminal)

# Optional: If using AutoGen later
pip install pyautogen
```

---

## 🔐 Code Integration Examples

### 1. Secure Credential Loading (Replace Current Pattern)

**Before** (current file-based):
```python
# tradey/config.py
from tradey.config import load_secrets

secrets = load_secrets()  # Reads from file
api_key = secrets.get_secret("MOOMOO_API_KEY")
```

**After** (OS keychain):
```python
# tradey/config.py
from security_hardening import SecureCredentialStore

credential_store = SecureCredentialStore("tradey")
api_key = credential_store.get("MOOMOO_API_KEY")

# First time setup (run once, then comment out):
# credential_store.set("MOOMOO_API_KEY", "your_actual_key")
```

---

### 2. LangGraph with Security Hardening

```python
# tradey/agents/orchestrator.py
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.sqlite import SqliteSaver
from security_hardening import SecureCheckpointSaver, create_safe_tool_executor

# Define agent state
class AgentState(TypedDict):
    messages: list
    analysis: dict
    recommendation: dict | None

# Create secure checkpoint saver
base_saver = SqliteSaver.from_conn_string("checkpoints.db")
secure_saver = SecureCheckpointSaver(base_saver)

# Define allowed tools (read-only only!)
ALLOWED_TOOLS = [
    "fetch_market_data",
    "fetch_fundamentals",
    "analyze_sentiment",
    "check_shariah_compliance",
    # "place_order"  # ⛔ NEVER allow direct order placement
]

tool_executor = create_safe_tool_executor(ALLOWED_TOOLS)

# Build graph
def fundamental_analyst(state: AgentState):
    # Your fundamental analysis logic
    # Uses ALLOWED_TOOLS only
    pass

def risk_manager(state: AgentState):
    # Your risk analysis logic
    pass

def final_decision(state: AgentState):
    # Outputs recommendation, NOT an order
    # Your deterministic gate validates this separately
    pass

graph = StateGraph(AgentState)
graph.add_node("fundamental", fundamental_analyst)
graph.add_node("risk", risk_manager)
graph.add_node("decision", final_decision)
graph.add_edge("fundamental", "risk")
graph.add_edge("risk", "decision")
graph.add_edge("decision", END)
graph.set_entry_point("fundamental")

# Compile with secure checkpointing
app = graph.compile(checkpointer=secure_saver)
```

---

### 3. OpenBB SDK with Rate Limiting

```python
# tradey/data/market_data.py
from openbb import obb
from security_hardening import (
    SecureCredentialStore,
    rate_limited,
    SecureLogger
)

logger = SecureLogger("tradey.data")
credential_store = SecureCredentialStore("tradey")

# Configure OpenBB credentials from keychain
def configure_openbb():
    """One-time setup to configure OpenBB with secure credentials."""
    credentials = {
        "alpha_vantage": credential_store.get("ALPHA_VANTAGE_KEY"),
        "fmp": credential_store.get("FMP_API_KEY"),
        # Add other providers as needed
    }
    
    # Remove None values
    credentials = {k: v for k, v in credentials.items() if v is not None}
    
    if credentials:
        obb.account.credentials.set(credentials)
        logger.info(f"Configured OpenBB with {len(credentials)} data providers")
    else:
        logger.warning("No OpenBB credentials found in keychain")

# Rate-limited data fetching
@rate_limited(max_calls_per_minute=5)
def fetch_company_overview(symbol: str):
    """
    Fetch company fundamental data with rate limiting.
    
    Args:
        symbol: Stock symbol (e.g., "1155.KL" for Maybank)
        
    Returns:
        Company overview dict
    """
    try:
        data = obb.equity.profile(symbol=symbol)
        logger.info(f"Fetched overview for {symbol}")
        return data.to_dict()
    except Exception as e:
        logger.error(f"Failed to fetch {symbol}: {str(e)}")
        return None

@rate_limited(max_calls_per_minute=10)
def fetch_historical_quotes(symbol: str, start_date: str, end_date: str):
    """
    Fetch historical OHLCV data with rate limiting.
    
    Args:
        symbol: Stock symbol
        start_date: Start date (YYYY-MM-DD)
        end_date: End date (YYYY-MM-DD)
        
    Returns:
        DataFrame with OHLCV data
    """
    try:
        data = obb.equity.price.historical(
            symbol=symbol,
            start_date=start_date,
            end_date=end_date
        )
        logger.info(f"Fetched {len(data)} bars for {symbol}")
        return data.to_df()
    except Exception as e:
        logger.error(f"Failed to fetch historical data: {str(e)}")
        return None
```

---

### 4. Secure Logging (Replace Standard Logging)

```python
# tradey/agents/fundamental_analyst.py
from security_hardening import SecureLogger

# Replace:
# import logging
# logger = logging.getLogger(__name__)

# With:
logger = SecureLogger("tradey.agents.fundamental")

# Now all logs automatically scrub secrets:
def analyze_company(symbol: str, api_key: str):
    # This will log with api_key redacted automatically
    logger.info(f"Analyzing {symbol}", {"api_key": api_key})
    
    # Even nested secrets are scrubbed
    logger.debug("API response", {
        "data": {...},
        "headers": {
            "Authorization": f"Bearer {api_key}"  # ✓ Redacted
        }
    })
```

---

### 5. Tool Allow-Listing for Agents

```python
# tradey/agents/tools.py
from typing import Callable
from security_hardening import SecureLogger

logger = SecureLogger("tradey.agents.tools")

# Define all possible tools
def fetch_quote(symbol: str):
    """✓ Read-only - SAFE for agents"""
    # Your implementation
    pass

def fetch_fundamentals(symbol: str):
    """✓ Read-only - SAFE for agents"""
    # Your implementation
    pass

def place_order(symbol: str, quantity: int, side: str):
    """⛔ DANGEROUS - NEVER expose to agents directly"""
    raise RuntimeError(
        "place_order cannot be called by agents. "
        "Use deterministic gate for order placement."
    )

# Tool registry with safety annotations
TOOL_REGISTRY = {
    "fetch_quote": {
        "function": fetch_quote,
        "safe_for_agents": True,  # ✓ Agents can call this
        "description": "Get real-time quote"
    },
    "fetch_fundamentals": {
        "function": fetch_fundamentals,
        "safe_for_agents": True,  # ✓ Agents can call this
        "description": "Get company fundamentals"
    },
    "place_order": {
        "function": place_order,
        "safe_for_agents": False,  # ⛔ Agents CANNOT call this
        "description": "Place order (admin only)"
    }
}

def get_agent_tools() -> dict[str, Callable]:
    """Get tools that are safe for agent use."""
    safe_tools = {
        name: spec["function"]
        for name, spec in TOOL_REGISTRY.items()
        if spec["safe_for_agents"]
    }
    
    logger.info(f"Loaded {len(safe_tools)} safe tools for agents")
    return safe_tools

def execute_tool_safely(tool_name: str, **kwargs):
    """
    Execute a tool with safety checks.
    
    Raises:
        ValueError: If tool not allowed for agents
    """
    if tool_name not in TOOL_REGISTRY:
        raise ValueError(f"Unknown tool: {tool_name}")
    
    spec = TOOL_REGISTRY[tool_name]
    
    if not spec["safe_for_agents"]:
        logger.error(f"Agent attempted to call unsafe tool: {tool_name}")
        raise ValueError(
            f"Tool '{tool_name}' not allowed for agent use. "
            f"Use deterministic gate for order operations."
        )
    
    return spec["function"](**kwargs)
```

---

### 6. Integration with Your Existing Deterministic Gate

```python
# tradey/execution/pre_trade_gate.py
from security_hardening import SecureLogger, scrub_secrets

logger = SecureLogger("tradey.execution")

def validate_order_intent(intent: dict, mode: str) -> dict:
    """
    Your existing deterministic gate - enhanced with security logging.
    
    Args:
        intent: Order intent from agent recommendation
        mode: "PAPER" or "REAL"
        
    Returns:
        Validation result with approved: bool
    """
    # Log intent with secrets scrubbed
    logger.info("Validating order intent", scrub_secrets(intent))
    
    # Your existing validation logic
    if intent["quantity"] > MAX_POSITION_SIZE:
        logger.warning("Order rejected: exceeds position limit")
        return {"approved": False, "reason": "Position limit exceeded"}
    
    if intent["value"] > MAX_ORDER_VALUE:
        logger.warning("Order rejected: exceeds order value limit")
        return {"approved": False, "reason": "Order value too high"}
    
    # Shariah check
    if not intent.get("shariah_compliant"):
        logger.warning("Order rejected: not Shariah compliant")
        return {"approved": False, "reason": "Shariah compliance failed"}
    
    # Manual approval for REAL mode (your existing pattern ✓)
    if mode == "REAL":
        print("\n" + "="*60)
        print("LIVE ORDER APPROVAL REQUIRED")
        print("="*60)
        print(f"Symbol:   {intent['symbol']}")
        print(f"Side:     {intent['side']}")
        print(f"Quantity: {intent['quantity']}")
        print(f"Value:    RM {intent['value']:.2f}")
        print("="*60)
        
        approval = input("Approve this order? (yes/no): ").strip().lower()
        
        if approval != "yes":
            logger.info("Order rejected by manual review")
            return {"approved": False, "reason": "Manual approval denied"}
    
    logger.info("Order intent validated successfully")
    return {"approved": True, "reason": "All checks passed"}
```

---

## 🚦 Testing Checklist

Before deploying with LangGraph/OpenBB:

```bash
# 1. Test secret scrubbing
python security_hardening.py

# 2. Test credential store (macOS)
python -c "
from security_hardening import SecureCredentialStore
store = SecureCredentialStore('tradey')
store.set('test_key', 'test_value')
assert store.get('test_key') == 'test_value'
store.delete('test_key')
print('✅ Credential store working')
"

# 3. Test rate limiting
python -c "
from security_hardening import rate_limited
import time

@rate_limited(max_calls_per_minute=120)
def test_call():
    pass

start = time.time()
for _ in range(3):
    test_call()
elapsed = time.time() - start
print(f'✅ Rate limiting working: {elapsed:.2f}s for 3 calls')
"

# 4. Test with paper trading mode
python -c "
from tradey.main import run_system
# Your test here with mode='PAPER'
"
```

---

## 📋 License Compliance Documentation

Create `LICENSES.md` in your repo:

```markdown
# Third-Party Licenses

This project uses the following open-source software:

## LangGraph
- License: MIT License
- Copyright: © LangChain, Inc.
- Source: https://github.com/langchain-ai/langgraph

## OpenBB SDK
- License: MIT License (SDK components)
- Copyright: © OpenBB Team
- Source: https://github.com/OpenBB-finance/OpenBB
- Note: Using SDK only, not GPL-licensed terminal

## Additional Dependencies
- See requirements.txt for full list
- All dependencies use permissive licenses (MIT/Apache/BSD)
- No GPL/AGPL components included
```

---

## 🔄 Migration Timeline

### Week 1: Security Hardening
1. Install `keyring` and migrate secrets to OS keychain
2. Replace all `logging` with `SecureLogger`
3. Add rate limiting to Moomoo API calls
4. Test with paper trading

### Week 2: LangGraph Integration
1. Install LangGraph
2. Implement secure checkpoint saver
3. Define tool allow-list
4. Build agent graph with your existing agents (fundamental, sentiment, technical)
5. Test multi-agent workflow in paper mode

### Week 3: OpenBB Integration
1. Install OpenBB SDK
2. Configure credentials via keychain
3. Test data feeds (fundamentals, historical quotes)
4. Integrate with agents as data sources
5. Verify no execution capabilities

### Week 4: Production Hardening
1. Add circuit breakers
2. Implement agent budget limits
3. Conduct security review of full system
4. Run adversarial tests (try to bypass gates)
5. Document incident response procedures

---

## 🆘 Troubleshooting

### Issue: keyring not working on macOS
```bash
# Verify keychain access
python -c "import keyring; print(keyring.get_keyring())"

# Should output: keyring.backends.macOS.Keyring

# If not, install backend:
pip install keyring[completion]
```

### Issue: LangGraph checkpoint database locked
```bash
# If using SQLite, ensure single-process access:
# Use file lock or switch to async SQLite
pip install aiosqlite
```

### Issue: OpenBB credentials not loading
```python
# Debug credential loading:
from openbb import obb
print(obb.account.credentials.list())
# Should show configured providers

# If empty, manually set:
obb.account.credentials.set({"alpha_vantage": "your_key"})
```

---

## ✅ Final Security Checklist

Before REAL mode trading:

- [ ] All secrets in OS keychain (not files)
- [ ] Logs sanitized (no secrets in stdout/files)
- [ ] Rate limiting on all external APIs
- [ ] Agent tools are read-only only
- [ ] Deterministic gate tested adversarially
- [ ] Manual approval gate functional
- [ ] Event ledger capturing all decisions
- [ ] Circuit breakers for API failures
- [ ] Emergency stop procedure documented
- [ ] License compliance documented (LICENSES.md)

---

**Next Steps**: 
1. Run `pip install keyring langgraph openbb`
2. Migrate first secret to keychain: `python security_hardening.py`
3. Replace logging imports with SecureLogger
4. Test in PAPER mode for 1 week minimum

**Questions?** Review `SECURITY_LICENSING_ASSESSMENT.md` for detailed analysis.
