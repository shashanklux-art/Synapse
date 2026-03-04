"""Phase 3: Generate candlestick chart images from price data for CNN input."""

import io
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import mplfinance as mpf
import numpy as np
import pandas as pd
from PIL import Image

from config import CHART_IMG_DIR, CNN_IMAGE_SIZE, CNN_WINDOW_SIZE


def generate_chart_image(
    df: pd.DataFrame,
    start_idx: int | None = None,
    window: int = CNN_WINDOW_SIZE,
    size: tuple = CNN_IMAGE_SIZE,
) -> np.ndarray:
    """Generate a candlestick chart image from OHLCV data.

    Args:
        df: OHLCV DataFrame with DatetimeIndex
        start_idx: Starting index for the window. If None, uses the last `window` candles.
        window: Number of candles in the chart
        size: Output image size (width, height)

    Returns:
        numpy array of shape (3, H, W) normalized to [0, 1]
    """
    if start_idx is not None:
        segment = df.iloc[start_idx : start_idx + window].copy()
    else:
        segment = df.tail(window).copy()

    if len(segment) < 10:
        # Return blank image if not enough data
        return np.zeros((3, size[1], size[0]), dtype=np.float32)

    # Ensure DatetimeIndex
    if not isinstance(segment.index, pd.DatetimeIndex):
        segment.index = pd.to_datetime(segment.index)

    # Rename columns for mplfinance
    segment.columns = [c.capitalize() if c in ['open', 'high', 'low', 'close', 'volume'] else c for c in segment.columns]

    # Create chart in memory
    style = mpf.make_mpf_style(
        base_mpf_style="charles",
        rc={"axes.grid": False},
    )

    buf = io.BytesIO()
    fig, axes = mpf.plot(
        segment,
        type="candle",
        style=style,
        volume=True,
        figsize=(size[0] / 100, size[1] / 100),
        returnfig=True,
        tight_layout=True,
    )
    # Remove axis labels and ticks for clean CNN input
    for ax in axes:
        ax.set_xticks([])
        ax.set_yticks([])
        ax.set_xlabel("")
        ax.set_ylabel("")

    fig.savefig(buf, format="png", dpi=100, bbox_inches="tight", pad_inches=0)
    plt.close(fig)
    buf.seek(0)

    # Convert to numpy array
    img = Image.open(buf).convert("RGB").resize(size)
    arr = np.array(img, dtype=np.float32) / 255.0
    # CHW format for PyTorch
    arr = arr.transpose(2, 0, 1)
    return arr


def generate_training_images(
    df: pd.DataFrame,
    window: int = CNN_WINDOW_SIZE,
    stride: int = 5,
) -> list[np.ndarray]:
    """Generate a series of chart images using a sliding window.

    Args:
        df: OHLCV DataFrame
        window: Window size
        stride: Step size between windows

    Returns:
        List of image arrays
    """
    images = []
    for i in range(0, len(df) - window, stride):
        img = generate_chart_image(df, start_idx=i, window=window)
        images.append(img)
    return images


def save_chart_image(
    df: pd.DataFrame, ticker: str, suffix: str = "latest"
) -> str:
    """Save a chart image to disk and return the path.

    Args:
        df: OHLCV DataFrame
        ticker: Coin ticker
        suffix: Filename suffix

    Returns:
        Path to saved image
    """
    os.makedirs(CHART_IMG_DIR, exist_ok=True)
    safe_name = ticker.replace("-", "_").lower()
    path = os.path.join(CHART_IMG_DIR, f"{safe_name}_{suffix}.png")

    segment = df.tail(CNN_WINDOW_SIZE).copy()
    if not isinstance(segment.index, pd.DatetimeIndex):
        segment.index = pd.to_datetime(segment.index)

    segment.columns = [c.capitalize() if c in ['open', 'high', 'low', 'close', 'volume'] else c for c in segment.columns]

    style = mpf.make_mpf_style(base_mpf_style="charles")
    fig, _ = mpf.plot(
        segment,
        type="candle",
        style=style,
        volume=True,
        figsize=(10, 6),
        returnfig=True,
        title=f"{ticker} - Last {CNN_WINDOW_SIZE} Days",
    )
    fig.savefig(path, dpi=100, bbox_inches="tight")
    plt.close(fig)
    return path
