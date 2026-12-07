"""Generic report export serialization."""

from __future__ import annotations

from rdsr_domain.report import DoseReport

from .registry import SerializationRegistry


class ReportSerializer:
	"""Serialize processed reports into flat and nested export payloads.

	Parameters
	----------
	registry:
		Optional modality-aware serializer registry. When omitted, a default
		:class:`SerializationRegistry` instance is used.

	Notes
	-----
	This class provides the canonical export shape used by CSV, event CSV,
	and JSON outputs in :mod:`rdsr_services`. Source-path metadata stays on
	:class:`rdsr_services.processor.ProcessedReport` and is not embedded in the
	serialized JSON payloads.
	"""

	def __init__(self, registry: SerializationRegistry | None = None):
		"""Create a serializer for processed report exports.

		Parameters
		----------
		registry:
			Optional modality-aware serializer registry used to enrich report
			and event payloads with modality-specific fields.
		"""
		self.registry = registry or SerializationRegistry()

	@property
	def csv_fieldnames(self) -> list[str]:
		"""Return the default flattened report-level CSV columns.

		Returns
		-------
		list[str]
			Ordered base field names used for report-oriented CSV output.
		"""
		return [
			"parse_status",
			"patient_id",
			"patient_sex",
			"patient_age",
			"patient_age_years",
			"patient_weight",
			"patient_size",
			"study_uid",
			"study_description",
			"accession_number",
			"series_uid",
			"sop_instance_uid",
			"study_date",
			"study_time",
			"modality",
			"modality_parser",
			"device",
			"event_count",
			"warning_text",
		]

	def csv_fieldnames_for_rows(self, rows: list[dict[str, object]]) -> list[str]:
		"""Extend the default CSV header with any dynamic row keys.

		Parameters
		----------
		rows:
			Serialized rows that may include modality-specific columns.

		Returns
		-------
		list[str]
			Combined field names preserving the default order and appending any
			additional keys found in ``rows``.
		"""
		fieldnames = list(self.csv_fieldnames)
		for row in rows:
			for key in row:
				if key not in fieldnames:
					fieldnames.append(key)
		return fieldnames

	def csv_row(self, result) -> dict[str, object]:
		"""Serialize one processed report into a flattened CSV row.

		Parameters
		----------
		result:
			Processed report wrapper containing the parsed
			:class:`rdsr_domain.report.DoseReport`.

		Returns
		-------
		dict[str, object]
			Flattened report payload suitable for CSV export.
		"""
		report = result.report
		payload = {
			"parse_status": report.parse_status,
			"patient_id": report.patient_id,
			"patient_sex": report.patient_sex,
			"patient_age": report.patient_age,
			"patient_age_years": report.patient_age_years,
			"patient_weight": report.patient_weight,
			"patient_size": report.patient_size,
			"study_uid": report.study_uid,
			"study_description": report.study_description,
			"accession_number": report.accession_number,
			"series_uid": report.series_uid,
			"sop_instance_uid": report.sop_instance_uid,
			"study_date": report.study_date,
			"study_time": report.study_time,
			"modality": report.modality,
			"modality_parser": report.modality_parser,
			"device": report.device,
			"event_count": len(report.events),
			"warning_text": " | ".join(report.parse_warnings),
		}
		return self._enrich_report_payload(report, payload)

	def csv_event_rows(self, result) -> list[dict[str, object]]:
		"""Serialize one processed report into event-level CSV rows.

		Parameters
		----------
		result:
			Processed report whose events should be expanded into one row per
			irradiation event.

		Returns
		-------
		list[dict[str, object]]
			Event-oriented rows that include report-level fields plus an
			``event_index`` and modality-specific event data.
		"""
		report_row = self.csv_row(result)
		rows: list[dict[str, object]] = []
		for event_index, event in enumerate(result.report.events, start=1):
			event_row = dict(report_row)
			event_row["event_index"] = event_index
			event_row.update(self.event_payload(event, result.report))
			rows.append(event_row)
		return rows

	def json_row(self, result) -> dict[str, object]:
		"""Serialize one processed report into a nested JSON-compatible payload.

		Parameters
		----------
		result:
			Processed report wrapper containing the parsed report.

		Returns
		-------
		dict[str, object]
			Nested payload containing report metadata, warnings, and serialized
			event objects, without the source path wrapper.
		"""
		report = result.report
		payload = {
			"parse_status": report.parse_status,
			"patient_id": report.patient_id,
			"patient_sex": report.patient_sex,
			"patient_age": report.patient_age,
			"patient_age_years": report.patient_age_years,
			"patient_weight": report.patient_weight,
			"patient_size": report.patient_size,
			"study_uid": report.study_uid,
			"study_date": report.study_date,
			"study_time": report.study_time,
			"study_description": report.study_description,
			"accession_number": report.accession_number,
			"series_uid": report.series_uid,
			"sop_instance_uid": report.sop_instance_uid,
			"modality": report.modality,
			"modality_parser": report.modality_parser,
			"device": report.device,
			"total_events": report.total_events,
			"warnings": list(report.parse_warnings),
			"events": [self.event_payload(event, report) for event in report.events],
		}
		return self._enrich_report_payload(report, payload)

	def event_payload(self, event: object, report: DoseReport) -> dict[str, object]:
		"""Serialize one irradiation event into an export payload.

		Parameters
		----------
		event:
			Irradiation event object to serialize.
		report:
			Parent report used to resolve modality-specific serializers.

		Returns
		-------
		dict[str, object]
			Base event payload enriched with modality-specific fields when a
			matching serializer is available.
		"""
		payload = {
			"uid": getattr(event, "uid", None),
			"event_type": event.__class__.__name__,
		}
		serializer = self.registry.serializer_for_event(event, report.modality)
		if serializer is not None:
			payload = serializer.enrich_event_payload(event, payload)
		return payload

	def _enrich_report_payload(self, report: DoseReport, payload: dict[str, object]) -> dict[str, object]:
		serializer = self.registry.serializer_for_report(report)
		if serializer is not None:
			payload = serializer.enrich_report_payload(report, payload)
		return payload
