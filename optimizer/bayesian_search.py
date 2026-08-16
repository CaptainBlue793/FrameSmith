# ============================================================
#  BAYESIAN SEARCH
#  Uses scikit-optimize to intelligently suggest the next
#  settings combination to try.
#  Much smarter than random search — learns from past results
#  to focus on promising regions of the search space.
# ============================================================

import logging
import random
from skopt import Optimizer
from skopt.space import Categorical

from .search_space  import SearchSpace
from .pareto_scorer import ParetoScorer

logger = logging.getLogger(__name__)


class BayesianSearch:

    def __init__(self, search_space: SearchSpace,
                 pareto_scorer: ParetoScorer,
                 n_random_starts: int = 5):
        """
        search_space    : SearchSpace instance for the active game
        pareto_scorer   : ParetoScorer instance for scoring results
        n_random_starts : how many random trials before Bayesian kicks in
                          random exploration first, then exploitation
        """
        self.space          = search_space
        self.scorer         = pareto_scorer
        self.n_random_starts = n_random_starts
        self._optimizer     = None
        self._trial_count   = 0
        self._best_score    = 0.0
        self._best_settings = {}
        self._history       = []

    def initialize(self) -> bool:
        """
        Set up the Bayesian optimizer with the current search space.
        Call this after set_game() on the SearchSpace.
        """
        dimensions = self.space.get_dimensions()
        if not dimensions:
            logger.error("Search space has no dimensions. Call set_game() first.")
            return False

        # Convert option lists to scikit-optimize Categorical dimensions
        skopt_dims = [
            Categorical(options, name=name)
            for name, options in zip(
                self.space.get_setting_names(),
                dimensions
            )
        ]

        self._optimizer = Optimizer(
            dimensions=skopt_dims,
            base_estimator="GP",        # Gaussian Process surrogate model
            n_initial_points=self.n_random_starts,
            acq_func="EI",              # Expected Improvement acquisition
            random_state=42
        )

        self._trial_count   = 0
        self._best_score    = 0.0
        self._best_settings = self.space.get_defaults()
        self._history       = []

        logger.info("BayesianSearch initialized.")
        print(f"[BayesianSearch] Ready — "
              f"{self.space.total_combinations()} possible combinations, "
              f"{self.n_random_starts} random starts")
        return True

    def suggest(self) -> dict:
        """
        Suggest the next settings combination to try.
        First n_random_starts trials are random exploration.
        After that, Bayesian optimization guides the search.
        Returns a settings dict.
        """
        if not self._optimizer:
            logger.error("Not initialized. Call initialize() first.")
            return self.space.get_defaults()

        try:
            # Ask the optimizer for the next point to evaluate
            suggestion = self._optimizer.ask()

            # Convert list of values back to settings dict
            names    = self.space.get_setting_names()
            settings = {name: str(val) for name, val in zip(names, suggestion)}  # type: ignore

            mode = "random" if self._trial_count < self.n_random_starts \
                   else "bayesian"
            logger.info(f"Suggestion ({mode}): {settings}")
            print(f"[BayesianSearch] Suggesting ({mode}): {settings}")
            return settings

        except Exception as e:
            logger.error(f"Suggest failed: {e}. Using random sample.")
            return self.space.random_sample()

    def update(self, settings: dict, fps_avg: float,
               iq_score: float, power_watts: float = -1) -> float:
        """
        Tell the optimizer how good the last suggestion was.
        Call this after every benchmark + IQ score.

        settings    : the settings that were applied
        fps_avg     : measured FPS
        iq_score    : measured image quality
        power_watts : GPU power draw (-1 if unknown)

        Returns the Pareto score for this trial.
        """
        if not self._optimizer:
            return 0.0

        # Compute Pareto score
        pareto_score = self.scorer.score(fps_avg, iq_score, power_watts)

        # scikit-optimize minimizes — so we negate the score
        cost = -pareto_score

        # Convert settings dict to ordered list for skopt
        names  = self.space.get_setting_names()
        values = [settings.get(name, "") for name in names]

        try:
            self._optimizer.tell(values, cost)
        except Exception as e:
            logger.warning(f"Optimizer update failed: {e}")

        # Track history
        self._trial_count += 1
        record = {
            "trial":        self._trial_count,
            "settings":     settings,
            "fps_avg":      fps_avg,
            "iq_score":     iq_score,
            "power_watts":  power_watts,
            "pareto_score": pareto_score
        }
        self._history.append(record)

        # Update best
        if pareto_score > self._best_score:
            self._best_score    = pareto_score
            self._best_settings = settings.copy()
            print(f"[BayesianSearch] New best! Score: {pareto_score:.4f} "
                  f"— {settings}")

        logger.info(f"Trial {self._trial_count} updated: score={pareto_score:.4f}")
        return pareto_score

    def get_best(self) -> dict:
        """Return the best settings found so far."""
        return {
            "settings":     self._best_settings,
            "pareto_score": self._best_score,
            "trial_count":  self._trial_count
        }

    def get_history(self) -> list:
        """Return full history of all trials."""
        return self._history

    def should_stop(self, max_trials: int, target_score: float = 0.90) -> bool:
        """
        Check if optimization should stop.
        Stops if max trials reached OR target score achieved.
        """
        if self._trial_count >= max_trials:
            print(f"[BayesianSearch] Max trials ({max_trials}) reached.")
            return True
        if self._best_score >= target_score:
            print(f"[BayesianSearch] Target score ({target_score}) achieved!")
            return True
        return False

    def summary(self) -> str:
        """Return a text summary of optimization progress."""
        return (
            f"Trials: {self._trial_count} | "
            f"Best score: {self._best_score:.4f} | "
            f"Best settings: {self._best_settings}"
        )


# ── Quick test ───────────────────────────────────────────────
if __name__ == "__main__":
    import sys
    sys.path.insert(0, ".")

    space  = SearchSpace("config/game_registry.yaml")
    scorer = ParetoScorer(min_fps=60, target_fps=144, max_power_w=285)

    space.set_game("cyberpunk2077")

    search = BayesianSearch(
        search_space=space,
        pareto_scorer=scorer,
        n_random_starts=3
    )
    search.initialize()

    print("\n--- Simulating 6 optimization trials ---\n")
    for i in range(6):
        # Get next suggestion
        settings = search.suggest()

        # Simulate benchmark result
        # In real use, these come from actual benchmarks
        simulated_fps   = random.uniform(60, 160)
        simulated_iq    = random.uniform(0.75, 0.98)
        simulated_power = random.uniform(150, 285)

        # Update optimizer with result
        score = search.update(
            settings=settings,
            fps_avg=simulated_fps,
            iq_score=simulated_iq,
            power_watts=simulated_power
        )
        print(f"  Trial {i+1}: fps={simulated_fps:.1f} "
              f"iq={simulated_iq:.3f} "
              f"score={score:.4f}\n")

    print("--- Optimization Summary ---")
    print(f"  {search.summary()}")

    best = search.get_best()
    print(f"\n--- Best Found ---")
    print(f"  Score:    {best['pareto_score']:.4f}")
    print(f"  Settings: {best['settings']}")
