# ============================================================
#  AGENT CORE
#  The brain of the optimizer.
#  Wires together Ollama LLM + LangChain + all tools into
#  a full perceive → reason → act loop.
# ============================================================

import warnings
warnings.filterwarnings("ignore", category=DeprecationWarning)

import time
import logging
import yaml
from pathlib import Path

from langchain_ollama import ChatOllama
from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.prebuilt import create_react_agent

from telemetry.state_builder import StateBuilder
from tools.tool_registry      import get_tools
from memory.db                import Database
from memory.trial_log         import TrialLog
from memory.game_profiles     import GameProfiles
from memory.session_store     import SessionStore
from agent.perceive           import Perceiver
from agent.act                import Actor
from agent.prompts            import SYSTEM_PROMPT, build_optimization_prompt

logger = logging.getLogger(__name__)


class AgentCore:

    def __init__(self, config_path: str = "config/settings.yaml"):
        self.config = self._load_config(config_path)
        self._setup_components()

    def _load_config(self, path: str) -> dict:
        with open(path, "r") as f:
            return yaml.safe_load(f)

    def _setup_components(self):
        """Initialize all components."""
        cfg = self.config

        # ── Telemetry ─────────────────────────────────────────
        self.state_builder = StateBuilder(config_path="config/settings.yaml")
        self.state_builder.initialize()
        self.perceiver = Perceiver(self.state_builder)

        # ── Tools ─────────────────────────────────────────────
        tools, injector, benchmark, iq_scorer, gpu_ctrl = get_tools()
        self.tools    = tools
        self.injector = injector
        self.actor    = Actor(injector, benchmark, iq_scorer, gpu_ctrl)

        # ── Memory ────────────────────────────────────────────
        self.db       = Database(cfg["paths"]["db"])
        self.trial_log    = TrialLog(self.db)
        self.profiles     = GameProfiles(self.db)
        self.session      = SessionStore(self.db)

        # ── LLM ───────────────────────────────────────────────
        llm_cfg = cfg["llm"]
        self.llm = ChatOllama(
            base_url=llm_cfg["host"],
            model=llm_cfg["model"],
            temperature=llm_cfg["temperature"],
        )

        # ── LangGraph agent ───────────────────────────────────
        self.agent = create_react_agent(
            model=self.llm,
            tools=self.tools,
        )

        print("[AgentCore] All components initialized.")
        logger.info("AgentCore initialized.")

    # ── Main optimization loop ────────────────────────────────

    def run(self, game_key: str):
        """
        Run the full optimization loop for a game.
        This is the main entry point called from main.py
        """
        cfg         = self.config
        max_trials  = cfg["agent"]["trials_per_session"]
        min_fps     = cfg["targets"]["min_fps"]
        target_fps  = cfg["targets"]["target_fps"]

        print(f"\n{'='*50}")
        print(f"  Starting optimization for: {game_key}")
        print(f"  Max trials: {max_trials}")
        print(f"  FPS target: {min_fps} - {target_fps}")
        print(f"{'='*50}\n")

        # Start session
        session_id = self.session.start(game_key)
        self.injector.set_active_game(game_key)

        best_score    = 0.0
        trial_count   = 0

        try:
            while trial_count < max_trials:
                trial_count += 1
                print(f"\n--- Trial {trial_count}/{max_trials} ---")

                # Step 1 — Perceive current state
                state = self.perceiver.perceive()

                # Step 2 — Safety check
                if not self.perceiver.is_safe(state):
                    print("[AgentCore] Safety limit hit — pausing 30s...")
                    time.sleep(30)
                    continue

                # Step 3 — Build prompt context
                current_settings = self.injector.get_current_settings()
                tried_settings   = self.trial_log.get_tried_settings(
                    game_key, session_id
                )

                prompt = build_optimization_prompt(
                    state=state,
                    trial_count=trial_count,
                    max_trials=max_trials,
                    game_key=game_key,
                    current_settings=current_settings,
                    best_score=best_score,
                    tried_settings=tried_settings
                )

                # Step 4 — Agent reasons and acts
                print("[AgentCore] Agent is reasoning...")
                try:
                    messages = [
                        SystemMessage(content=SYSTEM_PROMPT),
                        HumanMessage(content=prompt)
                    ]
                    response = self.agent.invoke({"messages": messages})
                    last_msg = response["messages"][-1].content
                    logger.info(f"Agent response: {last_msg[:200]}")
                    print(f"[AgentCore] Agent: {last_msg[:300]}")

                except Exception as e:
                    logger.error(f"Agent error on trial {trial_count}: {e}")
                    print(f"[AgentCore] Agent error: {e}")
                    continue

                # Step 5 — Collect result and log trial
                state_after      = self.perceiver.perceive()
                current_settings = self.injector.get_current_settings()

                # Simple pareto score from current state
                fps_avg  = state_after.get("fps_avg", 0)
                fps_score = min(fps_avg / target_fps, 1.0) if fps_avg > 0 else 0
                pareto_score = round(fps_score * 0.7 + 0.3, 3)

                self.trial_log.log(
                    session_id=session_id,
                    game_key=game_key,
                    settings=current_settings,
                    benchmark_result={
                        "fps_avg":           state_after.get("fps_avg", -1),
                        "fps_1pct_low":      state_after.get("fps_1pct_low", -1),
                        "fps_min":           state_after.get("fps_min", -1),
                        "fps_max":           state_after.get("fps_max", -1),
                        "frame_time_avg_ms": state_after.get("frame_time_ms", -1),
                    },
                    iq_result={"iq_score": 0.85},
                    gpu_state=state_after,
                    pareto_score=pareto_score
                )

                # Update best score
                if pareto_score > best_score:
                    best_score = pareto_score
                    self.profiles.save(
                        game_key=game_key,
                        profile_name="best",
                        settings=current_settings,
                        fps_avg=fps_avg,
                        iq_score=0.85,
                        pareto_score=best_score
                    )
                    print(f"[AgentCore] New best score: {best_score:.3f}")

                self.session.update_progress(trial_count, best_score)

                # Poll interval
                interval = self.config["agent"]["poll_interval_seconds"]
                time.sleep(interval)

        except KeyboardInterrupt:
            print("\n[AgentCore] Optimization stopped by user.")

        finally:
            self.session.end(best_score)
            self.state_builder.shutdown()
            print(f"\n[AgentCore] Done! Best score: {best_score:.3f}")

        return best_score


# ── Quick test ───────────────────────────────────────────────
if __name__ == "__main__":
    print("Initializing AgentCore...")
    agent = AgentCore(config_path="config/settings.yaml")
    print("[AgentCore] Ready! Call agent.run('cyberpunk2077') to start.")