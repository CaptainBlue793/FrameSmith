# ============================================================
#  SESSION STORE
#  Tracks the current optimization session.
#  Each time the agent starts a new run it creates a session.
#  Sessions store progress, trial count, and best score so far.
# ============================================================

import time
import uuid
import logging
from .db import Database

logger = logging.getLogger(__name__)


class SessionStore:

    def __init__(self, db: Database):
        self.db         = db
        self.session_id = None
        self.game_key   = None
        self._started   = False

    # ── Session lifecycle ─────────────────────────────────────

    def start(self, game_key: str) -> str:
        """
        Start a new optimization session.
        Returns the session ID.
        """
        self.session_id = str(uuid.uuid4())[:8]   # short readable ID
        self.game_key   = game_key
        self._started   = True

        self.db.execute("""
            INSERT INTO sessions (id, game_key, started_at, status)
            VALUES (?, ?, ?, 'running')
        """, (self.session_id, game_key, time.time()))

        logger.info(f"Session started: {self.session_id} for {game_key}")
        print(f"[SessionStore] Session started: {self.session_id} — game: {game_key}")
        return self.session_id

    def end(self, best_score: float = 0.0):
        """Mark the current session as completed."""
        if not self.session_id:
            return

        self.db.execute("""
            UPDATE sessions
            SET ended_at = ?, best_score = ?, status = 'completed'
            WHERE id = ?
        """, (time.time(), best_score, self.session_id))

        logger.info(f"Session ended: {self.session_id} — best score: {best_score:.3f}")
        print(f"[SessionStore] Session {self.session_id} completed — "
              f"best score: {best_score:.3f}")

    def update_progress(self, trial_count: int, best_score: float):
        """Update trial count and best score during the session."""
        if not self.session_id:
            return

        self.db.execute("""
            UPDATE sessions
            SET trial_count = ?, best_score = ?
            WHERE id = ?
        """, (trial_count, best_score, self.session_id))

    # ── Getters ───────────────────────────────────────────────

    def get_current(self) -> dict:
        """Get the current session info."""
        if not self.session_id:
            return {}
        return self.db.fetchone("""
            SELECT * FROM sessions WHERE id = ?
        """, (self.session_id,)) or {}

    def get_history(self, game_key: str = None) -> list: # type: ignore
        """Get all past sessions, optionally filtered by game."""
        if game_key:
            return self.db.fetchall("""
                SELECT * FROM sessions
                WHERE game_key = ?
                ORDER BY started_at DESC
            """, (game_key,))
        return self.db.fetchall("""
            SELECT * FROM sessions
            ORDER BY started_at DESC
        """)

    def get_id(self) -> str:
        """Return current session ID."""
        return self.session_id # type: ignore

    def is_active(self) -> bool:
        """Check if a session is currently running."""
        return self._started and self.session_id is not None


# ── Quick test ───────────────────────────────────────────────
if __name__ == "__main__":
    import sys
    sys.path.insert(0, ".")
    from memory.db import Database

    db      = Database()
    session = SessionStore(db)

    print("Starting a session...")
    sid = session.start("cyberpunk2077")

    print(f"\nSession ID: {sid}")
    print(f"Is active: {session.is_active()}")

    session.update_progress(trial_count=5, best_score=0.72)

    print("\nCurrent session info:")
    info = session.get_current()
    for k, v in info.items():
        print(f"  {k}: {v}")

    session.end(best_score=0.89)

    print("\nSession history:")
    for s in session.get_history("cyberpunk2077"):
        print(f"  {s['id']} — trials: {s['trial_count']} "
              f"— best: {s['best_score']} — status: {s['status']}")

    db.close()
