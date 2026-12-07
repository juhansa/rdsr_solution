"""Foundational data models for PACS query and retrieval."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SeriesRef:
	"""Stable series identifier produced by query and consumed by retrieval.

	The study and series instance UIDs are the retrieval keys. Additional
	optional metadata is carried through query results for downstream display or
	filtering without affecting retrieval behavior.
	"""

	study_uid: str
	series_uid: str
	study_description: str | None = None
	series_description: str | None = None
	station_name: str | None = None