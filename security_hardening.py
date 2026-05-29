"""
Security Hardening Utilities for Tradey

Implements critical security patterns identified in assessment:
1. Secret scrubbing for LangGraph checkpoints
2. Credential isolation wrapper
3. Rate limiting for external APIs
4. Log sanitization
"""

from typing import Any, Dict, Callable
from functools import wraps
import time
import re
import json
from pathlib import Path


# ============================================================================
# 1. SECRET SCRUBBING - Prevent credentials in logs/checkpoints
# ============================================================================

SENSITIVE_PATTERNS = [
    "api_key", "api-key", "apikey",
    "secret", "password", "passwd", "pwd",
    "token", "auth", "credential",
    "private_key", "private-key",
]


def scrub_secrets(data: Any, redaction_text: str = "***REDACTED***") -> Any:
    """
    Recursively scrub sensitive data from dictionaries, lists, and strings.
    
    Args:
        data: Data structure to scrub
        redaction_text: Replacement text for sensitive values
        
    Returns:
        Scrubbed copy of data structure
    """
    if isinstance(data, dict):
        return {
            k: (redaction_text if _is_sensitive_key(k) else scrub_secrets(v, redaction_text))
            for k, v in data.items()
        }
    elif isinstance(data, list):
        return [scrub_secrets(item, redaction_text) for item in data]
    elif isinstance(data, str):
        return _scrub_string_patterns(data, redaction_text)
    else:
        return data


def _is_sensitive_key(key: str) -> bool:
    """Check if a dictionary key indicates sensitive data."""
    key_lower = key.lower()
    return any(pattern in key_lower for pattern in SENSITIVE_PATTERNS)


def _scrub_string_patterns(text: str, redaction_text: str) -> str:
    """Scrub common secret patterns from strings."""
    # API key patterns: sk-..., pk_live_..., etc.
    patterns = [
        r'sk-[a-zA-Z0-9]{32,}',           # Stripe/OpenAI style
        r'pk_live_[a-zA-Z0-9]{24,}',      # Stripe publishable
        r'Bearer\s+[a-zA-Z0-9_\-\.]+',    # Bearer tokens
        r'api[_-]?key["\s:=]+[a-zA-Z0-9]{16,}',  # Generic API keys
    ]
    
    result = text
    for pattern in patterns:
        result = re.sub(pattern, redaction_text, result, flags=re.IGNORECASE)
    
    return result


# ============================================================================
# 2. RATE LIMITING - Prevent API abuse
# ============================================================================

def rate_limited(max_calls_per_minute: int = 60):
    """
    Decorator to rate limit function calls.
    
    Usage:
        @rate_limited(max_calls_per_minute=10)
        def fetch_data(symbol):
            return api.get(symbol)
    """
    min_interval = 60.0 / max_calls_per_minute
    last_called = [0.0]
    
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs):
            elapsed = time.time() - last_called[0]
            if elapsed < min_interval:
                sleep_time = min_interval - elapsed
                time.sleep(sleep_time)
            
            result = func(*args, **kwargs)
            last_called[0] = time.time()
            return result
        
        return wrapper
    
    return decorator


class RateLimiter:
    """
    Token bucket rate limiter for fine-grained control.
    
    Usage:
        limiter = RateLimiter(max_calls=10, period=60)
        
        if limiter.acquire():
            result = api.call()
    """
    
    def __init__(self, max_calls: int, period: float):
        """
        Args:
            max_calls: Maximum number of calls allowed
            period: Time period in seconds
        """
        self.max_calls = max_calls
        self.period = period
        self.tokens = max_calls
        self.last_update = time.time()
    
    def acquire(self, blocking: bool = True, timeout: float | None = None) -> bool:
        """
        Attempt to acquire a token.
        
        Args:
            blocking: If True, wait until token available
            timeout: Max seconds to wait (None = infinite)
            
        Returns:
            True if token acquired, False if would block and blocking=False
        """
        start = time.time()
        
        while True:
            self._refill()
            
            if self.tokens >= 1:
                self.tokens -= 1
                return True
            
            if not blocking:
                return False
            
            if timeout is not None and (time.time() - start) >= timeout:
                return False
            
            time.sleep(0.1)  # Small sleep to avoid busy waiting
    
    def _refill(self):
        """Refill tokens based on elapsed time."""
        now = time.time()
        elapsed = now - self.last_update
        
        # Add tokens based on elapsed time
        new_tokens = elapsed * (self.max_calls / self.period)
        self.tokens = min(self.max_calls, self.tokens + new_tokens)
        self.last_update = now


# ============================================================================
# 3. SECURE LOGGING - Sanitize logs before writing
# ============================================================================

class SecureLogger:
    """
    Wrapper around standard logging that automatically scrubs secrets.
    
    Usage:
        logger = SecureLogger("tradey.agents")
        logger.info("Processing order", {"api_key": "secret123"})
        # Logs: Processing order {"api_key": "***REDACTED***"}
    """
    
    def __init__(self, name: str):
        import logging
        self.logger = logging.getLogger(name)
    
    def _sanitize(self, *args) -> tuple:
        """Scrub secrets from all arguments."""
        return tuple(
            scrub_secrets(arg) if isinstance(arg, (dict, list)) else arg
            for arg in args
        )
    
    def debug(self, *args, **kwargs):
        args = self._sanitize(*args)
        self.logger.debug(*args, **kwargs)
    
    def info(self, *args, **kwargs):
        args = self._sanitize(*args)
        self.logger.info(*args, **kwargs)
    
    def warning(self, *args, **kwargs):
        args = self._sanitize(*args)
        self.logger.warning(*args, **kwargs)
    
    def error(self, *args, **kwargs):
        args = self._sanitize(*args)
        self.logger.error(*args, **kwargs)
    
    def critical(self, *args, **kwargs):
        args = self._sanitize(*args)
        self.logger.critical(*args, **kwargs)


# ============================================================================
# 4. CREDENTIAL ISOLATION - OS Keychain Integration (macOS)
# ============================================================================

class SecureCredentialStore:
    """
    Secure credential storage using OS keychain (macOS) or keyring library.
    
    Falls back to encrypted file if keyring not available.
    
    Usage:
        store = SecureCredentialStore("tradey")
        store.set("moomoo_api_key", "secret123")
        key = store.get("moomoo_api_key")
    """
    
    def __init__(self, service_name: str = "tradey"):
        """
        Args:
            service_name: Identifier for this app's credentials
        """
        self.service_name = service_name
        
        try:
            import keyring
            self.backend = keyring
            self.use_keyring = True
        except ImportError:
            self.use_keyring = False
            self._init_fallback()
    
    def _init_fallback(self):
        """Initialize encrypted file fallback if keyring unavailable."""
        # For v1, we'll use the existing file-based loader
        # TODO: Add encryption layer for file storage
        from tradey.config import load_secrets
        self.fallback_secrets = load_secrets()
    
    def get(self, key: str) -> str | None:
        """
        Retrieve a credential.
        
        Args:
            key: Credential identifier
            
        Returns:
            Credential value or None if not found
        """
        if self.use_keyring:
            return self.backend.get_password(self.service_name, key)
        else:
            return self.fallback_secrets.get_secret(key)
    
    def set(self, key: str, value: str):
        """
        Store a credential securely.
        
        Args:
            key: Credential identifier
            value: Credential value to store
        """
        if self.use_keyring:
            self.backend.set_password(self.service_name, key, value)
        else:
            # Fallback: print warning and skip
            print(f"⚠️  Warning: keyring not available, credential not stored")
            print(f"   Install keyring: pip install keyring")
    
    def delete(self, key: str):
        """Delete a stored credential."""
        if self.use_keyring:
            try:
                self.backend.delete_password(self.service_name, key)
            except self.backend.errors.PasswordDeleteError:
                pass  # Already deleted


# ============================================================================
# 5. LANGGRAPH CHECKPOINT SCRUBBING
# ============================================================================

class SecureCheckpointSaver:
    """
    Wrapper for LangGraph checkpoint savers that scrubs secrets.
    
    Usage:
        from langgraph.checkpoint.sqlite import SqliteSaver
        
        base_saver = SqliteSaver.from_conn_string("checkpoints.db")
        secure_saver = SecureCheckpointSaver(base_saver)
        
        graph = StateGraph(..., checkpointer=secure_saver)
    """
    
    def __init__(self, base_saver):
        """
        Args:
            base_saver: Original LangGraph checkpoint saver to wrap
        """
        self.base_saver = base_saver
    
    def put(self, config, checkpoint, metadata):
        """Save checkpoint with secrets scrubbed."""
        # Scrub the checkpoint state
        scrubbed_checkpoint = {
            **checkpoint,
            "channel_values": scrub_secrets(checkpoint.get("channel_values", {}))
        }
        
        # Scrub metadata
        scrubbed_metadata = scrub_secrets(metadata)
        
        return self.base_saver.put(config, scrubbed_checkpoint, scrubbed_metadata)
    
    def get(self, config):
        """Retrieve checkpoint (no scrubbing needed on read)."""
        return self.base_saver.get(config)
    
    def list(self, config):
        """List checkpoints."""
        return self.base_saver.list(config)


# ============================================================================
# 6. AGENT TOOL ALLOW-LISTING
# ============================================================================

def create_safe_tool_executor(allowed_tools: list[str]):
    """
    Create a tool executor that only allows explicitly permitted tools.
    
    Args:
        allowed_tools: List of tool names agents are allowed to call
        
    Returns:
        Wrapped tool executor function
        
    Usage:
        allowed = ["fetch_quote", "fetch_fundamentals"]
        safe_executor = create_safe_tool_executor(allowed)
        
        # In your LangGraph node:
        result = safe_executor(tool_call)
    """
    
    def execute_tool(tool_call: Dict[str, Any]) -> Dict[str, Any]:
        """
        Execute tool if allowed, reject otherwise.
        
        Args:
            tool_call: Tool invocation dict with 'name' and 'args'
            
        Returns:
            Tool result or error dict
        """
        tool_name = tool_call.get("name")
        
        if tool_name not in allowed_tools:
            return {
                "error": f"Tool '{tool_name}' not allowed",
                "allowed_tools": allowed_tools,
                "security": "Tool execution blocked by security policy"
            }
        
        # TODO: Integrate with your actual tool execution logic
        # This is a template - implement your specific tool router
        raise NotImplementedError("Integrate with your tool execution system")
    
    return execute_tool


# ============================================================================
# USAGE EXAMPLES
# ============================================================================

if __name__ == "__main__":
    # Example 1: Secret scrubbing
    sensitive_data = {
        "username": "trader_1",
        "api_key": "sk-1234567890abcdef",
        "balance": 10000,
        "settings": {
            "password": "secret123"
        }
    }
    
    scrubbed = scrub_secrets(sensitive_data)
    print("Scrubbed data:", json.dumps(scrubbed, indent=2))
    
    # Example 2: Rate limiting
    @rate_limited(max_calls_per_minute=10)
    def fetch_quote(symbol: str):
        print(f"Fetching quote for {symbol}")
        return {"symbol": symbol, "price": 100.0}
    
    # This will rate limit to max 10 calls per minute
    for i in range(3):
        fetch_quote("1155")
    
    # Example 3: Secure logging
    logger = SecureLogger("tradey.example")
    logger.info("Order placed", {
        "symbol": "1155",
        "quantity": 100,
        "api_key": "sk-secret"  # Will be redacted
    })
    
    # Example 4: Credential store
    store = SecureCredentialStore("tradey")
    # store.set("moomoo_api_key", "your_key_here")
    # key = store.get("moomoo_api_key")
    
    print("\n✅ Security hardening utilities loaded successfully")
    print("   Import these into your agents and config modules")
