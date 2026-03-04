"""Phase 5: LLM Reasoning Layer using Claude API.

Packages all signals into a structured summary and sends to Claude
for intelligent synthesis and analysis.
"""

import json

import anthropic


SYSTEM_PROMPT = """You are a quantitative crypto analyst. Given the following technical data, pattern detections, and model predictions for {coin}, provide:

1) A synthesis of all signals and whether they agree or conflict
2) A final directional bias with conviction level (low/medium/high)
3) Key risk factors and what would invalidate this thesis
4) Suggested entry/exit zones based on support/resistance

Be honest about uncertainty. Never claim >80% confidence unless all signals strongly align. Acknowledge the limitations of synthetic CNN training data and LSTM predictions on volatile crypto markets. Format your response with clear headers and bullet points."""


def build_analysis_summary(
    ticker: str,
    current_price: float,
    candlestick_patterns: list[dict],
    sr_levels: dict,
    volume_behavior: dict,
    cnn_prediction: dict,
    lstm_predictions: dict,
    backtest_metrics: dict,
    indicator_snapshot: dict,
) -> str:
    """Build a structured summary of all signals for Claude analysis.

    Args:
        ticker: Coin ticker symbol
        current_price: Current price
        candlestick_patterns: Active candlestick patterns
        sr_levels: Support/resistance levels
        volume_behavior: Recent volume analysis
        cnn_prediction: CNN pattern detection result
        lstm_predictions: LSTM direction predictions
        backtest_metrics: Backtest performance metrics
        indicator_snapshot: Current indicator values

    Returns:
        Formatted string summary for Claude.
    """
    summary = f"""
## Analysis Data for {ticker}

### Current State
- **Current Price**: ${current_price:,.2f}
- **Analysis Date**: Latest available data

### Technical Indicators (Current Values)
"""
    for key, val in indicator_snapshot.items():
        if isinstance(val, float):
            summary += f"- **{key}**: {val:,.4f}\n"
        else:
            summary += f"- **{key}**: {val}\n"

    summary += f"""
### Candlestick Patterns Detected (Last 5 Candles)
"""
    if candlestick_patterns:
        for p in candlestick_patterns:
            summary += f"- **{p['pattern']}** on {p['date']} (Signal: {p['signal']})\n"
    else:
        summary += "- No significant patterns detected\n"

    summary += f"""
### CNN Visual Pattern Detection
- **Detected Pattern**: {cnn_prediction.get('detected_pattern', 'N/A')}
- **Confidence**: {cnn_prediction.get('confidence', 0):.1%}
- **Historical Direction**: {cnn_prediction.get('direction', 'N/A')}
- **Historical Win Rate**: {cnn_prediction.get('historical_win_rate', 0):.1%}
- **Disclaimer**: {cnn_prediction.get('disclaimer', '')}

**Top 3 CNN Predictions:**
"""
    for pred in cnn_prediction.get("top3_predictions", []):
        summary += f"  - {pred['pattern']}: {pred['confidence']:.1%} confidence\n"

    summary += f"""
### LSTM Direction Predictions
"""
    for horizon, pred in lstm_predictions.items():
        summary += f"- **{horizon} Prediction**: {pred.get('direction', 'N/A')} "
        summary += f"(Confidence: {pred.get('confidence', 0):.1%}, "
        summary += f"Backtest Accuracy: {pred.get('backtest_accuracy', 'N/A')})\n"

    summary += f"""
### Support & Resistance Levels
**Resistance Levels:**
"""
    for lvl in sr_levels.get("resistance_levels", []):
        summary += f"- ${lvl['level']:,.2f} ({lvl['strength']}, {lvl['touches']} touches)\n"

    summary += "\n**Support Levels:**\n"
    for lvl in sr_levels.get("support_levels", []):
        summary += f"- ${lvl['level']:,.2f} ({lvl['strength']}, {lvl['touches']} touches)\n"

    summary += f"""
### Volume Analysis
- **Recent vs Average**: {volume_behavior.get('volume_vs_average', 'N/A')}
- **Trend**: {volume_behavior.get('volume_trend', 'N/A')}
- **Recent Anomalies**: {volume_behavior.get('recent_anomalies', 0)}
- **Assessment**: {volume_behavior.get('assessment', 'N/A')}

### Backtest Performance (SMA Crossover Baseline)
- **Total Return**: {backtest_metrics.get('total_return_pct', 0):.2f}%
- **Win Rate**: {backtest_metrics.get('win_rate', 0):.1%}
- **Sharpe Ratio**: {backtest_metrics.get('sharpe_ratio', 0):.2f}
- **Max Drawdown**: {backtest_metrics.get('max_drawdown_pct', 0):.2f}%
- **Total Trades**: {backtest_metrics.get('total_trades', 0)}
"""

    return summary


def get_indicator_snapshot(df) -> dict:
    """Extract current indicator values from the latest row."""
    if df.empty:
        return {}

    last = df.iloc[-1]
    snapshot = {}
    indicator_cols = [
        "close", "sma_20", "sma_50", "sma_200",
        "ema_20", "ema_50", "ema_200",
        "rsi", "macd", "macd_signal", "macd_histogram",
        "bb_upper", "bb_middle", "bb_lower", "bb_pct",
        "atr", "obv",
    ]
    for col in indicator_cols:
        if col in last.index and not (isinstance(last[col], float) and str(last[col]) == 'nan'):
            snapshot[col] = last[col]
    return snapshot


def analyze_with_claude(
    ticker: str,
    current_price: float,
    candlestick_patterns: list[dict],
    sr_levels: dict,
    volume_behavior: dict,
    cnn_prediction: dict,
    lstm_predictions: dict,
    backtest_metrics: dict,
    indicator_snapshot: dict,
) -> str:
    """Send analysis summary to Claude API and return the synthesis.

    Uses the anthropic SDK (already authenticated via Claude Code environment).

    Returns:
        Claude's analysis as a formatted string. Returns error message if API fails.
    """
    summary = build_analysis_summary(
        ticker=ticker,
        current_price=current_price,
        candlestick_patterns=candlestick_patterns,
        sr_levels=sr_levels,
        volume_behavior=volume_behavior,
        cnn_prediction=cnn_prediction,
        lstm_predictions=lstm_predictions,
        backtest_metrics=backtest_metrics,
        indicator_snapshot=indicator_snapshot,
    )

    try:
        client = anthropic.Anthropic()
        coin_name = ticker.replace("-USD", "")

        message = client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=2000,
            system=SYSTEM_PROMPT.format(coin=coin_name),
            messages=[
                {
                    "role": "user",
                    "content": f"Please analyze the following technical data and provide your synthesis:\n\n{summary}",
                }
            ],
        )

        return message.content[0].text

    except anthropic.AuthenticationError:
        return (
            "**Claude API Authentication Error**\n\n"
            "The anthropic SDK could not authenticate. Ensure your ANTHROPIC_API_KEY "
            "is set or that you're running within an authenticated Claude Code environment.\n\n"
            f"**Raw Signal Summary:**\n{summary}"
        )
    except Exception as e:
        return (
            f"**Claude API Error**: {str(e)}\n\n"
            f"**Raw Signal Summary (fallback):**\n{summary}"
        )
