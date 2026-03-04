"""Phase 4: Time series prediction model (LSTM with walk-forward validation).

Predicts directional movement for next 1d and 7d.
Uses walk-forward validation to prevent future data leakage.
"""

import os

import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from sklearn.preprocessing import StandardScaler
from torch.utils.data import DataLoader, TensorDataset

from config import (
    LSTM_DROPOUT,
    LSTM_HIDDEN_SIZE,
    LSTM_NUM_LAYERS,
    LSTM_PREDICTION_HORIZONS,
    LSTM_SEQUENCE_LENGTH,
    MODEL_DIR,
    WALK_FORWARD_TEST_SIZE,
    WALK_FORWARD_TRAIN_SIZE,
)


class DirectionLSTM(nn.Module):
    """LSTM model for predicting price direction."""

    def __init__(
        self,
        input_size: int,
        hidden_size: int = LSTM_HIDDEN_SIZE,
        num_layers: int = LSTM_NUM_LAYERS,
        dropout: float = LSTM_DROPOUT,
    ):
        super().__init__()
        self.lstm = nn.LSTM(
            input_size=input_size,
            hidden_size=hidden_size,
            num_layers=num_layers,
            dropout=dropout if num_layers > 1 else 0,
            batch_first=True,
        )
        self.fc = nn.Sequential(
            nn.Linear(hidden_size, 64),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(64, 1),
            nn.Sigmoid(),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        lstm_out, _ = self.lstm(x)
        # Use last timestep output
        last = lstm_out[:, -1, :]
        return self.fc(last).squeeze(-1)


def prepare_features(df: pd.DataFrame) -> pd.DataFrame:
    """Prepare feature columns from OHLCV + indicators DataFrame.

    Returns DataFrame with only numeric, non-NaN feature columns.
    """
    feature_cols = []
    for col in df.columns:
        if col in ["open", "high", "low", "close", "volume"]:
            feature_cols.append(col)
        elif col.startswith(("sma_", "ema_", "rsi", "macd", "bb_", "atr", "obv")):
            feature_cols.append(col)

    # Add returns
    df = df.copy()
    df["return_1d"] = df["close"].pct_change()
    df["return_5d"] = df["close"].pct_change(5)
    df["return_10d"] = df["close"].pct_change(10)
    df["volatility_10d"] = df["return_1d"].rolling(10).std()
    df["volume_change"] = df["volume"].pct_change()

    feature_cols += ["return_1d", "return_5d", "return_10d", "volatility_10d", "volume_change"]
    available = [c for c in feature_cols if c in df.columns]
    result = df[available].copy()
    result = result.replace([np.inf, -np.inf], np.nan).dropna()
    return result


def create_sequences(
    features: np.ndarray,
    targets: np.ndarray,
    seq_length: int = LSTM_SEQUENCE_LENGTH,
) -> tuple:
    """Create input sequences and targets for the LSTM.

    Args:
        features: 2D array of shape (n_samples, n_features)
        targets: 1D array of binary direction labels
        seq_length: Length of each input sequence

    Returns:
        Tuple of (X, y) arrays
    """
    X, y = [], []
    for i in range(len(features) - seq_length):
        X.append(features[i : i + seq_length])
        if i + seq_length < len(targets):
            y.append(targets[i + seq_length])
    return np.array(X, dtype=np.float32), np.array(y, dtype=np.float32)


class TimeSeriesPredictor:
    """LSTM-based directional predictor with walk-forward validation."""

    def __init__(self):
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.models = {}  # keyed by horizon
        self.scalers = {}
        self.metrics = {}

    def _train_single_model(
        self,
        X_train: np.ndarray,
        y_train: np.ndarray,
        input_size: int,
        epochs: int = 50,
        batch_size: int = 32,
        lr: float = 1e-3,
    ) -> DirectionLSTM:
        """Train a single LSTM model."""
        model = DirectionLSTM(input_size=input_size).to(self.device)
        optimizer = torch.optim.Adam(model.parameters(), lr=lr, weight_decay=1e-5)
        criterion = nn.BCELoss()

        dataset = TensorDataset(
            torch.tensor(X_train).to(self.device),
            torch.tensor(y_train).to(self.device),
        )
        loader = DataLoader(dataset, batch_size=batch_size, shuffle=True)

        model.train()
        for epoch in range(epochs):
            for xb, yb in loader:
                optimizer.zero_grad()
                pred = model(xb)
                loss = criterion(pred, yb)
                loss.backward()
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                optimizer.step()

        return model

    def walk_forward_validate(
        self, df_features: pd.DataFrame, horizon: int = 1
    ) -> dict:
        """Perform walk-forward validation.

        Args:
            df_features: DataFrame with feature columns
            horizon: Prediction horizon in days (1 or 7)

        Returns:
            Dict with accuracy metrics.
        """
        # Create target: 1 if price goes up after `horizon` days, else 0
        closes = df_features["close"].values if "close" in df_features.columns else None
        if closes is None:
            return {"error": "No close column found"}

        # Direction labels
        future_return = pd.Series(closes).pct_change(horizon).shift(-horizon)
        targets = (future_return > 0).astype(float).values

        # Scale features
        scaler = StandardScaler()
        feature_values = df_features.values

        all_predictions = []
        all_actuals = []
        n = len(feature_values)

        train_size = WALK_FORWARD_TRAIN_SIZE
        test_size = WALK_FORWARD_TEST_SIZE
        seq_len = LSTM_SEQUENCE_LENGTH

        # Walk forward
        step = 0
        while train_size + step * test_size + test_size + seq_len < n - horizon:
            train_end = train_size + step * test_size
            test_end = train_end + test_size

            # Split
            train_features = feature_values[:train_end]
            train_targets = targets[:train_end]
            test_features = feature_values[train_end - seq_len : test_end]
            test_targets = targets[train_end : test_end]

            # Remove NaN targets
            valid_train = ~np.isnan(train_targets)
            train_features_clean = train_features[valid_train[-len(train_features):]]
            train_targets_clean = train_targets[valid_train[-len(train_targets):]]

            if len(train_features_clean) < seq_len + 10:
                step += 1
                continue

            # Scale
            scaler_fold = StandardScaler()
            train_scaled = scaler_fold.fit_transform(train_features_clean)
            test_scaled = scaler_fold.transform(test_features)

            # Create sequences
            X_train, y_train = create_sequences(train_scaled, train_targets_clean, seq_len)
            X_test, y_test = create_sequences(test_scaled, test_targets, seq_len)

            if len(X_train) < 10 or len(X_test) == 0:
                step += 1
                continue

            # Train
            model = self._train_single_model(
                X_train, y_train, input_size=train_scaled.shape[1], epochs=30
            )

            # Predict
            model.eval()
            with torch.no_grad():
                x_t = torch.tensor(X_test).to(self.device)
                preds = model(x_t).cpu().numpy()

            valid_test = ~np.isnan(y_test)
            all_predictions.extend(preds[valid_test].tolist())
            all_actuals.extend(y_test[valid_test].tolist())

            step += 1
            if step > 10:  # Limit walk-forward steps for speed
                break

        if not all_predictions:
            return {
                "accuracy": 0.5,
                "n_predictions": 0,
                "note": "Insufficient data for walk-forward validation",
            }

        # Calculate metrics
        pred_binary = [1 if p > 0.5 else 0 for p in all_predictions]
        correct = sum(p == a for p, a in zip(pred_binary, all_actuals))
        accuracy = correct / len(pred_binary) if pred_binary else 0.5

        return {
            "accuracy": accuracy,
            "n_predictions": len(pred_binary),
            "n_correct": correct,
            "horizon_days": horizon,
        }

    def train_and_validate(self, df_with_indicators: pd.DataFrame) -> dict:
        """Train models for all horizons with walk-forward validation.

        Args:
            df_with_indicators: OHLCV DataFrame with indicator columns

        Returns:
            Dict with metrics for each horizon.
        """
        df_features = prepare_features(df_with_indicators)

        if len(df_features) < WALK_FORWARD_TRAIN_SIZE + LSTM_SEQUENCE_LENGTH:
            return {
                "error": f"Need at least {WALK_FORWARD_TRAIN_SIZE + LSTM_SEQUENCE_LENGTH} data points, got {len(df_features)}",
            }

        results = {}
        for horizon in LSTM_PREDICTION_HORIZONS:
            # Walk-forward validation
            metrics = self.walk_forward_validate(df_features, horizon)
            results[f"{horizon}d"] = metrics

            # Train final model on all data for prediction
            closes = df_features["close"].values
            future_return = pd.Series(closes).pct_change(horizon).shift(-horizon)
            targets = (future_return > 0).astype(float).values

            scaler = StandardScaler()
            scaled = scaler.fit_transform(df_features.values)

            valid = ~np.isnan(targets)
            X, y = create_sequences(scaled[valid], targets[valid], LSTM_SEQUENCE_LENGTH)

            if len(X) > LSTM_SEQUENCE_LENGTH:
                model = self._train_single_model(
                    X, y, input_size=scaled.shape[1], epochs=50
                )
                self.models[horizon] = model
                self.scalers[horizon] = scaler

        self.metrics = results

        # Overfitting warning
        for key, m in results.items():
            if isinstance(m, dict) and m.get("accuracy", 0) > 0.85:
                m["overfitting_warning"] = (
                    "Accuracy >85% is suspicious and may indicate overfitting. "
                    "Treat with caution."
                )

        return results

    def predict(self, df_with_indicators: pd.DataFrame) -> dict:
        """Predict direction for configured horizons.

        Args:
            df_with_indicators: OHLCV DataFrame with indicator columns

        Returns:
            Dict with predictions for each horizon.
        """
        df_features = prepare_features(df_with_indicators)

        if not self.models:
            # Auto-train if no models exist
            self.train_and_validate(df_with_indicators)

        predictions = {}
        for horizon in LSTM_PREDICTION_HORIZONS:
            model = self.models.get(horizon)
            scaler = self.scalers.get(horizon)

            if model is None or scaler is None:
                predictions[f"{horizon}d"] = {
                    "direction": "uncertain",
                    "confidence": 0.5,
                    "note": "Model not trained for this horizon",
                }
                continue

            # Get last sequence
            recent = df_features.tail(LSTM_SEQUENCE_LENGTH)
            if len(recent) < LSTM_SEQUENCE_LENGTH:
                predictions[f"{horizon}d"] = {
                    "direction": "uncertain",
                    "confidence": 0.5,
                    "note": "Insufficient recent data",
                }
                continue

            scaled = scaler.transform(recent.values)
            x = torch.tensor(scaled).unsqueeze(0).float().to(self.device)

            model.eval()
            with torch.no_grad():
                prob = model(x).cpu().item()

            direction = "up" if prob > 0.5 else "down"
            confidence = prob if prob > 0.5 else 1 - prob

            val_metrics = self.metrics.get(f"{horizon}d", {})
            backtest_accuracy = val_metrics.get("accuracy", None)

            predictions[f"{horizon}d"] = {
                "direction": direction,
                "confidence": float(confidence),
                "raw_probability": float(prob),
                "backtest_accuracy": backtest_accuracy,
                "horizon_days": horizon,
            }

        return predictions
