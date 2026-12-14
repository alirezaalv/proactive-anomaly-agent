"""Remember published insights so the same incident is not re-published every day.

Rule: an incident is a duplicate when the same metric, partner, market and channel is
already published and its action is not completed. Duplicates are counted (seen_count) instead.
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path


class Store:
    def __init__(self, path: str | Path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path))
        self.db.execute("""CREATE TABLE IF NOT EXISTS insights (
            stable_key TEXT PRIMARY KEY, incident_id TEXT, run_id TEXT, published INTEGER,
            action_status TEXT, seen_count INTEGER, first_seen TEXT, last_seen TEXT, insight_json TEXT)""")

    @staticmethod
    def key(inc: dict) -> str:
        return "|".join([inc["metric"], inc["partner"], inc["market"], inc["channel"]])

    def existing(self, inc: dict) -> dict | None:
        row = self.db.execute("SELECT incident_id, published, action_status, seen_count FROM insights WHERE stable_key=?",
                              (self.key(inc),)).fetchone()
        if not row:
            return None
        return dict(incident_id=row[0], published=bool(row[1]), action_status=row[2], seen_count=row[3])

    def is_duplicate(self, inc: dict) -> bool:
        e = self.existing(inc)
        return bool(e and e["published"] and e["action_status"] != "action_completed")

    def mark_seen(self, inc: dict, as_of: str) -> int:
        self.db.execute("UPDATE insights SET seen_count = seen_count + 1, last_seen=? WHERE stable_key=?",
                        (as_of, self.key(inc)))
        self.db.commit()
        return self.existing(inc)["seen_count"]

    def publish(self, inc: dict, insight: dict, run_id: str, as_of: str) -> None:
        self.db.execute("""INSERT INTO insights VALUES (?,?,?,?,?,?,?,?,?)
            ON CONFLICT(stable_key) DO UPDATE SET incident_id=excluded.incident_id, run_id=excluded.run_id,
            published=1, action_status='new', seen_count=1, last_seen=excluded.last_seen, insight_json=excluded.insight_json""",
                        (self.key(inc), inc["incident_id"], run_id, 1, "new", 1, as_of, as_of, json.dumps(insight)))
        self.db.commit()

    def set_action_status(self, inc: dict, status: str) -> None:
        self.db.execute("UPDATE insights SET action_status=? WHERE stable_key=?", (status, self.key(inc)))
        self.db.commit()
