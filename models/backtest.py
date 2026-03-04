"""Backtesting engine for evaluating prediction signals.

Computes equity curve, win rate, max drawdown, and Sharpe ratio.
"""

import numpy as np
import pandas as pd


def backtest_direction_signals(
    df: pd.DataFrame,
    signals: pd.Series,
    initial_capital: float = 10000.0,
    position_size: float = 1.0,
) -> dict:
    """Backtest directional signals on historical price data.

    Args:
        df: OHLCV DataFrame
        signals: Series of 1 (long) / -1 (short) / 0 (neutral)
        initial_capital: Starting capital
        position_size: Fraction of capital per trade (0-1)

    Returns:
        Dict with backtest metrics and equity curve.
    """
    df = df.copy()
    signals = signals.reindex(df.index).fillna(0)

    returns = df["close"].pct_change().fillna(0)
    strategy_returns = signals.shift(1) * returns * position_size

    # Equity curve
    equity = initial_capital * (1 + strategy_returns).cumprod()

    # Trade analysis
    signal_changes = signals.diff().fillna(0)
    trades = signal_changes[signal_changes != 0]

    # Win rate
    trade_returns = []
    positions = list(zip(trades.index[:-1], trades.index[1:]))
    for entry_date, exit_date in positions:
        entry_price = df.loc[entry_date, "close"]
        exit_price = df.loc[exit_date, "close"]
        direction = signals.loc[entry_date]
        if direction != 0:
            pnl = (exit_price / entry_price - 1) * direction
            trade_returns.append(pnl)

    winning_trades = sum(1 for r in trade_returns if r > 0)
    total_trades = len(trade_returns)
    win_rate = winning_trades / total_trades if total_trades > 0 else 0

    # Max drawdown
    rolling_max = equity.expanding().max()
    drawdown = (equity - rolling_max) / rolling_max
    max_drawdown = float(drawdown.min())

    # Sharpe ratio (annualized, assuming daily)
    if strategy_returns.std() > 0:
        sharpe = float(strategy_returns.mean() / strategy_returns.std() * np.sqrt(252))
    else:
        sharpe = 0.0

    # Total return
    total_return = float((equity.iloc[-1] / initial_capital - 1) * 100)

    return {
        "equity_curve": equity.tolist(),
        "equity_dates": [str(d) for d in equity.index],
        "total_return_pct": total_return,
        "win_rate": win_rate,
        "total_trades": total_trades,
        "winning_trades": winning_trades,
        "max_drawdown_pct": max_drawdown * 100,
        "sharpe_ratio": sharpe,
        "avg_trade_return": float(np.mean(trade_returns)) if trade_returns else 0,
        "final_equity": float(equity.iloc[-1]),
    }


def generate_simple_signals(df: pd.DataFrame) -> pd.Series:
    """Generate simple trading signals based on SMA crossover for backtesting.

    Uses SMA 20/50 crossover as a baseline signal generator.
    """
    signals = pd.Series(0, index=df.index)

    if "sma_20" in df.columns and "sma_50" in df.columns:
        signals[df["sma_20"] > df["sma_50"]] = 1
        signals[df["sma_20"] < df["sma_50"]] = -1
    else:
        # Compute inline if indicators not present
        sma_20 = df["close"].rolling(20).mean()
        sma_50 = df["close"].rolling(50).mean()
        signals[sma_20 > sma_50] = 1
        signals[sma_20 < sma_50] = -1

    return signals


def run_backtest(df_with_indicators: pd.DataFrame) -> dict:
    """Run a complete backtest with SMA crossover signals.

    Args:
        df_with_indicators: OHLCV DataFrame with indicator columns

    Returns:
        Backtest results dict
    """
    signals = generate_simple_signals(df_with_indicators)
    return backtest_direction_signals(df_with_indicators, signals)
