"""本地 SQLite 持久化：安装记录。"""

from __future__ import annotations

import sqlite3
import threading
import time
from pathlib import Path

from .config import DB_PATH

_SCHEMA = """
CREATE TABLE IF NOT EXISTS records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    name TEXT,
    pkg_id TEXT,
    source TEXT,
    version TEXT,
    action TEXT,
    status TEXT,
    message TEXT
);
CREATE INDEX IF NOT EXISTS idx_records_ts ON records(ts DESC);
"""


class Database:
    def __init__(self, path: Path = DB_PATH):
        self.path = Path(path)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.executescript(_SCHEMA)
            try:
                self._conn.execute("PRAGMA journal_mode=WAL")
            except sqlite3.Error:
                pass
            self._conn.commit()

    def add_record(
        self,
        name: str,
        pkg_id: str,
        source: str,
        version: str,
        action: str,
        status: str,
        message: str = "",
    ) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO records (ts, name, pkg_id, source, version, action, status, message)"
                " VALUES (?,?,?,?,?,?,?,?)",
                (time.time(), name, pkg_id, source, version, action, status, message),
            )
            self._conn.commit()

    def records(self, limit: int = 300) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT ts, name, pkg_id, source, version, action, status, message"
                " FROM records ORDER BY ts DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def clear_records(self) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM records")
            self._conn.commit()

    def stats(self) -> dict:
        with self._lock:
            row = self._conn.execute(
                "SELECT COUNT(*) AS total,"
                " SUM(CASE WHEN status='success' THEN 1 ELSE 0 END) AS ok,"
                " SUM(CASE WHEN status='failed' THEN 1 ELSE 0 END) AS failed"
                " FROM records"
            ).fetchone()
        return {
            "total": row["total"] or 0,
            "success": row["ok"] or 0,
            "failed": row["failed"] or 0,
        }

    def close(self) -> None:
        with self._lock:
            try:
                self._conn.close()
            except Exception:
                pass