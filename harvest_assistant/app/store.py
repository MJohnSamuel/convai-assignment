"""SQLite persistence for sessions and per-turn runtime metadata.

Owner: Member 4 (platform: persistence, interfaces, observability).

Two tables:
  * sessions(session_id, state_json, created_at, updated_at)
      one row per conversation; the full DialogueState as JSON, so a
      session can resume in any process (CLI or Streamlit).
  * turns(...)
      one row per user turn: text, reply, intent, NLU source, latency and
      tokens. This is the "flight recorder" from Session 3, slide 17, and the
      source data for the evaluation metrics.
"""
from __future__ import annotations

import datetime as dt
import json
import sqlite3
import threading
import uuid
from pathlib import Path
from typing import Dict, List, Optional

from harvest_assistant import config
from harvest_assistant.dialogue.state import DialogueState

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    session_id TEXT PRIMARY KEY,
    state_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS turns (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    turn_no INTEGER NOT NULL,
    ts TEXT NOT NULL,
    user_text TEXT NOT NULL,
    bot_text TEXT NOT NULL,
    intent TEXT,
    nlu_source TEXT,
    events TEXT,
    plan_version INTEGER,
    nlu_latency_ms REAL,
    total_latency_ms REAL,
    prompt_tokens INTEGER,
    completion_tokens INTEGER,
    error TEXT,
    FOREIGN KEY(session_id) REFERENCES sessions(session_id)
);
CREATE INDEX IF NOT EXISTS idx_turns_session ON turns(session_id);
"""


def _now() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


class SessionStore:
    def __init__(self, path: Optional[Path] = None):
        self.path = str(path or config.DB_PATH)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(SCHEMA)

    # ---------------------------------------------------------- sessions
    def new_session(self) -> DialogueState:
        state = DialogueState(session_id=uuid.uuid4().hex[:8])
        self.save(state)
        return state

    def load(self, session_id: str) -> Optional[DialogueState]:
        row = self._conn.execute("SELECT state_json FROM sessions WHERE session_id=?", (session_id,)).fetchone()
        return DialogueState.from_dict(json.loads(row["state_json"])) if row else None

    def load_or_create(self, session_id: Optional[str]) -> DialogueState:
        if session_id:
            st = self.load(session_id)
            if st:
                return st
            st = DialogueState(session_id=session_id)
            self.save(st)
            return st
        return self.new_session()

    def save(self, state: DialogueState) -> None:
        now = _now()
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO sessions(session_id, state_json, created_at, updated_at) VALUES(?,?,?,?) "
                "ON CONFLICT(session_id) DO UPDATE SET state_json=excluded.state_json, updated_at=excluded.updated_at",
                (state.session_id, json.dumps(state.to_dict(), default=str), now, now),
            )

    def list_sessions(self, limit: int = 20) -> List[Dict]:
        rows = self._conn.execute(
            "SELECT session_id, created_at, updated_at FROM sessions ORDER BY updated_at DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]

    # ------------------------------------------------------------- turns
    def log_turn(self, **kw) -> None:
        cols = ("session_id", "turn_no", "ts", "user_text", "bot_text", "intent", "nlu_source", "events",
                "plan_version", "nlu_latency_ms", "total_latency_ms", "prompt_tokens", "completion_tokens", "error")
        kw.setdefault("ts", _now())
        if isinstance(kw.get("events"), list):
            kw["events"] = ",".join(kw["events"])
        with self._lock, self._conn:
            self._conn.execute(
                f"INSERT INTO turns({','.join(cols)}) VALUES({','.join('?' * len(cols))})",
                tuple(kw.get(c) for c in cols),
            )

    def turns(self, session_id: str) -> List[Dict]:
        rows = self._conn.execute("SELECT * FROM turns WHERE session_id=? ORDER BY id", (session_id,)).fetchall()
        return [dict(r) for r in rows]

    def close(self) -> None:
        self._conn.close()
