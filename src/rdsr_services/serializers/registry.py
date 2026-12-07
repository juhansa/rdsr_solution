"""Registry for modality-specific export serializers."""

from __future__ import annotations

from rdsr_domain.modalities import CTIrradiationEvent
from rdsr_domain.report import DoseReport

from .modalities.ct import CTExportSerializer


class SerializationRegistry:
	"""Resolve modality-aware serializers for reports and events.

	Notes
	-----
	The registry maps modality identifiers such as ``CT`` to serializer
	objects that know how to add modality-specific fields to generic export
	payloads. It can also fall back to CT serialization heuristics when a
	report or event is recognizably CT-specific.
	"""

	def __init__(self):
		"""Create a registry with the built-in modality serializers."""
		self._serializers = {
			"CT": CTExportSerializer(),
		}

	def serializer_for_report(self, report: DoseReport):
		"""Return the serializer best suited for a report.

		Parameters
		----------
		report:
			Parsed report whose modality determines the serializer choice.

		Returns
		-------
		object | None
			Serializer capable of enriching report payloads, or ``None`` when no
			modality-specific serializer applies. CT is chosen as a fallback when
			``report.total_dlp`` is populated even if ``report.modality`` is unset.
		"""
		if report.modality:
			serializer = self._serializers.get(report.modality.upper())
			if serializer is not None:
				return serializer
		if report.total_dlp is not None:
			return self._serializers["CT"]
		return None

	def serializer_for_event(self, event: object, modality: str | None = None):
		"""Return the serializer best suited for an event.

		Parameters
		----------
		event:
			Irradiation event object to serialize.
		modality:
			Optional modality hint from the parent report. When omitted, the
			registry falls back to event-type inspection.

		Returns
		-------
		object | None
			Serializer capable of enriching event payloads, or ``None`` when no
			modality-specific serializer applies.
		"""
		if modality:
			serializer = self._serializers.get(modality.upper())
			if serializer is not None:
				return serializer
		if isinstance(event, CTIrradiationEvent):
			return self._serializers["CT"]
		return None
