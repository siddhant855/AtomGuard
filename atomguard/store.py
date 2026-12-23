"""Small local SQLite repository. Samples are immutable; imported calls are removable."""

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from datetime import datetime, timezone
from uuid import uuid4

from .trace import Trace, normalize

ROOT = Path(__file__).resolve().parent


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.db() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS calls(id TEXT PRIMARY KEY, data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS runs(
                  id TEXT PRIMARY KEY, call_id TEXT NOT NULL REFERENCES calls(id) ON DELETE CASCADE,
                  data TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS by_call ON runs(call_id);
            """)
            for file in sorted((ROOT / "samples").glob("*.json")):
                trace = normalize(
                    json.loads(file.read_text(encoding="utf-8")),
                    source="sample",
                    sample_id=file.stem,
                )
                db.execute(
                    "INSERT OR IGNORE INTO calls VALUES(?,?)",
                    (trace.id, trace.model_dump_json()),
                )

    @contextmanager
    def db(self):
        conn = sqlite3.connect(self.path, timeout=8)
        try:
            conn.execute("PRAGMA foreign_keys=ON")
            with conn:
                yield conn
        finally:
            conn.close()

    def add(self, trace):
        with self.db() as db:
            db.execute(
                "INSERT INTO calls VALUES(?,?)", (trace.id, trace.model_dump_json())
            )

    def calls(self):
        with self.db() as db:
            return [
                Trace.model_validate_json(r[0])
                for r in db.execute("SELECT data FROM calls ORDER BY rowid DESC")
            ]

    def call(self, key):
        with self.db() as db:
            row = db.execute("SELECT data FROM calls WHERE id=?", (key,)).fetchone()
            if not row:
                raise KeyError("Unknown call.")
            return Trace.model_validate_json(row[0])

    def delete(self, key):
        if self.call(key).source == "sample":
            raise ValueError("Built-in examples are read-only.")
        with self.db() as db:
            db.execute("DELETE FROM calls WHERE id=?", (key,))

    def save(self, trace, finding, patch, suite):
        run = dict(
            id=uuid4().hex,
            call_id=trace.id,
            external_id=trace.external_id,
            title=trace.title,
            created=datetime.now(timezone.utc).isoformat(),
            finding=finding,
            patch=patch,
            **suite,
        )
        with self.db() as db:
            db.execute(
                "INSERT INTO runs VALUES (?,?,?)",
                (run["id"], trace.id, json.dumps(run)),
            )
        return run

    def runs(self, call_id=None):
        with self.db() as db:
            sql = (
                "SELECT data FROM runs"
                + (" WHERE call_id=?" if call_id else "")
                + " ORDER BY rowid DESC"
            )
            return [
                json.loads(r[0]) for r in db.execute(sql, (call_id,) if call_id else ())
            ]
