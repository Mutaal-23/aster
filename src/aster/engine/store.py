"""SQLite store: messages, facts, journal, ledger, tasks, meta (D-006).

One file, WAL, versioned migrations. No ORM.
"""

from __future__ import annotations

import json
import re
import sqlite3
import time
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 3

MIGRATIONS: list[str] = [
    """
    CREATE TABLE IF NOT EXISTS messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        session_id TEXT NOT NULL,
        role TEXT NOT NULL,
        text TEXT NOT NULL,
        meta TEXT NOT NULL DEFAULT '{}',
        ts REAL NOT NULL
    );
    CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session_id, id);

    CREATE TABLE IF NOT EXISTS facts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        key TEXT NOT NULL,
        value TEXT NOT NULL,
        source TEXT NOT NULL DEFAULT 'owner',
        ts REAL NOT NULL,
        retired_at REAL
    );
    CREATE INDEX IF NOT EXISTS idx_facts_key ON facts(key) WHERE retired_at IS NULL;

    CREATE TABLE IF NOT EXISTS journal (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        text TEXT NOT NULL,
        importance REAL NOT NULL DEFAULT 0.5,
        ts REAL NOT NULL
    );

    CREATE TABLE IF NOT EXISTS ledger (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        kind TEXT NOT NULL,
        detail TEXT NOT NULL,
        ts REAL NOT NULL
    );

    CREATE TABLE IF NOT EXISTS tasks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        goal TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'open',
        next_step TEXT NOT NULL DEFAULT '',
        updated_at REAL NOT NULL
    );

    CREATE TABLE IF NOT EXISTS meta (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    );
    """,
    # v2: keyword recall over the journal
    """
    CREATE VIRTUAL TABLE IF NOT EXISTS journal_fts USING fts5(
        text, content='journal', content_rowid='id'
    );
    CREATE TRIGGER IF NOT EXISTS journal_ai AFTER INSERT ON journal BEGIN
        INSERT INTO journal_fts(rowid, text) VALUES (new.id, new.text);
    END;
    CREATE TRIGGER IF NOT EXISTS journal_ad AFTER DELETE ON journal BEGIN
        INSERT INTO journal_fts(journal_fts, rowid, text) VALUES('delete', old.id, old.text);
    END;
    CREATE TRIGGER IF NOT EXISTS journal_au AFTER UPDATE ON journal BEGIN
        INSERT INTO journal_fts(journal_fts, rowid, text) VALUES('delete', old.id, old.text);
        INSERT INTO journal_fts(rowid, text) VALUES (new.id, new.text);
    END;
    """,
    # v3: per-turn spend, so quota is observable and capped
    """
    CREATE TABLE IF NOT EXISTS usage (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        ts REAL NOT NULL,
        model TEXT NOT NULL,
        input_tokens INTEGER NOT NULL DEFAULT 0,
        output_tokens INTEGER NOT NULL DEFAULT 0,
        cost REAL NOT NULL DEFAULT 0,
        source TEXT NOT NULL DEFAULT 'lane'
    );
    CREATE INDEX IF NOT EXISTS idx_usage_ts ON usage(ts);
    """,
]


class Store:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self._migrate()

    def _migrate(self) -> None:
        version = self.conn.execute("PRAGMA user_version").fetchone()[0]
        for index, script in enumerate(MIGRATIONS[version:], start=version + 1):
            with self.conn:
                self.conn.executescript(script)
                self.conn.execute(f"PRAGMA user_version={index}")

    def close(self) -> None:
        self.conn.close()

    # messages -------------------------------------------------------------
    def add_message(
        self, session_id: str, role: str, text: str, **meta: Any
    ) -> int:
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO messages(session_id, role, text, meta, ts) VALUES (?,?,?,?,?)",
                (session_id, role, text, json.dumps(meta), time.time()),
            )
        return int(cur.lastrowid)

    def recent_messages(self, session_id: str, limit: int = 12) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT role, text, ts FROM messages WHERE session_id=? ORDER BY id DESC LIMIT ?",
            (session_id, limit),
        ).fetchall()
        return [dict(r) for r in reversed(rows)]

    # facts ----------------------------------------------------------------
    def remember(self, key: str, value: str, source: str = "owner") -> None:
        """One current value per key: retire the previous (D-006)."""
        now = time.time()
        with self.conn:
            self.conn.execute(
                "UPDATE facts SET retired_at=? WHERE key=? AND retired_at IS NULL", (now, key)
            )
            self.conn.execute(
                "INSERT INTO facts(key, value, source, ts) VALUES (?,?,?,?)",
                (key, value, source, now),
            )

    def facts(self) -> dict[str, str]:
        rows = self.conn.execute(
            "SELECT key, value FROM facts WHERE retired_at IS NULL ORDER BY id"
        ).fetchall()
        return {r["key"]: r["value"] for r in rows}

    # journal --------------------------------------------------------------
    def journal(self, text: str, importance: float = 0.5) -> None:
        with self.conn:
            self.conn.execute(
                "INSERT INTO journal(text, importance, ts) VALUES (?,?,?)",
                (text, importance, time.time()),
            )

    def recall(self, query: str, limit: int = 5) -> list[str]:
        """Keyword recall over the journal. FTS5 first, LIKE as fallback."""
        terms = [t for t in re.split(r"\W+", query.lower()) if len(t) > 2][:8]
        if not terms:
            return []
        try:
            rows = self.conn.execute(
                "SELECT j.text FROM journal_fts f JOIN journal j ON j.id = f.rowid "
                "WHERE journal_fts MATCH ? ORDER BY rank LIMIT ?",
                (" OR ".join(terms), limit),
            ).fetchall()
        except sqlite3.OperationalError:
            rows = []
        if not rows:
            rows = self.conn.execute(
                "SELECT text FROM journal WHERE text LIKE ? ORDER BY id DESC LIMIT ?",
                (f"%{query.strip()}%", limit),
            ).fetchall()
        return [r["text"] for r in rows]

    # ledger ---------------------------------------------------------------
    def log(self, kind: str, detail: str) -> None:
        with self.conn:
            self.conn.execute(
                "INSERT INTO ledger(kind, detail, ts) VALUES (?,?,?)", (kind, detail, time.time())
            )

    def misses(self, limit: int = 10) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT kind, detail, ts FROM ledger WHERE kind='miss' ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]

    # tasks ----------------------------------------------------------------
    def add_task(self, goal: str, next_step: str = "") -> int:
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO tasks(goal, next_step, updated_at) VALUES (?,?,?)",
                (goal, next_step, time.time()),
            )
        return int(cur.lastrowid)

    def open_tasks(self) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT id, goal, status, next_step FROM tasks WHERE status='open' ORDER BY id"
        ).fetchall()
        return [dict(r) for r in rows]

    # usage ----------------------------------------------------------------
    def record_usage(
        self,
        model: str,
        input_tokens: int = 0,
        output_tokens: int = 0,
        cost: float = 0.0,
        source: str = "lane",
    ) -> None:
        with self.conn:
            self.conn.execute(
                "INSERT INTO usage(ts, model, input_tokens, output_tokens, cost, source) "
                "VALUES (?,?,?,?,?,?)",
                (time.time(), model, input_tokens, output_tokens, cost, source),
            )

    def spend_since(self, since: float) -> float:
        row = self.conn.execute(
            "SELECT COALESCE(SUM(cost), 0) AS total FROM usage WHERE ts >= ?", (since,)
        ).fetchone()
        return float(row["total"])

    def spend_today(self) -> float:
        start = time.mktime(time.localtime()[:3] + (0, 0, 0, 0, 0, -1))
        return self.spend_since(start)

    # meta -----------------------------------------------------------------
    def set_meta(self, key: str, value: str) -> None:
        with self.conn:
            self.conn.execute(
                "INSERT INTO meta(key, value) VALUES (?,?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, value),
            )

    def get_meta(self, key: str, default: str | None = None) -> str | None:
        row = self.conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default
