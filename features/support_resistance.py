"""Phase 2: Support and resistance level detection.

Uses pivot points and price clustering to identify key levels.
"""

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans


def pivot_points(df: pd.DataFrame, window: int = 10) -> dict:
    """Detect support and resistance using rolling pivot highs/lows.

    Args:
        df: OHLCV DataFrame
        window: Lookback window for pivot detection

    Returns:
        Dict with 'support' and 'resistance' lists of (price, strength) tuples.
    """
    highs = df["high"].values
    lows = df["low"].values
    n = len(df)

    pivot_highs = []
    pivot_lows = []

    for i in range(window, n - window):
        # Pivot high: highest point in window
        if highs[i] == max(highs[i - window : i + window + 1]):
            pivot_highs.append(highs[i])
        # Pivot low: lowest point in window
        if lows[i] == min(lows[i - window : i + window + 1]):
            pivot_lows.append(lows[i])

    return {
        "resistance_pivots": sorted(set(pivot_highs), reverse=True),
        "support_pivots": sorted(set(pivot_lows)),
    }


def cluster_levels(
    prices: list[float], n_clusters: int = 5, min_touches: int = 2
) -> list[dict]:
    """Cluster price levels to find key support/resistance zones.

    Args:
        prices: List of pivot prices
        n_clusters: Number of clusters
        min_touches: Minimum touches to qualify as a level

    Returns:
        List of dicts with 'level', 'touches', and 'strength'.
    """
    if len(prices) < n_clusters:
        return [{"level": p, "touches": 1, "strength": "weak"} for p in prices]

    X = np.array(prices).reshape(-1, 1)
    n_clusters = min(n_clusters, len(prices))
    kmeans = KMeans(n_clusters=n_clusters, random_state=42, n_init=10)
    kmeans.fit(X)

    levels = []
    for i, center in enumerate(kmeans.cluster_centers_):
        touches = int(np.sum(kmeans.labels_ == i))
        strength = "strong" if touches >= min_touches * 2 else "moderate" if touches >= min_touches else "weak"
        levels.append({
            "level": float(center[0]),
            "touches": touches,
            "strength": strength,
        })

    return sorted(levels, key=lambda x: x["level"])


def find_support_resistance(
    df: pd.DataFrame, window: int = 10, n_clusters: int = 5
) -> dict:
    """Find support and resistance levels combining pivot points and clustering.

    Args:
        df: OHLCV DataFrame
        window: Pivot detection window
        n_clusters: Number of clusters for level grouping

    Returns:
        Dict with 'support_levels' and 'resistance_levels' lists.
    """
    pivots = pivot_points(df, window)
    current_price = df["close"].iloc[-1]

    all_pivots = pivots["support_pivots"] + pivots["resistance_pivots"]
    if not all_pivots:
        return {"support_levels": [], "resistance_levels": []}

    clustered = cluster_levels(all_pivots, n_clusters=n_clusters)

    support_levels = [
        lvl for lvl in clustered if lvl["level"] < current_price
    ]
    resistance_levels = [
        lvl for lvl in clustered if lvl["level"] >= current_price
    ]

    # Sort: support descending (nearest first), resistance ascending
    support_levels.sort(key=lambda x: x["level"], reverse=True)
    resistance_levels.sort(key=lambda x: x["level"])

    return {
        "support_levels": support_levels[:5],
        "resistance_levels": resistance_levels[:5],
        "current_price": float(current_price),
    }
