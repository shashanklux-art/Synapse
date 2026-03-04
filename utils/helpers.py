"""Utility helpers for the crypto pattern recognition system."""

import hashlib
import json
import os
import time
from functools import wraps


def cache_result(cache_dir: str, ttl_seconds: int = 3600):
    """Decorator to cache function results as JSON files.

    Args:
        cache_dir: Directory to store cache files
        ttl_seconds: Cache time-to-live in seconds
    """
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            os.makedirs(cache_dir, exist_ok=True)

            # Create cache key from function name and arguments
            key_data = f"{func.__name__}:{str(args)}:{str(sorted(kwargs.items()))}"
            cache_key = hashlib.md5(key_data.encode()).hexdigest()
            cache_path = os.path.join(cache_dir, f"{cache_key}.json")

            # Check cache
            if os.path.exists(cache_path):
                mtime = os.path.getmtime(cache_path)
                if time.time() - mtime < ttl_seconds:
                    try:
                        with open(cache_path, "r") as f:
                            return json.load(f)
                    except (json.JSONDecodeError, IOError):
                        pass

            # Call function
            result = func(*args, **kwargs)

            # Cache result (only JSON-serializable results)
            try:
                with open(cache_path, "w") as f:
                    json.dump(result, f)
            except (TypeError, ValueError):
                pass  # Not serializable, skip caching

            return result
        return wrapper
    return decorator


def format_price(price: float) -> str:
    """Format a price value for display."""
    if price >= 1000:
        return f"${price:,.2f}"
    elif price >= 1:
        return f"${price:.4f}"
    else:
        return f"${price:.6f}"


def format_pct(value: float) -> str:
    """Format a percentage value."""
    return f"{value:+.2f}%"


def safe_divide(a: float, b: float, default: float = 0.0) -> float:
    """Safe division that returns default on zero/NaN."""
    try:
        if b == 0 or b != b:  # b != b checks for NaN
            return default
        result = a / b
        if result != result:  # Check for NaN
            return default
        return result
    except (ZeroDivisionError, TypeError, ValueError):
        return default
