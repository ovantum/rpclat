'''SQLite storage for probe runs.'''

from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA = '''
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT NOT NULL,
    samples INTEGER NOT NULL,
    best_block INTEGER
);
CREATE TABLE IF NOT EXISTS measurements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL REFERENCES runs(id),
    endpoint TEXT NOT NULL,
    url TEXT NOT NULL,
    ok INTEGER NOT NULL,
    latency_ms REAL,
    block INTEGER
);
'''


def connect(path):
    db_path = Path(path)
    if str(db_path.parent) not in ('', '.'):
        db_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(db_path))
    connection.executescript(SCHEMA)
    return connection


def save_run(connection, summary, samples, started_at):
    cursor = connection.execute(
        'INSERT INTO runs (started_at, samples, best_block) VALUES (?, ?, ?)',
        (started_at, samples, summary['best_block']),
    )
    run_id = cursor.lastrowid
    rows = [
        (run_id, row['name'], row['url'], 1 if row['ok'] else 0,
         row['p50_ms'], row['head'])
        for row in summary['endpoints']
    ]
    connection.executemany(
        'INSERT INTO measurements (run_id, endpoint, url, ok, latency_ms, block)'
        ' VALUES (?, ?, ?, ?, ?, ?)',
        rows,
    )
    connection.commit()
    return run_id


def latest_runs(connection, limit=5):
    cursor = connection.execute(
        'SELECT id, started_at, samples, best_block FROM runs ORDER BY id DESC LIMIT ?',
        (limit,),
    )
    return cursor.fetchall()
