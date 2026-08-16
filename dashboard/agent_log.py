# ============================================================
#  AGENT LOG
#  Streams the agent's reasoning output to the dashboard.
#  Shows what the AI is thinking in real time.
# ============================================================

import streamlit as st
from datetime import datetime


def render_agent_log(log_entries: list):
    """
    Render the agent reasoning log panel.
    log_entries: list of dicts with keys: time, type, message
    """
    st.subheader("Agent Reasoning Log")

    if not log_entries:
        st.info("Agent not started yet. "
                "Press Start Optimization to begin.")
        return

    # Show latest entries first — reverse order
    log_container = st.container()
    with log_container:
        for entry in reversed(log_entries[-50:]):
            _render_entry(entry)


def _render_entry(entry: dict):
    """Render a single log entry with appropriate styling."""
    msg_type = entry.get("type", "info")
    message  = entry.get("message", "")
    time_str = entry.get("time", "")

    prefix = f"`{time_str}` " if time_str else ""

    if msg_type == "agent":
        st.markdown(f"{prefix}**Agent:** {message}")
    elif msg_type == "tool":
        st.markdown(f"{prefix}:wrench: **Tool:** `{message}`")
    elif msg_type == "result":
        st.markdown(f"{prefix}:bar_chart: **Result:** {message}")
    elif msg_type == "best":
        st.success(f"{prefix}New best! {message}")
    elif msg_type == "warning":
        st.warning(f"{prefix}{message}")
    elif msg_type == "error":
        st.error(f"{prefix}{message}")
    else:
        st.markdown(f"{prefix}{message}")


def make_log_entry(message: str, msg_type: str = "info") -> dict:
    """
    Helper to create a log entry dict.
    Use this in agent_core.py to build log entries.
    """
    return {
        "time":    datetime.now().strftime("%H:%M:%S"),
        "type":    msg_type,
        "message": message
    }


def render_trial_progress(trial_count: int, max_trials: int,
                           best_score: float):
    """Render a progress bar showing optimization progress."""
    st.subheader("Optimization Progress")

    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("Trial", f"{trial_count} / {max_trials}")
    with col2:
        st.metric("Best Score", f"{best_score:.4f}")
    with col3:
        pct = int((trial_count / max_trials) * 100) if max_trials > 0 else 0
        st.metric("Progress", f"{pct}%")

    st.progress(trial_count / max_trials if max_trials > 0 else 0)
