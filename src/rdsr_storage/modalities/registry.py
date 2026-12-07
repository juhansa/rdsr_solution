"""Registry for modality-specific storage writers."""

from __future__ import annotations

from rdsr_domain.modalities import CTIrradiationEvent

from .ct import CTEventWriter


class ModalityStorageRegistry:
	def __init__(self):
		self._event_writers = {
			"CT": CTEventWriter(),
		}

	def event_writer_for(self, modality: str | None):
		if not modality:
			return None
		return self._event_writers.get(modality.upper())

	def event_writer_for_event(self, event: object, modality: str | None = None):
		writer = self.event_writer_for(modality)
		if writer is not None:
			return writer
		if isinstance(event, CTIrradiationEvent):
			return self._event_writers["CT"]
		return None

	def enrich_event_rows(self, database_path, rows: list[dict[str, object]]) -> list[dict[str, object]]:
		for writer in self._event_writers.values():
			if hasattr(writer, "enrich_event_rows"):
				rows = writer.enrich_event_rows(database_path, rows)
		return rows

	def enrich_report_rows(self, database_path, rows: list[dict[str, object]]) -> list[dict[str, object]]:
		for writer in self._event_writers.values():
			if hasattr(writer, "enrich_report_rows"):
				rows = writer.enrich_report_rows(database_path, rows)
		return rows
