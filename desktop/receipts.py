"""Local import history. Commit only after successful delivery."""

import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path


@contextmanager
def open_receipts(path: Path):
    with closing(sqlite3.connect(path)) as db:
        db.execute("create table if not exists done (name text primary key, capture text)")
        yield db


def has_file(db: sqlite3.Connection, name: str) -> bool:
    return db.execute("select 1 from done where name=?", (name,)).fetchone() is not None


def has_capture(db: sqlite3.Connection, key: str) -> bool:
    return db.execute("select 1 from done where capture=?", (key,)).fetchone() is not None


def record(db: sqlite3.Connection, name: str, key: str) -> None:
    with db:
        db.execute("insert into done values (?,?)", (name, key))
