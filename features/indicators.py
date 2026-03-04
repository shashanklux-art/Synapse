"""Phase 2: Technical indicator computation.

Computes SMA, EMA, RSI, MACD, Bollinger Bands, ATR, OBV.
All indicators implemented from scratch using pandas — no external ta library needed.
"""

import numpy as np
import pandas as pd

from config import (
    ATR_PERIOD,
    BB_PERIOD,
    BB_STD,
    EMA_PERIODS,
    MACD_FAST,
    MACD_SIGNAL,
    MACD_SLOW,
    RSI_PERIOD,
    SMA_PERIODS,
)


def add_sma(df: pd.DataFrame) -> pd.DataFrame:
    """Add Simple Moving Averages."""
    for period in SMA_PERIODS:
        df[f"sma_{period}"] = df["close"].rolling(window=period).mean()
    return df


def add_ema(df: pd.DataFrame) -> pd.DataFrame:
    """Add Exponential Moving Averages."""
    for period in EMA_PERIODS:
        df[f"ema_{period}"] = df["close"].ewm(span=period, adjust=False).mean()
    return df


def add_rsi(df: pd.DataFrame) -> pd.DataFrame:
    """Add Relative Strength Index."""
    delta = df["close"].diff()
    gain = delta.where(delta > 0, 0.0)
    loss = (-delta).where(delta < 0, 0.0)

    avg_gain = gain.ewm(com=RSI_PERIOD - 1, min_periods=RSI_PERIOD).mean()
    avg_loss = loss.ewm(com=RSI_PERIOD - 1, min_periods=RSI_PERIOD).mean()

    rs = avg_gain / avg_loss.replace(0, np.nan)
    df["rsi"] = 100 - (100 / (1 + rs))
    return df


def add_macd(df: pd.DataFrame) -> pd.DataFrame:
    """Add MACD, signal line, and histogram."""
    ema_fast = df["close"].ewm(span=MACD_FAST, adjust=False).mean()
    ema_slow = df["close"].ewm(span=MACD_SLOW, adjust=False).mean()

    df["macd"] = ema_fast - ema_slow
    df["macd_signal"] = df["macd"].ewm(span=MACD_SIGNAL, adjust=False).mean()
    df["macd_histogram"] = df["macd"] - df["macd_signal"]
    return df


def add_bollinger_bands(df: pd.DataFrame) -> pd.DataFrame:
    """Add Bollinger Bands (upper, middle, lower)."""
    sma = df["close"].rolling(window=BB_PERIOD).mean()
    std = df["close"].rolling(window=BB_PERIOD).std()

    df["bb_upper"] = sma + BB_STD * std
    df["bb_middle"] = sma
    df["bb_lower"] = sma - BB_STD * std
    df["bb_width"] = (df["bb_upper"] - df["bb_lower"]) / df["bb_middle"]
    df["bb_pct"] = (df["close"] - df["bb_lower"]) / (df["bb_upper"] - df["bb_lower"])
    return df


def add_atr(df: pd.DataFrame) -> pd.DataFrame:
    """Add Average True Range."""
    high_low = df["high"] - df["low"]
    high_close = (df["high"] - df["close"].shift(1)).abs()
    low_close = (df["low"] - df["close"].shift(1)).abs()

    true_range = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
    df["atr"] = true_range.rolling(window=ATR_PERIOD).mean()
    return df


def add_obv(df: pd.DataFrame) -> pd.DataFrame:
    """Add On-Balance Volume."""
    direction = np.sign(df["close"].diff())
    df["obv"] = (df["volume"] * direction).fillna(0).cumsum()
    return df


def compute_all_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """Compute all technical indicators on an OHLCV DataFrame.

    Args:
        df: DataFrame with columns [open, high, low, close, volume]

    Returns:
        DataFrame with all indicator columns added.
    """
    df = df.copy()
    df = add_sma(df)
    df = add_ema(df)
    df = add_rsi(df)
    df = add_macd(df)
    df = add_bollinger_bands(df)
    df = add_atr(df)
    df = add_obv(df)
    return df
