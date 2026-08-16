# ============================================================
#  STATE BUILDER
#  Merges GPU stats + FPS stats + Display info into one
#  clean state dictionary that the agent reads every loop
# ============================================================

import time
import logging
import yaml
from pathlib import Path

from .gpu_poller   import GPUPoller
from .fps_collector import FPSCollector
from .display_info  import DisplayInfo

logger = logging.getLogger(__name__)


class StateBuilder:

    def __init__(self, config_path: str = "config/settings.yaml"):
        """
        Loads settings and initializes all three telemetry collectors.
        """
        self.config = self._load_config(config_path)

        gpu_index        = self.config["gpu"]["index"]
        capframex_path   = self.config["paths"]["capframex_cli"]

        self.gpu_poller   = GPUPoller(gpu_index=gpu_index)
        self.fps_collector = FPSCollector(capframex_path=capframex_path)
        self.display_info  = DisplayInfo()

        self._initialized  = False
        self._last_state   = {}

    def _load_config(self, config_path: str) -> dict:
        """Load settings.yaml"""
        path = Path(config_path)
        if not path.exists():
            raise FileNotFoundError(f"Config not found at: {config_path}")
        with open(path, "r") as f:
            return yaml.safe_load(f)

    def initialize(self):
        """
        Start up all telemetry collectors.
        Call this once before the agent loop begins.
        """
        self.gpu_poller.initialize()
        self._initialized = True
        logger.info("StateBuilder initialized — all telemetry collectors ready.")
        print("[StateBuilder] All telemetry collectors ready.")

    def build(self) -> dict:
        """
        Collect all telemetry RIGHT NOW and return a single state dict.
        The agent calls this every few seconds.
        """
        if not self._initialized:
            raise RuntimeError("StateBuilder not initialized. Call initialize() first.")

        timestamp = time.time()

        # ── Collect from each source ──────────────────────────
        gpu_stats     = self.gpu_poller.poll()
        fps_stats     = self.fps_collector.poll_fps()
        display_stats = self.display_info.get_info()

        # ── Merge into one flat state dict ────────────────────
        state = {
            "timestamp": timestamp,

            # GPU
            "gpu_temp_c":      gpu_stats.get("temp_celsius",  -1),
            "gpu_load_pct":    gpu_stats.get("gpu_load_pct",  -1),
            "gpu_power_w":     gpu_stats.get("power_watts",   -1),
            "gpu_clock_mhz":   gpu_stats.get("clock_mhz",     -1),
            "vram_used_mb":    gpu_stats.get("vram_used_mb",  -1),
            "vram_total_mb":   gpu_stats.get("vram_total_mb", -1),
            "vram_used_pct":   gpu_stats.get("vram_used_pct", -1),
            "fan_speed_pct":   gpu_stats.get("fan_speed_pct", -1),

            # FPS
            "fps_avg":           fps_stats.get("fps_avg",           -1),
            "fps_1pct_low":      fps_stats.get("fps_1pct_low",      -1),
            "fps_min":           fps_stats.get("fps_min",           -1),
            "fps_max":           fps_stats.get("fps_max",           -1),
            "frame_time_ms":     fps_stats.get("frame_time_avg_ms", -1),
            "fps_trend":         self.fps_collector.get_fps_trend(),
            "fps_source":        fps_stats.get("source", "unknown"),

            # Display
            "display_width":    display_stats.get("width",           1920),
            "display_height":   display_stats.get("height",          1080),
            "display_res":      display_stats.get("resolution",      "1920x1080"),
            "refresh_rate_hz":  display_stats.get("refresh_rate_hz", 60),
            "hdr_enabled":      display_stats.get("hdr_enabled",     False),

            # Health flags (agent uses these for safety checks)
            "is_overheating":   gpu_stats.get("temp_celsius", 0) >
                                self.config["gpu"]["max_temp_celsius"],
            "is_over_power":    gpu_stats.get("power_watts", 0) >
                                self.config["gpu"]["max_power_watts"],
            "fps_below_target": fps_stats.get("fps_avg", 999) <
                                self.config["targets"]["min_fps"],
        }

        self._last_state = state
        logger.debug(f"State built at {timestamp}")
        return state

    def get_last_state(self) -> dict:
        """Return the most recently built state without polling again."""
        return self._last_state

    def summarize(self, state: dict) -> str:
        """
        Return a human-readable one-line summary of the current state.
        The agent includes this in its prompt context.
        """
        return (
            f"GPU: {state['gpu_temp_c']}°C | "
            f"Load: {state['gpu_load_pct']}% | "
            f"VRAM: {state['vram_used_pct']}% | "
            f"FPS: {state['fps_avg']} (1%low: {state['fps_1pct_low']}) | "
            f"Trend: {state['fps_trend']} | "
            f"Display: {state['display_res']}@{state['refresh_rate_hz']}Hz"
        )

    def shutdown(self):
        """Clean up all telemetry collectors."""
        self.gpu_poller.shutdown()
        logger.info("StateBuilder shut down.")
        print("[StateBuilder] Shut down complete.")


# ── Quick test ───────────────────────────────────────────────
if __name__ == "__main__":
    import sys
    sys.path.insert(0, ".")   # make sure project root is in path

    builder = StateBuilder(config_path="config/settings.yaml")
    builder.initialize()

    print("\nBuilding state...")
    state = builder.build()

    print("\n--- Full State ---")
    for key, value in state.items():
        print(f"  {key}: {value}")

    print(f"\n--- Summary ---")
    print(f"  {builder.summarize(state)}")

    builder.shutdown()
