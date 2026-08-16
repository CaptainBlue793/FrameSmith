<div align="center">

<img src="images/framesmith.svg" width="96" alt="FrameSmith logo">

# FrameSmith

**Stop guessing at your graphics settings. Let an agent measure them.**

An agentic optimizer that searches a game's graphics settings for the best
trade-off between framerate, visual quality, and power draw — applying each
candidate, benchmarking it, and learning from the result. Runs entirely on your
own machine against a local LLM.

<sub>
Python 3.12 · LangGraph · Ollama · scikit-optimize · PresentMon · NVML · Streamlit · SQLite
</sub>

</div>

---

## The problem

Every PC game ships a settings menu with a dozen sliders and no way to know what
they cost you. Shadow quality from High to Medium might buy you 20 FPS or 2. Ray
tracing might be the single most expensive thing on the screen, or barely
noticeable at your resolution. The only honest answer is measurement, and nobody
wants to alt-tab through 1,296 combinations with a stopwatch.

FrameSmith does exactly that, one combination at a time, and keeps the receipts.
For Cyberpunk 2077 the search space it walks is **6 settings → 1,296
combinations**; Elden Ring is 216 and The Witcher 3 is 2,160.

## How it works

```mermaid
flowchart LR
    GP["<b>GPU poller</b><br/>NVML · temp · power<br/>VRAM · clock · fan"] --> SB
    FC["<b>FPS collector</b><br/>PresentMon CSV"] --> SB
    DI["<b>Display info</b><br/>res · refresh · HDR"] --> SB

    SB["<b>State builder</b><br/>one flat state dict"] --> SAFE{"temp / power<br/>within limits?"}
    SAFE -->|no| WAIT["back off 30s"]
    WAIT --> SB
    SAFE -->|yes| PROP["<b>Propose settings</b><br/>Bayesian GP + EI<br/><i>or</i> LLM ReAct agent"]

    PROP --> APPLY["<b>Apply</b><br/>settings injector"]
    APPLY --> BENCH["<b>Measure</b><br/>PresentMon capture<br/>FPS avg · 1% low"]
    BENCH --> IQ["<b>Score quality</b><br/>SSIM vs baseline"]
    IQ --> PAR["<b>Pareto score</b><br/>0.45 FPS · 0.40 IQ<br/>0.15 power"]
    PAR -->|tell| PROP
    PAR --> DB[("SQLite<br/>trials · profiles<br/>sessions")]
    DB --> DASH["Streamlit<br/>dashboard"]
```

<sub>The original hand-drawn high-level design sketch is kept at
<a href="images/architecture-hlsd.svg">images/architecture-hlsd.svg</a>.</sub>

**1 · Perceive** — three collectors are merged into a single flat state dict every
few seconds: NVML for temperature, power, VRAM, core clock, fan and load;
PresentMon for frame times; and the Win32 display info for resolution, refresh
rate and HDR. The state carries precomputed health flags so the loop never has to
re-derive "are we overheating" from raw numbers.

**2 · Guard** — before any trial, temperature and power are checked against the
configured ceilings (85 °C, 285 W). Over either one, the loop sleeps 30 seconds
and re-reads rather than applying a setting to a GPU already in trouble. Thermal
safety is a precondition of the loop, not a tool the model can forget to call.

**3 · Propose** — this is the part with two implementations, and the split is
deliberate:

| Driver | How it picks | When to use it |
|---|---|---|
| **`direct_optimizer.py`** | scikit-optimize `Optimizer` with a Gaussian-Process surrogate and Expected-Improvement acquisition, over categorical dimensions built from the game registry. Random-samples the first `min(5, trials//3)` points, then exploits. | The reliable path. Use this. |
| **`main.py`** | A LangGraph ReAct agent on a local Mistral, given nine callable tools and told to change one setting at a time and benchmark after each. | The interesting path — an LLM reasoning about the trade-off in words. |

The LLM route came first and is why `direct_optimizer.py` exists: a 7B model
driving nine tools would skip the benchmark step, re-try combinations it had
already logged, and narrate power-efficiency reasoning it had no power reading to
support. Bayesian search over the same space is not as good a demo, and it works.

**4 · Apply and measure** — settings are written, the loop waits out a configured
warm-up so the frame rate settles, then PresentMon captures for a fixed window and
the CSV is parsed into average FPS, 1 % low, min, max and mean frame time. A
screenshot is compared against a stored baseline with SSIM for a quality number.

**5 · Score and remember** — the three objectives collapse into one weighted Pareto
score (0.45 FPS, 0.40 image quality, 0.15 power). FPS is scored against the target
and plateaus there, with a steep penalty below the floor; power is scored inverted,
so less is better. Every trial lands in SQLite with its full settings JSON, and a
new best writes a named profile that survives across sessions. `find_pareto_front()`
can pull the non-dominated set back out afterwards.

The Streamlit dashboard reads the same database live — GPU charts, trial history,
agent log, and the current best profile.

## Status — what is proven and what is not

The control loop runs end to end: 50 trials across 5 sessions against Cyberpunk
2077 on an RTX 5070 Ti, every one of them applied, benchmarked, scored and
persisted without intervention. **The measurement layer underneath it is not
trustworthy yet, and the shipped trial history should not be read as results.**
Three defects, with the evidence:

**1 · PresentMon over-counting — fixed.** In `Hardware: Independent Flip` present
mode, roughly **half** the rows in a capture carry a sub-millisecond
`msBetweenPresents` — the same displayed frame reported across several present
events. Averaging all of them reported ~1,700 FPS on a scene actually running near
30. The parser now drops frame times outside 1–500 ms and skips the first second of
warm-up; re-parsing the identical capture file gives **29.6 FPS** where the logged
trial says 1,742. Trials #128–156 predate the fix.

**2 · Image quality is not measuring image quality — open.** Every trial scored SSIM
between 0.17 and 0.19 regardless of settings. Full-screen SSIM against a stored
baseline compares whatever happened to be on screen: camera angle, time of day and
NPC positions all move between captures, so the score is dominated by scene
difference, not render quality. This needs a fixed benchmark camera before the
number means anything.

**3 · Power was never recorded — open.** All 50 trials logged `gpu_power_w = -1`,
even though `nvmlDeviceGetPowerUsage` returns a valid reading when polled directly
today. Not yet diagnosed.

**4 · Settings application is best-effort — open.** When Nvidia Profile Inspector is
missing, `_apply_via_inspector` logs and returns success so the loop keeps moving,
and the trial is recorded as though the settings took effect. More fundamentally,
Profile Inspector controls *driver-level* settings; per-game options like
`crowd_density` and `shadow_quality` live in the game's own config files. The
current injector is a placeholder for a per-game config writer.

**Why this matters more than the individual bugs:** with quality pinned near 0.175
and power falling back to its neutral 0.5, the Pareto score degenerates to
`0.45 × fps_component + 0.145`. Because `fps_component` saturates at 1.0 above the
144 FPS target, every over-counted trial scored **0.595 — identical to three
decimals**. The optimizer spent a whole session choosing between points it could
not tell apart. A search loop is only ever as good as the objective it is handed,
and this one was handed a constant.

So: the agent loop, the search, the scoring maths, the persistence and the
dashboard are real and work. The sensors feeding them are the project.

## Quickstart

**Prerequisites** — Windows, an NVIDIA GPU, Python 3.10+, and
[Ollama](https://ollama.com) running locally. FPS capture needs
[PresentMon](https://github.com/GameTechDev/PresentMon) (it ships alongside
[CapFrameX](https://www.capframex.com/)); without it the runner falls back to a
crude GPU-utilisation estimate that should not be trusted for real numbers.
Applying driver settings needs
[Nvidia Profile Inspector](https://github.com/Orbmu2k/nvidiaProfileInspector).

`requirements.txt` pins no versions. The LLM path needs a langgraph new enough to
export `langgraph.prebuilt.create_react_agent`; if `main.py` dies on that import,
reinstall langgraph before debugging anything else. `direct_optimizer.py` does not
import langgraph at all and is unaffected.

```bash
# 1. Install
pip install -r requirements.txt

# 2. Pull the model used by the LLM path
ollama pull mistral

# 3. Point the config at your machine
cp env.example env          # then edit the paths inside
#   also check paths: in config/settings.yaml

# 4. Run — Bayesian path, recommended
python direct_optimizer.py --game cyberpunk2077 --trials 10

#    or the LLM agent path
python main.py --game cyberpunk2077 --trials 10
python main.py --list-games

# 5. Live dashboard, in a second terminal
streamlit run dashboard/app.py
```

`run_optimizer.bat` wraps all of this — it elevates to Administrator, activates the
conda environment, launches the game, waits for it to load, starts the dashboard
and then the optimizer. Its paths are hard-coded to one machine; edit before use.

Capture a baseline once per game, at maximum settings and from a repeatable camera
position, before the quality score means anything.

### Configuration

`config/settings.yaml` is the single source of truth — model and host, GPU index and
safety ceilings, FPS floor and target, Pareto weights, trial count, warm-up, tool
paths, dashboard and logging. `config/game_registry.yaml` defines the search space:
each game lists its tunable settings, the valid options for each, and a default.
Adding a game is a registry entry, not code.

`env` holds the values worth keeping out of version control; copy `env.example` and
edit. Note that the tool paths are currently read from `settings.yaml`, so `env` is
mostly forward-looking.

## Project layout

```
telemetry/    gpu_poller (NVML) · fps_collector · display_info · state_builder
tools/        settings_injector · benchmark_runner · iq_scorer · gpu_control · tool_registry
optimizer/    search_space · bayesian_search (GP + EI) · pareto_scorer
agent/        agent_core (LangGraph ReAct) · perceive · act · prompts
memory/       db (SQLite) · trial_log · game_profiles · session_store
dashboard/    Streamlit app · live_metrics · trial_history · agent_log · best_profile · sidebar
config/       settings.yaml · game_registry.yaml
main.py             LLM agent entry point
direct_optimizer.py Bayesian entry point
```

## Design decisions worth calling out

- **Safety is structural, not a tool.** Thermal and power ceilings are checked by the
  loop before every trial. Exposing them as a tool the model may or may not call is
  the obvious design and it is wrong — a 7B model that forgets one step should not
  be able to cook a GPU.
- **The search space is data.** Settings, their valid options and defaults live in
  `game_registry.yaml`, and both the Bayesian dimensions and the LLM's tool
  descriptions are generated from it. A new game is a YAML block.
- **Categorical dimensions, not encoded integers.** Graphics settings are ordered
  labels, not numbers; handing skopt `Categorical` avoids implying that Medium is
  the arithmetic mean of Low and High.
- **The optimizer is told the score, not the settings' meaning.** `update()` feeds
  back a single scalar, negated because skopt minimises. Everything the search knows
  about graphics comes through that one number — which is exactly why the Status
  section above matters.
- **Best settings are restored on exit.** `direct_optimizer.py` reloads and re-applies
  the winning profile in its `finally` block, so an interrupted run does not leave
  the GPU on whatever random combination it was testing when you hit Ctrl-C.
- **Frame times are filtered, not trusted.** Present events outside 1–500 ms are
  discarded and the first second is dropped. This is the single fix that moved a
  reported 1,742 FPS to a real 29.6.

## Roadmap

- [ ] Fixed benchmark camera so SSIM compares like with like
- [ ] Diagnose the NVML power read; the power objective is dead weight until then
- [ ] Per-game config-file writer to replace the Profile Inspector placeholder
- [ ] A test suite — `tests/` is currently an empty directory
- [ ] Verify an applied setting actually changed something before scoring the trial
- [ ] Surface the Pareto front in the dashboard, not just the single best profile

## The name

A smith works metal by heating it, striking it, and checking the result — then
doing it again, hundreds of times, because the material only tells you what it
wants through the hammer. FrameSmith does the same thing to a settings menu.
