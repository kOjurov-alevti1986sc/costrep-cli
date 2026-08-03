'''SQLite storage and aggregation for token usage.'''

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


@dataclass(frozen=True)
class UsageRecord:
    day: str
    model: str
    input_tokens: int
    output_tokens: int


SCHEMA = '''
CREATE TABLE IF NOT EXISTS usage (
    day TEXT NOT NULL,
    model TEXT NOT NULL,
    input_tokens INTEGER NOT NULL,
    output_tokens INTEGER NOT NULL,
    PRIMARY KEY (day, model)
);
'''


def open_store(path: str | Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path))
    conn.execute('PRAGMA journal_mode=WAL')
    conn.executescript(SCHEMA)
    return conn


def add_usage(conn: sqlite3.Connection, records: Iterable[UsageRecord]) -> int:
    rows = [(r.day, r.model, r.input_tokens, r.output_tokens) for r in records]
    if not rows:
        return 0
    conn.executemany(
        '''
        INSERT INTO usage (day, model, input_tokens, output_tokens)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(day, model) DO UPDATE SET
            input_tokens = input_tokens + excluded.input_tokens,
            output_tokens = output_tokens + excluded.output_tokens
        ''',
        rows,
    )
    conn.commit()
    return len(rows)


def totals(conn: sqlite3.Connection, since: str | None = None) -> list[dict[str, object]]:
    query = 'SELECT day, model, input_tokens, output_tokens FROM usage'
    params: list[str] = []
    if since:
        query += ' WHERE day >= ?'
        params.append(since)
    query += ' ORDER BY day, model'
    return [
        {'day': day, 'model': model, 'input_tokens': inp, 'output_tokens': out}
        for day, model, inp, out in conn.execute(query, params)
    ]
