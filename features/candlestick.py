"""Phase 2: Candlestick pattern detection.

Detects doji, hammer, engulfing, morning/evening star patterns.
"""

import numpy as np
import pandas as pd


def _body(df: pd.DataFrame) -> pd.Series:
    """Absolute body size."""
    return (df["close"] - df["open"]).abs()


def _upper_shadow(df: pd.DataFrame) -> pd.Series:
    """Upper shadow length."""
    return df["high"] - df[["open", "close"]].max(axis=1)


def _lower_shadow(df: pd.DataFrame) -> pd.Series:
    """Lower shadow length."""
    return df[["open", "close"]].min(axis=1) - df["low"]


def _range(df: pd.DataFrame) -> pd.Series:
    """Full candle range (high - low)."""
    return df["high"] - df["low"]


def _is_bullish(df: pd.DataFrame) -> pd.Series:
    """True if close > open."""
    return df["close"] > df["open"]


def _is_bearish(df: pd.DataFrame) -> pd.Series:
    """True if close < open."""
    return df["close"] < df["open"]


def detect_doji(df: pd.DataFrame, threshold: float = 0.05) -> pd.Series:
    """Detect doji: body < threshold * range."""
    candle_range = _range(df)
    body = _body(df)
    return (body < threshold * candle_range) & (candle_range > 0)


def detect_hammer(df: pd.DataFrame) -> pd.Series:
    """Detect hammer: small body at top, long lower shadow (>2x body)."""
    body = _body(df)
    lower = _lower_shadow(df)
    upper = _upper_shadow(df)
    candle_range = _range(df)
    return (
        (lower >= 2 * body)
        & (upper < body * 0.5)
        & (body > 0)
        & (candle_range > 0)
    )


def detect_inverted_hammer(df: pd.DataFrame) -> pd.Series:
    """Detect inverted hammer: small body at bottom, long upper shadow."""
    body = _body(df)
    lower = _lower_shadow(df)
    upper = _upper_shadow(df)
    candle_range = _range(df)
    return (
        (upper >= 2 * body)
        & (lower < body * 0.5)
        & (body > 0)
        & (candle_range > 0)
    )


def detect_bullish_engulfing(df: pd.DataFrame) -> pd.Series:
    """Detect bullish engulfing: current bullish candle body engulfs previous bearish candle body."""
    result = pd.Series(False, index=df.index)
    for i in range(1, len(df)):
        prev_bearish = df["close"].iloc[i - 1] < df["open"].iloc[i - 1]
        curr_bullish = df["close"].iloc[i] > df["open"].iloc[i]
        engulfs = (
            df["open"].iloc[i] <= df["close"].iloc[i - 1]
            and df["close"].iloc[i] >= df["open"].iloc[i - 1]
        )
        result.iloc[i] = prev_bearish and curr_bullish and engulfs
    return result


def detect_bearish_engulfing(df: pd.DataFrame) -> pd.Series:
    """Detect bearish engulfing: current bearish candle body engulfs previous bullish candle body."""
    result = pd.Series(False, index=df.index)
    for i in range(1, len(df)):
        prev_bullish = df["close"].iloc[i - 1] > df["open"].iloc[i - 1]
        curr_bearish = df["close"].iloc[i] < df["open"].iloc[i]
        engulfs = (
            df["open"].iloc[i] >= df["close"].iloc[i - 1]
            and df["close"].iloc[i] <= df["open"].iloc[i - 1]
        )
        result.iloc[i] = prev_bullish and curr_bearish and engulfs
    return result


def detect_morning_star(df: pd.DataFrame) -> pd.Series:
    """Detect morning star: 3-candle bullish reversal."""
    result = pd.Series(False, index=df.index)
    body = _body(df)
    avg_body = body.rolling(20).mean()

    for i in range(2, len(df)):
        # Day 1: large bearish candle
        day1_bearish = (
            df["close"].iloc[i - 2] < df["open"].iloc[i - 2]
            and body.iloc[i - 2] > avg_body.iloc[i - 2] * 0.8
        )
        # Day 2: small body (star)
        day2_small = body.iloc[i - 1] < avg_body.iloc[i - 1] * 0.5 if pd.notna(avg_body.iloc[i - 1]) else False
        # Day 3: large bullish candle closing above midpoint of day 1
        midpoint = (df["open"].iloc[i - 2] + df["close"].iloc[i - 2]) / 2
        day3_bullish = (
            df["close"].iloc[i] > df["open"].iloc[i]
            and df["close"].iloc[i] > midpoint
        )
        result.iloc[i] = day1_bearish and day2_small and day3_bullish
    return result


def detect_evening_star(df: pd.DataFrame) -> pd.Series:
    """Detect evening star: 3-candle bearish reversal."""
    result = pd.Series(False, index=df.index)
    body = _body(df)
    avg_body = body.rolling(20).mean()

    for i in range(2, len(df)):
        # Day 1: large bullish candle
        day1_bullish = (
            df["close"].iloc[i - 2] > df["open"].iloc[i - 2]
            and body.iloc[i - 2] > avg_body.iloc[i - 2] * 0.8
        )
        # Day 2: small body (star)
        day2_small = body.iloc[i - 1] < avg_body.iloc[i - 1] * 0.5 if pd.notna(avg_body.iloc[i - 1]) else False
        # Day 3: large bearish candle closing below midpoint of day 1
        midpoint = (df["open"].iloc[i - 2] + df["close"].iloc[i - 2]) / 2
        day3_bearish = (
            df["close"].iloc[i] < df["open"].iloc[i]
            and df["close"].iloc[i] < midpoint
        )
        result.iloc[i] = day1_bullish and day2_small and day3_bearish
    return result


def detect_all_candlestick_patterns(df: pd.DataFrame) -> pd.DataFrame:
    """Detect all candlestick patterns and return a DataFrame of boolean signals.

    Args:
        df: OHLCV DataFrame

    Returns:
        DataFrame with boolean columns for each pattern.
    """
    patterns = pd.DataFrame(index=df.index)
    patterns["doji"] = detect_doji(df)
    patterns["hammer"] = detect_hammer(df)
    patterns["inverted_hammer"] = detect_inverted_hammer(df)
    patterns["bullish_engulfing"] = detect_bullish_engulfing(df)
    patterns["bearish_engulfing"] = detect_bearish_engulfing(df)
    patterns["morning_star"] = detect_morning_star(df)
    patterns["evening_star"] = detect_evening_star(df)
    return patterns


def get_active_patterns(df: pd.DataFrame, lookback: int = 5) -> list[dict]:
    """Get patterns active in the last `lookback` candles.

    Returns:
        List of dicts with pattern name, date detected, and signal direction.
    """
    patterns_df = detect_all_candlestick_patterns(df)
    recent = patterns_df.tail(lookback)
    active = []

    signal_map = {
        "doji": "neutral",
        "hammer": "bullish",
        "inverted_hammer": "bullish",
        "bullish_engulfing": "bullish",
        "bearish_engulfing": "bearish",
        "morning_star": "bullish",
        "evening_star": "bearish",
    }

    for col in recent.columns:
        dates = recent.index[recent[col]]
        for date in dates:
            active.append({
                "pattern": col,
                "date": str(date.date()) if hasattr(date, 'date') else str(date),
                "signal": signal_map.get(col, "neutral"),
            })
    return active
