# ============================================================
#  SIDEBAR
#  Streamlit sidebar with user preferences and controls.
#  User sets FPS target, quality minimum, thermal limit etc.
# ============================================================

import sqlite3
import streamlit as st
import yaml
from pathlib import Path


def render_sidebar() -> dict:
    """
    Render the sidebar and return user preferences as a dict.
    Called once at the top of app.py on every rerun.
    """
    st.sidebar.title("GPU Optimizer")
    st.sidebar.caption("RTX 5070 Ti — Agentic AI")
    st.sidebar.divider()

    # ── Game selection ────────────────────────────────────────
    st.sidebar.subheader("Game")
    games = _load_game_list()
    game_key = st.sidebar.selectbox(
        "Select game to optimize",
        options=list(games.keys()),
        format_func=lambda k: games[k]
    )

    st.sidebar.divider()

    # ── FPS targets ───────────────────────────────────────────
    st.sidebar.subheader("FPS Targets")

    min_fps = st.sidebar.slider(
        "Minimum FPS floor",
        min_value=30,
        max_value=120,
        value=60,
        step=5,
        help="Agent will never let FPS drop below this"
    )

    target_fps = st.sidebar.slider(
        "Target FPS",
        min_value=60,
        max_value=240,
        value=144,
        step=10,
        help="Ideal FPS the agent aims for"
    )

    st.sidebar.divider()

    # ── Quality preferences ───────────────────────────────────
    st.sidebar.subheader("Quality")

    min_iq = st.sidebar.slider(
        "Minimum image quality",
        min_value=0.60,
        max_value=1.00,
        value=0.80,
        step=0.05,
        help="SSIM quality score — 1.0 = perfect, 0.8 = good"
    )

    st.sidebar.divider()

    # ── Thermal limits ────────────────────────────────────────
    st.sidebar.subheader("Thermal & Power")

    max_temp = st.sidebar.slider(
        "Max GPU temperature (°C)",
        min_value=60,
        max_value=95,
        value=85,
        step=5,
        help="Agent pauses if GPU exceeds this temperature"
    )

    max_power = st.sidebar.slider(
        "Max power limit (W)",
        min_value=150,
        max_value=285,
        value=285,
        step=10,
        help="RTX 5070 Ti TDP is 285W"
    )

    st.sidebar.divider()

    # ── Agent controls ────────────────────────────────────────
    st.sidebar.subheader("Agent")

    max_trials = st.sidebar.number_input(
        "Max trials per session",
        min_value=5,
        max_value=100,
        value=10,
        step=5
    )

    benchmark_duration = st.sidebar.slider(
        "Benchmark duration (s)",
        min_value=5,
        max_value=30,
        value=10,
        step=5,
        help="How long to measure FPS per trial"
    )

    st.sidebar.divider()

    # ── Data Management ───────────────────────────────────────
    st.sidebar.subheader("Data Management")

    clear_scope = st.sidebar.radio(
        "Clear scope",
        options=["This game only", "All games"],
        index=0,
        horizontal=True
    )

    if st.sidebar.button(
        "Clear Logs",
        type="secondary",
        use_container_width=True
    ):
        _clear_logs(
            game_key=game_key if clear_scope == "This game only" else None # type: ignore
        )
        # Reset session state too
        for key in ["fps_history", "temp_history", "power_history", "log_entries"]:
            if key in st.session_state:
                st.session_state[key] = []
        if "trial_count" in st.session_state:
            st.session_state.trial_count = 0
        if "best_score" in st.session_state:
            st.session_state.best_score = 0.0

    st.sidebar.divider()
    st.sidebar.caption("v1.0 — FrameSmith")

    return {
        "game_key":           game_key,
        "min_fps":            min_fps,
        "target_fps":         target_fps,
        "min_iq":             min_iq,
        "max_temp_c":         max_temp,
        "max_power_w":        max_power,
        "max_trials":         max_trials,
        "benchmark_duration": benchmark_duration,
    }


def _clear_logs(game_key: str = None): # type: ignore
    """
    Clear trial logs, sessions and profiles from the database.
    If game_key is provided, only clears that game's data.
    If game_key is None, clears everything.
    """
    db_path = Path("data/optimizer.db")
    if not db_path.exists():
        st.sidebar.warning("No database found.")
        return

    try:
        conn = sqlite3.connect(str(db_path))

        if game_key:
            conn.execute(
                "DELETE FROM trials WHERE game_key = ?", (game_key,)
            )
            conn.execute(
                "DELETE FROM sessions WHERE game_key = ?", (game_key,)
            )
            conn.execute(
                "DELETE FROM game_profiles WHERE game_key = ?", (game_key,)
            )
            conn.commit()
            conn.close()
            st.sidebar.success(f"Logs cleared for {game_key}!")
        else:
            conn.execute("DELETE FROM trials")
            conn.execute("DELETE FROM sessions")
            conn.execute("DELETE FROM game_profiles")
            conn.commit()
            conn.close()
            st.sidebar.success("All logs cleared!")

    except Exception as e:
        st.sidebar.error(f"Failed to clear logs: {e}")


def _load_game_list() -> dict:
    """Load game display names from registry."""
    path = Path("config/game_registry.yaml")
    if not path.exists():
        return {"cyberpunk2077": "Cyberpunk 2077"}
    with open(path, "r") as f:
        data = yaml.safe_load(f)
    games = data.get("games", {})
    return {k: v["display_name"] for k, v in games.items()}