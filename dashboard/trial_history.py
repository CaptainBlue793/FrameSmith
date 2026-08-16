# ============================================================
#  TRIAL HISTORY
#  Shows a table of all trials and a Pareto front chart.
# ============================================================

import streamlit as st
import pandas as pd


def render_trial_history(trials: list):
    """
    Render trial history table and Pareto chart.
    trials: list of trial dicts from TrialLog.get_all()
    """
    st.subheader("Trial History")

    if not trials:
        st.info("No trials yet. Start optimization to see results.")
        return

    # ── Summary metrics ───────────────────────────────────────
    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("Total Trials", len(trials))
    with col2:
        best = max(trials, key=lambda t: t.get("pareto_score", 0))
        st.metric("Best Score", f"{best.get('pareto_score', 0):.4f}")
    with col3:
        avg_fps = sum(t.get("fps_avg", 0) for t in trials) / len(trials)
        st.metric("Avg FPS", f"{avg_fps:.1f}")

    st.divider()

    # ── Pareto score chart ────────────────────────────────────
    st.caption("Pareto score per trial")
    scores = [t.get("pareto_score", 0) for t in trials]
    df_scores = pd.DataFrame({
        "Trial":        list(range(1, len(scores) + 1)),
        "Pareto Score": scores
    }).set_index("Trial")
    st.line_chart(df_scores, use_container_width=True, height=200)

    st.divider()

    # ── FPS history chart ─────────────────────────────────────
    st.caption("FPS per trial")
    fps_vals = [t.get("fps_avg", 0) for t in trials]
    df_fps = pd.DataFrame({
        "Trial": list(range(1, len(fps_vals) + 1)),
        "FPS":   fps_vals
    }).set_index("Trial")
    st.line_chart(df_fps, use_container_width=True, height=200)

    st.divider()

    # ── Full trials table ─────────────────────────────────────
    st.caption("All trials")

    rows = []
    for i, t in enumerate(trials, 1):
        settings = t.get("settings", {})
        row = {
            "#":           i,
            "Score":       round(t.get("pareto_score", 0), 4),
            "FPS":         round(t.get("fps_avg", 0), 1),
            "1% Low":      round(t.get("fps_1pct_low", 0), 1),
            "IQ":          round(t.get("iq_score", 0), 3),
            "Temp °C":     t.get("gpu_temp_c", "—"),
        }
        # Add settings columns
        for k, v in settings.items():
            row[k] = v
        rows.append(row)

    df = pd.DataFrame(rows)
    st.dataframe(
        df,
        use_container_width=True,
        hide_index=True,
        height=300
    )
