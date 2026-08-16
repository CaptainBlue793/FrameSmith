# ============================================================
#  DATABASE
#  SQLite connection manager and schema creator.
#  All other memory files use this as their base.
# ============================================================

import sqlite3
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


class Database:

    def __init__(self, db_path: str = "data/optimizer.db"):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = None
        self._initialize_schema()

    def connect(self) -> sqlite3.Connection:
        """Get a database connection."""
        if self._conn is None:
            self._conn = sqlite3.connect(
                str(self.db_path),
                check_same_thread=False
            )
            self._conn.row_factory = sqlite3.Row
        return self._conn

    def _initialize_schema(self):
        """Create all tables if they don't exist yet."""
        conn = self.connect()
        cursor = conn.cursor()

        # ── Trials table ──────────────────────────────────────
        # Every setting combination the agent tries gets logged here
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS trials (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id      TEXT    NOT NULL,
                game_key        TEXT    NOT NULL,
                settings_json   TEXT    NOT NULL,
                fps_avg         REAL,
                fps_1pct_low    REAL,
                fps_min         REAL,
                fps_max         REAL,
                frame_time_ms   REAL,
                iq_score        REAL,
                gpu_temp_c      REAL,
                gpu_power_w     REAL,
                pareto_score    REAL,
                is_pareto_front INTEGER DEFAULT 0,
                timestamp       REAL    NOT NULL
            )
        """)

        # ── Game profiles table ───────────────────────────────
        # Best known settings per game — persists across sessions
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS game_profiles (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                game_key        TEXT    NOT NULL,
                profile_name    TEXT    NOT NULL,
                settings_json   TEXT    NOT NULL,
                fps_avg         REAL,
                iq_score        REAL,
                pareto_score    REAL,
                created_at      REAL    NOT NULL,
                updated_at      REAL    NOT NULL,
                UNIQUE(game_key, profile_name)
            )
        """)

        # ── Sessions table ────────────────────────────────────
        # Tracks each optimization run
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                id              TEXT    PRIMARY KEY,
                game_key        TEXT    NOT NULL,
                started_at      REAL    NOT NULL,
                ended_at        REAL,
                trial_count     INTEGER DEFAULT 0,
                best_score      REAL    DEFAULT 0,
                status          TEXT    DEFAULT 'running'
            )
        """)

        conn.commit()
        logger.info(f"Database initialized at: {self.db_path}")
        print(f"[Database] Ready at: {self.db_path}")

    def execute(self, query: str, params: tuple = ()) -> sqlite3.Cursor:
        """Execute a query and return the cursor."""
        conn = self.connect()
        cursor = conn.cursor()
        cursor.execute(query, params)
        conn.commit()
        return cursor

    def fetchall(self, query: str, params: tuple = ()) -> list:
        """Execute a query and return all rows."""
        conn = self.connect()
        cursor = conn.cursor()
        cursor.execute(query, params)
        return [dict(row) for row in cursor.fetchall()]

    def fetchone(self, query: str, params: tuple = ()) -> dict:
        """Execute a query and return one row."""
        conn = self.connect()
        cursor = conn.cursor()
        cursor.execute(query, params)
        row = cursor.fetchone()
        return dict(row) if row else None # type: ignore

    def close(self):
        """Close the database connection."""
        if self._conn:
            self._conn.close()
            self._conn = None
            logger.info("Database connection closed.")


# ── Quick test ───────────────────────────────────────────────
if __name__ == "__main__":
    db = Database(db_path="data/optimizer.db")
    print("\n--- Tables created successfully ---")
    tables = db.fetchall("SELECT name FROM sqlite_master WHERE type='table'")
    for t in tables:
        print(f"  {t['name']}")
    db.close()
