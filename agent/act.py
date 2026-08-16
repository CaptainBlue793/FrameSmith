# ============================================================
#  ACT
#  The agent's hands — executes tool calls decided by the
#  LLM reasoning step and records what happened.
#  Called after the agent decides what to do next.
# ============================================================

import time
import logging

logger = logging.getLogger(__name__)


class Actor:

    def __init__(self, injector, benchmark, iq_scorer, gpu_ctrl):
        """
        injector   : SettingsInjector instance
        benchmark  : BenchmarkRunner instance
        iq_scorer  : IQScorer instance
        gpu_ctrl   : GPUControl instance
        """
        self.injector   = injector
        self.benchmark  = benchmark
        self.iq_scorer  = iq_scorer
        self.gpu_ctrl   = gpu_ctrl
        self._action_log = []

    def apply_and_measure(self, setting_name: str, value: str,
                           game_key: str,
                           benchmark_duration: int = 10) -> dict:
        """
        The core action loop:
        1. Apply a setting change
        2. Wait for GPU to settle
        3. Run benchmark
        4. Score image quality
        5. Return combined result

        This is what the agent calls after deciding what to try.
        """
        print(f"\n[Actor] Applying: {setting_name} = {value}")

        # Step 1 — Apply the setting
        success = self.injector.apply_setting(setting_name, value)
        if not success:
            logger.error(f"Failed to apply {setting_name}={value}")
            return self._failed_result(setting_name, value)

        # Step 2 — Run benchmark (warmup is built into benchmark runner)
        label = f"{setting_name}={value}"
        benchmark_result = self.benchmark.run(
            duration_seconds=benchmark_duration,
            label=label
        )

        # Step 3 — Score image quality
        iq_result = self.iq_scorer.score(game_key)

        # Step 4 — Get benchmark performance score
        perf_score = self.benchmark.score(benchmark_result)

        # Step 5 — Compile full result
        result = {
            "setting_name":    setting_name,
            "value":           value,
            "benchmark":       benchmark_result,
            "iq":              iq_result,
            "perf_score":      perf_score,
            "iq_score":        iq_result.get("iq_score", 0.85),
            "success":         True,
            "timestamp":       time.time(),
        }

        self._log_action(result)
        self._print_result(result)
        return result

    def revert_setting(self, setting_name: str, previous_value: str) -> bool:
        """
        Revert a setting to its previous value.
        Called when a change made things worse.
        """
        print(f"[Actor] Reverting: {setting_name} → {previous_value}")
        return self.injector.apply_setting(setting_name, previous_value)

    def apply_full_profile(self, settings: dict, game_key: str,
                            benchmark_duration: int = 10) -> dict:
        """
        Apply a complete settings profile and measure the result.
        Used at the end of optimization to confirm the best profile.
        """
        print(f"[Actor] Applying full profile: {settings}")
        self.injector.apply_profile(settings)

        benchmark_result = self.benchmark.run(
            duration_seconds=benchmark_duration,
            label="full_profile"
        )
        iq_result    = self.iq_scorer.score(game_key)
        perf_score   = self.benchmark.score(benchmark_result)

        return {
            "settings":    settings,
            "benchmark":   benchmark_result,
            "iq":          iq_result,
            "perf_score":  perf_score,
            "iq_score":    iq_result.get("iq_score", 0.85),
            "success":     True,
            "timestamp":   time.time(),
        }

    def set_power_limit(self, watts: int) -> bool:
        """Set GPU power limit — agent calls this to tune efficiency."""
        return self.gpu_ctrl.set_power_limit(watts)

    def reset_power_limit(self) -> bool:
        """Reset GPU power limit to default."""
        return self.gpu_ctrl.reset_power_limit()

    # ── Internal helpers ──────────────────────────────────────

    def _log_action(self, result: dict):
        """Keep an in-memory log of all actions this session."""
        self._action_log.append(result)
        logger.info(
            f"Action: {result['setting_name']}={result['value']} "
            f"→ fps={result['benchmark'].get('fps_avg')} "
            f"iq={result['iq_score']:.3f}"
        )

    def _print_result(self, result: dict):
        """Print a clean summary of the action result."""
        b = result["benchmark"]
        print(f"[Actor] Result:")
        print(f"  FPS avg:    {b.get('fps_avg')}")
        print(f"  FPS 1% low: {b.get('fps_1pct_low')}")
        print(f"  IQ score:   {result['iq_score']:.3f}")
        print(f"  Perf score: {result['perf_score']:.3f}")

    def _failed_result(self, setting_name: str, value: str) -> dict:
        """Return a failed result dict."""
        return {
            "setting_name": setting_name,
            "value":        value,
            "benchmark":    {},
            "iq":           {},
            "perf_score":   0.0,
            "iq_score":     0.0,
            "success":      False,
            "timestamp":    time.time(),
        }

    def get_action_log(self) -> list:
        """Return all actions taken this session."""
        return self._action_log
