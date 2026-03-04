"""Phase 3: CNN-based visual chart pattern classification.

Uses a lightweight CNN to classify candlestick chart images into
technical patterns (head & shoulders, double top/bottom, triangles, etc).
"""

import os

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.utils.data import DataLoader, TensorDataset

from config import CNN_IMAGE_SIZE, CNN_PATTERNS, MODEL_DIR, PATTERN_WIN_RATES


class ChartPatternCNN(nn.Module):
    """Lightweight CNN for chart pattern classification."""

    def __init__(self, num_classes: int = len(CNN_PATTERNS)):
        super().__init__()
        self.features = nn.Sequential(
            nn.Conv2d(3, 32, kernel_size=3, padding=1),
            nn.BatchNorm2d(32),
            nn.ReLU(inplace=True),
            nn.Conv2d(32, 32, kernel_size=3, padding=1),
            nn.BatchNorm2d(32),
            nn.ReLU(inplace=True),
            nn.MaxPool2d(2, 2),
            nn.Dropout2d(0.25),
            nn.Conv2d(32, 64, kernel_size=3, padding=1),
            nn.BatchNorm2d(64),
            nn.ReLU(inplace=True),
            nn.Conv2d(64, 64, kernel_size=3, padding=1),
            nn.BatchNorm2d(64),
            nn.ReLU(inplace=True),
            nn.MaxPool2d(2, 2),
            nn.Dropout2d(0.25),
            nn.Conv2d(64, 128, kernel_size=3, padding=1),
            nn.BatchNorm2d(128),
            nn.ReLU(inplace=True),
            nn.MaxPool2d(2, 2),
            nn.Dropout2d(0.25),
        )

        dummy = torch.zeros(1, 3, CNN_IMAGE_SIZE[1], CNN_IMAGE_SIZE[0])
        with torch.no_grad():
            out = self.features(dummy)
        flat_size = out.view(1, -1).shape[1]

        self.classifier = nn.Sequential(
            nn.Linear(flat_size, 256),
            nn.ReLU(inplace=True),
            nn.Dropout(0.5),
            nn.Linear(256, num_classes),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        x = self.features(x)
        x = x.view(x.size(0), -1)
        x = self.classifier(x)
        return x


def _generate_pattern_curve(pattern_name: str) -> np.ndarray:
    """Generate a 60-point price curve for a given pattern type."""
    if pattern_name == "head_and_shoulders":
        y = np.concatenate([
            np.linspace(0, 3, 10), np.linspace(3, 1, 5),
            np.linspace(1, 5, 10), np.linspace(5, 1, 10),
            np.linspace(1, 3, 5), np.linspace(3, 0, 10),
            np.linspace(0, -1, 10),
        ])
    elif pattern_name == "inverse_head_and_shoulders":
        y = np.concatenate([
            np.linspace(0, -3, 10), np.linspace(-3, -1, 5),
            np.linspace(-1, -5, 10), np.linspace(-5, -1, 10),
            np.linspace(-1, -3, 5), np.linspace(-3, 0, 10),
            np.linspace(0, 1, 10),
        ])
    elif pattern_name == "double_top":
        y = np.concatenate([
            np.linspace(0, 5, 15), np.linspace(5, 2, 10),
            np.linspace(2, 5, 10), np.linspace(5, 0, 15),
            np.linspace(0, -1, 10),
        ])
    elif pattern_name == "double_bottom":
        y = np.concatenate([
            np.linspace(0, -5, 15), np.linspace(-5, -2, 10),
            np.linspace(-2, -5, 10), np.linspace(-5, 0, 15),
            np.linspace(0, 1, 10),
        ])
    elif pattern_name == "ascending_triangle":
        y = np.concatenate([
            np.linspace(0, 3, 10), np.linspace(3, 1, 10),
            np.linspace(1, 3, 8), np.linspace(3, 1.5, 8),
            np.linspace(1.5, 3, 6), np.linspace(3, 2, 6),
            np.linspace(2, 3.5, 6), np.linspace(3.5, 4, 6),
        ])
    elif pattern_name == "descending_triangle":
        y = np.concatenate([
            np.linspace(5, 2, 10), np.linspace(2, 4, 10),
            np.linspace(4, 2, 8), np.linspace(2, 3.5, 8),
            np.linspace(3.5, 2, 6), np.linspace(2, 3, 6),
            np.linspace(3, 2, 6), np.linspace(2, 1, 6),
        ])
    elif pattern_name == "symmetric_triangle":
        y = np.concatenate([
            np.linspace(0, 4, 10), np.linspace(4, -3, 10),
            np.linspace(-3, 3, 10), np.linspace(3, -2, 10),
            np.linspace(-2, 2, 10), np.linspace(2, 0, 10),
        ])
    elif pattern_name == "bull_flag":
        y = np.concatenate([
            np.linspace(0, 5, 15),
            np.linspace(5, 4, 8), np.linspace(4, 4.5, 7),
            np.linspace(4.5, 3.5, 8), np.linspace(3.5, 4, 7),
            np.linspace(4, 6, 15),
        ])
    elif pattern_name == "bear_flag":
        y = np.concatenate([
            np.linspace(5, 0, 15),
            np.linspace(0, 1, 8), np.linspace(1, 0.5, 7),
            np.linspace(0.5, 1.5, 8), np.linspace(1.5, 1, 7),
            np.linspace(1, -1, 15),
        ])
    elif pattern_name == "rising_wedge":
        upper = np.linspace(3, 5, 60)
        lower = np.linspace(0, 4.5, 60)
        y = (upper + lower) / 2 + np.sin(np.linspace(0, 6 * np.pi, 60)) * (upper - lower) / 2
    elif pattern_name == "falling_wedge":
        upper = np.linspace(5, 0.5, 60)
        lower = np.linspace(4, 0, 60)
        y = (upper + lower) / 2 + np.sin(np.linspace(0, 6 * np.pi, 60)) * (upper - lower) / 2
    elif pattern_name == "cup_and_handle":
        cup = np.concatenate([np.linspace(5, 0, 20), np.linspace(0, 5, 20)])
        handle = np.concatenate([np.linspace(5, 3.5, 10), np.linspace(3.5, 5, 10)])
        y = np.concatenate([cup, handle])
    else:  # no_pattern
        y = np.cumsum(np.random.randn(60) * 0.5)
    return y[:60]


def _render_curve_to_image(y: np.ndarray, h: int, w: int) -> np.ndarray:
    """Render a price curve to an RGB image array using pure numpy (fast).

    Args:
        y: 1D array of price values (length 60)
        h: Image height
        w: Image width

    Returns:
        Array of shape (3, h, w) in [0, 1]
    """
    img = np.ones((h, w, 3), dtype=np.float32) * 0.95  # Light gray background

    # Normalize y to pixel coordinates
    y_min, y_max = y.min(), y.max()
    y_range = y_max - y_min if y_max > y_min else 1.0
    margin = 0.1
    y_norm = margin + (1 - 2 * margin) * (1 - (y - y_min) / y_range)  # Invert for screen coords

    x_pixels = np.linspace(0, w - 1, len(y)).astype(int)
    y_pixels = (y_norm * (h - 1)).astype(int)
    y_pixels = np.clip(y_pixels, 0, h - 1)

    # Draw line by connecting consecutive points
    for i in range(len(y) - 1):
        x0, y0 = x_pixels[i], y_pixels[i]
        x1, y1 = x_pixels[i + 1], y_pixels[i + 1]

        # Bresenham-like line drawing
        steps = max(abs(x1 - x0), abs(y1 - y0), 1)
        for t in range(steps + 1):
            frac = t / steps
            px = int(x0 + frac * (x1 - x0))
            py = int(y0 + frac * (y1 - y0))
            px = min(max(px, 0), w - 1)
            py = min(max(py, 0), h - 1)
            # Draw thick line (3px)
            for dy in range(-1, 2):
                for dx in range(-1, 2):
                    ny, nx = py + dy, px + dx
                    if 0 <= ny < h and 0 <= nx < w:
                        img[ny, nx] = [0.1, 0.1, 0.1]  # Dark gray line

    # Add area fill below line
    for i, (px, py) in enumerate(zip(x_pixels, y_pixels)):
        for row in range(py, h):
            if 0 <= px < w:
                img[row, px] = np.minimum(img[row, px], [0.85, 0.9, 0.95])

    return img.transpose(2, 0, 1)  # CHW format


class PatternDetector:
    """High-level interface for chart pattern detection."""

    def __init__(self):
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.model = ChartPatternCNN(num_classes=len(CNN_PATTERNS)).to(self.device)
        self.model_path = os.path.join(MODEL_DIR, "cnn_pattern_model.pt")
        self._trained = False

        if os.path.exists(self.model_path):
            try:
                self.model.load_state_dict(
                    torch.load(self.model_path, map_location=self.device, weights_only=True)
                )
                self._trained = True
            except Exception:
                pass

    def _generate_synthetic_training_data(self, n_samples: int = 520) -> tuple:
        """Generate synthetic labeled chart images using fast numpy rendering."""
        h, w = CNN_IMAGE_SIZE
        images = np.zeros((n_samples, 3, h, w), dtype=np.float32)
        labels = np.zeros(n_samples, dtype=np.int64)

        for i in range(n_samples):
            pattern_idx = i % len(CNN_PATTERNS)
            pattern_name = CNN_PATTERNS[pattern_idx]

            y = _generate_pattern_curve(pattern_name)
            noise = np.random.randn(60) * 0.3 * (1 + np.random.rand())
            y = y + noise

            images[i] = _render_curve_to_image(y, h, w)
            labels[i] = pattern_idx

        return images, labels

    def train(self, epochs: int = 30, batch_size: int = 32) -> dict:
        """Train the CNN on synthetic data."""
        os.makedirs(MODEL_DIR, exist_ok=True)

        X, y = self._generate_synthetic_training_data(n_samples=520)

        split = int(len(X) * 0.8)
        X_train, X_val = X[:split], X[split:]
        y_train, y_val = y[:split], y[split:]

        train_ds = TensorDataset(torch.tensor(X_train), torch.tensor(y_train))
        val_ds = TensorDataset(torch.tensor(X_val), torch.tensor(y_val))
        train_dl = DataLoader(train_ds, batch_size=batch_size, shuffle=True)
        val_dl = DataLoader(val_ds, batch_size=batch_size)

        optimizer = torch.optim.Adam(self.model.parameters(), lr=1e-3, weight_decay=1e-4)
        scheduler = torch.optim.lr_scheduler.StepLR(optimizer, step_size=10, gamma=0.5)
        criterion = nn.CrossEntropyLoss()

        best_val_acc = 0
        train_losses = []

        for epoch in range(epochs):
            self.model.train()
            epoch_loss = 0
            for xb, yb in train_dl:
                xb, yb = xb.to(self.device), yb.to(self.device)
                optimizer.zero_grad()
                out = self.model(xb)
                loss = criterion(out, yb)
                loss.backward()
                optimizer.step()
                epoch_loss += loss.item()
            scheduler.step()
            train_losses.append(epoch_loss / len(train_dl))

            self.model.eval()
            correct = total = 0
            with torch.no_grad():
                for xb, yb in val_dl:
                    xb, yb = xb.to(self.device), yb.to(self.device)
                    out = self.model(xb)
                    pred = out.argmax(dim=1)
                    correct += (pred == yb).sum().item()
                    total += yb.size(0)
            val_acc = correct / total if total > 0 else 0

            if val_acc > best_val_acc:
                best_val_acc = val_acc
                torch.save(self.model.state_dict(), self.model_path)

        self._trained = True

        final_train_loss = train_losses[-1] if train_losses else float("inf")
        overfitting_warning = None
        if best_val_acc < 0.5 and final_train_loss < 0.5:
            overfitting_warning = (
                "WARNING: Low validation accuracy with low training loss suggests overfitting. "
                "CNN trained on synthetic data - accuracy on real charts will be lower."
            )

        return {
            "epochs": epochs,
            "best_val_accuracy": best_val_acc,
            "final_train_loss": final_train_loss,
            "overfitting_warning": overfitting_warning,
            "note": "Trained on synthetic geometric patterns. Real-world accuracy will be lower.",
        }

    def predict(self, image: np.ndarray) -> dict:
        """Classify a chart image into a pattern.

        Args:
            image: numpy array of shape (3, H, W) normalized to [0, 1]

        Returns:
            Dict with pattern name, confidence, and historical win rate.
        """
        if not self._trained:
            self.train()

        self.model.eval()
        with torch.no_grad():
            x = torch.tensor(image).unsqueeze(0).to(self.device)
            logits = self.model(x)
            probs = F.softmax(logits, dim=1).cpu().numpy()[0]

        top_idx = int(np.argmax(probs))
        pattern_name = CNN_PATTERNS[top_idx]
        confidence = float(probs[top_idx])

        top3_idx = np.argsort(probs)[::-1][:3]
        top3 = [
            {
                "pattern": CNN_PATTERNS[i],
                "confidence": float(probs[i]),
                "win_rate": PATTERN_WIN_RATES[CNN_PATTERNS[i]],
            }
            for i in top3_idx
        ]

        return {
            "detected_pattern": pattern_name,
            "confidence": confidence,
            "direction": PATTERN_WIN_RATES[pattern_name]["direction"],
            "historical_win_rate": PATTERN_WIN_RATES[pattern_name]["win_rate"],
            "top3_predictions": top3,
            "disclaimer": "CNN trained on synthetic patterns. Treat predictions as one signal among many.",
        }
