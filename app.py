"""
Crypto Chart Pattern Recognition & Prediction System
=====================================================
Streamlit dashboard integrating:
- Data collection (yfinance + CoinGecko fallback)
- Technical feature engineering
- CNN visual pattern detection
- LSTM time series prediction
- Claude LLM reasoning layer

Run with: streamlit run app.py
"""

import sys
import os

# Ensure project root is on path
sys.path.insert(0, os.path.dirname(__file__))

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

from config import COINS, CNN_WINDOW_SIZE
from data.collector import get_ohlcv
from features.indicators import compute_all_indicators
from features.candlestick import detect_all_candlestick_patterns, get_active_patterns
from features.support_resistance import find_support_resistance
from features.volume import get_recent_volume_behavior, volume_profile
from models.chart_image import generate_chart_image
from models.cnn_patterns import PatternDetector
from models.time_series import TimeSeriesPredictor
from models.backtest import run_backtest
from analysis.llm_reasoning import analyze_with_claude, get_indicator_snapshot

# ─── Page Config ───────────────────────────────────────────────────────────────

st.set_page_config(
    page_title="Synapse - Crypto Pattern AI",
    page_icon="chart_with_upwards_trend",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.title("Synapse - Crypto Pattern Recognition & AI Analysis")
st.caption("Technical analysis, CNN pattern detection, LSTM predictions, and Claude AI synthesis")

# ─── Sidebar ───────────────────────────────────────────────────────────────────

with st.sidebar:
    st.header("Configuration")

    selected_coin = st.selectbox(
        "Select Coin",
        options=list(COINS.keys()),
        format_func=lambda x: f"{COINS[x]['name']} ({x})",
        index=0,
    )

    interval = st.radio(
        "Data Interval",
        options=["1d", "1h"],
        index=0,
        horizontal=True,
    )

    chart_window = st.slider(
        "Chart Window (candles)",
        min_value=30,
        max_value=365,
        value=90,
        step=10,
    )

    run_cnn = st.checkbox("Run CNN Pattern Detection", value=True)
    run_lstm = st.checkbox("Run LSTM Prediction", value=True)
    run_llm = st.checkbox("Run Claude AI Analysis", value=True)

    st.divider()

    force_refresh = st.button("Refresh Data & Re-run Analysis", type="primary", use_container_width=True)

    st.divider()
    st.caption(
        "**Data Sources**: yfinance (primary), CoinGecko (fallback)\n\n"
        "**Models**: CNN (synthetic-trained), LSTM (walk-forward validated)\n\n"
        "**AI**: Claude API via anthropic SDK"
    )

# ─── Data Loading ──────────────────────────────────────────────────────────────


@st.cache_data(ttl=3600, show_spinner="Fetching price data...")
def load_data(ticker: str, intv: str, _force: bool = False) -> pd.DataFrame:
    return get_ohlcv(ticker, intv, force_refresh=_force)


@st.cache_data(ttl=3600, show_spinner="Computing technical indicators...")
def compute_indicators(df_json: str) -> str:
    df = pd.read_json(df_json, orient="split")
    result = compute_all_indicators(df)
    return result.to_json(orient="split", date_format="iso")


try:
    df_raw = load_data(selected_coin, interval, force_refresh)
except RuntimeError as e:
    st.error(f"Failed to load data: {e}")
    st.stop()

if df_raw.empty:
    st.error("No data available for the selected coin.")
    st.stop()

# Compute indicators
df_indicators = compute_all_indicators(df_raw.copy())

# ─── Price Chart ───────────────────────────────────────────────────────────────

st.header(f"{COINS[selected_coin]['name']} ({selected_coin})")

col_price, col_change = st.columns([3, 1])
current_price = df_raw["close"].iloc[-1]
prev_price = df_raw["close"].iloc[-2] if len(df_raw) > 1 else current_price
price_change = (current_price - prev_price) / prev_price * 100

with col_price:
    st.metric(
        "Current Price",
        f"${current_price:,.2f}",
        f"{price_change:+.2f}%",
    )
with col_change:
    st.metric("24h Volume", f"{df_raw['volume'].iloc[-1]:,.0f}")

# Interactive candlestick chart
df_chart = df_indicators.tail(chart_window)

fig = make_subplots(
    rows=4,
    cols=1,
    shared_xaxes=True,
    vertical_spacing=0.03,
    row_heights=[0.5, 0.15, 0.15, 0.2],
    subplot_titles=("Price", "RSI", "MACD", "Volume"),
)

# Candlestick
fig.add_trace(
    go.Candlestick(
        x=df_chart.index,
        open=df_chart["open"],
        high=df_chart["high"],
        low=df_chart["low"],
        close=df_chart["close"],
        name="OHLC",
    ),
    row=1, col=1,
)

# Moving averages
for ma_col, color in [("sma_20", "#2196F3"), ("sma_50", "#FF9800"), ("sma_200", "#9C27B0")]:
    if ma_col in df_chart.columns:
        fig.add_trace(
            go.Scatter(
                x=df_chart.index,
                y=df_chart[ma_col],
                name=ma_col.upper(),
                line=dict(color=color, width=1),
            ),
            row=1, col=1,
        )

# Bollinger Bands
if "bb_upper" in df_chart.columns:
    fig.add_trace(
        go.Scatter(
            x=df_chart.index, y=df_chart["bb_upper"],
            name="BB Upper", line=dict(color="rgba(128,128,128,0.3)", dash="dash"),
            showlegend=False,
        ),
        row=1, col=1,
    )
    fig.add_trace(
        go.Scatter(
            x=df_chart.index, y=df_chart["bb_lower"],
            name="BB Lower", line=dict(color="rgba(128,128,128,0.3)", dash="dash"),
            fill="tonexty", fillcolor="rgba(128,128,128,0.05)",
            showlegend=False,
        ),
        row=1, col=1,
    )

# Support/Resistance levels
sr_levels = find_support_resistance(df_raw)
for lvl in sr_levels.get("resistance_levels", [])[:3]:
    fig.add_hline(
        y=lvl["level"], line_dash="dot", line_color="red",
        annotation_text=f"R: ${lvl['level']:,.0f}",
        row=1, col=1,
    )
for lvl in sr_levels.get("support_levels", [])[:3]:
    fig.add_hline(
        y=lvl["level"], line_dash="dot", line_color="green",
        annotation_text=f"S: ${lvl['level']:,.0f}",
        row=1, col=1,
    )

# Candlestick pattern markers
candle_patterns = detect_all_candlestick_patterns(df_chart)
active_patterns = get_active_patterns(df_chart, lookback=chart_window)
for pattern_info in active_patterns:
    try:
        date = pd.Timestamp(pattern_info["date"])
        if date in df_chart.index:
            marker_y = df_chart.loc[date, "high"] * 1.02 if pattern_info["signal"] == "bearish" else df_chart.loc[date, "low"] * 0.98
            color = "red" if pattern_info["signal"] == "bearish" else "green" if pattern_info["signal"] == "bullish" else "gray"
            fig.add_trace(
                go.Scatter(
                    x=[date], y=[marker_y],
                    mode="markers+text",
                    marker=dict(size=8, color=color, symbol="triangle-up" if pattern_info["signal"] == "bullish" else "triangle-down"),
                    text=[pattern_info["pattern"]],
                    textposition="top center",
                    textfont=dict(size=8),
                    name=pattern_info["pattern"],
                    showlegend=False,
                ),
                row=1, col=1,
            )
    except (KeyError, ValueError):
        pass

# RSI
if "rsi" in df_chart.columns:
    fig.add_trace(
        go.Scatter(x=df_chart.index, y=df_chart["rsi"], name="RSI", line=dict(color="#E91E63")),
        row=2, col=1,
    )
    fig.add_hline(y=70, line_dash="dash", line_color="red", row=2, col=1)
    fig.add_hline(y=30, line_dash="dash", line_color="green", row=2, col=1)

# MACD
if "macd" in df_chart.columns:
    fig.add_trace(
        go.Scatter(x=df_chart.index, y=df_chart["macd"], name="MACD", line=dict(color="#2196F3")),
        row=3, col=1,
    )
    fig.add_trace(
        go.Scatter(x=df_chart.index, y=df_chart["macd_signal"], name="Signal", line=dict(color="#FF9800")),
        row=3, col=1,
    )
    colors = ["green" if v >= 0 else "red" for v in df_chart["macd_histogram"].fillna(0)]
    fig.add_trace(
        go.Bar(x=df_chart.index, y=df_chart["macd_histogram"], name="Histogram", marker_color=colors),
        row=3, col=1,
    )

# Volume
vol_colors = ["green" if df_chart["close"].iloc[i] >= df_chart["open"].iloc[i] else "red" for i in range(len(df_chart))]
fig.add_trace(
    go.Bar(x=df_chart.index, y=df_chart["volume"], name="Volume", marker_color=vol_colors),
    row=4, col=1,
)

fig.update_layout(
    height=900,
    xaxis_rangeslider_visible=False,
    template="plotly_dark",
    showlegend=True,
    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
)
fig.update_yaxes(title_text="Price", row=1, col=1)
fig.update_yaxes(title_text="RSI", row=2, col=1)
fig.update_yaxes(title_text="MACD", row=3, col=1)
fig.update_yaxes(title_text="Volume", row=4, col=1)

st.plotly_chart(fig, use_container_width=True)

# ─── Analysis Panels ──────────────────────────────────────────────────────────

st.divider()

# Candlestick patterns summary
st.subheader("Active Candlestick Patterns")
recent_patterns = get_active_patterns(df_raw, lookback=5)
if recent_patterns:
    cols = st.columns(min(len(recent_patterns), 4))
    for i, p in enumerate(recent_patterns[:4]):
        with cols[i]:
            signal_color = {"bullish": "green", "bearish": "red", "neutral": "gray"}
            st.markdown(
                f"**{p['pattern'].replace('_', ' ').title()}**\n\n"
                f"Date: {p['date']}\n\n"
                f"Signal: :{signal_color.get(p['signal'], 'gray')}[{p['signal'].upper()}]"
            )
else:
    st.info("No significant candlestick patterns detected in the last 5 candles.")

# Support/Resistance
st.subheader("Support & Resistance Levels")
col_support, col_resistance = st.columns(2)

with col_support:
    st.markdown("**Support Levels**")
    for lvl in sr_levels.get("support_levels", []):
        pct_away = (current_price - lvl["level"]) / current_price * 100
        st.markdown(f"${lvl['level']:,.2f} — {lvl['strength']} ({lvl['touches']} touches, {pct_away:.1f}% below)")

with col_resistance:
    st.markdown("**Resistance Levels**")
    for lvl in sr_levels.get("resistance_levels", []):
        pct_away = (lvl["level"] - current_price) / current_price * 100
        st.markdown(f"${lvl['level']:,.2f} — {lvl['strength']} ({lvl['touches']} touches, {pct_away:.1f}% above)")

# Volume Analysis
st.subheader("Volume Analysis")
vol_behavior = get_recent_volume_behavior(df_raw)
vol_cols = st.columns(4)
with vol_cols[0]:
    st.metric("Recent vs Average", vol_behavior["volume_vs_average"])
with vol_cols[1]:
    st.metric("Volume Trend", vol_behavior["volume_trend"].title())
with vol_cols[2]:
    st.metric("Recent Anomalies", vol_behavior["recent_anomalies"])
with vol_cols[3]:
    st.metric("Assessment", vol_behavior["assessment"])

st.divider()

# ─── CNN Pattern Detection ─────────────────────────────────────────────────────

cnn_result = {"detected_pattern": "N/A", "confidence": 0, "direction": "N/A", "historical_win_rate": 0, "top3_predictions": [], "disclaimer": "CNN not run"}

if run_cnn:
    st.subheader("CNN Visual Pattern Detection")

    with st.spinner("Running CNN pattern detection..."):
        try:
            chart_img = generate_chart_image(df_raw)
            detector = PatternDetector()
            if not detector._trained:
                with st.status("Training CNN on synthetic patterns...", expanded=True):
                    st.write("Generating synthetic chart pattern images...")
                    train_metrics = detector.train(epochs=20)
                    st.write(f"Training complete. Best validation accuracy: {train_metrics['best_val_accuracy']:.1%}")
                    if train_metrics.get("overfitting_warning"):
                        st.warning(train_metrics["overfitting_warning"])
                    st.write(f"Note: {train_metrics['note']}")

            cnn_result = detector.predict(chart_img)

            cnn_cols = st.columns(3)
            with cnn_cols[0]:
                st.metric("Detected Pattern", cnn_result["detected_pattern"].replace("_", " ").title())
            with cnn_cols[1]:
                st.metric("Confidence", f"{cnn_result['confidence']:.1%}")
            with cnn_cols[2]:
                st.metric("Historical Win Rate", f"{cnn_result['historical_win_rate']:.0%}")

            st.markdown(f"**Direction**: {cnn_result['direction'].title()}")

            with st.expander("Top 3 CNN Predictions"):
                for pred in cnn_result.get("top3_predictions", []):
                    st.markdown(
                        f"- **{pred['pattern'].replace('_', ' ').title()}**: "
                        f"{pred['confidence']:.1%} confidence, "
                        f"{pred['win_rate']['direction']} ({pred['win_rate']['win_rate']:.0%} win rate)"
                    )

            st.caption(cnn_result.get("disclaimer", ""))
        except Exception as e:
            st.error(f"CNN pattern detection failed: {e}")

st.divider()

# ─── LSTM Prediction ──────────────────────────────────────────────────────────

lstm_predictions = {}

if run_lstm:
    st.subheader("LSTM Direction Prediction")

    with st.spinner("Training LSTM and running walk-forward validation..."):
        try:
            predictor = TimeSeriesPredictor()
            val_metrics = predictor.train_and_validate(df_indicators)
            lstm_predictions = predictor.predict(df_indicators)

            pred_cols = st.columns(len(lstm_predictions))
            for i, (horizon, pred) in enumerate(lstm_predictions.items()):
                with pred_cols[i]:
                    direction = pred.get("direction", "uncertain")
                    confidence = pred.get("confidence", 0.5)
                    color = "green" if direction == "up" else "red" if direction == "down" else "gray"

                    st.markdown(f"### {horizon} Prediction")
                    st.markdown(f"**Direction**: :{color}[{direction.upper()}]")
                    st.metric("Confidence", f"{confidence:.1%}")

                    bt_acc = pred.get("backtest_accuracy")
                    if bt_acc is not None:
                        st.metric("Backtest Accuracy", f"{bt_acc:.1%}")
                        if bt_acc > 0.85:
                            st.warning("High accuracy may indicate overfitting")

            with st.expander("Walk-Forward Validation Details"):
                for horizon, metrics in val_metrics.items():
                    st.markdown(f"**{horizon}**: {metrics}")
        except Exception as e:
            st.error(f"LSTM prediction failed: {e}")

st.divider()

# ─── Backtest ──────────────────────────────────────────────────────────────────

st.subheader("Backtest Results (SMA 20/50 Crossover)")

try:
    bt_results = run_backtest(df_indicators)

    bt_cols = st.columns(5)
    with bt_cols[0]:
        st.metric("Total Return", f"{bt_results['total_return_pct']:.2f}%")
    with bt_cols[1]:
        st.metric("Win Rate", f"{bt_results['win_rate']:.1%}")
    with bt_cols[2]:
        st.metric("Sharpe Ratio", f"{bt_results['sharpe_ratio']:.2f}")
    with bt_cols[3]:
        st.metric("Max Drawdown", f"{bt_results['max_drawdown_pct']:.2f}%")
    with bt_cols[4]:
        st.metric("Total Trades", bt_results["total_trades"])

    # Equity curve
    if bt_results["equity_curve"] and bt_results["equity_dates"]:
        eq_fig = go.Figure()
        eq_fig.add_trace(
            go.Scatter(
                x=bt_results["equity_dates"],
                y=bt_results["equity_curve"],
                mode="lines",
                name="Equity Curve",
                line=dict(color="#2196F3"),
                fill="tozeroy",
                fillcolor="rgba(33, 150, 243, 0.1)",
            )
        )
        eq_fig.update_layout(
            title="Equity Curve",
            template="plotly_dark",
            height=300,
            yaxis_title="Portfolio Value ($)",
        )
        st.plotly_chart(eq_fig, use_container_width=True)
except Exception as e:
    st.error(f"Backtest failed: {e}")

st.divider()

# ─── Claude AI Analysis ───────────────────────────────────────────────────────

if run_llm:
    st.subheader("Claude AI Analysis")
    st.caption("Powered by Claude API via anthropic SDK")

    indicator_snapshot = get_indicator_snapshot(df_indicators)

    with st.spinner("Consulting Claude for signal synthesis..."):
        try:
            analysis = analyze_with_claude(
                ticker=selected_coin,
                current_price=float(current_price),
                candlestick_patterns=recent_patterns,
                sr_levels=sr_levels,
                volume_behavior=vol_behavior,
                cnn_prediction=cnn_result,
                lstm_predictions=lstm_predictions,
                backtest_metrics=bt_results if "bt_results" in dir() else {},
                indicator_snapshot=indicator_snapshot,
            )
            st.markdown(analysis)
        except Exception as e:
            st.error(f"Claude analysis failed: {e}")

# ─── Footer ───────────────────────────────────────────────────────────────────

st.divider()
st.caption(
    "**Disclaimer**: This tool is for educational and research purposes only. "
    "It is NOT financial advice. Cryptocurrency markets are highly volatile. "
    "CNN is trained on synthetic data — real-world accuracy will be lower. "
    "LSTM predictions are based on historical patterns that may not repeat. "
    "Always do your own research before making any investment decisions."
)
