"""Local event memory with SQLite full-text search. Disabled by default."""

from __future__ import annotations

import json
import os
import sqlite3
import threading
from functools import wraps
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional


def _locked(fn):
    """One SQLite connection is shared with the app's safety/mode threads."""

    @wraps(fn)
    def wrapped(self, *args, **kwargs):
        with self._lock:
            return fn(self, *args, **kwargs)

    return wrapped


STOPWORDS = {
    "the", "a", "an", "is", "are", "was", "were", "where", "what", "who", "when",
    "why", "how", "which", "i", "my", "me", "you", "your", "it", "this", "that",
    "to", "of", "in", "on", "for", "and", "or", "do", "does", "did", "about", "please",
}


@dataclass(frozen=True)
class MemoryHit:
    id: int
    ts: str
    kind: str
    lang: str
    text: str
    location: Optional[str]
    meta: Optional[str]
    score: Optional[float] = None

    def as_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id, "ts": self.ts, "kind": self.kind, "lang": self.lang,
            "text": self.text, "location": self.location, "meta": self.meta,
            "score": self.score,
        }


class MemoryStore:
    """Stores only what the config allows. No cloud upload, no telemetry."""

    def __init__(self, cfg: Dict[str, Any], log: Any = None) -> None:
        self.cfg = cfg
        self.log = log
        section = cfg.get("memory", {}) or {}
        self.enabled = bool(section.get("enabled", False))
        self.top_k = max(1, int(section.get("top_k", 5)))
        configured = section.get("db_path")
        if configured:
            self.path = Path(str(configured))
        else:
            data_dir = Path(str(cfg.get("paths", {}).get("data_dir", "/var/lib/eduvision")))
            self.path = data_dir / "memory.sqlite"
        self._fts = False
        self._conn: Optional[sqlite3.Connection] = None
        self._lock = threading.RLock()
        if self.enabled:
            self._connect()

    @_locked
    def _connect(self) -> None:
        if self._conn is not None:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.path), check_same_thread=False)
        try:
            os.chmod(self.path, 0o600)
        except OSError:
            pass
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS events ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, kind TEXT NOT NULL, "
            "lang TEXT, text TEXT NOT NULL, location TEXT, meta TEXT)"
        )
        self._conn.execute("CREATE INDEX IF NOT EXISTS idx_events_kind ON events(kind)")
        try:
            self._conn.execute(
                "CREATE VIRTUAL TABLE IF NOT EXISTS events_fts "
                "USING fts5(text, content='events', content_rowid='id')"
            )
            self._conn.execute(
                "CREATE TRIGGER IF NOT EXISTS events_ai AFTER INSERT ON events BEGIN "
                "INSERT INTO events_fts(rowid, text) VALUES (new.id, new.text); END"
            )
            self._conn.execute(
                "CREATE TRIGGER IF NOT EXISTS events_ad AFTER DELETE ON events BEGIN "
                "INSERT INTO events_fts(events_fts, rowid, text) VALUES('delete', old.id, old.text); END"
            )
            self._fts = True
        except sqlite3.Error as exc:
            # Some SQLite builds omit FTS5. Fall back to LIKE, never crash.
            self._fts = False
            if self.log:
                self.log.warning("SQLite FTS5 unavailable (%s); using substring search", exc)
        self._conn.commit()

    @property
    def fts_available(self) -> bool:
        return self._fts

    @_locked
    def add(
        self,
        kind: str,
        text: str,
        lang: str = "",
        location: Any = None,
        meta: Any = None,
    ) -> bool:
        if not self.enabled or not text:
            return False
        self._connect()
        assert self._conn is not None
        ts = datetime.now(timezone.utc).isoformat()
        try:
            self._conn.execute(
                "INSERT INTO events(ts, kind, lang, text, location, meta) VALUES (?,?,?,?,?,?)",
                (ts, str(kind), str(lang), str(text)[:8000], self._json(location), self._json(meta)),
            )
            self._prune()
            self._conn.commit()
            return True
        except sqlite3.Error as exc:
            if self.log:
                self.log.warning("Could not store memory event: %s", exc)
            return False

    @_locked
    def _prune(self) -> None:
        retain = int((self.cfg.get("memory", {}) or {}).get("retain_days", 90))
        if retain <= 0 or self._conn is None:
            return
        cutoff = (datetime.now(timezone.utc) - timedelta(days=retain)).isoformat()
        self._conn.execute("DELETE FROM events WHERE ts < ?", (cutoff,))

    @_locked
    def search(self, query: str, limit: Optional[int] = None) -> List[MemoryHit]:
        if not self.enabled or not query.strip() or self._conn is None:
            return []
        limit = int(limit or self.top_k)
        tokens = []
        for part in query.split():
            token = part.strip('"').strip("'?.,!:").casefold()
            if not token or token in STOPWORDS or (len(token) < 3 and token.isascii()):
                continue
            tokens.append(token)
        if not tokens:
            return []
        if self._fts:
            expression = " AND ".join('"' + t.replace('"', '""') + '"' for t in tokens)
            try:
                rows = self._conn.execute(
                    "SELECT e.id, e.ts, e.kind, e.lang, e.text, e.location, e.meta, bm25(events_fts) AS score "
                    "FROM events_fts f JOIN events e ON e.id = f.rowid "
                    "WHERE events_fts MATCH ? ORDER BY score LIMIT ?",
                    (expression, limit),
                ).fetchall()
                return [MemoryHit(*row) for row in rows]
            except sqlite3.Error as exc:
                if self.log:
                    self.log.warning("FTS query failed (%s); using substring search", exc)
        clauses = " AND ".join("text LIKE ?" for _ in tokens)
        rows = self._conn.execute(
            f"SELECT id, ts, kind, lang, text, location, meta, NULL FROM events "
            f"WHERE {clauses} ORDER BY id DESC LIMIT ?",
            tuple(f"%{t}%" for t in tokens) + (limit,),
        ).fetchall()
        return [MemoryHit(*row) for row in rows]

    @_locked
    def recent(self, limit: int = 10) -> List[MemoryHit]:
        if not self.enabled or self._conn is None:
            return []
        rows = self._conn.execute(
            "SELECT id, ts, kind, lang, text, location, meta, NULL FROM events ORDER BY id DESC LIMIT ?",
            (int(limit),),
        ).fetchall()
        return [MemoryHit(*row) for row in rows]

    @_locked
    def stats(self) -> Dict[str, Any]:
        if not self.enabled or self._conn is None:
            return {"enabled": False, "count": 0, "fts_available": False, "db_path": str(self.path)}
        count = self._conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]
        kinds = dict(self._conn.execute("SELECT kind, COUNT(*) FROM events GROUP BY kind").fetchall())
        return {
            "enabled": True, "count": count, "by_kind": kinds,
            "fts_available": self._fts, "db_path": str(self.path),
        }

    @_locked
    def clear(self, confirm: bool = False) -> bool:
        if not confirm:
            return False
        if not self.enabled or self._conn is None:
            return False
        self._conn.execute("DELETE FROM events")
        self._conn.commit()
        return True

    @_locked
    def export_json(self, path: str) -> bool:
        if not self.enabled or self._conn is None:
            return False
        rows = self._conn.execute(
            "SELECT id, ts, kind, lang, text, location, meta FROM events ORDER BY id"
        ).fetchall()
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps([MemoryHit(*row, None).as_dict() for row in rows], indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        return True

    @_locked
    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    @staticmethod
    def _json(value: Any) -> Optional[str]:
        if value is None:
            return None
        return json.dumps(value, ensure_ascii=False, default=str)
