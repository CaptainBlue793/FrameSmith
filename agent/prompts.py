# ============================================================
#  PROMPTS
#  All LLM prompt templates for the agent.
#  Keeping prompts in one place makes them easy to tune.
# ============================================================


SYSTEM_PROMPT = """
You are an expert GPU optimization agent for an NVIDIA RTX 5070 Ti.
Your goal is to find the best combination of graphics settings that
maximizes visual quality AND framerate simultaneously.

You have access to these tools:
- set_game: Set which game to optimize
- get_available_settings: See all tunable settings for a game
- get_current_settings: See current setting values
- apply_setting: Change a single graphics setting
- run_benchmark: Measure FPS after a change
- score_image_quality: Measure visual quality vs baseline
- capture_baseline: Save a reference frame at max quality
- set_gpu_power_limit: Adjust GPU power limit in Watts
- reset_gpu_power_limit: Reset GPU power to default

RULES YOU MUST FOLLOW:
1. Always run a benchmark after applying a setting change
2. Never let FPS drop below the minimum target
3. Always check image quality after performance settings
4. Change ONE setting at a time so you know what caused the change
5. If a setting made things worse, revert it before trying another
6. Keep GPU temperature below the thermal limit at all times
7. Prefer DLSS/FSR changes first — they have the biggest FPS impact
8. Document your reasoning before each tool call

SCORING:
- A good result has high FPS, high IQ score, and low power draw
- Pareto optimal = you cannot improve one metric without hurting another
- Your job is to find that Pareto sweet spot
"""


def build_optimization_prompt(state: dict, trial_count: int,
                               max_trials: int, game_key: str,
                               current_settings: dict,
                               best_score: float,
                               tried_settings: list) -> str:
    """
    Build the per-iteration prompt that gives the agent
    full context about the current state of optimization.
    """
    tried_count = len(tried_settings)

    prompt = f"""
CURRENT OPTIMIZATION STATE
===========================
Game:           {game_key}
Trial:          {trial_count} / {max_trials}
Best score:     {best_score:.3f}
Tried so far:   {tried_count} combinations

GPU STATE
---------
Temperature:    {state.get('gpu_temp_c', '?')}°C
Load:           {state.get('gpu_load_pct', '?')}%
VRAM used:      {state.get('vram_used_pct', '?')}%
Power:          {state.get('gpu_power_w', '?')}W
Clock:          {state.get('gpu_clock_mhz', '?')} MHz

CURRENT PERFORMANCE
-------------------
FPS avg:        {state.get('fps_avg', '?')}
FPS 1% low:     {state.get('fps_1pct_low', '?')}
Frame time:     {state.get('frame_time_ms', '?')}ms
FPS trend:      {state.get('fps_trend', '?')}
Display:        {state.get('display_res', '?')} @ {state.get('refresh_rate_hz', '?')}Hz

CURRENT SETTINGS
----------------
{_format_settings(current_settings)}

HEALTH FLAGS
------------
Overheating:    {state.get('is_overheating', False)}
Over power:     {state.get('is_over_power', False)}
Below FPS min:  {state.get('fps_below_target', False)}

YOUR TASK
---------
Based on the current state, decide which setting to change next
to improve the overall score (FPS + quality + power efficiency).
Think step by step:
1. What is the current bottleneck? (FPS too low? Quality too low?)
2. Which setting is most likely to help?
3. What value should you try?
4. Apply the change, benchmark, and score the result.

If you have already found a good balance (score > 0.85), try to
push further or confirm the result with another benchmark.
"""
    return prompt.strip()


def build_summary_prompt(game_key: str, best_trials: list) -> str:
    """
    Build a prompt asking the agent to summarize the optimization
    results and recommend the best profile.
    """
    trials_text = ""
    for i, t in enumerate(best_trials[:5], 1):
        trials_text += (
            f"\n  {i}. Score: {t.get('pareto_score', 0):.3f} | "
            f"FPS: {t.get('fps_avg', 0)} | "
            f"IQ: {t.get('iq_score', 0):.3f} | "
            f"Settings: {t.get('settings', {})}"
        )

    return f"""
Optimization complete for {game_key}.

Top performing configurations:{trials_text}

Please:
1. Identify the best overall configuration
2. Explain why it is the best trade-off
3. List the final recommended settings
4. Note any settings that had no meaningful impact
""".strip()


def _format_settings(settings: dict) -> str:
    """Format settings dict as readable lines."""
    if not settings:
        return "  (none)"
    return "\n".join(f"  {k}: {v}" for k, v in settings.items())
