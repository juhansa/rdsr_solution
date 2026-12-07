"""CT-specific export serialization helpers."""

from __future__ import annotations

from dataclasses import asdict

from rdsr_domain.modalities.ct import CTIrradiationEvent
from rdsr_domain.report import DoseReport


class CTExportSerializer:
	"""Add CT-specific fields to generic export payloads.

	Notes
	-----
	This serializer is used by :class:`rdsr_services.serializers.registry.SerializationRegistry`
	when a report or event belongs to the CT modality or can be inferred as CT.
	"""

	def enrich_report_payload(self, report: DoseReport, payload: dict[str, object]) -> dict[str, object]:
		"""Add CT report-level fields to a generic payload.

		Parameters
		----------
		report:
			Parsed CT dose report.
		payload:
			Existing generic export payload to extend.

		Returns
		-------
		dict[str, object]
			Payload including CT-specific report aggregates such as ``total_dlp``.
		"""
		payload["total_dlp"] = report.total_dlp
		return payload

	def enrich_event_payload(self, event: object, payload: dict[str, object]) -> dict[str, object]:
		"""Add CT event fields to a generic event payload when applicable.

		Parameters
		----------
		event:
			Event object that may be a :class:`CTIrradiationEvent`.
		payload:
			Existing generic event payload to extend.

		Returns
		-------
		dict[str, object]
			Payload updated with all CT event fields when ``event`` is a CT event;
			otherwise the original payload.
		"""
		if not isinstance(event, CTIrradiationEvent):
			return payload
		payload.update(asdict(event))
		return payload
