"""SQLite log of one confirmed plate pass."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path


class Database:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.path)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS passes (
                id INTEGER PRIMARY KEY,
                plate TEXT NOT NULL,
                track_id INTEGER,
                vote_count INTEGER,
                vote_total INTEGER,
                seen_at TEXT NOT NULL,
                clip_path TEXT,
                snapshot_path TEXT,
                camera TEXT
            )
            """
        )
        columns = {row[1] for row in self._conn.execute("PRAGMA table_info(passes)")}
        if "camera" not in columns:
            self._conn.execute("ALTER TABLE passes ADD COLUMN camera TEXT")
        self._conn.commit()

    def insert(
        self,
        plate: str,
        track_id: int | None,
        vote_count: int,
        vote_total: int,
        clip_path: str,
        snapshot_path: str,
        seen_at: str | None = None,
        camera: str = "",
    ) -> int:
        created = seen_at or datetime.now(timezone.utc).isoformat(timespec="seconds")
        cursor = self._conn.execute(
            """
            INSERT INTO passes (
                plate, track_id, vote_count, vote_total, seen_at, clip_path, snapshot_path, camera
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (plate, track_id, vote_count, vote_total, created, clip_path, snapshot_path, camera),
        )
        self._conn.commit()
        return int(cursor.lastrowid)

    def recent(self, limit: int = 50, plate: str = "") -> list[dict]:
        query = plate.strip().upper()
        if query:
            rows = self._conn.execute(
                """
                SELECT * FROM passes
                WHERE plate LIKE ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (f"%{query}%", limit),
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM passes ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def get(self, row_id: int) -> dict | None:
        row = self._conn.execute("SELECT * FROM passes WHERE id = ?", (row_id,)).fetchone()
        return dict(row) if row else None

    def close(self) -> None:
        self._conn.close()
