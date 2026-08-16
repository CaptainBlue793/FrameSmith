# ============================================================
#  BEST PROFILE
#  Shows the current best settings profile and lets
#  the user export it as a JSON file.
# ============================================================

import json
import streamlit as st


def render_best_profile(profile: dict):
    """
    Render the best settings profile panel.
    profile: dict from GameProfiles.get_best()
    """
    st.subheader("Best Settings Profile")

    if not profile:
        st.info("No profile found yet. "
                "Run optimization to find the best settings.")
        return

    # ── Score summary ─────────────────────────────────────────
    col1, col2, col3 = st.columns(3)

    with col1:
        st.metric(
            "Pareto Score",
            f"{profile.get('pareto_score', 0):.4f}"
        )
    with col2:
        st.metric(
            "FPS Average",
            f"{profile.get('fps_avg', 0):.1f}"
        )
    with col3:
        st.metric(
            "Image Quality",
            f"{profile.get('iq_score', 0):.3f}"
        )

    st.divider()

    # ── Settings table ────────────────────────────────────────
    settings = profile.get("settings", {})
    if settings:
        st.caption("Recommended graphics settings")

        for setting, value in settings.items():
            col_a, col_b = st.columns([2, 1])
            with col_a:
                st.markdown(f"**{setting.replace('_', ' ').title()}**")
            with col_b:
                st.markdown(f"`{value}`")

    st.divider()

    # ── Export button ─────────────────────────────────────────
    if settings:
        export_data = {
            "game":          profile.get("game_key", "unknown"),
            "pareto_score":  profile.get("pareto_score", 0),
            "fps_avg":       profile.get("fps_avg", 0),
            "iq_score":      profile.get("iq_score", 0),
            "settings":      settings
        }

        json_str = json.dumps(export_data, indent=2)

        st.download_button(
            label="Export profile as JSON",
            data=json_str,
            file_name=f"{profile.get('game_key', 'game')}_best_profile.json",
            mime="application/json"
        )


def render_current_settings(settings: dict):
    """
    Show what settings are currently applied.
    """
    st.subheader("Current Settings")

    if not settings:
        st.info("No game selected.")
        return

    for setting, value in settings.items():
        col_a, col_b = st.columns([2, 1])
        with col_a:
            st.markdown(f"{setting.replace('_', ' ').title()}")
        with col_b:
            st.markdown(f"`{value}`")
