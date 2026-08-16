# ============================================================
#  GAME PROFILES
#  Saves and loads the best known settings per game.
#  Persists across sessions so the agent gets smarter
#  every time it runs.
# ============================================================

import json
import time
import logging
from .db import Database

logger = logging.getLogger(__name__)


class GameProfiles:

    def __init__(self, db: Database):
        self.db = db

    def save(self, game_key: str, profile_name: str,
             settings: dict, fps_avg: float,
             iq_score: float, pareto_score: float) -> bool:
        """
        Save or update a named profile for a game.
        If profile already exists it gets updated.
        """
        now = time.time()
        try:
            self.db.execute("""
                INSERT INTO game_profiles (
                    game_key, profile_name, settings_json,
                    fps_avg, iq_score, pareto_score,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(game_key, profile_name)
                DO UPDATE SET
                    settings_json = excluded.settings_json,
                    fps_avg       = excluded.fps_avg,
                    iq_score      = excluded.iq_score,
                    pareto_score  = excluded.pareto_score,
                    updated_at    = excluded.updated_at
            """, (
                game_key,
                profile_name,
                json.dumps(settings),
                fps_avg,
                iq_score,
                pareto_score,
                now,
                now
            ))
            logger.info(f"Profile saved: {game_key}/{profile_name}")
            print(f"[GameProfiles] Saved: {game_key} → {profile_name} "
                  f"(score: {pareto_score:.3f})")
            return True
        except Exception as e:
            logger.error(f"Failed to save profile: {e}")
            return False

    def load(self, game_key: str, profile_name: str = "best") -> dict:
        """
        Load a saved profile for a game.
        Returns the settings dict or empty dict if not found.
        """
        row = self.db.fetchone("""
            SELECT * FROM game_profiles
            WHERE game_key = ? AND profile_name = ?
        """, (game_key, profile_name))

        if not row:
            logger.info(f"No profile found: {game_key}/{profile_name}")
            return {}

        row["settings"] = json.loads(row["settings_json"])
        logger.info(f"Profile loaded: {game_key}/{profile_name}")
        print(f"[GameProfiles] Loaded: {game_key} → {profile_name}")
        return row

    def get_best(self, game_key: str) -> dict:
        """Get the highest scoring profile for a game."""
        row = self.db.fetchone("""
            SELECT * FROM game_profiles
            WHERE game_key = ?
            ORDER BY pareto_score DESC
            LIMIT 1
        """, (game_key,))

        if not row:
            return {}

        row["settings"] = json.loads(row["settings_json"])
        return row

    def list_profiles(self, game_key: str) -> list:
        """List all saved profiles for a game."""
        rows = self.db.fetchall("""
            SELECT profile_name, fps_avg, iq_score, pareto_score, updated_at
            FROM game_profiles
            WHERE game_key = ?
            ORDER BY pareto_score DESC
        """, (game_key,))
        return rows

    def delete(self, game_key: str, profile_name: str) -> bool:
        """Delete a specific profile."""
        self.db.execute("""
            DELETE FROM game_profiles
            WHERE game_key = ? AND profile_name = ?
        """, (game_key, profile_name))
        logger.info(f"Profile deleted: {game_key}/{profile_name}")
        return True


# ── Quick test ───────────────────────────────────────────────
if __name__ == "__main__":
    import sys
    sys.path.insert(0, ".")
    from memory.db import Database

    db       = Database()
    profiles = GameProfiles(db)

    print("Saving test profile...")
    profiles.save(
        game_key="cyberpunk2077",
        profile_name="best",
        settings={"shadow_quality": "Medium", "dlss_mode": "Performance"},
        fps_avg=98.5,
        iq_score=0.88,
        pareto_score=0.76
    )

    print("\nLoading best profile...")
    profile = profiles.get_best("cyberpunk2077")
    if profile:
        print(f"  Game:     {profile['game_key']}")
        print(f"  Name:     {profile['profile_name']}")
        print(f"  FPS:      {profile['fps_avg']}")
        print(f"  IQ:       {profile['iq_score']}")
        print(f"  Score:    {profile['pareto_score']}")
        print(f"  Settings: {profile['settings']}")

    print("\nAll profiles for cyberpunk2077:")
    for p in profiles.list_profiles("cyberpunk2077"):
        print(f"  {p['profile_name']} — score: {p['pareto_score']}")

    db.close()
