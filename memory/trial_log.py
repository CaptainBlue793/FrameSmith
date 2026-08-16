# ============================================================
#  TRIAL LOG
#  Records every setting combination the agent tries.
#  The optimizer reads this to avoid retrying bad settings
#  and to find the Pareto front.
# ============================================================

import json
import time
import logging
from .db import Database

logger = logging.getLogger(__name__)


class TrialLog:

    def __init__(self, db: Database):
        self.db = db

    def log(self, session_id: str, game_key: str, settings: dict,
            benchmark_result: dict, iq_result: dict,
            gpu_state: dict, pareto_score: float) -> int:
        """
        Log a completed trial to the database.
        Returns the trial ID.
        """
        cursor = self.db.execute("""
            INSERT INTO trials (
                session_id, game_key, settings_json,
                fps_avg, fps_1pct_low, fps_min, fps_max,
                frame_time_ms, iq_score,
                gpu_temp_c, gpu_power_w,
                pareto_score, timestamp
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            session_id,
            game_key,
            json.dumps(settings),
            benchmark_result.get("fps_avg",      -1),
            benchmark_result.get("fps_1pct_low", -1),
            benchmark_result.get("fps_min",      -1),
            benchmark_result.get("fps_max",      -1),
            benchmark_result.get("frame_time_avg_ms", -1),
            iq_result.get("iq_score",            -1),
            gpu_state.get("gpu_temp_c",          -1),
            gpu_state.get("gpu_power_w",         -1),
            pareto_score,
            time.time()
        ))

        trial_id = cursor.lastrowid
        logger.info(f"Trial logged: id={trial_id} score={pareto_score:.3f}")
        print(f"[TrialLog] Trial #{trial_id} logged — score: {pareto_score:.3f}")
        return trial_id # type: ignore

    def get_all(self, game_key: str, session_id: str = None) -> list: # type: ignore
        """Get all trials for a game, optionally filtered by session."""
        if session_id:
            rows = self.db.fetchall("""
                SELECT * FROM trials
                WHERE game_key = ? AND session_id = ?
                ORDER BY timestamp ASC
            """, (game_key, session_id))
        else:
            rows = self.db.fetchall("""
                SELECT * FROM trials
                WHERE game_key = ?
                ORDER BY timestamp ASC
            """, (game_key,))

        # Parse settings JSON back to dict
        for row in rows:
            row["settings"] = json.loads(row["settings_json"])
        return rows

    def get_best(self, game_key: str, n: int = 5) -> list:
        """Get the top N trials by pareto_score for a game."""
        rows = self.db.fetchall("""
            SELECT * FROM trials
            WHERE game_key = ?
            ORDER BY pareto_score DESC
            LIMIT ?
        """, (game_key, n))

        for row in rows:
            row["settings"] = json.loads(row["settings_json"])
        return rows

    def get_tried_settings(self, game_key: str, session_id: str) -> list:
        """
        Return list of all settings dicts already tried this session.
        Agent uses this to avoid repeating the same combination.
        """
        rows = self.db.fetchall("""
            SELECT settings_json FROM trials
            WHERE game_key = ? AND session_id = ?
        """, (game_key, session_id))
        return [json.loads(r["settings_json"]) for r in rows]

    def count(self, session_id: str) -> int:
        """Count how many trials have been run this session."""
        row = self.db.fetchone("""
            SELECT COUNT(*) as cnt FROM trials
            WHERE session_id = ?
        """, (session_id,))
        return row["cnt"] if row else 0

    def mark_pareto_front(self, trial_ids: list):
        """Mark specific trials as being on the Pareto front."""
        for tid in trial_ids:
            self.db.execute("""
                UPDATE trials SET is_pareto_front = 1
                WHERE id = ?
            """, (tid,))
        logger.info(f"Marked {len(trial_ids)} trials as Pareto front.")


# ── Quick test ───────────────────────────────────────────────
if __name__ == "__main__":
    import sys
    sys.path.insert(0, ".")
    from memory.db import Database

    db  = Database()
    log = TrialLog(db)

    print("Logging a test trial...")
    trial_id = log.log(
        session_id="test_session_001",
        game_key="cyberpunk2077",
        settings={"shadow_quality": "Medium", "dlss_mode": "Performance"},
        benchmark_result={"fps_avg": 98.5, "fps_1pct_low": 72.3,
                          "fps_min": 61.0, "fps_max": 120.0,
                          "frame_time_avg_ms": 10.15},
        iq_result={"iq_score": 0.88},
        gpu_state={"gpu_temp_c": 72, "gpu_power_w": 210},
        pareto_score=0.76
    )

    print(f"\nBest trials for cyberpunk2077:")
    for t in log.get_best("cyberpunk2077", n=3):
        print(f"  Trial #{t['id']} — score: {t['pareto_score']} — "
              f"fps: {t['fps_avg']} — settings: {t['settings']}")

    print(f"\nTotal trials this session: {log.count('test_session_001')}")
    db.close()
