<div align="center">

<img src="images/framesmith.svg" width="96" alt="FrameSmith logo">

# FrameSmith

**Let your computer search for a game's best graphics settings, by trying them and measuring. Everything runs on your computer.**

<a href="#install"><b>Get Started</b></a>

<sub>A working prototype · Needs Windows and an NVIDIA graphics card · <a href="docs/how-it-works.md">How It Works</a></sub>

</div>

<p align="center">
  <img src="images/screenshot-dashboard.png" width="880" alt="The FrameSmith dashboard before a run: the game and FPS targets on the left, and live GPU temperature, memory, power and clock speed on the right">
</p>

> [!IMPORTANT]
> The search loop works, but some of the measurements feeding it don't yet. Don't treat its results as
> recommendations. [See what is proven](#status--what-is-proven-and-what-is-not).

## What It Does

A game can have over a thousand combinations of graphics settings, and no way to tell what each one
costs. FrameSmith picks a combination, measures it, and uses the result to choose the next one.

- **Balances three things.** Frame rate, picture quality and power use become one score.
- **Learns as it goes.** Bayesian search uses earlier results, so it doesn't need to try everything.
- **Watches the temperature.** If the graphics card is above 85 °C, it waits before the next trial.
- **Remembers every trial**, and saves the best settings for each game.
- **Shows it live** on a dashboard.

| Game | Settings It Changes | Combinations |
|---|---|---|
| Cyberpunk 2077 | 6 | 1,296 |
| Elden Ring | 5 | 216 |
| The Witcher 3 | 6 | 2,160 |

## Status — What Is Proven And What Is Not

FrameSmith has run 50 trials over 5 sessions of Cyberpunk 2077 on an RTX 5070 Ti, without help. It has
**not** been shown to improve a game's performance yet.

| Part | Status |
|---|---|
| Search, scoring, saved trials, dashboard | ✅ Works from start to end |
| Frame rate | ✅ Fixed. It once reported 1,742 FPS for a scene running at 29.6 |
| Picture quality | ❌ Compares whatever is on screen, so moving the camera changes the score |
| Power use | ❌ Was never recorded in those 50 trials |
| Applying settings | ❌ Not reliable. A trial can be recorded even if the setting didn't change |

The [full account](docs/how-it-works.md#status--what-is-proven-and-what-is-not) has the evidence for
each one.

## Install

You need Windows, an NVIDIA graphics card and Python 3.12. You also need
[PresentMon](https://github.com/GameTechDev/PresentMon), which measures the frame rate and comes with
[CapFrameX](https://www.capframex.com/). Without it, FrameSmith only makes a rough guess.

```bash
git clone https://github.com/CaptainBlue793/FrameSmith.git
cd FrameSmith
python -m pip install -r requirements.txt
```

Then open `config/settings.yaml` and check the temperature and power limits, the FPS targets and the
paths for your computer.

## Your First Run

1. Start the game and load into a scene.
2. Start the search:

   ```bash
   python direct_optimizer.py --game cyberpunk2077 --trials 10
   ```

3. In a second terminal, open the dashboard:

   ```bash
   python -m streamlit run dashboard/app.py
   ```

The other games are `eldenring` and `witcher3`. You can add your own in `config/game_registry.yaml`,
without writing code.

### Let A Language Model Choose

There is also a version where a language model on your computer picks the settings. It is slower and
less reliable, but you can read its reasoning. It needs [Ollama](https://ollama.com):

```bash
ollama pull mistral
python main.py --game cyberpunk2077 --trials 10
```

## How It Works

<p align="center">
  <img src="images/diagrams/01-system-overview.svg" alt="System overview: the GPU state is read and checked against safe limits; settings are picked, applied, benchmarked, scored for picture quality and combined into one score that guides the next pick; every trial is saved to SQLite and shown on the dashboard">
</p>

<p align="center"><sub>🟦 your graphics card · 🟨 safety check · 🟪 chooses the settings · 🟩 processing · 🟧 stored on this computer · 🟥 interface</sub></p>

1. **Check.** FrameSmith reads the graphics card and waits if it is too hot.
2. **Try.** It applies one combination, lets the game settle, and measures it.
3. **Learn.** The score is 45% frame rate, 40% picture quality and 15% power. It decides what to try
   next.

### Built With

Python, scikit-optimize, LangGraph, Ollama, PresentMon, SQLite and Streamlit.
[How FrameSmith works](docs/how-it-works.md) has the full design, the reasons behind it and the plan for
what comes next.

## About The Name

A smith heats metal, strikes it, checks the result and does it again. FrameSmith does the same to a
settings menu.
