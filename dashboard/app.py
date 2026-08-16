# ============================================================
#  STREAMLIT DASHBOARD — MAIN APP
#  Run with: streamlit run dashboard/app.py
#
#  This is the live dashboard for the GPU Optimizer.
#  It shows real-time GPU stats, agent reasoning,
#  trial history, and the best settings profile.
# ============================================================

import sys
import time
import threading
import streamlit as st

sys.path.insert(0, ".")

from dashboard.sidebar       import render_sidebar
from dashboard.live_metrics  import render_live_metrics, render_fps_chart, render_gpu_chart
from dashboard.agent_log     import render_agent_log, render_trial_progress, make_log_entry
from dashboard.trial_history import render_trial_history
from dashboard.best_profile  import render_best_profile, render_current_settings

from telemetry.state_builder import StateBuilder
from memory.db               import Database
from memory.trial_log        import TrialLog
from memory.game_profiles    import GameProfiles

# ── Page config ───────────────────────────────────────────────
st.set_page_config(
    page_title="FrameSmith",
    page_icon="GPU",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ── Session state init ────────────────────────────────────────
if "initialized" not in st.session_state:
    st.session_state.initialized    = False
    st.session_state.running        = False
    st.session_state.fps_history    = []
    st.session_state.temp_history   = []
    st.session_state.power_history  = []
    st.session_state.log_entries    = []
    st.session_state.trial_count    = 0
    st.session_state.best_score     = 0.0
    st.session_state.current_state  = {}
    st.session_state.prefs          = {}

# ── Initialize telemetry ──────────────────────────────────────
@st.cache_resource
def get_state_builder():
    builder = StateBuilder("config/settings.yaml")
    builder.initialize()
    return builder

@st.cache_resource
def get_database():
    return Database("data/optimizer.db")

# ── Main layout ───────────────────────────────────────────────
def main():
    # Sidebar
    prefs = render_sidebar()
    st.session_state.prefs = prefs

    # Header
    st.title("GPU Optimizer Dashboard")
    st.caption(f"RTX 5070 Ti — Game: {prefs['game_key']} — "
               f"Target: {prefs['target_fps']} FPS")

    # Start / Stop buttons
    col_btn1, col_btn2, col_btn3 = st.columns([1, 1, 4])
    with col_btn1:
        if st.button("Start Optimization", type="primary",
                     disabled=st.session_state.running):
            st.session_state.running = True
            st.session_state.log_entries.append(
                make_log_entry(
                    f"Optimization started for {prefs['game_key']}",
                    "info"
                )
            )

    with col_btn2:
        if st.button("Stop", disabled=not st.session_state.running):
            st.session_state.running = False
            st.session_state.log_entries.append(
                make_log_entry("Optimization stopped by user.", "warning")
            )

    st.divider()

    # ── Tabs ──────────────────────────────────────────────────
    tab1, tab2, tab3, tab4 = st.tabs([
        "Live Metrics",
        "Agent Log",
        "Trial History",
        "Best Profile"
    ])

    # ── Tab 1: Live Metrics ───────────────────────────────────
    with tab1:
        try:
            builder = get_state_builder()
            state   = builder.build()
            st.session_state.current_state = state

            # Update histories
            if state.get("fps_avg", -1) > 0:
                st.session_state.fps_history.append(state["fps_avg"])
            if state.get("gpu_temp_c", -1) > 0:
                st.session_state.temp_history.append(state["gpu_temp_c"])
            st.session_state.power_history.append(
                state.get("gpu_power_w", -1)
            )

            # Keep last 100 points
            for key in ["fps_history", "temp_history", "power_history"]:
                if len(st.session_state[key]) > 100:
                    st.session_state[key] = st.session_state[key][-100:]

            render_live_metrics(state)

            st.caption("FPS History")
            render_fps_chart(st.session_state.fps_history)
            render_gpu_chart(
                st.session_state.temp_history,
                st.session_state.power_history
            )

        except Exception as e:
            st.error(f"Telemetry error: {e}")

    # ── Tab 2: Agent Log ──────────────────────────────────────
    with tab2:
        render_trial_progress(
            trial_count=st.session_state.trial_count,
            max_trials=prefs["max_trials"],
            best_score=st.session_state.best_score
        )
        st.divider()
        render_agent_log(st.session_state.log_entries)

    # ── Tab 3: Trial History ──────────────────────────────────
    with tab3:
        try:
            db        = get_database()
            trial_log = TrialLog(db)
            trials    = trial_log.get_all(prefs["game_key"])
            render_trial_history(trials)
        except Exception as e:
            st.error(f"Could not load trial history: {e}")

    # ── Tab 4: Best Profile ───────────────────────────────────
    with tab4:
        col_left, col_right = st.columns(2)

        with col_left:
            try:
                db       = get_database()
                profiles = GameProfiles(db)
                profile  = profiles.get_best(prefs["game_key"])
                render_best_profile(profile)
            except Exception as e:
                st.error(f"Could not load profile: {e}")

        with col_right:
            render_current_settings(
                st.session_state.current_state.get("settings", {})
            )

    # ── Auto refresh ──────────────────────────────────────────
    refresh = 2   # seconds
    time.sleep(refresh)
    st.rerun()


if __name__ == "__main__":
    main()
