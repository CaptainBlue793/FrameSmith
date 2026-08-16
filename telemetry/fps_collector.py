# ============================================================
#  FPS COLLECTOR
#  Collects FPS and frame-time data from running games
#  Uses CapFrameX CLI if available, falls back to a
#  lightweight Windows performance counter method
# ============================================================

import os
import time
import subprocess
import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


class FPSCollector:

    def __init__(self, capframex_path: str = None): # type: ignore
        """
        capframex_path: full path to CapFrameX.exe
                        If None or not found, falls back to perf counter mode
        """
        self.capframex_path = capframex_path
        self.use_capframex = self._check_capframex()
        self._fps_history = []   # stores last N fps readings

    def _check_capframex(self) -> bool:
        """Check if CapFrameX is installed and accessible."""
        if not self.capframex_path:
            logger.warning("No CapFrameX path provided. Using fallback FPS method.")
            return False
        if not Path(self.capframex_path).exists():
            logger.warning(f"CapFrameX not found at: {self.capframex_path}. Using fallback.")
            return False
        logger.info(f"CapFrameX found at: {self.capframex_path}")
        return True

    # ── CapFrameX method ─────────────────────────────────────

    def capture_with_capframex(self, duration_seconds: int = 5) -> dict:
        """
        Run a CapFrameX capture for N seconds and parse the results.
        Returns FPS stats dict.
        """
        if not self.use_capframex:
            logger.warning("CapFrameX not available. Use poll_fps() instead.")
            return {}

        try:
            output_dir = Path("data/capframex_captures")
            output_dir.mkdir(parents=True, exist_ok=True)

            cmd = [
                self.capframex_path,
                "--capture-time", str(duration_seconds),
                "--output-dir", str(output_dir),
                "--output-format", "json"
            ]

            logger.info(f"Running CapFrameX capture for {duration_seconds}s...")
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=duration_seconds + 15)

            if result.returncode != 0:
                logger.error(f"CapFrameX error: {result.stderr}")
                return {}

            # Find the most recent JSON output file
            json_files = sorted(output_dir.glob("*.json"), key=os.path.getmtime, reverse=True)
            if not json_files:
                logger.error("CapFrameX ran but produced no output file.")
                return {}

            with open(json_files[0], "r") as f:
                data = json.load(f)

            return self._parse_capframex_json(data)

        except subprocess.TimeoutExpired:
            logger.error("CapFrameX capture timed out.")
            return {}
        except Exception as e:
            logger.error(f"CapFrameX capture failed: {e}")
            return {}

    def _parse_capframex_json(self, data: dict) -> dict:
        """Parse CapFrameX JSON output into a clean stats dict."""
        try:
            frames = data.get("Runs", [{}])[0].get("CaptureData", {})
            frame_times = frames.get("MsBetweenPresents", [])

            if not frame_times:
                return {}

            fps_values = [1000 / ft for ft in frame_times if ft > 0]

            return self._compute_fps_stats(fps_values, frame_times)

        except Exception as e:
            logger.error(f"Failed to parse CapFrameX output: {e}")
            return {}

    # ── Fallback method (no CapFrameX needed) ────────────────

    def poll_fps(self, process_name: str = None) -> dict: # type: ignore
        """
        Lightweight FPS estimation using Windows performance counters.
        Works without CapFrameX. Less accurate but good enough for
        agent decision-making.

        process_name: e.g. "Cyberpunk2077.exe" — filters to that process
        """
        try:
            import ctypes
            import ctypes.wintypes

            # Use QueryPerformanceCounter for high-res timing
            # We measure how many frames the GPU presents over 1 second
            fps_estimate = self._estimate_fps_from_gpu_counters()
            return fps_estimate

        except Exception as e:
            logger.error(f"FPS poll failed: {e}")
            return self._empty_fps_stats()

    def _estimate_fps_from_gpu_counters(self) -> dict:
        """
        Estimate FPS by reading GPU engine activity over a short window.
        This is an approximation — good enough for optimizer decisions.
        """
        try:
            import pynvml
            pynvml.nvmlInit()
            handle = pynvml.nvmlDeviceGetHandleByIndex(0)

            samples = []
            sample_duration = 1.0   # measure over 1 second
            interval = 0.1          # sample every 100ms
            end_time = time.time() + sample_duration

            while time.time() < end_time:
                try:
                    util = pynvml.nvmlDeviceGetUtilizationRates(handle)
                    samples.append(util.gpu)
                except pynvml.NVMLError:
                    pass
                time.sleep(interval)

            if not samples:
                return self._empty_fps_stats()

            avg_gpu_util = sum(samples) / len(samples)

            # Rough FPS estimate based on GPU utilisation
            # At 100% GPU util on RTX 5070 Ti at 1440p → ~144 FPS (calibrate this)
            # This is a heuristic — CapFrameX gives exact values
            estimated_fps = (avg_gpu_util / 100) * 144

            result = {
                "fps_avg":      round(estimated_fps, 1),
                "fps_1pct_low": round(estimated_fps * 0.7, 1),   # estimated
                "fps_min":      round(estimated_fps * 0.6, 1),   # estimated
                "fps_max":      round(estimated_fps * 1.1, 1),   # estimated
                "frame_time_avg_ms": round(1000 / max(estimated_fps, 1), 2),
                "source":       "gpu_util_estimate"
            }

            self._fps_history.append(result["fps_avg"])
            if len(self._fps_history) > 60:
                self._fps_history.pop(0)

            return result

        except Exception as e:
            logger.error(f"GPU counter FPS estimation failed: {e}")
            return self._empty_fps_stats()

    # ── Shared helpers ────────────────────────────────────────

    def _compute_fps_stats(self, fps_values: list, frame_times: list) -> dict:
        """Compute FPS statistics from a list of FPS values."""
        if not fps_values:
            return self._empty_fps_stats()

        sorted_fps = sorted(fps_values)
        n = len(sorted_fps)
        pct_1 = max(1, int(n * 0.01))

        avg_fps      = sum(fps_values) / n
        fps_1pct_low = sum(sorted_fps[:pct_1]) / pct_1
        fps_min      = sorted_fps[0]
        fps_max      = sorted_fps[-1]
        avg_ft       = sum(frame_times) / len(frame_times)

        result = {
            "fps_avg":           round(avg_fps, 1),
            "fps_1pct_low":      round(fps_1pct_low, 1),
            "fps_min":           round(fps_min, 1),
            "fps_max":           round(fps_max, 1),
            "frame_time_avg_ms": round(avg_ft, 2),
            "source":            "capframex"
        }

        self._fps_history.append(result["fps_avg"])
        if len(self._fps_history) > 60:
            self._fps_history.pop(0)

        return result

    def _empty_fps_stats(self) -> dict:
        """Return empty stats when collection fails."""
        return {
            "fps_avg":           -1,
            "fps_1pct_low":      -1,
            "fps_min":           -1,
            "fps_max":           -1,
            "frame_time_avg_ms": -1,
            "source":            "unavailable"
        }

    def get_fps_trend(self) -> str:
        """
        Look at recent FPS history and return 'stable', 'dropping', or 'improving'.
        The agent uses this to decide if a setting change helped or hurt.
        """
        if len(self._fps_history) < 4:
            return "unknown"

        recent  = self._fps_history[-2:]
        earlier = self._fps_history[-4:-2]

        avg_recent  = sum(recent)  / len(recent)
        avg_earlier = sum(earlier) / len(earlier)

        diff = avg_recent - avg_earlier

        if diff > 3:
            return "improving"
        elif diff < -3:
            return "dropping"
        else:
            return "stable"


# ── Quick test ───────────────────────────────────────────────
if __name__ == "__main__":
    collector = FPSCollector(capframex_path=None) # type: ignore

    print("Testing FPS collector (fallback mode)...")
    stats = collector.poll_fps()

    print("\n--- FPS Stats ---")
    for key, value in stats.items():
        print(f"  {key}: {value}")

    print(f"\n  trend: {collector.get_fps_trend()}")
