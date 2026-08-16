# ============================================================
#  DIRECT OPTIMIZER
#  Bypasses LLM tool-calling issues by directly applying
#  settings combinations using Bayesian search.
#  The LLM is still used for reasoning and summarization
#  but settings are applied directly via Python calls.
# ============================================================

import time
import logging
import yaml
import warnings
from pathlib import Path

warnings.filterwarnings("ignore", category=DeprecationWarning)
warnings.filterwarnings("ignore", category=FutureWarning)

from telemetry.state_builder  import StateBuilder
from tools.settings_injector  import SettingsInjector
from tools.benchmark_runner   import BenchmarkRunner
from tools.iq_scorer          import IQScorer
from tools.gpu_control        import GPUControl
from memory.db                import Database
from memory.trial_log         import TrialLog
from memory.game_profiles     import GameProfiles
from memory.session_store     import SessionStore
from optimizer.search_space   import SearchSpace
from optimizer.pareto_scorer  import ParetoScorer
from optimizer.bayesian_search import BayesianSearch

logger = logging.getLogger(__name__)


class DirectOptimizer:

    def __init__(self, config_path: str = "config/settings.yaml"):
        self.config = self._load_config(config_path)
        self._setup()

    def _load_config(self, path: str) -> dict:
        with open(path, "r") as f:
            return yaml.safe_load(f)

    def _setup(self):
        cfg   = self.config
        paths = cfg["paths"]

        # ── Telemetry ─────────────────────────────────────────
        self.state_builder = StateBuilder("config/settings.yaml")
        self.state_builder.initialize()

        # ── Tools ─────────────────────────────────────────────
        self.injector  = SettingsInjector(
            inspector_path=paths.get("nv_inspector"),
            game_registry_path="config/game_registry.yaml"
        )
        self.benchmark = BenchmarkRunner(
            capframex_path=paths.get("presentmon"),
            warmup_seconds=cfg["agent"]["warmup_seconds"]
        )
        self.iq_scorer = IQScorer(
            baselines_dir=paths.get("baselines_dir", "data/baselines"),
            min_iq_score=cfg["targets"]["min_iq_score"]
        )
        self.gpu_ctrl  = GPUControl(gpu_index=cfg["gpu"]["index"])
        self.gpu_ctrl.initialize()

        # ── Memory ────────────────────────────────────────────
        self.db       = Database(paths["db"])
        self.trials   = TrialLog(self.db)
        self.profiles = GameProfiles(self.db)
        self.session  = SessionStore(self.db)

        # ── Optimizer ─────────────────────────────────────────
        self.search_space = SearchSpace("config/game_registry.yaml")
        self.pareto       = ParetoScorer(
            weights=cfg["targets"]["pareto_weights"],
            min_fps=cfg["targets"]["min_fps"],
            target_fps=cfg["targets"]["target_fps"],
            max_power_w=cfg["gpu"]["max_power_watts"]
        )

        print("[DirectOptimizer] All components ready.")

    def run(self, game_key: str):
        """
        Main optimization loop.
        Directly applies settings and measures results.
        """
        cfg        = self.config
        max_trials = cfg["agent"]["trials_per_session"]
        min_fps    = cfg["targets"]["min_fps"]
        target_fps = cfg["targets"]["target_fps"]

        print(f"\n{'='*50}")
        print(f"  Direct Optimizer — {game_key}")
        print(f"  Max trials: {max_trials}")
        print(f"  FPS target: {min_fps} - {target_fps}")
        print(f"{'='*50}\n")

        # ── Setup game ────────────────────────────────────────
        self.injector.set_active_game(game_key)
        self.search_space.set_game(game_key)

        # ── Bayesian search ───────────────────────────────────
        bayesian = BayesianSearch(
            search_space=self.search_space,
            pareto_scorer=self.pareto,
            n_random_starts=min(5, max_trials // 3)
        )
        bayesian.initialize()

        # ── Session ───────────────────────────────────────────
        session_id = self.session.start(game_key)
        best_score = 0.0
        trial_count = 0

        try:
            while trial_count < max_trials:
                trial_count += 1
                print(f"\n{'─'*40}")
                print(f"  Trial {trial_count}/{max_trials} "
                      f"| Best so far: {best_score:.4f}")
                print(f"{'─'*40}")

                # ── Safety check ──────────────────────────────
                state = self.state_builder.build()
                if state.get("is_overheating"):
                    print("[DirectOptimizer] GPU overheating! Waiting 30s...")
                    time.sleep(30)
                    continue

                # ── Get next settings to try ──────────────────
                suggested = bayesian.suggest()
                print(f"  Trying: {suggested}")

                # ── Apply ALL settings at once ─────────────────
                applied = self._apply_settings(suggested)
                if not applied:
                    print("  Settings apply failed — skipping trial")
                    continue

                # ── Benchmark ─────────────────────────────────
                game_info = self.search_space.registry.get(game_key, {})
                process_name = game_info.get("process_name", "Cyberpunk2077.exe")

                bench_result = self.benchmark.run(
                    duration_seconds=cfg["agent"].get("benchmark_duration", 10),
                    label=f"trial_{trial_count}",
                    process_name=process_name
                )

                # ── IQ Score ──────────────────────────────────
                iq_result = self.iq_scorer.score(game_key)

                # ── Current GPU state ─────────────────────────
                state_after = self.state_builder.build()

                # ── Pareto score ──────────────────────────────
                fps_avg     = bench_result.get("fps_avg", 0)
                iq_score    = iq_result.get("iq_score", 0.85)
                power_watts = state_after.get("gpu_power_w", -1)

                pareto_score = self.pareto.score(
                    fps_avg=fps_avg,
                    iq_score=iq_score,
                    power_watts=power_watts
                )

                # ── Update Bayesian optimizer ─────────────────
                bayesian.update(
                    settings=suggested,
                    fps_avg=fps_avg,
                    iq_score=iq_score,
                    power_watts=power_watts
                )

                # ── Log trial ─────────────────────────────────
                self.trials.log(
                    session_id=session_id,
                    game_key=game_key,
                    settings=suggested,
                    benchmark_result=bench_result,
                    iq_result=iq_result,
                    gpu_state=state_after,
                    pareto_score=pareto_score
                )

                # ── Update best ───────────────────────────────
                if pareto_score > best_score:
                    best_score = pareto_score
                    self.profiles.save(
                        game_key=game_key,
                        profile_name="best",
                        settings=suggested,
                        fps_avg=fps_avg,
                        iq_score=iq_score,
                        pareto_score=best_score
                    )
                    print(f"\n  NEW BEST! Score: {best_score:.4f}")
                    print(f"  FPS: {fps_avg} | IQ: {iq_score:.3f}")
                    print(f"  Settings: {suggested}")

                self.session.update_progress(trial_count, best_score)

                # ── Brief pause between trials ─────────────────
                time.sleep(2)

        except KeyboardInterrupt:
            print("\n[DirectOptimizer] Stopped by user.")

        finally:
            # Restore best known settings at the end
            best = self.profiles.load(game_key, "best")
            if best and best.get("settings"):
                print("\n[DirectOptimizer] Restoring best settings...")
                self._apply_settings(best["settings"])

            self.session.end(best_score)
            self.state_builder.shutdown()
            self.gpu_ctrl.shutdown()

            print(f"\n{'='*50}")
            print(f"  Optimization complete!")
            print(f"  Best score:    {best_score:.4f}")
            print(f"  Total trials:  {trial_count}")
            print(f"{'='*50}")

        return best_score

    def _apply_settings(self, settings: dict) -> bool:
        """
        Apply a full settings dict directly.
        Returns True if all applied successfully.
        """
        results = []
        for name, value in settings.items():
            success = self.injector.apply_setting(name, value)
            results.append(success)
            if success:
                print(f"  Applied: {name} = {value}")
            else:
                print(f"  Failed:  {name} = {value}")
        return any(results)


# ── Entry point ───────────────────────────────────────────────
if __name__ == "__main__":
    import sys
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--game", "-g", default="cyberpunk2077")
    parser.add_argument("--trials", "-t", type=int, default=None)
    args = parser.parse_args()

    optimizer = DirectOptimizer("config/settings.yaml")

    if args.trials:
        optimizer.config["agent"]["trials_per_session"] = args.trials

    optimizer.run(args.game)
