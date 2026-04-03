from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional


@dataclass
class PollRecord:
    id: int
    checked_at: str
    url: str
    available: bool
    price: Optional[str]
    reasoning: str
    details: Optional[str]


class StateManager:
    def __init__(self, db_path: str = "data/state.db") -> None:
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._create_schema()

    def _create_schema(self) -> None:
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS polls (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                checked_at  TEXT NOT NULL,
                url         TEXT NOT NULL,
                available   INTEGER NOT NULL,
                price       TEXT,
                reasoning   TEXT NOT NULL,
                details     TEXT
            )
            """
        )
        self._conn.commit()

    def record(
        self,
        url: str,
        available: bool,
        reasoning: str,
        price: Optional[str] = None,
        details: Optional[str] = None,
    ) -> None:
        self._conn.execute(
            """
            INSERT INTO polls (checked_at, url, available, price, reasoning, details)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (datetime.utcnow().isoformat(), url, int(available), price, reasoning, details),
        )
        self._conn.commit()

    def last_record(self, url: str) -> Optional[PollRecord]:
        row = self._conn.execute(
            "SELECT * FROM polls WHERE url = ? ORDER BY id DESC LIMIT 1", (url,)
        ).fetchone()
        if row is None:
            return None
        return PollRecord(*row)

    def was_previously_available(self, url: str) -> bool:
        rec = self.last_record(url)
        return rec is not None and bool(rec.available)

    def close(self) -> None:
        self._conn.close()
