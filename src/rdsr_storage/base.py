"""Shared SQLite repository primitives."""

from __future__ import annotations

from contextlib import closing
from pathlib import Path

from .db.engine import connect_sqlite
from .db.schema import SCHEMA_STATEMENTS


class SQLiteRepositoryBase:
	"""Shared base class for SQLite-backed repositories.

	Parameters
	----------
	database_path:
		Path to the SQLite database file managed by the repository.
	"""

	def __init__(self, database_path: str | Path):
		"""Bind the repository to a SQLite database path."""
		self.database_path = Path(database_path)

	def initialize(self) -> None:
		"""Ensure the SQLite schema exists before reads or writes."""
		with closing(connect_sqlite(self.database_path)) as connection:
			for statement in SCHEMA_STATEMENTS:
				connection.execute(statement)
			connection.commit()
