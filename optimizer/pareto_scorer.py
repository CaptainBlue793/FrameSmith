# ============================================================
#  PARETO SCORER
#  Scores each trial on 3 objectives simultaneously:
#  FPS (higher is better)
#  Image Quality (higher is better)
#  Power draw (lower is better)
#
#  Finds the Pareto front — the set of results where you
#  cannot improve one metric without hurting another.
# ============================================================

import logging

logger = logging.getLogger(__name__)


class ParetoScorer:

    def __init__(self, weights: dict = None, # type: ignore
                 min_fps: int = 60,
                 target_fps: int = 144,
                 max_power_w: int = 285):
        """
        weights     : how much each objective matters
                      default: fps=0.45, iq=0.40, power=0.15
        min_fps     : hard floor — scores below this are penalized
        target_fps  : ideal FPS — scoring plateaus here
        max_power_w : RTX 5070 Ti TDP — used to normalize power
        """
        self.weights = weights or {
            "fps":   0.45,
            "iq":    0.40,
            "power": 0.15
        }
        self.min_fps    = min_fps
        self.target_fps = target_fps
        self.max_power  = max_power_w

    def score(self, fps_avg: float, iq_score: float,
              power_watts: float = -1) -> float:
        """
        Compute a single Pareto score from 0.0 to 1.0.

        fps_avg     : average FPS from benchmark
        iq_score    : SSIM image quality score (0.0 - 1.0)
        power_watts : GPU power draw in Watts (-1 if unknown)

        Returns a weighted composite score.
        """
        # ── FPS score ─────────────────────────────────────────
        if fps_avg <= 0:
            fps_component = 0.0
        elif fps_avg < self.min_fps:
            # Heavy penalty below minimum FPS floor
            fps_component = (fps_avg / self.min_fps) * 0.3
        else:
            # Score plateaus at target FPS
            fps_component = min(fps_avg / self.target_fps, 1.0)

        # ── IQ score ──────────────────────────────────────────
        iq_component = max(0.0, min(float(iq_score), 1.0))

        # ── Power score ───────────────────────────────────────
        if power_watts <= 0:
            # Unknown power — use neutral score
            power_component = 0.5
        else:
            # Lower power = higher score
            power_component = 1.0 - min(power_watts / self.max_power, 1.0)

        # ── Weighted composite ────────────────────────────────
        score = (
            self.weights["fps"]   * fps_component +
            self.weights["iq"]    * iq_component  +
            self.weights["power"] * power_component
        )

        final = round(score, 4)
        logger.debug(f"Pareto score: fps={fps_component:.3f} "
                     f"iq={iq_component:.3f} "
                     f"power={power_component:.3f} "
                     f"→ {final}")
        return final

    def score_trial(self, trial: dict) -> float:
        """
        Score a trial dict directly.
        Expects keys: fps_avg, iq_score, gpu_power_w
        """
        return self.score(
            fps_avg     = trial.get("fps_avg",    0),
            iq_score    = trial.get("iq_score",   0.85),
            power_watts = trial.get("gpu_power_w", -1)
        )

    def find_pareto_front(self, trials: list) -> list:
        """
        Find the Pareto front from a list of trial dicts.
        A trial is on the Pareto front if no other trial
        dominates it on ALL objectives simultaneously.

        Returns list of trial dicts that are on the front.
        """
        if not trials:
            return []

        pareto_front = []

        for candidate in trials:
            dominated = False
            for other in trials:
                if other is candidate:
                    continue
                # Does 'other' dominate 'candidate' on all objectives?
                if (other.get("fps_avg",   0) >= candidate.get("fps_avg",   0) and
                    other.get("iq_score",  0) >= candidate.get("iq_score",  0) and
                    other.get("gpu_power_w", 999) <= candidate.get("gpu_power_w", 999)):
                    # And strictly better on at least one
                    if (other.get("fps_avg",  0) > candidate.get("fps_avg",  0) or
                        other.get("iq_score", 0) > candidate.get("iq_score", 0) or
                        other.get("gpu_power_w", 999) < candidate.get("gpu_power_w", 999)):
                        dominated = True
                        break

            if not dominated:
                pareto_front.append(candidate)

        logger.info(f"Pareto front: {len(pareto_front)}/{len(trials)} trials")
        return pareto_front

    def rank_trials(self, trials: list) -> list:
        """
        Sort trials by Pareto score descending.
        Returns sorted list with scores added.
        """
        scored = []
        for t in trials:
            t_copy = dict(t)
            t_copy["pareto_score"] = self.score_trial(t)
            scored.append(t_copy)
        return sorted(scored, key=lambda x: x["pareto_score"], reverse=True)

    def best(self, trials: list) -> dict:
        """Return the single best trial by Pareto score."""
        if not trials:
            return {}
        ranked = self.rank_trials(trials)
        return ranked[0] if ranked else {}


# ── Quick test ───────────────────────────────────────────────
if __name__ == "__main__":
    scorer = ParetoScorer(
        min_fps=60,
        target_fps=144,
        max_power_w=285
    )

    # Simulate some trial results
    trials = [
        {"fps_avg": 144, "iq_score": 0.95, "gpu_power_w": 280, "label": "Ultra"},
        {"fps_avg": 120, "iq_score": 0.90, "gpu_power_w": 230, "label": "High"},
        {"fps_avg": 98,  "iq_score": 0.88, "gpu_power_w": 200, "label": "Medium"},
        {"fps_avg": 160, "iq_score": 0.78, "gpu_power_w": 170, "label": "Low"},
        {"fps_avg": 45,  "iq_score": 0.97, "gpu_power_w": 285, "label": "RT Ultra"},
    ]

    print("--- Scoring all trials ---")
    for t in trials:
        s = scorer.score_trial(t)
        print(f"  {t['label']:12} → score: {s:.4f} "
              f"(fps:{t['fps_avg']} iq:{t['iq_score']} power:{t['gpu_power_w']}W)")

    print("\n--- Ranked by Pareto score ---")
    ranked = scorer.rank_trials(trials)
    for i, t in enumerate(ranked, 1):
        print(f"  #{i} {t['label']:12} → {t['pareto_score']:.4f}")

    print(f"\n--- Best trial ---")
    best = scorer.best(trials)
    print(f"  {best['label']} (score: {best['pareto_score']:.4f})")

    print(f"\n--- Pareto front ---")
    front = scorer.find_pareto_front(trials)
    for t in front:
        print(f"  {t['label']}")
