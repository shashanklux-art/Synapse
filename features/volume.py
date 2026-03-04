"""Phase 2: Volume profile analysis and anomaly detection."""

import numpy as np
import pandas as pd


def volume_profile(df: pd.DataFrame, n_bins: int = 20) -> dict:
    """Compute volume profile: distribution of volume across price levels.

    Args:
        df: OHLCV DataFrame
        n_bins: Number of price bins

    Returns:
        Dict with volume profile data.
    """
    price_range = (df["low"].min(), df["high"].max())
    bins = np.linspace(price_range[0], price_range[1], n_bins + 1)
    bin_centers = (bins[:-1] + bins[1:]) / 2

    # Distribute each candle's volume across its price range
    volumes = np.zeros(n_bins)
    for _, row in df.iterrows():
        for j in range(n_bins):
            if bins[j] <= row["high"] and bins[j + 1] >= row["low"]:
                overlap_low = max(bins[j], row["low"])
                overlap_high = min(bins[j + 1], row["high"])
                candle_range = row["high"] - row["low"]
                if candle_range > 0:
                    fraction = (overlap_high - overlap_low) / candle_range
                    volumes[j] += row["volume"] * fraction

    # Point of Control (POC): price level with highest volume
    poc_idx = np.argmax(volumes)

    # Value Area: 70% of volume concentrated around POC
    total_vol = volumes.sum()
    sorted_idx = np.argsort(volumes)[::-1]
    cumulative = 0
    value_area_indices = []
    for idx in sorted_idx:
        cumulative += volumes[idx]
        value_area_indices.append(idx)
        if cumulative >= total_vol * 0.7:
            break

    value_area_low = bin_centers[min(value_area_indices)]
    value_area_high = bin_centers[max(value_area_indices)]

    return {
        "price_levels": bin_centers.tolist(),
        "volumes": volumes.tolist(),
        "poc": float(bin_centers[poc_idx]),
        "value_area_low": float(value_area_low),
        "value_area_high": float(value_area_high),
    }


def detect_volume_anomalies(
    df: pd.DataFrame, window: int = 20, threshold: float = 2.0
) -> pd.DataFrame:
    """Detect volume anomalies using z-score method.

    Args:
        df: OHLCV DataFrame
        window: Rolling window for mean/std calculation
        threshold: Z-score threshold for anomaly

    Returns:
        DataFrame with volume anomaly information.
    """
    vol = df["volume"].copy()
    rolling_mean = vol.rolling(window).mean()
    rolling_std = vol.rolling(window).std()

    z_score = (vol - rolling_mean) / rolling_std.replace(0, np.nan)

    anomalies = pd.DataFrame(index=df.index)
    anomalies["volume"] = vol
    anomalies["volume_z_score"] = z_score
    anomalies["is_anomaly"] = z_score.abs() > threshold
    anomalies["anomaly_type"] = "normal"
    anomalies.loc[z_score > threshold, "anomaly_type"] = "spike"
    anomalies.loc[z_score < -threshold, "anomaly_type"] = "drought"

    return anomalies


def get_recent_volume_behavior(df: pd.DataFrame, lookback: int = 10) -> dict:
    """Summarize recent volume behavior for the LLM reasoning layer.

    Args:
        df: OHLCV DataFrame
        lookback: Number of recent candles to analyze

    Returns:
        Dict with volume behavior summary.
    """
    recent = df.tail(lookback)
    longer = df.tail(50)

    avg_recent = recent["volume"].mean()
    avg_longer = longer["volume"].mean()
    volume_ratio = avg_recent / avg_longer if avg_longer > 0 else 1.0

    anomalies = detect_volume_anomalies(df)
    recent_anomalies = anomalies.tail(lookback)
    anomaly_count = recent_anomalies["is_anomaly"].sum()

    # Volume trend: compare first half vs second half of recent period
    half = lookback // 2
    first_half = recent.head(half)["volume"].mean()
    second_half = recent.tail(half)["volume"].mean()
    vol_trend = "increasing" if second_half > first_half * 1.1 else "decreasing" if second_half < first_half * 0.9 else "stable"

    return {
        "avg_recent_volume": float(avg_recent),
        "volume_vs_average": f"{volume_ratio:.2f}x",
        "volume_trend": vol_trend,
        "recent_anomalies": int(anomaly_count),
        "assessment": (
            "High unusual activity" if volume_ratio > 2 else
            "Above average" if volume_ratio > 1.3 else
            "Normal" if volume_ratio > 0.7 else
            "Below average - low interest"
        ),
    }
