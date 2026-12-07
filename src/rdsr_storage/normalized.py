"""Normalized relational repository for dose reports."""

from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass
from enum import Enum
from typing import Iterable

from rdsr_services.processor import ProcessedReport

from .base import SQLiteRepositoryBase
from .db.engine import connect_sqlite
from .modalities.registry import ModalityStorageRegistry


@dataclass
class NormalizedWriteSummary:
	"""Outcome summary for one normalized report persistence batch.

	These counters describe what happened while attempting to persist the
	input processed reports into normalized storage.
	"""

	total_processed: int = 0
	total_inserted: int = 0
	total_skipped_duplicate: int = 0
	total_rejected: int = 0


class NormalizedWriteStatus(Enum):
	"""Per-report normalized persistence outcome.

	`INSERTED` means a new normalized report row was written.
	`DUPLICATE` means an existing row with the same `sop_instance_uid` was
	reused.
	`REJECTED` means the processed report could not be written to normalized
	storage at all, for example because required identifying fields were
	missing.
	"""

	INSERTED = "inserted"
	DUPLICATE = "duplicate"
	REJECTED = "rejected"


class NormalizedDoseRepository(SQLiteRepositoryBase):
	"""Normalized relational storage for reports and modality-specific events."""

	def __init__(self, database_path, modality_registry: ModalityStorageRegistry | None = None):
		"""Create a normalized repository bound to one SQLite database.

		Parameters
		----------
		database_path:
			Path to the SQLite database file.
		modality_registry:
			Optional modality storage registry used to persist and rehydrate
			modality-specific fields.
		"""
		super().__init__(database_path)
		self.modality_registry = modality_registry or ModalityStorageRegistry()

	def save_processed_reports(self, results: Iterable[ProcessedReport]) -> int:
		"""Persist processed reports into normalized relational tables.

		Parameters
		----------
		results:
			Processed reports to insert or upsert.

		Returns
		-------
		int
			Number of input reports accepted for saving.

		Notes
		-----
		Reports are deduplicated by ``sop_instance_uid``. When a report already
		exists, its existing identifier is reused and duplicate event inserts are
		skipped.
		"""
		return self.save_processed_reports_with_summary(results).total_processed

	def save_processed_reports_with_summary(self, results: Iterable[ProcessedReport]) -> NormalizedWriteSummary:
		"""Persist processed reports and return normalized write outcomes.

		This method is the storage source of truth for insert-versus-duplicate
		accounting used to enrich ingestion-run metadata.
		"""
		results = list(results)
		if not results:
			return NormalizedWriteSummary()

		self.initialize()
		summary = NormalizedWriteSummary(total_processed=len(results))
		with closing(connect_sqlite(self.database_path)) as connection:
			for result in results:
				status = self._save_one(connection, result)
				if status is NormalizedWriteStatus.INSERTED:
					summary.total_inserted += 1
				elif status is NormalizedWriteStatus.DUPLICATE:
					summary.total_skipped_duplicate += 1
				else:
					summary.total_rejected += 1
			connection.commit()
		return summary

	def list_reports(self) -> list[dict[str, object]]:
		"""Return normalized report rows from the database.

		Returns
		-------
		list[dict[str, object]]
			One dictionary per report containing report, patient, study, series,
			and device columns assembled from the normalized schema.
		"""
		self.initialize()
		with closing(connect_sqlite(self.database_path)) as connection:
			cursor = connection.execute(
				"""
				SELECT reports.id AS report_id,
				       reports.sop_instance_uid,
				       reports.patient_age,
				       reports.patient_age_years,
				       reports.patient_weight,
				       reports.patient_size,
				       reports.parse_status,
				       reports.warning_text,
				       reports.modality_parser,
				       series.series_uid,
				       series.modality,
				       patients.patient_id,
				       patients.patient_sex,
				       studies.study_uid,
				       studies.study_date,
				       studies.study_time,
				       studies.study_description,
				       studies.accession_number,
				       devices.name AS device,
				       COALESCE(
				           (
				               SELECT value_real FROM report_totals
				               WHERE report_id = reports.id AND name = 'event_count'
				           ),
				           (
				               SELECT CAST(COUNT(*) AS REAL) FROM events
				               WHERE report_id = reports.id
				           )
				       ) AS event_count
				FROM reports
				LEFT JOIN series ON series.id = reports.series_id
				LEFT JOIN studies ON studies.id = series.study_id
				LEFT JOIN patients ON patients.id = studies.patient_id
				LEFT JOIN devices ON devices.id = series.device_id
				ORDER BY reports.id
				"""
			)
			return [dict(row) for row in cursor.fetchall()]

	def list_events(self) -> list[dict[str, object]]:
		"""Return normalized event rows from the database.

		Returns
		-------
		list[dict[str, object]]
			One dictionary per stored event containing the generic event columns
			from the normalized schema.
		"""
		self.initialize()
		with closing(connect_sqlite(self.database_path)) as connection:
			cursor = connection.execute(
				"""
				SELECT events.id AS event_id,
				       events.report_id,
				       events.event_index,
				       events.event_uid,
				       events.event_type,
				       events.modality
				FROM events
				ORDER BY events.id
				"""
			)
			return [dict(row) for row in cursor.fetchall()]

	def _save_one(self, connection, result: ProcessedReport) -> NormalizedWriteStatus:
		report = result.report
		patient_pk = self._upsert_patient(connection, report.patient_id, report.patient_sex)
		study_id = self._upsert_study(
			connection,
			report.study_uid,
			patient_pk,
			report.study_date,
			report.study_time,
			report.study_description,
			report.accession_number,
		)
		device_id = self._upsert_device(connection, report.device)
		series_id = self._upsert_series(connection, report.series_uid, study_id, device_id, report.modality)
		report_id, status = self._insert_report(connection, result, series_id)
		if status is not NormalizedWriteStatus.INSERTED:
			return status
		totals = dict(report.modality_summary.totals)
		totals.setdefault("event_count", len(report.events))
		self._insert_report_totals(connection, report_id, totals)
		self._insert_events(connection, report_id, report.modality, report.events)
		return NormalizedWriteStatus.INSERTED

	def _upsert_patient(
		self,
		connection,
		patient_id: str | None,
		patient_sex: str | None,
	) -> int | None:
		if not patient_id:
			return None
		connection.execute(
			"""
			INSERT OR IGNORE INTO patients (patient_id, patient_sex)
			VALUES (?, ?)
			""",
			(patient_id, patient_sex),
		)
		if patient_sex:
			connection.execute(
				"""
				UPDATE patients
				SET patient_sex = COALESCE(patient_sex, ?)
				WHERE patient_id = ?
				""",
				(patient_sex, patient_id),
			)
		cursor = connection.execute("SELECT id FROM patients WHERE patient_id = ?", (patient_id,))
		row = cursor.fetchone()
		return int(row[0]) if row else None

	def _upsert_study(
		self,
		connection,
		study_uid: str | None,
		patient_pk: int | None,
		study_date: str | None,
		study_time: str | None,
		study_description: str | None,
		accession_number: str | None,
	) -> int | None:
		if not study_uid or patient_pk is None:
			return None
		connection.execute(
			"""
			INSERT OR IGNORE INTO studies (
				study_uid,
				patient_id,
				study_date,
				study_time,
				study_description,
				accession_number
			) VALUES (?, ?, ?, ?, ?, ?)
			""",
			(study_uid, patient_pk, study_date, study_time, study_description, accession_number),
		)
		connection.execute(
			"""
			UPDATE studies
			SET patient_id = COALESCE(patient_id, ?),
			    study_date = COALESCE(study_date, ?),
			    study_time = COALESCE(study_time, ?),
			    study_description = COALESCE(study_description, ?),
			    accession_number = COALESCE(accession_number, ?)
			WHERE study_uid = ?
			""",
			(patient_pk, study_date, study_time, study_description, accession_number, study_uid),
		)
		cursor = connection.execute("SELECT id FROM studies WHERE study_uid = ?", (study_uid,))
		row = cursor.fetchone()
		return int(row[0]) if row else None

	def _upsert_series(
		self,
		connection,
		series_uid: str | None,
		study_id: int | None,
		device_id: int | None,
		modality: str | None,
	) -> int | None:
		if not series_uid or study_id is None:
			return None
		connection.execute(
			"""
			INSERT OR IGNORE INTO series (
				series_uid,
				study_id,
				device_id,
				modality,
				is_rdsr
			) VALUES (?, ?, ?, ?, 1)
			""",
			(series_uid, study_id, device_id, modality),
		)
		connection.execute(
			"""
			UPDATE series
			SET study_id = COALESCE(study_id, ?),
			    device_id = COALESCE(device_id, ?),
			    modality = COALESCE(modality, ?),
			    is_rdsr = 1
			WHERE series_uid = ?
			""",
			(study_id, device_id, modality, series_uid),
		)
		cursor = connection.execute("SELECT id FROM series WHERE series_uid = ?", (series_uid,))
		row = cursor.fetchone()
		return int(row[0]) if row else None

	def _upsert_device(self, connection, device_name: str | None) -> int | None:
		if not device_name:
			return None
		normalized_name = self._normalize_device_name(device_name)
		cursor = connection.execute(
			"SELECT id, name FROM devices WHERE serial_number IS NULL AND name IS NOT NULL",
		)
		for row in cursor.fetchall():
			if self._normalize_device_name(row[1]) == normalized_name:
				return int(row[0])
		stored_name = device_name.strip()
		connection.execute(
			"""
			INSERT OR IGNORE INTO devices (name, manufacturer, model, serial_number)
			VALUES (?, NULL, NULL, NULL)
			""",
			(stored_name,),
		)
		cursor = connection.execute(
			"""
			SELECT id FROM devices
			WHERE name = ? AND manufacturer IS NULL AND model IS NULL AND serial_number IS NULL
			""",
			(stored_name,),
		)
		row = cursor.fetchone()
		return int(row[0]) if row else None

	@staticmethod
	def _normalize_device_name(device_name: str | None) -> str:
		if not device_name:
			return ""
		return " ".join(device_name.split()).casefold()

	def _insert_report(
		self,
		connection,
		result: ProcessedReport,
		series_id: int | None,
	) -> tuple[int | None, NormalizedWriteStatus]:
		report = result.report
		if series_id is None or not report.sop_instance_uid:
			return None, NormalizedWriteStatus.REJECTED
		cursor = connection.execute(
			"SELECT id FROM reports WHERE sop_instance_uid = ?",
			(report.sop_instance_uid,),
		)
		row = cursor.fetchone()
		if row:
			return int(row[0]), NormalizedWriteStatus.DUPLICATE
		cursor = connection.execute(
			"""
			INSERT INTO reports (
				series_id,
				sop_instance_uid,
				patient_age,
				patient_age_years,
				patient_weight,
				patient_size,
				modality_parser,
				parse_status,
				warning_text
			) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
			""",
			(
				series_id,
				report.sop_instance_uid,
				report.patient_age,
				report.patient_age_years,
				report.patient_weight,
				report.patient_size,
				report.modality_parser,
				report.parse_status,
				" | ".join(report.parse_warnings),
			),
		)
		return int(cursor.lastrowid), NormalizedWriteStatus.INSERTED

	def _insert_report_totals(self, connection, report_id: int, totals: dict[str, object]) -> None:
		for name, value in totals.items():
			if value is None:
				continue
			unit = "mGy.cm" if name == "total_dlp" else None
			connection.execute(
				"""
				INSERT OR REPLACE INTO report_totals (report_id, name, value_real, unit)
				VALUES (?, ?, ?, ?)
				""",
				(report_id, name, float(value), unit),
			)

	def _insert_events(self, connection, report_id: int, modality: str | None, events: list[object]) -> None:
		if report_id is None:
			return
		for event_index, event in enumerate(events, start=1):
			writer = self.modality_registry.event_writer_for_event(event, modality)
			cursor = connection.execute(
				"""
				INSERT INTO events (
					report_id,
					event_index,
					event_uid,
					event_type,
					modality
				) VALUES (?, ?, ?, ?, ?)
				""",
				(
					report_id,
					event_index,
					getattr(event, "uid", None),
					event.__class__.__name__,
					modality,
				),
			)
			event_id = int(cursor.lastrowid)
			if writer is not None:
				writer.save_event_details(connection, event_id, event)
