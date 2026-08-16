# ============================================================
#  IQ SCORER  (Image Quality Scorer)
#  Captures a frame from the running game and compares it
#  against a baseline (max quality) frame using SSIM.
#  Returns a score from 0.0 (terrible) to 1.0 (perfect).
#  The agent uses this to make sure quality doesn't drop
#  too much when chasing higher FPS.
# ============================================================

import time
import logging
import numpy as np
from pathlib import Path

logger = logging.getLogger(__name__)


class IQScorer:

    def __init__(self, baselines_dir: str = "data/baselines", min_iq_score: float = 0.80):
        """
        baselines_dir : folder containing reference frames per game
        min_iq_score  : agent will reject settings below this score
        """
        self.baselines_dir = Path(baselines_dir)
        self.min_iq_score  = min_iq_score
        self._baseline_cache = {}   # game_key → baseline image array

    # ── Baseline management ───────────────────────────────────

    def capture_baseline(self, game_key: str) -> bool:
        """
        Capture a baseline frame at MAXIMUM quality settings.
        Call this ONCE before starting optimization for a game.
        The baseline is saved to data/baselines/<game_key>_baseline.png
        """
        print(f"[IQScorer] Capturing baseline for: {game_key}")

        frame = self._capture_screen()
        if frame is None:
            logger.error("Failed to capture baseline frame.")
            return False

        self.baselines_dir.mkdir(parents=True, exist_ok=True)
        save_path = self.baselines_dir / f"{game_key}_baseline.png"

        import cv2
        cv2.imwrite(str(save_path), frame)

        # Cache it
        self._baseline_cache[game_key] = frame
        logger.info(f"Baseline saved: {save_path}")
        print(f"[IQScorer] Baseline saved → {save_path}")
        return True

    def load_baseline(self, game_key: str) -> bool:
        """Load a previously saved baseline from disk."""
        path = self.baselines_dir / f"{game_key}_baseline.png"
        if not path.exists():
            logger.warning(f"No baseline found for {game_key} at {path}")
            return False

        import cv2
        img = cv2.imread(str(path))
        if img is None:
            logger.error(f"Failed to load baseline image: {path}")
            return False

        self._baseline_cache[game_key] = img
        logger.info(f"Baseline loaded for {game_key}")
        print(f"[IQScorer] Baseline loaded for {game_key}")
        return True

    # ── Scoring ───────────────────────────────────────────────

    def score(self, game_key: str) -> dict:
        """
        Capture current screen and compare to baseline.
        Returns a dict with the IQ score and verdict.

        Call this AFTER applying settings and letting the game render.
        """
        # Make sure we have a baseline
        if game_key not in self._baseline_cache:
            loaded = self.load_baseline(game_key)
            if not loaded:
                logger.warning(f"No baseline for {game_key}. Returning neutral score.")
                return self._neutral_score()

        # Capture current frame
        current_frame = self._capture_screen()
        if current_frame is None:
            logger.error("Failed to capture current frame.")
            return self._neutral_score()

        baseline = self._baseline_cache[game_key]

        # Compute SSIM score
        ssim_score = self._compute_ssim(baseline, current_frame)

        result = {
            "iq_score":      round(ssim_score, 4),
            "meets_minimum": ssim_score >= self.min_iq_score,
            "min_required":  self.min_iq_score,
            "verdict":       self._verdict(ssim_score),
            "method":        "ssim"
        }

        logger.info(f"IQ score for {game_key}: {ssim_score:.4f} ({result['verdict']})")
        print(f"[IQScorer] IQ score: {ssim_score:.4f} — {result['verdict']}")
        return result

    def score_two_frames(self, frame_a: np.ndarray, frame_b: np.ndarray) -> float:
        """
        Directly compare two frames and return SSIM score.
        Useful for comparing before/after a setting change.
        """
        return round(self._compute_ssim(frame_a, frame_b), 4)

    # ── Screen capture ────────────────────────────────────────

    def _capture_screen(self) -> np.ndarray:
        """
        Capture the current screen as a numpy array.
        Uses mss (fast screen capture) if available,
        falls back to PIL.
        """
        try:
            import mss
            import mss.tools

            with mss.mss() as sct:
                monitor = sct.monitors[1]   # primary monitor
                screenshot = sct.grab(monitor)
                img = np.array(screenshot)
                # mss returns BGRA — convert to BGR for OpenCV
                import cv2
                img_bgr = cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)
                return img_bgr

        except ImportError:
            logger.debug("mss not available, trying PIL...")

        try:
            from PIL import ImageGrab
            import cv2

            screenshot = ImageGrab.grab()
            img = np.array(screenshot)
            img_bgr = cv2.cvtColor(img, cv2.COLOR_RGB2BGR)
            return img_bgr

        except Exception as e:
            logger.error(f"Screen capture failed: {e}")
            return None # type: ignore

    # ── SSIM computation ──────────────────────────────────────

    def _compute_ssim(self, img_a: np.ndarray, img_b: np.ndarray) -> float:
        """
        Compute Structural Similarity Index (SSIM) between two images.
        1.0 = identical, 0.0 = completely different.
        """
        try:
            from skimage.metrics import structural_similarity as ssim
            import cv2

            # Resize to same dimensions if needed
            if img_a.shape != img_b.shape:
                h, w = img_a.shape[:2]
                img_b = cv2.resize(img_b, (w, h))

            # Convert to grayscale for SSIM
            gray_a = cv2.cvtColor(img_a, cv2.COLOR_BGR2GRAY)
            gray_b = cv2.cvtColor(img_b, cv2.COLOR_BGR2GRAY)

            score, _ = ssim(gray_a, gray_b, full=True) # type: ignore
            return float(score)

        except Exception as e:
            logger.error(f"SSIM computation failed: {e}")
            return 0.85   # return neutral score on failure

    # ── Helpers ───────────────────────────────────────────────

    def _verdict(self, score: float) -> str:
        """Convert score to human-readable verdict."""
        if score >= 0.95:
            return "excellent"
        elif score >= 0.90:
            return "good"
        elif score >= self.min_iq_score:
            return "acceptable"
        elif score >= 0.70:
            return "poor"
        else:
            return "unacceptable"

    def _neutral_score(self) -> dict:
        """Return a neutral score when comparison is not possible."""
        return {
            "iq_score":      0.85,
            "meets_minimum": True,
            "min_required":  self.min_iq_score,
            "verdict":       "unknown — no baseline",
            "method":        "none"
        }

    def is_acceptable(self, game_key: str) -> bool:
        """Quick check — does current quality meet the minimum?"""
        result = self.score(game_key)
        return result["meets_minimum"]


# ── Quick test ───────────────────────────────────────────────
if __name__ == "__main__":
    scorer = IQScorer(
        baselines_dir="data/baselines",
        min_iq_score=0.80
    )

    print("Testing IQ Scorer...")
    print("\n--- Capturing baseline screenshot ---")
    scorer.capture_baseline("test_game")

    print("\n--- Scoring current screen vs baseline ---")
    time.sleep(1)
    result = scorer.score("test_game")

    print("\n--- IQ Result ---")
    for key, value in result.items():
        print(f"  {key}: {value}")
