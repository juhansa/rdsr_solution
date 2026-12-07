"""Database engine configuration."""

from __future__ import annotations

import sqlite3
from pathlib import Path


def connect_sqlite(path: str | Path) -> sqlite3.Connection:
	"""Open a SQLite database connection for the given path."""
	database_path = Path(path)
	database_path.parent.mkdir(parents=True, exist_ok=True)
	connection = sqlite3.connect(database_path)
	connection.execute("PRAGMA foreign_keys = ON")
	connection.row_factory = sqlite3.Row
	return connection
