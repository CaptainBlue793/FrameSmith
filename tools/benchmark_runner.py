# ============================================================
#  BENCHMARK RUNNER
#  Uses PresentMon CLI directly for FPS capture.
#  PresentMon is the engine behind CapFrameX — free & CLI-friendly.
#  Falls back to GPU utilization estimate if not available.
# ============================================================

import os
import time
import csv
import logging
import subprocess
import threading
from pathlib import Path

logger = logging.getLogger(__name__)


class BenchmarkRunner:

    def __init__(self, capframex_path: str = None, warmup_seconds: int = 5): # type: ignore
        """
        capframex_path  : ignored — we now use PresentMon directly
        warmup_seconds  : wait time after setting change before measuring
        """
        self.warmup_seconds = warmup_seconds
        self.presentmon_path = self._find_presentmon()
        self._last_result = {}

    def _find_presentmon(self) -> str:
        """
        Find PresentMon executable.
        Checks common locations automatically.
        """
        candidates = [
            r"C:\Program Files (x86)\CapFrameX\PresentMon\PresentMon-2.4.1-x64.exe",
            r"C:\Program Files\PresentMon\PresentMon.exe",
            r"C:\Program Files (x86)\PresentMon\PresentMon.exe",
            r"C:\tools\PresentMon.exe",
            r"C:\tools\presentmon\PresentMon.exe",
            # PresentMon bundled with CapFrameX
            r"C:\Program Files (x86)\CapFrameX\PresentMon.exe",
            r"C:\Program Files (x86)\CapFrameX\PresentMonCLI.exe",
        ]

        for path in candidates:
            if Path(path).exists():
                logger.info(f"PresentMon found at: {path}")
                print(f"[BenchmarkRunner] PresentMon found: {path}")
                return path

        logger.warning("PresentMon not found. Using GPU utilization fallback.")
        print("[BenchmarkRunner] PresentMon not found — using fallback FPS method.")
        return None # type: ignore

    # ── Main entry point ──────────────────────────────────────

    def run(self, duration_seconds: int = 10, label: str = "",
            process_name: str = "Cyberpunk2077.exe") -> dict:
        """
        Run a benchmark capture for N seconds.
        Call this AFTER applying a setting change.
        """
        print(f"[BenchmarkRunner] Warming up for {self.warmup_seconds}s...")
        time.sleep(self.warmup_seconds)

        print(f"[BenchmarkRunner] Capturing FPS for {duration_seconds}s... ({label})")

        if self.presentmon_path:
            result = self._run_presentmon(duration_seconds, process_name)
        else:
            result = self._run_fallback(duration_seconds)

        result["label"]     = label
        result["timestamp"] = time.time()
        self._last_result   = result

        self._print_result(result)
        return result

    # ── PresentMon capture ────────────────────────────────────

    def _run_presentmon(self, duration_seconds: int,
                        process_name: str = "Cyberpunk2077.exe") -> dict:
        """
        Capture FPS using PresentMon CLI.
        PresentMon is free, CLI-native, and installed alongside CapFrameX.
        """
        try:
            output_dir = Path("data/presentmon_captures")
            output_dir.mkdir(parents=True, exist_ok=True)
            output_file = output_dir / f"capture_{int(time.time())}.csv"

            cmd = [
                self.presentmon_path,
                "--process_name",         process_name,
                "--output_file",          str(output_file),
                "--timed",                str(duration_seconds),
                "--terminate_after_timed",
                "--stop_existing_session",
                "--no_console_stats",
                "--v1_metrics",
            ]

            logger.info(f"Running PresentMon: {' '.join(cmd)}")

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=duration_seconds + 30
            )

            if output_file.exists():
                return self._parse_presentmon_csv(output_file)
            else:
                logger.warning("PresentMon produced no output file.")
                return self._run_fallback(duration_seconds)

        except subprocess.TimeoutExpired:
            logger.error("PresentMon timed out.")
            return self._run_fallback(duration_seconds)
        except Exception as e:
            logger.error(f"PresentMon error: {e}")
            return self._run_fallback(duration_seconds)

    def _parse_presentmon_csv(self, csv_file: Path) -> dict:
        """Parse PresentMon CSV output into FPS stats."""
        try:
            frame_times = []

            with open(csv_file, "r") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    try:
                        t = float(row.get("TimeInSeconds", 0))
                        if t < 1.0:  # skip first second warmup frames
                            continue
                        ms = float(row.get("msBetweenPresents",
                                row.get("MsBetweenPresents", 0)))
                        if 1.0 < ms < 500.0:  # valid frame time range only
                            frame_times.append(ms)
                    except (ValueError, KeyError):
                        continue
                    
            if not frame_times:
                logger.warning("No frame times in PresentMon output.")
                return self._run_fallback(10)

            fps_values = [1000 / ft for ft in frame_times]
            sorted_fps = sorted(fps_values)
            n          = len(sorted_fps)
            pct_1      = max(1, int(n * 0.01))

            return {
                "fps_avg":           round(sum(fps_values) / n, 1),
                "fps_1pct_low":      round(sum(sorted_fps[:pct_1]) / pct_1, 1),
                "fps_min":           round(sorted_fps[0], 1),
                "fps_max":           round(sorted_fps[-1], 1),
                "frame_time_avg_ms": round(sum(frame_times) / len(frame_times), 2),
                "frame_count":       n,
                "source":            "presentmon"
            }

        except Exception as e:
            logger.error(f"Failed to parse PresentMon CSV: {e}")
            return self._run_fallback(10)

    # ── Fallback (GPU utilization) ────────────────────────────

    def _run_fallback(self, duration_seconds: int) -> dict:
        """
        Estimate FPS from GPU utilization.
        Used when PresentMon is not available.
        """
        try:
            import pynvml
            pynvml.nvmlInit()
            handle = pynvml.nvmlDeviceGetHandleByIndex(0)

            samples  = []
            interval = 0.2
            end_time = time.time() + duration_seconds

            while time.time() < end_time:
                try:
                    util = pynvml.nvmlDeviceGetUtilizationRates(handle)
                    samples.append(util.gpu)
                except pynvml.NVMLError:
                    pass
                time.sleep(interval)

            if not samples:
                return self._empty_result()

            avg_util      = sum(samples) / len(samples)
            estimated_fps = (avg_util / 100) * 144

            sorted_s = sorted(samples)
            n        = len(sorted_s)
            pct_1    = max(1, int(n * 0.01))
            fps_1pct = (sum(sorted_s[:pct_1]) / pct_1 / 100) * 144

            return {
                "fps_avg":           round(estimated_fps, 1),
                "fps_1pct_low":      round(fps_1pct, 1),
                "fps_min":           round((min(samples) / 100) * 144, 1),
                "fps_max":           round((max(samples) / 100) * 144, 1),
                "frame_time_avg_ms": round(1000 / max(estimated_fps, 1), 2),
                "frame_count":       len(samples),
                "source":            "gpu_util_estimate"
            }

        except Exception as e:
            logger.error(f"Fallback failed: {e}")
            return self._empty_result()

    # ── Scoring ───────────────────────────────────────────────

    def score(self, result: dict, min_fps: int = 60,
              target_fps: int = 144) -> float:
        """Score a benchmark result 0.0 to 1.0."""
        fps_avg = result.get("fps_avg", 0)
        fps_low = result.get("fps_1pct_low", 0)

        if fps_avg <= 0:
            return 0.0
        if fps_avg < min_fps:
            return max(0.0, fps_avg / min_fps * 0.3)

        fps_score  = min(fps_avg / target_fps, 1.0)
        stability  = fps_low / max(fps_avg, 1)
        return round((fps_score * 0.7) + (stability * 0.3), 3)

    def get_last_result(self) -> dict:
        return self._last_result

    def _empty_result(self) -> dict:
        return {
            "fps_avg":           -1,
            "fps_1pct_low":      -1,
            "fps_min":           -1,
            "fps_max":           -1,
            "frame_time_avg_ms": -1,
            "frame_count":       0,
            "source":            "failed"
        }

    def _print_result(self, result: dict):
        print(f"[BenchmarkRunner] Results:")
        print(f"  FPS avg:    {result['fps_avg']}")
        print(f"  FPS 1% low: {result['fps_1pct_low']}")
        print(f"  Frame time: {result['frame_time_avg_ms']}ms")
        print(f"  Source:     {result['source']}")


# ── Quick test ───────────────────────────────────────────────
if __name__ == "__main__":
    runner = BenchmarkRunner(warmup_seconds=2)
    print(f"PresentMon path: {runner.presentmon_path}")
    print("\nRunning 5s test benchmark...")
    result = runner.run(duration_seconds=5, label="test")
    print(f"\nScore: {runner.score(result)}")