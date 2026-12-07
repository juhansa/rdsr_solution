"""Thin staging repository for parsed reports."""

from __future__ import annotations

import json
from contextlib import closing
from dataclasses import asdict
from typing import Iterable

from rdsr_domain.modalities.ct import CTIrradiationEvent
from rdsr_services.processor import ProcessedReport

from .base import SQLiteRepositoryBase
from .db.engine import connect_sqlite


class ParsedStagingRepository(SQLiteRepositoryBase):
	"""Thin ingestion/debug storage for parsed outputs."""

	def save_processed_reports(self, results: Iterable[ProcessedReport]) -> int:
		"""Persist processed reports into the thin staging tables.

		Parameters
		----------
		results:
			Processed reports to store in the staging schema.

		Returns
		-------
		int
			Number of input reports accepted for saving.

		Notes
		-----
		The staging tables preserve a light-weight snapshot of parsed report and
		generic event payload data for debugging and ingestion inspection.
		"""
		results = list(results)
		if not results:
			return 0

		self.initialize()
		with closing(connect_sqlite(self.database_path)) as connection:
			for result in results:
				parsed_report_id, is_new = self._insert_report(connection, result)
				if is_new:
					self._insert_events(connection, parsed_report_id, result)
			connection.commit()
		return len(results)

	def list_reports(self) -> list[dict[str, object]]:
		"""Return rows from the staging report table.

		Returns
		-------
		list[dict[str, object]]
			Staging report rows ordered by insertion id.
		"""
		self.initialize()
		with closing(connect_sqlite(self.database_path)) as connection:
			cursor = connection.execute(
				"""
				SELECT id AS parsed_report_id, sop_instance_uid, series_uid,
				       parse_status, warning_text,
				       patient_id, patient_sex, patient_age, patient_age_years, patient_weight, patient_size,
				       study_uid, modality, created_at
				FROM parsed_reports
				ORDER BY id
				"""
			)
			return [dict(row) for row in cursor.fetchall()]

	def list_events(self) -> list[dict[str, object]]:
		"""Return rows from the staging event table.

		Returns
		-------
		list[dict[str, object]]
			Staging event rows including decoded ``payload`` dictionaries.
		"""
		self.initialize()
		with closing(connect_sqlite(self.database_path)) as connection:
			cursor = connection.execute(
				"""
				SELECT id AS parsed_event_id, parsed_report_id, event_index, event_uid,
				       event_type, payload_json, created_at
				FROM parsed_events
				ORDER BY id
				"""
			)
			rows = []
			for row in cursor.fetchall():
				data = dict(row)
				payload = data.get("payload_json")
				data["payload"] = json.loads(payload) if payload else None
				rows.append(data)
			return rows

	def _insert_report(self, connection, result: ProcessedReport) -> tuple[int, bool]:
		report = result.report
		existing_id = self._find_existing_report_id(connection, report.sop_instance_uid)
		if existing_id is not None:
			return existing_id, False
		cursor = connection.execute(
			"""
			INSERT INTO parsed_reports (
				sop_instance_uid,
				series_uid,
				parse_status,
				warning_text,
				patient_id,
				patient_sex,
				patient_age,
				patient_age_years,
				patient_weight,
				patient_size,
				study_uid,
				modality
			) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
			""",
			(
				report.sop_instance_uid,
				report.series_uid,
				report.parse_status,
				" | ".join(report.parse_warnings),
				report.patient_id,
				report.patient_sex,
				report.patient_age,
				report.patient_age_years,
				report.patient_weight,
				report.patient_size,
				report.study_uid,
				report.modality,
			),
		)
		return int(cursor.lastrowid), True

	@staticmethod
	def _find_existing_report_id(connection, sop_instance_uid: str | None) -> int | None:
		if not sop_instance_uid:
			return None
		cursor = connection.execute(
			"SELECT id FROM parsed_reports WHERE sop_instance_uid = ?",
			(sop_instance_uid,),
		)
		row = cursor.fetchone()
		return int(row[0]) if row else None

	def _insert_events(self, connection, parsed_report_id: int, result: ProcessedReport) -> None:
		for event_index, event in enumerate(result.report.events, start=1):
			connection.execute(
				"""
				INSERT INTO parsed_events (
					parsed_report_id,
					event_index,
					event_uid,
					event_type,
					payload_json
				) VALUES (?, ?, ?, ?, ?)
				""",
				(
					parsed_report_id,
					event_index,
					getattr(event, "uid", None),
					event.__class__.__name__,
					json.dumps(self._event_payload(event), ensure_ascii=False),
				),
			)

	@staticmethod
	def _event_payload(event) -> dict[str, object]:
		if isinstance(event, CTIrradiationEvent):
			payload = asdict(event)
			payload["event_type"] = event.__class__.__name__
			return payload
		return {
			"uid": getattr(event, "uid", None),
			"event_type": event.__class__.__name__,
		}
