"""Phase 1: Data collection with yfinance primary + CoinGecko fallback.

Fetches OHLCV data at daily and hourly granularity.
Caches locally as parquet files to avoid redundant fetching.
"""

import os
import time
from datetime import datetime, timedelta

import pandas as pd
import requests
import yfinance as yf

from config import CACHE_TTL_HOURS, COINS, DATA_DIR


def _parquet_path(ticker: str, interval: str) -> str:
    """Return the parquet cache file path for a given ticker and interval."""
    safe_name = ticker.replace("-", "_").lower()
    return os.path.join(DATA_DIR, f"{safe_name}_{interval}.parquet")


def _cache_is_fresh(path: str) -> bool:
    """Check if a cached parquet file exists and is within TTL."""
    if not os.path.exists(path):
        return False
    mtime = datetime.fromtimestamp(os.path.getmtime(path))
    return (datetime.now() - mtime) < timedelta(hours=CACHE_TTL_HOURS)


def fetch_yfinance(ticker: str, interval: str = "1d") -> pd.DataFrame | None:
    """Fetch OHLCV data from yfinance.

    Args:
        ticker: Yahoo Finance ticker symbol (e.g. 'BTC-USD')
        interval: '1d' for daily or '1h' for hourly

    Returns:
        DataFrame with OHLCV columns or None if fetch fails.
    """
    try:
        coin = yf.Ticker(ticker)
        if interval == "1h":
            # yfinance hourly data limited to last 730 days
            df = coin.history(period="2y", interval="1h")
        else:
            df = coin.history(period="max", interval="1d")

        if df.empty:
            return None

        # Standardize column names
        df.columns = [c.lower().replace(" ", "_") for c in df.columns]
        # Keep only OHLCV columns
        keep_cols = ["open", "high", "low", "close", "volume"]
        available = [c for c in keep_cols if c in df.columns]
        df = df[available].copy()
        df.index.name = "date"
        df.index = df.index.tz_localize(None) if df.index.tz else df.index
        return df
    except Exception as e:
        print(f"[yfinance] Failed to fetch {ticker} ({interval}): {e}")
        return None


def fetch_coingecko(ticker: str, interval: str = "1d") -> pd.DataFrame | None:
    """Fallback: fetch from CoinGecko free API (no key needed).

    Args:
        ticker: Yahoo Finance ticker symbol (used to look up CoinGecko ID)
        interval: '1d' for daily or '1h' for hourly

    Returns:
        DataFrame with OHLCV columns or None if fetch fails.
    """
    coin_info = COINS.get(ticker)
    if not coin_info:
        return None

    cg_id = coin_info["coingecko_id"]
    base_url = "https://api.coingecko.com/api/v3"

    try:
        if interval == "1h":
            # CoinGecko: up to 90 days at hourly granularity
            url = f"{base_url}/coins/{cg_id}/market_chart"
            params = {"vs_currency": "usd", "days": "90"}
        else:
            # Max daily data
            url = f"{base_url}/coins/{cg_id}/market_chart"
            params = {"vs_currency": "usd", "days": "max"}

        resp = requests.get(url, params=params, timeout=30)
        resp.raise_for_status()
        data = resp.json()

        # CoinGecko returns prices, market_caps, total_volumes
        prices = data.get("prices", [])
        volumes = data.get("total_volumes", [])

        if not prices:
            return None

        df_prices = pd.DataFrame(prices, columns=["timestamp", "close"])
        df_prices["date"] = pd.to_datetime(df_prices["timestamp"], unit="ms")
        df_prices = df_prices.set_index("date").drop(columns=["timestamp"])

        if volumes:
            df_vol = pd.DataFrame(volumes, columns=["timestamp", "volume"])
            df_vol["date"] = pd.to_datetime(df_vol["timestamp"], unit="ms")
            df_vol = df_vol.set_index("date").drop(columns=["timestamp"])
            df_prices = df_prices.join(df_vol, how="left")

        # CoinGecko doesn't provide OHLC in market_chart, estimate from close
        df_prices["open"] = df_prices["close"].shift(1)
        df_prices["high"] = df_prices["close"] * 1.001  # Approximation
        df_prices["low"] = df_prices["close"] * 0.999
        df_prices = df_prices.dropna()
        df_prices.index = df_prices.index.tz_localize(None) if hasattr(df_prices.index, 'tz') and df_prices.index.tz else df_prices.index

        return df_prices[["open", "high", "low", "close", "volume"]]
    except Exception as e:
        print(f"[CoinGecko] Failed to fetch {ticker} ({interval}): {e}")
        return None


def get_ohlcv(ticker: str, interval: str = "1d", force_refresh: bool = False) -> pd.DataFrame:
    """Get OHLCV data with caching, yfinance primary, CoinGecko fallback.

    Args:
        ticker: Yahoo Finance ticker symbol (e.g. 'BTC-USD')
        interval: '1d' for daily or '1h' for hourly
        force_refresh: If True, bypass cache and re-fetch

    Returns:
        DataFrame with OHLCV data. Raises RuntimeError if both sources fail.
    """
    os.makedirs(DATA_DIR, exist_ok=True)
    cache_path = _parquet_path(ticker, interval)

    # Check cache first
    if not force_refresh and _cache_is_fresh(cache_path):
        try:
            df = pd.read_parquet(cache_path)
            if not df.empty:
                return df
        except Exception:
            pass  # Cache corrupted, re-fetch

    # Try yfinance first
    df = fetch_yfinance(ticker, interval)

    # Fallback to CoinGecko
    if df is None or df.empty:
        print(f"[Collector] yfinance failed for {ticker}, trying CoinGecko...")
        time.sleep(1)  # Rate limit courtesy
        df = fetch_coingecko(ticker, interval)

    if df is None or df.empty:
        # Try loading stale cache as last resort
        if os.path.exists(cache_path):
            print(f"[Collector] Both sources failed, using stale cache for {ticker}")
            return pd.read_parquet(cache_path)
        raise RuntimeError(
            f"Failed to fetch data for {ticker} from all sources and no cache exists."
        )

    # Sort by date and remove duplicates
    df = df.sort_index()
    df = df[~df.index.duplicated(keep="last")]

    # Save to parquet cache
    df.to_parquet(cache_path, engine="pyarrow")
    print(f"[Collector] Cached {len(df)} rows for {ticker} ({interval}) -> {cache_path}")

    return df


def get_all_coins(interval: str = "1d", force_refresh: bool = False) -> dict[str, pd.DataFrame]:
    """Fetch OHLCV data for all configured coins.

    Returns:
        Dict mapping ticker -> DataFrame
    """
    results = {}
    for ticker in COINS:
        try:
            results[ticker] = get_ohlcv(ticker, interval, force_refresh)
        except RuntimeError as e:
            print(f"[Collector] Skipping {ticker}: {e}")
    return results
