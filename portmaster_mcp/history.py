"""Keeps the connections on disk, because Portmaster forgets them 10 minutes after they close."""

import msvcrt
import sqlite3
import time
from contextlib import closing
from pathlib import Path

from . import api

FILE = api.FOLDER / "history.db"
EVERY = 60  # seconds between two looks
GAP = 180  # a longer silence is shown as a time that was not recorded
KEEP_DAYS = 30
FIELDS = ("id", "started", "seen", "path", "name", "domain", "ip", "port", "owner", "country", "direction", "blocked", "reason")


def connect(file: Path | None = None) -> sqlite3.Connection:
    file = file or FILE
    file.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(file, timeout=15)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.execute(f"CREATE TABLE IF NOT EXISTS connections ({', '.join(FIELDS)}, PRIMARY KEY (id))")
    db.execute("CREATE INDEX IF NOT EXISTS by_time ON connections (seen)")
    db.execute("CREATE TABLE IF NOT EXISTS recorded (start INTEGER PRIMARY KEY, end INTEGER)")
    return db


def look(db: sqlite3.Connection, now: int) -> int:
    """One look at Portmaster. Browsers are never written to the disk."""
    last = db.execute("SELECT start, end FROM recorded ORDER BY start DESC LIMIT 1").fetchone()
    going_on = bool(last) and now - last["end"] <= GAP
    rows = api.connections()
    with db:
        db.executemany(
            f"INSERT OR REPLACE INTO connections VALUES ({', '.join('?' * len(FIELDS))})",
            [tuple(row[f] for f in FIELDS) for row in rows],
        )
        if going_on:
            db.execute("UPDATE recorded SET end = ? WHERE start = ?", (now, last["start"]))
        else:
            db.execute("INSERT INTO recorded VALUES (?, ?)", (now, now))
        limit = now - KEEP_DAYS * 86400
        db.execute("DELETE FROM connections WHERE seen < ?", (limit,))
        db.execute("DELETE FROM recorded WHERE end < ?", (limit,))
    return len(rows)


def record() -> None:
    """Runs until it is stopped. A second copy ends at once."""
    api.FOLDER.mkdir(parents=True, exist_ok=True)
    with open(api.FOLDER / "recorder.lock", "w") as lock:
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            raise SystemExit("The recorder is already running.") from None
        with closing(connect()) as db:
            while True:
                try:
                    look(db, int(time.time()))
                except (api.PortmasterError, sqlite3.OperationalError):
                    pass  # Portmaster is off or restarting: the gap shows in the answers
                time.sleep(EVERY)


def read(since: int, until: int) -> tuple[list[dict], list[tuple[int, int]]]:
    """The connections that were open at any time in a period, and the parts of it that were recorded."""
    with closing(connect()) as db:
        rows = [dict(r) for r in db.execute("SELECT * FROM connections WHERE seen >= ? AND started <= ? ORDER BY started", (since, until))]
        times = [(r["start"], r["end"]) for r in db.execute("SELECT * FROM recorded WHERE end >= ? AND start <= ? ORDER BY start", (since, until))]
    return rows, times


def extent() -> tuple[int | None, int | None, int]:
    """When the history begins, when the recorder last wrote, and how many connections there are."""
    with closing(connect()) as db:
        first, last = db.execute("SELECT MIN(start), MAX(end) FROM recorded").fetchone()
        return first, last, db.execute("SELECT COUNT(*) FROM connections").fetchone()[0]
