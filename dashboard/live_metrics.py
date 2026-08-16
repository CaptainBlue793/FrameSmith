# ============================================================
#  LIVE METRICS
#  Renders the real-time GPU and FPS metrics section
#  of the Streamlit dashboard.
# ============================================================

import streamlit as st
import pandas as pd


def render_live_metrics(state: dict):
    """
    Render live GPU + FPS metric cards and charts.
    Called on every dashboard refresh with latest state.
    """
    st.subheader("Live Metrics")

    # ── Top metric cards ──────────────────────────────────────
    col1, col2, col3, col4 = st.columns(4)

    with col1:
        fps = state.get("fps_avg", -1)
        st.metric(
            label="FPS (avg)",
            value=f"{fps:.1f}" if fps > 0 else "—",
            delta=_fps_delta(state),
            delta_color="normal"
        )

    with col2:
        temp = state.get("gpu_temp_c", -1)
        st.metric(
            label="GPU Temp",
            value=f"{temp}°C" if temp > 0 else "—",
            delta_color="inverse"
        )

    with col3:
        vram = state.get("vram_used_pct", -1)
        st.metric(
            label="VRAM Used",
            value=f"{vram:.1f}%" if vram > 0 else "—"
        )

    with col4:
        power = state.get("gpu_power_w", -1)
        st.metric(
            label="GPU Power",
            value=f"{power}W" if power > 0 else "—"
        )

    st.divider()

    # ── Second row ────────────────────────────────────────────
    col5, col6, col7, col8 = st.columns(4)

    with col5:
        fps_low = state.get("fps_1pct_low", -1)
        st.metric(
            label="1% Low FPS",
            value=f"{fps_low:.1f}" if fps_low > 0 else "—"
        )

    with col6:
        load = state.get("gpu_load_pct", -1)
        st.metric(
            label="GPU Load",
            value=f"{load}%" if load >= 0 else "—"
        )

    with col7:
        clock = state.get("gpu_clock_mhz", -1)
        st.metric(
            label="GPU Clock",
            value=f"{clock} MHz" if clock > 0 else "—"
        )

    with col8:
        ft = state.get("frame_time_ms", -1)
        st.metric(
            label="Frame Time",
            value=f"{ft:.1f}ms" if ft > 0 else "—"
        )

    st.divider()

    # ── Health status ─────────────────────────────────────────
    col_a, col_b, col_c = st.columns(3)

    with col_a:
        if state.get("is_overheating", False):
            st.error("GPU Overheating!")
        else:
            st.success("Temperature OK")

    with col_b:
        if state.get("fps_below_target", False):
            st.warning("FPS Below Target")
        else:
            st.success("FPS On Target")

    with col_c:
        trend = state.get("fps_trend", "unknown")
        if trend == "improving":
            st.success(f"FPS Trend: Improving")
        elif trend == "dropping":
            st.warning(f"FPS Trend: Dropping")
        else:
            st.info(f"FPS Trend: {trend.capitalize()}")


def render_fps_chart(fps_history: list):
    """
    Render a live FPS line chart from history.
    fps_history: list of fps_avg values over time.
    """
    if len(fps_history) < 2:
        st.info("Collecting FPS data...")
        return

    df = pd.DataFrame({
        "FPS": fps_history
    })

    st.line_chart(df, use_container_width=True, height=200)


def render_gpu_chart(temp_history: list, power_history: list):
    """
    Render GPU temperature and power history charts.
    """
    if len(temp_history) < 2:
        return

    col1, col2 = st.columns(2)

    with col1:
        st.caption("GPU Temperature (°C)")
        df_temp = pd.DataFrame({"Temp °C": temp_history})
        st.line_chart(df_temp, use_container_width=True, height=150)

    with col2:
        st.caption("GPU Power (W)")
        valid_power = [p for p in power_history if p > 0]
        if valid_power:
            df_power = pd.DataFrame({"Power W": valid_power})
            st.line_chart(df_power, use_container_width=True, height=150)
        else:
            st.info("Power data unavailable")


def _fps_delta(state: dict):
    """Compute FPS delta string for metric card."""
    fps    = state.get("fps_avg", 0)
    target = 144
    if fps <= 0:
        return None
    diff = fps - target
    return f"{diff:+.1f} vs target"
