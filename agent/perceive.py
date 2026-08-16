# ============================================================
#  PERCEIVE
#  The agent's eyes — reads the current state vector and
#  converts it into a rich context string for the LLM.
#  Called at the start of every agent loop iteration.
# ============================================================

import logging
from telemetry.state_builder import StateBuilder

logger = logging.getLogger(__name__)


class Perceiver:

    def __init__(self, state_builder: StateBuilder):
        self.state_builder = state_builder
        self._last_state   = {}

    def perceive(self) -> dict:
        """
        Poll all telemetry right now and return the full state dict.
        This is the first step of every agent loop iteration.
        """
        state = self.state_builder.build()
        self._last_state = state

        logger.debug(f"Perceived state: {self.state_builder.summarize(state)}")
        return state

    def get_last(self) -> dict:
        """Return the most recently perceived state."""
        return self._last_state

    def summarize(self, state: dict = None) -> str: # type: ignore
        """
        One-line summary of the state.
        Used in logging and dashboard display.
        """
        s = state or self._last_state
        return self.state_builder.summarize(s)

    def is_safe(self, state: dict = None) -> bool: # type: ignore
        """
        Check if GPU is in a safe operating state.
        Returns False if overheating or over power limit.
        Agent will pause optimization if this returns False.
        """
        s = state or self._last_state
        if s.get("is_overheating", False):
            logger.warning("GPU is overheating! Pausing optimization.")
            print("[Perceiver] WARNING — GPU overheating! Pausing.")
            return False
        if s.get("is_over_power", False):
            logger.warning("GPU over power limit! Pausing optimization.")
            print("[Perceiver] WARNING — GPU over power limit! Pausing.")
            return False
        return True

    def extract_context(self, state: dict) -> dict:
        """
        Extract the most decision-relevant fields from the state.
        This trimmed context goes into the agent prompt to save tokens.
        """
        return {
            "gpu_temp_c":      state.get("gpu_temp_c"),
            "gpu_load_pct":    state.get("gpu_load_pct"),
            "gpu_power_w":     state.get("gpu_power_w"),
            "gpu_clock_mhz":   state.get("gpu_clock_mhz"),
            "vram_used_pct":   state.get("vram_used_pct"),
            "fps_avg":         state.get("fps_avg"),
            "fps_1pct_low":    state.get("fps_1pct_low"),
            "frame_time_ms":   state.get("frame_time_ms"),
            "fps_trend":       state.get("fps_trend"),
            "display_res":     state.get("display_res"),
            "refresh_rate_hz": state.get("refresh_rate_hz"),
            "is_overheating":  state.get("is_overheating"),
            "is_over_power":   state.get("is_over_power"),
            "fps_below_target": state.get("fps_below_target"),
        }
