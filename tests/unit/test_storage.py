from __future__ import annotations

from datetime import datetime
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from rdsr_domain import CTIrradiationEvent, DoseReport
from rdsr_services import IngestionRunSummary, ProcessedReport
from rdsr_storage import SQLiteReportRepository, StagingPolicy


class SQLiteReportRepositoryTests(unittest.TestCase):
	def test_save_and_list_reports_to_normalized_schema(self):
		with tempfile.TemporaryDirectory() as tmp_dir:
			database_path = Path(tmp_dir) / "reports.db"
			repository = SQLiteReportRepository(database_path)

			report = DoseReport.empty()
			report.patient_id = "P001"
			report.patient_sex = "F"
			report.study_uid = "1.2.3"
			report.series_uid = "1.2.3.4"
			report.sop_instance_uid = "1.2.3.4.5"
			report.study_date = "2026-03-23"
			report.study_time = "09:15:30"
			report.patient_age = "045Y"
			report.patient_weight = 72.5
			report.patient_size = 1.74
			report.modality = "CT"
			report.modality_parser = "CTParser"
			report.device = "Scanner A"
			report.parse_status = "ok"
			report.events = []
			report.modality_summary.totals["total_dlp"] = 123.4

			result = ProcessedReport(path=Path(tmp_dir) / "input.dcm", report=report)

			stored = repository.save_processed_reports([result])
			rows = repository.list_reports()
			staged_rows = repository.list_staged_reports()

			self.assertEqual(stored, 1)
			self.assertEqual(len(rows), 1)
			self.assertEqual(rows[0]["patient_id"], "P001")
			self.assertEqual(rows[0]["patient_sex"], "F")
			self.assertEqual(rows[0]["patient_age"], "045Y")
			self.assertEqual(rows[0]["patient_age_years"], 45.0)
			self.assertEqual(rows[0]["patient_weight"], 72.5)
			self.assertEqual(rows[0]["patient_size"], 1.74)
			self.assertEqual(rows[0]["study_date"], "2026-03-23")
			self.assertEqual(rows[0]["study_time"], "09:15:30")
			self.assertEqual(rows[0]["series_uid"], "1.2.3.4")
			self.assertEqual(rows[0]["sop_instance_uid"], "1.2.3.4.5")
			self.assertEqual(rows[0]["modality_parser"], "CTParser")
			self.assertEqual(rows[0]["total_dlp"], 123.4)
			self.assertEqual(rows[0]["event_count"], 0.0)
			self.assertEqual(len(staged_rows), 0)

	def test_save_and_list_event_rows_from_normalized_tables(self):
		with tempfile.TemporaryDirectory() as tmp_dir:
			database_path = Path(tmp_dir) / "reports.db"
			repository = SQLiteReportRepository(database_path)

			report = DoseReport.empty()
			report.patient_id = "P010"
			report.study_uid = "2.16.840"
			report.series_uid = "2.16.840.1"
			report.sop_instance_uid = "2.16.840.1.1"
			report.parse_status = "ok"
			report.events = [
				CTIrradiationEvent(
					uid="1.2.3.4.5",
					acquisition_type="Spiral Acquisition",
					protocol="Chest",
					label="Event 1",
					kvp=120.0,
					ctdivol=5.5,
					dlp=110.0,
					iec_phantom="IEC Body Dosimetry Phantom",
				)
			]

			result = ProcessedReport(path=Path(tmp_dir) / "input.dcm", report=report)
			repository.save_processed_reports([result])
			events = repository.list_events()

			self.assertEqual(len(events), 1)
			self.assertEqual(events[0]["event_uid"], "1.2.3.4.5")
			self.assertEqual(events[0]["acquisition_type"], "Spiral Acquisition")
			self.assertEqual(events[0]["ctdivol"], 5.5)
			self.assertEqual(len(repository.list_staged_events()), 0)

	def test_default_staging_policy_keeps_only_warnings_or_failures(self):
		with tempfile.TemporaryDirectory() as tmp_dir:
			database_path = Path(tmp_dir) / "reports.db"
			repository = SQLiteReportRepository(database_path)

			report = DoseReport.empty()
			report.patient_id = "P002"
			report.parse_status = "parse_error"
			report.parse_warnings = ["bad file"]

			result = ProcessedReport(path=Path(tmp_dir) / "failed.dcm", report=report)
			repository.save_processed_reports([result])

			staged_rows = repository.list_staged_reports()
			self.assertEqual(len(staged_rows), 1)
			self.assertEqual(staged_rows[0]["parse_status"], "parse_error")

	def test_always_staging_policy_writes_thin_staging_rows(self):
		with tempfile.TemporaryDirectory() as tmp_dir:
			database_path = Path(tmp_dir) / "reports.db"
			repository = SQLiteReportRepository(database_path, staging_policy=StagingPolicy.ALWAYS)

			report = DoseReport.empty()
			report.patient_id = "P003"
			report.patient_sex = "M"
			report.patient_age = "060Y"
			report.patient_weight = 81.2
			report.patient_size = 1.82
			report.series_uid = "9.8.7.6"
			report.sop_instance_uid = "9.8.7.6.5"
			report.modality = "CT"
			report.parse_status = "ok"

			result = ProcessedReport(path=Path(tmp_dir) / "ok.dcm", report=report)
			repository.save_processed_reports([result])

			staged_rows = repository.list_staged_reports()
			self.assertEqual(len(staged_rows), 1)
			self.assertEqual(staged_rows[0]["patient_id"], "P003")
			self.assertEqual(staged_rows[0]["patient_sex"], "M")
			self.assertEqual(staged_rows[0]["patient_age"], "060Y")
			self.assertEqual(staged_rows[0]["patient_age_years"], 60.0)
			self.assertEqual(staged_rows[0]["patient_weight"], 81.2)
			self.assertEqual(staged_rows[0]["patient_size"], 1.82)

	def test_duplicate_report_uid_is_not_inserted_twice(self):
		with tempfile.TemporaryDirectory() as tmp_dir:
			database_path = Path(tmp_dir) / "reports.db"
			repository = SQLiteReportRepository(database_path)

			report = DoseReport.empty()
			report.patient_id = "P004"
			report.study_uid = "4.3.2.1"
			report.series_uid = "4.3.2.1.1"
			report.sop_instance_uid = "4.3.2.1.1.9"
			report.modality = "CT"
			report.parse_status = "ok"

			result = ProcessedReport(path=Path(tmp_dir) / "dup.dcm", report=report)
			repository.save_processed_reports([result])
			repository.save_processed_reports([result])

			self.assertEqual(len(repository.list_reports()), 1)

	def test_device_name_fallback_deduplicates_case_and_whitespace_variants(self):
		with tempfile.TemporaryDirectory() as tmp_dir:
			database_path = Path(tmp_dir) / "reports.db"
			repository = SQLiteReportRepository(database_path)

			first = DoseReport.empty()
			first.patient_id = "P100"
			first.study_uid = "10.20.30"
			first.series_uid = "10.20.30.1"
			first.sop_instance_uid = "10.20.30.1.1"
			first.modality = "CT"
			first.parse_status = "ok"
			first.device = " TUKAPEX1 "

			second = DoseReport.empty()
			second.patient_id = "P101"
			second.study_uid = "10.20.31"
			second.series_uid = "10.20.31.1"
			second.sop_instance_uid = "10.20.31.1.1"
			second.modality = "CT"
			second.parse_status = "ok"
			second.device = "tukapex1"

			repository.save_processed_reports(
				[
					ProcessedReport(path=Path(tmp_dir) / "first.dcm", report=first),
					ProcessedReport(path=Path(tmp_dir) / "second.dcm", report=second),
				]
			)

			with closing(sqlite3.connect(database_path)) as connection:
				device_count = connection.execute("SELECT COUNT(*) FROM devices").fetchone()[0]

			self.assertEqual(device_count, 1)

	def test_initialize_creates_ingestion_runs_table_with_defaults(self):
		with tempfile.TemporaryDirectory() as tmp_dir:
			database_path = Path(tmp_dir) / "reports.db"
			repository = SQLiteReportRepository(database_path)

			repository.initialize()

			with closing(sqlite3.connect(database_path)) as connection:
				connection.row_factory = sqlite3.Row
				table = connection.execute(
					"SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'ingestion_runs'"
				).fetchone()
				self.assertIsNotNone(table)

				connection.execute("INSERT INTO ingestion_runs (status, source) VALUES (?, ?)", ("running", "PACS"))
				row = connection.execute(
					"""
					SELECT status, source, started_at, finished_at,
					       total_found, total_processed, total_inserted,
					       total_skipped_duplicate, total_failed, error_summary
					FROM ingestion_runs
					"""
				).fetchone()

			self.assertEqual(row["status"], "running")
			self.assertEqual(row["source"], "PACS")
			self.assertIsNotNone(row["started_at"])
			self.assertIsNone(row["finished_at"])
			self.assertEqual(row["total_found"], 0)
			self.assertEqual(row["total_processed"], 0)
			self.assertEqual(row["total_inserted"], 0)
			self.assertEqual(row["total_skipped_duplicate"], 0)
			self.assertEqual(row["total_failed"], 0)
			self.assertIsNone(row["error_summary"])

	def test_save_and_list_ingestion_run(self):
		with tempfile.TemporaryDirectory() as tmp_dir:
			database_path = Path(tmp_dir) / "reports.db"
			repository = SQLiteReportRepository(database_path)

			run = IngestionRunSummary(
				started_at=datetime.fromisoformat("2026-05-07T08:00:00+00:00"),
				finished_at=datetime.fromisoformat("2026-05-07T08:10:00+00:00"),
				status="partial_success",
				source="PACS",
				query_from="2026-03-01",
				query_to="2026-03-31",
				total_found=5,
				total_processed=4,
				total_failed=1,
				error_summary="processing_failed=1 (C-MOVE failed)",
			)

			run_id = repository.save_ingestion_run(run)
			rows = repository.list_ingestion_runs()

			self.assertEqual(run_id, 1)
			self.assertEqual(len(rows), 1)
			self.assertEqual(rows[0]["status"], "partial_success")
			self.assertEqual(rows[0]["source"], "PACS")
			self.assertEqual(rows[0]["query_from"], "2026-03-01")
			self.assertEqual(rows[0]["query_to"], "2026-03-31")
			self.assertEqual(rows[0]["total_found"], 5)
			self.assertEqual(rows[0]["total_processed"], 4)
			self.assertEqual(rows[0]["total_failed"], 1)

	def test_save_processed_reports_and_ingestion_run_enriches_duplicate_counters(self):
		with tempfile.TemporaryDirectory() as tmp_dir:
			database_path = Path(tmp_dir) / "reports.db"
			repository = SQLiteReportRepository(database_path)

			report = DoseReport.empty()
			report.patient_id = "P005"
			report.study_uid = "5.4.3.2"
			report.series_uid = "5.4.3.2.1"
			report.sop_instance_uid = "5.4.3.2.1.9"
			report.modality = "CT"
			report.parse_status = "ok"

			result = ProcessedReport(path=Path(tmp_dir) / "dup.dcm", report=report)
			first_run = IngestionRunSummary(
				started_at=datetime.fromisoformat("2026-05-07T08:00:00+00:00"),
				finished_at=datetime.fromisoformat("2026-05-07T08:01:00+00:00"),
				status="success",
				source="folder",
				total_found=1,
				total_processed=1,
			)
			second_run = IngestionRunSummary(
				started_at=datetime.fromisoformat("2026-05-07T08:02:00+00:00"),
				finished_at=datetime.fromisoformat("2026-05-07T08:03:00+00:00"),
				status="success",
				source="folder",
				total_found=1,
				total_processed=1,
			)

			repository.save_processing_result([result], first_run)
			repository.save_processing_result([result], second_run)
			rows = repository.list_ingestion_runs()

			self.assertEqual(first_run.total_inserted, 1)
			self.assertEqual(first_run.total_skipped_duplicate, 0)
			self.assertEqual(second_run.total_inserted, 0)
			self.assertEqual(second_run.total_skipped_duplicate, 1)
			self.assertEqual(len(rows), 2)
			self.assertEqual(rows[0]["total_inserted"], 1)
			self.assertEqual(rows[0]["total_skipped_duplicate"], 0)
			self.assertEqual(rows[1]["total_inserted"], 0)
			self.assertEqual(rows[1]["total_skipped_duplicate"], 1)

	def test_invalid_processed_report_is_not_counted_as_duplicate(self):
		with tempfile.TemporaryDirectory() as tmp_dir:
			database_path = Path(tmp_dir) / "reports.db"
			repository = SQLiteReportRepository(database_path)

			report = DoseReport.empty()
			report.patient_id = "P006"
			report.study_uid = "6.4.3.2"
			report.modality = "CT"
			report.parse_status = "ok"

			result = ProcessedReport(path=Path(tmp_dir) / "invalid.dcm", report=report)
			run = IngestionRunSummary(
				started_at=datetime.fromisoformat("2026-05-07T08:04:00+00:00"),
				finished_at=datetime.fromisoformat("2026-05-07T08:05:00+00:00"),
				status="success",
				source="folder",
				total_found=1,
				total_processed=1,
			)

			repository.save_processing_result([result], run)

			self.assertEqual(len(repository.list_reports()), 0)
			self.assertEqual(run.total_inserted, 0)
			self.assertEqual(run.total_skipped_duplicate, 0)
			rows = repository.list_ingestion_runs()
			self.assertEqual(rows[0]["total_inserted"], 0)
			self.assertEqual(rows[0]["total_skipped_duplicate"], 0)


if __name__ == "__main__":
	unittest.main()