"""Memoria operacional (SQLite).

Armazena procedimentos, erros e estrategias para reaproveitamento.
Thread-safe o suficiente para uso local (conexao por operacao).
"""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path
from typing import Any, Optional

from .models import MemoryRecord


def _default_db() -> Path:
    base = Path.home() / ".local" / "share" / "jarvis"
    base.mkdir(parents=True, exist_ok=True)
    return base / "vision_memory.db"


class OperationalMemory:
    def __init__(self, db_path: Optional[str] = None):
        self.db_path = Path(db_path) if db_path else _default_db()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=10)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS memories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    kind TEXT NOT NULL,
                    key TEXT NOT NULL,
                    value TEXT NOT NULL,
                    success INTEGER,
                    meta_json TEXT,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    hits INTEGER NOT NULL DEFAULT 0
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_memories_kind_key ON memories(kind, key)"
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    goal TEXT NOT NULL,
                    status TEXT NOT NULL,
                    steps_json TEXT,
                    summary TEXT,
                    created_at REAL NOT NULL,
                    finished_at REAL
                )
                """
            )
            conn.commit()

    def remember(self, record: MemoryRecord) -> int:
        now = time.time()
        meta_json = json.dumps(record.meta or {}, ensure_ascii=False)
        success = None if record.success is None else int(bool(record.success))
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO memories(kind, key, value, success, meta_json, created_at, updated_at, hits)
                VALUES (?, ?, ?, ?, ?, ?, ?, 0)
                """,
                (record.kind, record.key, record.value, success, meta_json, now, now),
            )
            conn.commit()
            return int(cur.lastrowid)

    def upsert_strategy(self, key: str, value: str, success: Optional[bool] = None, meta: Optional[dict] = None) -> None:
        now = time.time()
        meta_json = json.dumps(meta or {}, ensure_ascii=False)
        success_i = None if success is None else int(bool(success))
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id, hits FROM memories WHERE kind='strategy' AND key=? ORDER BY id DESC LIMIT 1",
                (key,),
            ).fetchone()
            if row:
                conn.execute(
                    """
                    UPDATE memories SET value=?, success=?, meta_json=?, updated_at=?, hits=hits+1
                    WHERE id=?
                    """,
                    (value, success_i, meta_json, now, int(row["id"])),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO memories(kind, key, value, success, meta_json, created_at, updated_at, hits)
                    VALUES ('strategy', ?, ?, ?, ?, ?, ?, 1)
                    """,
                    (key, value, success_i, meta_json, now, now),
                )
            conn.commit()

    def record_error(self, key: str, error: str, meta: Optional[dict] = None) -> int:
        return self.remember(MemoryRecord(kind="error", key=key, value=error, success=False, meta=meta or {}))

    def record_procedure(self, key: str, procedure: str, success: bool = True, meta: Optional[dict] = None) -> int:
        return self.remember(
            MemoryRecord(kind="procedure", key=key, value=procedure, success=success, meta=meta or {})
        )

    def recall(self, query: str = "", kind: Optional[str] = None, limit: int = 10) -> list[dict[str, Any]]:
        q = f"%{query.strip()}%" if query else "%"
        with self._connect() as conn:
            if kind:
                rows = conn.execute(
                    """
                    SELECT * FROM memories
                    WHERE kind=? AND (key LIKE ? OR value LIKE ?)
                    ORDER BY updated_at DESC LIMIT ?
                    """,
                    (kind, q, q, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT * FROM memories
                    WHERE key LIKE ? OR value LIKE ?
                    ORDER BY updated_at DESC LIMIT ?
                    """,
                    (q, q, limit),
                ).fetchall()
        return [self._row_to_dict(r) for r in rows]

    def best_strategies(self, key: str, limit: int = 5) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM memories
                WHERE kind='strategy' AND key=?
                ORDER BY COALESCE(success, 0) DESC, hits DESC, updated_at DESC
                LIMIT ?
                """,
                (key, limit),
            ).fetchall()
        return [self._row_to_dict(r) for r in rows]

    def recent_errors(self, key: str = "", limit: int = 5) -> list[dict[str, Any]]:
        return self.recall(query=key, kind="error", limit=limit)

    def start_run(self, goal: str) -> int:
        now = time.time()
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO runs(goal, status, steps_json, summary, created_at) VALUES (?, 'running', '[]', '', ?)",
                (goal, now),
            )
            conn.commit()
            return int(cur.lastrowid)

    def finish_run(self, run_id: int, status: str, steps: list[dict[str, Any]], summary: str = "") -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE runs SET status=?, steps_json=?, summary=?, finished_at=? WHERE id=?",
                (status, json.dumps(steps, ensure_ascii=False), summary, time.time(), run_id),
            )
            conn.commit()

    def list_runs(self, limit: int = 10) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM runs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            try:
                d["steps"] = json.loads(d.get("steps_json") or "[]")
            except Exception:
                d["steps"] = []
            out.append(d)
        return out

    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        try:
            d["meta"] = json.loads(d.get("meta_json") or "{}")
        except Exception:
            d["meta"] = {}
        return d
