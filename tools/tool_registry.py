# ============================================================
#  TOOL REGISTRY
#  Registers all agent-callable tools with LangChain.
#  This is the bridge between the AI agent and the actual
#  tool classes (GPUControl, SettingsInjector, etc.)
#  The agent calls these by name during its reasoning loop.
# ============================================================

import logging
import yaml
from pathlib import Path
from langchain.tools import tool

from .gpu_control       import GPUControl
from .settings_injector import SettingsInjector
from .benchmark_runner  import BenchmarkRunner
from .iq_scorer         import IQScorer

logger = logging.getLogger(__name__)


def get_tools(config_path: str = "config/settings.yaml"):
    """
    Initialize all tool instances and return a list of
    LangChain-compatible tools for the agent executor.
    """
    # ── Load config ───────────────────────────────────────────
    with open(config_path, "r") as f:
        config = yaml.safe_load(f)

    paths   = config["paths"]
    targets = config["targets"]
    agent   = config["agent"]

    # ── Initialize tool instances ─────────────────────────────
    gpu_ctrl  = GPUControl(gpu_index=config["gpu"]["index"])
    gpu_ctrl.initialize()

    injector  = SettingsInjector(
        inspector_path=paths.get("nv_inspector"),
        game_registry_path="config/game_registry.yaml"
    )

    benchmark = BenchmarkRunner(
        capframex_path=paths.get("capframex_cli"),
        warmup_seconds=agent.get("warmup_seconds", 5)
    )

    iq_scorer = IQScorer(
        baselines_dir=paths.get("baselines_dir", "data/baselines"),
        min_iq_score=targets.get("min_iq_score", 0.80)
    )

    # ── Define LangChain tools ────────────────────────────────

    @tool
    def set_game(game_key: str) -> str:
        """
        Set the active game to optimize.
        Input: game key from registry e.g. 'cyberpunk2077', 'eldenring', 'witcher3'
        """
        success = injector.set_active_game(game_key)
        if success:
            return f"Active game set to: {game_key}"
        return f"Failed to set game: {game_key}. Check game_registry.yaml."

    @tool
    def get_current_settings(placeholder: str = "") -> str:
        """
        Get the current graphics settings for the active game.
        Returns a summary of all current setting values.
        """
        settings = injector.get_current_settings()
        if not settings:
            return "No active game set. Call set_game first."
        lines = [f"{k}: {v}" for k, v in settings.items()]
        return "Current settings:\n" + "\n".join(lines)

    @tool
    def apply_setting(setting_and_value: str) -> str:
        """
        Apply a single graphics setting change.
        Input format: 'setting_name=value'
        Example: 'shadow_quality=Medium' or 'dlss_mode=Performance'
        """
        try:
            if "=" not in setting_and_value:
                return "Invalid format. Use: setting_name=value"
            name, value = setting_and_value.split("=", 1)
            name  = name.strip()
            value = value.strip()
            success = injector.apply_setting(name, value)
            if success:
                return f"Applied: {name} = {value}"
            return f"Failed to apply: {name} = {value}"
        except Exception as e:
            return f"Error applying setting: {e}"

    @tool
    def run_benchmark(duration: str = "10") -> str:
        """
        Run a benchmark to measure FPS after a setting change.
        Input: duration in seconds as a string e.g. '10'
        Returns FPS statistics and a performance score.
        """
        try:
            secs   = int(duration)
            result = benchmark.run(duration_seconds=secs, label="agent_benchmark")
            score  = benchmark.score(
                result,
                min_fps=targets["min_fps"],
                target_fps=targets["target_fps"]
            )
            return (
                f"Benchmark results:\n"
                f"  FPS avg: {result['fps_avg']}\n"
                f"  FPS 1% low: {result['fps_1pct_low']}\n"
                f"  Frame time: {result['frame_time_avg_ms']}ms\n"
                f"  Performance score: {score}\n"
                f"  Source: {result['source']}"
            )
        except Exception as e:
            return f"Benchmark failed: {e}"

    @tool
    def score_image_quality(game_key: str) -> str:
        """
        Score the current image quality against the baseline.
        Input: game key e.g. 'cyberpunk2077'
        Returns SSIM-based image quality score and verdict.
        """
        result = iq_scorer.score(game_key)
        return (
            f"Image quality results:\n"
            f"  IQ score: {result['iq_score']}\n"
            f"  Verdict: {result['verdict']}\n"
            f"  Meets minimum ({result['min_required']}): {result['meets_minimum']}"
        )

    @tool
    def capture_baseline(game_key: str) -> str:
        """
        Capture a baseline frame at current (max) quality settings.
        Call this ONCE before starting optimization for a game.
        Input: game key e.g. 'cyberpunk2077'
        """
        success = iq_scorer.capture_baseline(game_key)
        if success:
            return f"Baseline captured for {game_key}"
        return f"Failed to capture baseline for {game_key}"

    @tool
    def get_available_settings(game_key: str) -> str:
        """
        Get all tunable settings and their options for a game.
        Input: game key e.g. 'cyberpunk2077'
        Returns all settings with valid options the agent can choose from.
        """
        settings = injector.get_available_settings(game_key)
        if not settings:
            return f"No settings found for {game_key}"
        lines = []
        for name, info in settings.items():
            options = ", ".join(info["options"])
            default = info["default"]
            lines.append(f"  {name}: [{options}] (default: {default})")
        return f"Available settings for {game_key}:\n" + "\n".join(lines)

    @tool
    def set_gpu_power_limit(watts: str) -> str:
        """
        Set the GPU power limit in Watts.
        Input: power limit as string e.g. '200' for 200W
        RTX 5070 Ti range: 150 to 285 watts.
        """
        try:
            w = int(watts)
            if w < 100 or w > 350:
                return f"Power limit {w}W is out of safe range (100-350W)"
            success = gpu_ctrl.set_power_limit(w)
            if success:
                return f"GPU power limit set to {w}W"
            return f"Failed to set power limit to {w}W"
        except Exception as e:
            return f"Error setting power limit: {e}"

    @tool
    def reset_gpu_power_limit(placeholder: str = "") -> str:
        """
        Reset GPU power limit back to the default value.
        Call this at the end of an optimization session.
        """
        success = gpu_ctrl.reset_power_limit()
        if success:
            return "GPU power limit reset to default."
        return "Failed to reset GPU power limit."

    # ── Return all tools as a list ────────────────────────────
    all_tools = [
        set_game,
        get_current_settings,
        apply_setting,
        run_benchmark,
        score_image_quality,
        capture_baseline,
        get_available_settings,
        set_gpu_power_limit,
        reset_gpu_power_limit,
    ]

    logger.info(f"Tool registry loaded {len(all_tools)} tools.")
    print(f"[ToolRegistry] {len(all_tools)} tools registered.")
    return all_tools, injector, benchmark, iq_scorer, gpu_ctrl


# ── Quick test ───────────────────────────────────────────────
if __name__ == "__main__":
    print("Loading tool registry...")
    tools, injector, benchmark, iq_scorer, gpu_ctrl = get_tools()

    print(f"\n--- Registered Tools ---")
    for t in tools:
        print(f"  {t.name}: {t.description[:60]}...")

    gpu_ctrl.shutdown()
