"""Configuration constants for the crypto pattern recognition system."""

import os

# Supported coins
COINS = {
    "BTC-USD": {"name": "Bitcoin", "coingecko_id": "bitcoin"},
    "ETH-USD": {"name": "Ethereum", "coingecko_id": "ethereum"},
    "SOL-USD": {"name": "Solana", "coingecko_id": "solana"},
    "BNB-USD": {"name": "BNB", "coingecko_id": "binancecoin"},
    "ADA-USD": {"name": "Cardano", "coingecko_id": "cardano"},
    "XRP-USD": {"name": "XRP", "coingecko_id": "ripple"},
    "DOGE-USD": {"name": "Dogecoin", "coingecko_id": "dogecoin"},
    "AVAX-USD": {"name": "Avalanche", "coingecko_id": "avalanche-2"},
}

# Data paths
DATA_DIR = os.path.join(os.path.dirname(__file__), "data", "cache")
MODEL_DIR = os.path.join(os.path.dirname(__file__), "models", "saved")
CHART_IMG_DIR = os.path.join(os.path.dirname(__file__), "data", "chart_images")

# Technical indicator parameters
SMA_PERIODS = [20, 50, 200]
EMA_PERIODS = [20, 50, 200]
RSI_PERIOD = 14
MACD_FAST = 12
MACD_SLOW = 26
MACD_SIGNAL = 9
BB_PERIOD = 20
BB_STD = 2
ATR_PERIOD = 14

# CNN settings
CNN_WINDOW_SIZE = 60  # Days of price data per chart image
CNN_IMAGE_SIZE = (224, 224)
CNN_PATTERNS = [
    "head_and_shoulders",
    "inverse_head_and_shoulders",
    "double_top",
    "double_bottom",
    "ascending_triangle",
    "descending_triangle",
    "symmetric_triangle",
    "bull_flag",
    "bear_flag",
    "rising_wedge",
    "falling_wedge",
    "cup_and_handle",
    "no_pattern",
]

# Historical win rates for detected patterns (from academic literature)
PATTERN_WIN_RATES = {
    "head_and_shoulders": {"direction": "bearish", "win_rate": 0.65},
    "inverse_head_and_shoulders": {"direction": "bullish", "win_rate": 0.65},
    "double_top": {"direction": "bearish", "win_rate": 0.62},
    "double_bottom": {"direction": "bullish", "win_rate": 0.63},
    "ascending_triangle": {"direction": "bullish", "win_rate": 0.68},
    "descending_triangle": {"direction": "bearish", "win_rate": 0.67},
    "symmetric_triangle": {"direction": "neutral", "win_rate": 0.55},
    "bull_flag": {"direction": "bullish", "win_rate": 0.67},
    "bear_flag": {"direction": "bearish", "win_rate": 0.66},
    "rising_wedge": {"direction": "bearish", "win_rate": 0.60},
    "falling_wedge": {"direction": "bullish", "win_rate": 0.62},
    "cup_and_handle": {"direction": "bullish", "win_rate": 0.65},
    "no_pattern": {"direction": "neutral", "win_rate": 0.50},
}

# Time series model settings
LSTM_HIDDEN_SIZE = 128
LSTM_NUM_LAYERS = 2
LSTM_DROPOUT = 0.2
LSTM_SEQUENCE_LENGTH = 30  # Days of history for prediction input
LSTM_PREDICTION_HORIZONS = [1, 7]  # Predict 1d and 7d ahead
WALK_FORWARD_TRAIN_SIZE = 252  # ~1 year of trading days
WALK_FORWARD_TEST_SIZE = 30  # ~1 month test window

# Cache TTL
CACHE_TTL_HOURS = 1  # Re-fetch data if older than this
