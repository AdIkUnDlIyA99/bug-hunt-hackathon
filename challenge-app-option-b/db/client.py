"""One lazily opened SQLite connection per process."""

import os
import sqlite3

from config import env

from db.migrate import init_schema

_singleton: sqlite3.Connection | None = None


def resolve_db_file() -> str:
    """Return the configured SQLite path, creating its parent directory."""
    file = env.database_file
    if file == ":memory:" or file.startswith("file:"):
        return file
    absolute = os.path.abspath(os.path.join(os.getcwd(), file))
    os.makedirs(os.path.dirname(absolute), exist_ok=True)
    return absolute


def open_db() -> sqlite3.Connection:
    """Open or reuse the process-wide SQLite connection."""
    global _singleton
    if _singleton is not None:
        return _singleton
    db = sqlite3.connect(resolve_db_file(), check_same_thread=False, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    init_schema(db)
    _singleton = db
    return db


def close_db() -> None:
    """Close the cached connection. The next open_db() starts fresh."""
    global _singleton
    if _singleton is not None:
        _singleton.close()
        _singleton = None


def reset_db_for_test() -> None:
    """Test helper: forget the cached connection so the next open starts fresh."""
    close_db()
