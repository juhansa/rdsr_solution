from __future__ import annotations

import csv
from datetime import UTC, datetime
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from pydicom.dataset import Dataset

from rdsr_domain import CTIrradiationEvent, DoseReport
from rdsr_pacs import DicomConfig, QueryConfig, SeriesRef
from rdsr_services import (
	IngestionFailure,
	PatientAnonymizer,
	ProcessedReport,
	ProcessingWorkflow,
	ReportProcessor,
	ServiceProcessingConfig,
	build_ingestion_run_summary,
)


def _dataset_for_path(path: str | Path | None = None) -> Dataset:
	dataset = Dataset()
	dataset.SOPClassUID = "1.2.840.10008.5.1.4.1.1.88.67"
	if path is not None:
		dataset.filename = str(path)
		dataset.SOPInstanceUID = "1.2.840.10008.1"
	return dataset


def _dataset_loader(path: str | Path) -> Dataset:
	return _dataset_for_path(path)


class FakeParser:
	def __init__(self, patient_id: str | None = None, events: list[object] | None = None):
		self.patient_id = patient_id
		self.events = events or []

	def parse(self, dataset):
		report = DoseReport.empty()
		report.parse_status = "ok"
		report.study_uid = "1.2.3"
		report.series_uid = "1.2.3.4"
		report.sop_instance_uid = "1.2.3.4.5"
		report.study_date = "2026-03-23"
		report.study_time = "09:15:30"
		source_name = getattr(dataset, "filename", getattr(dataset, "source_name", "dataset"))
		report.study_description = Path(source_name).name
		report.accession_number = "ACC-001"
		report.patient_id = self.patient_id
		report.patient_sex = "F"
		report.patient_age = "045Y"
		report.patient_weight = 72.5
		report.patient_size = 1.74
		report.events = list(self.events)
		return report


class ExplodingParser:
	def parse(self, dataset):
		raise AssertionError("Parsing should not start without an anonymization key")


class WarningParser:
	def parse(self, dataset):
		report = DoseReport.empty()
		report.patient_id = "RAW-WARN-1"
		report.parse_status = "parse_error"
		report.parse_warnings = ["bad file", "missing content"]
		report.study_uid = "1.2.3"
		report.series_uid = "1.2.3.4"
		report.sop_instance_uid = "1.2.3.4.5"
		return report


class CountingParser:
	def __init__(self):
		self.seen_sources: list[str] = []

	def parse(self, dataset):
		source_name = getattr(dataset, "filename", getattr(dataset, "source_name", "dataset"))
		self.seen_sources.append(Path(source_name).name)
		report = DoseReport.empty()
		report.parse_status = "ok"
		report.study_description = Path(source_name).name
		return report


class ExplodingDatasetLoader:
	def __call__(self, path):
		raise AssertionError("Dataset loader should not be used")


class WorkflowRepositoryStub:
	def __init__(self, database_path, staging_policy=None):
		self.database_path = Path(database_path)
		self.staging_policy = staging_policy
		self.saved_results = None

	def save_processing_result(self, results, run=None):
		self.saved_results = list(results)
		self.database_path.parent.mkdir(parents=True, exist_ok=True)
		self.database_path.write_text("db", encoding="utf-8")
		return len(self.saved_results)


def _write_config(root: Path) -> Path:
	config_path = root / "anonymization.json"
	config_path.write_text('{"anonymization_key": "unit-test-secret"}', encoding="utf-8")
	return config_path


class ReportProcessorTests(unittest.TestCase):
	def test_iter_input_files_collects_dicom_files(self):
		with tempfile.TemporaryDirectory() as tmp_dir:
			root = Path(tmp_dir)
			config_path = _write_config(root)
			(root / "a.dcm").write_text("a", encoding="utf-8")
			(root / "b.txt").write_text("b", encoding="utf-8")
			(root / "nested").mkdir()
			(root / "nested" / "c.dcm").write_text("c", encoding="utf-8")

			processor = ReportProcessor(
				parser=FakeParser(),
				anonymization_config_path=config_path,
				dataset_loader=_dataset_loader,
			)

			non_recursive = processor.iter_input_files([root], recursive=False)
			recursive = processor.iter_input_files([root], recursive=True)

			self.assertEqual([path.name for path in non_recursive], ["a.dcm"])
			self.assertEqual([path.name for path in recursive], ["a.dcm", "c.dcm"])

	def test_process_inputs_returns_processed_reports_and_status_summary(self):
		with tempfile.TemporaryDirectory() as tmp_dir:
			root = Path(tmp_dir)
			config_path = _write_config(root)
			(root / "one.dcm").write_text("1", encoding="utf-8")
			(root / "two.dcm").write_text("2", encoding="utf-8")

			processor = ReportProcessor(
				parser=FakeParser(patient_id="RAW-001"),
				anonymization_config_path=config_path,
				dataset_loader=_dataset_loader,
			)
			results = processor.process_files(root)
			statuses = processor.summarize_statuses(results)
			expected_patient_id = PatientAnonymizer.from_config(config_path).anonymize("RAW-001")

			self.assertEqual(len(results), 2)
			self.assertEqual(statuses, {"ok": 2})
			self.assertEqual({result.report.study_description for result in results}, {"one.dcm", "two.dcm"})
			self.assertEqual({result.report.patient_id for result in results}, {expected_patient_id})

	def test_export_csv_writes_flattened_rows(self):
		with tempfile.TemporaryDirectory() as tmp_dir:
			root = Path(tmp_dir)
			config_path = _write_config(root)
			(root / "one.dcm").write_text("1", encoding="utf-8")
			csv_path = root / "out" / "reports.csv"

			processor = ReportProcessor(
				parser=FakeParser(patient_id="RAW-CSV-1"),
				anonymization_config_path=config_path,
				dataset_loader=_dataset_loader,
			)
			results = processor.process_files(root)
			written_path = processor.export_csv(results, csv_path)
			expected_patient_id = PatientAnonymizer.from_config(config_path).anonymize("RAW-CSV-1")

			self.assertEqual(written_path, csv_path)
			with csv_path.open("r", newline="", encoding="utf-8") as handle:
				rows = list(csv.DictReader(handle))

			self.assertEqual(len(rows), 1)
			self.assertEqual(rows[0]["parse_status"], "ok")
			self.assertEqual(rows[0]["patient_id"], expected_patient_id)
			self.assertEqual(rows[0]["patient_sex"], "F")
			self.assertEqual(rows[0]["patient_age"], "045Y")
			self.assertEqual(rows[0]["patient_age_years"], "45.0")
			self.assertEqual(rows[0]["patient_weight"], "72.5")
			self.assertEqual(rows[0]["patient_size"], "1.74")
			self.assertEqual(rows[0]["study_uid"], "1.2.3")
			self.assertEqual(rows[0]["study_date"], "2026-03-23")
			self.assertEqual(rows[0]["study_time"], "09:15:30")
			self.assertEqual(rows[0]["study_description"], "one.dcm")
			self.assertEqual(rows[0]["accession_number"], "ACC-001")
			self.assertEqual(rows[0]["series_uid"], "1.2.3.4")
			self.assertEqual(rows[0]["sop_instance_uid"], "1.2.3.4.5")

	def test_export_csv_events_writes_one_row_per_event(self):
		with tempfile.TemporaryDirectory() as tmp_dir:
			root = Path(tmp_dir)
			config_path = _write_config(root)
			(root / "one.dcm").write_text("1", encoding="utf-8")
			csv_path = root / "out" / "report_events.csv"
			events = [
				CTIrradiationEvent(uid="1.2.3.1", acquisition_type="Spiral", kvp=120.0, dlp=10.5),
				CTIrradiationEvent(uid="1.2.3.2", acquisition_type="Axial", kvp=100.0, dlp=8.2),
			]

			processor = ReportProcessor(
				parser=FakeParser(patient_id="RAW-EVENT-1", events=events),
				anonymization_config_path=config_path,
				dataset_loader=_dataset_loader,
			)
			results = processor.process_files(root)
			written_path = processor.export_csv_events(results, csv_path)
			expected_patient_id = PatientAnonymizer.from_config(config_path).anonymize("RAW-EVENT-1")

			self.assertEqual(written_path, csv_path)
			with csv_path.open("r", newline="", encoding="utf-8") as handle:
				rows = list(csv.DictReader(handle))

			self.assertEqual(len(rows), 2)
			self.assertEqual(rows[0]["patient_id"], expected_patient_id)
			self.assertEqual(rows[0]["study_description"], "one.dcm")
			self.assertEqual(rows[0]["accession_number"], "ACC-001")
			self.assertEqual(rows[0]["series_uid"], "1.2.3.4")
			self.assertEqual(rows[0]["sop_instance_uid"], "1.2.3.4.5")
			self.assertEqual(rows[0]["event_count"], "2")
			self.assertEqual(rows[0]["event_index"], "1")
			self.assertEqual(rows[0]["uid"], "1.2.3.1")
			self.assertEqual(rows[0]["acquisition_type"], "Spiral")
			self.assertEqual(rows[0]["kvp"], "120.0")
			self.assertEqual(rows[0]["dlp"], "10.5")
			self.assertEqual(rows[1]["event_index"], "2")
			self.assertEqual(rows[1]["uid"], "1.2.3.2")
			self.assertEqual(rows[1]["acquisition_type"], "Axial")

	def test_export_csv_events_writes_header_when_no_events_exist(self):
		with tempfile.TemporaryDirectory() as tmp_dir:
			root = Path(tmp_dir)
			config_path = _write_config(root)
			(root / "one.dcm").write_text("1", encoding="utf-8")
			csv_path = root / "out" / "report_events.csv"

			processor = ReportProcessor(
				parser=FakeParser(patient_id="RAW-NO-EVENTS"),
				anonymization_config_path=config_path,
				dataset_loader=_dataset_loader,
			)
			results = processor.process_files(root)
			processor.export_csv_events(results, csv_path)

			with csv_path.open("r", newline="", encoding="utf-8") as handle:
				rows = list(csv.DictReader(handle))

			self.assertEqual(rows, [])

	def test_export_json_writes_nested_payload(self):
		with tempfile.TemporaryDirectory() as tmp_dir:
			root = Path(tmp_dir)
			config_path = _write_config(root)
			(root / "one.dcm").write_text("1", encoding="utf-8")
			json_path = root / "out" / "reports.json"

			processor = ReportProcessor(
				parser=FakeParser(patient_id="RAW-JSON-1"),
				anonymization_config_path=config_path,
				dataset_loader=_dataset_loader,
			)
			results = processor.process_files(root)
			written_path = processor.export_json(results, json_path)
			expected_patient_id = PatientAnonymizer.from_config(config_path).anonymize("RAW-JSON-1")

			self.assertEqual(written_path, json_path)
			with json_path.open("r", encoding="utf-8") as handle:
				payload = json.load(handle)

			self.assertEqual(len(payload), 1)
			self.assertEqual(payload[0]["parse_status"], "ok")
			self.assertEqual(payload[0]["patient_id"], expected_patient_id)
			self.assertEqual(payload[0]["patient_sex"], "F")
			self.assertEqual(payload[0]["patient_age"], "045Y")
			self.assertEqual(payload[0]["patient_age_years"], 45.0)
			self.assertEqual(payload[0]["patient_weight"], 72.5)
			self.assertEqual(payload[0]["patient_size"], 1.74)
			self.assertEqual(payload[0]["study_date"], "2026-03-23")
			self.assertEqual(payload[0]["study_time"], "09:15:30")
			self.assertEqual(payload[0]["study_description"], "one.dcm")
			self.assertEqual(payload[0]["accession_number"], "ACC-001")
			self.assertEqual(payload[0]["series_uid"], "1.2.3.4")
			self.assertEqual(payload[0]["sop_instance_uid"], "1.2.3.4.5")

	def test_missing_patient_id_stays_empty(self):
		with tempfile.TemporaryDirectory() as tmp_dir:
			root = Path(tmp_dir)
			config_path = _write_config(root)
			(root / "one.dcm").write_text("1", encoding="utf-8")

			processor = ReportProcessor(
				parser=FakeParser(patient_id=None),
				anonymization_config_path=config_path,
				dataset_loader=_dataset_loader,
			)
			results = processor.process_files(root)

			self.assertIsNone(results[0].report.patient_id)

	def test_processing_raises_before_parsing_when_config_is_missing(self):
		processor = ReportProcessor(parser=ExplodingParser())

		with self.assertRaisesRegex(RuntimeError, "loaded from a config file before parsing"):
			processor.process_files("missing-config.dcm")

	def test_processing_can_skip_anonymization_when_disabled(self):
		processor = ReportProcessor(
			parser=FakeParser(patient_id="RAW-NO-ANON"),
			dataset_loader=_dataset_loader,
			service_config=ServiceProcessingConfig(anonymize_patient_id=False),
		)

		result = processor.process_files("report.dcm")[0]

		self.assertEqual(result.report.patient_id, "RAW-NO-ANON")

	def test_export_log_writes_warning_and_failure_entries(self):
		with tempfile.TemporaryDirectory() as tmp_dir:
			root = Path(tmp_dir)
			config_path = _write_config(root)
			(root / "broken.dcm").write_text("broken", encoding="utf-8")
			log_path = root / "out" / "issues.log"

			processor = ReportProcessor(
				parser=WarningParser(),
				anonymization_config_path=config_path,
				dataset_loader=_dataset_loader,
			)
			results = processor.process_files(root)
			written_path = processor.export_log(results, log_path)
			expected_patient_id = PatientAnonymizer.from_config(config_path).anonymize("RAW-WARN-1")

			self.assertEqual(written_path, log_path)
			content = log_path.read_text(encoding="utf-8")
			self.assertIn("path: ", content)
			self.assertIn("parse_status: parse_error", content)
			self.assertIn(f"patient_id: {expected_patient_id}", content)
			self.assertIn("study_uid: 1.2.3", content)
			self.assertIn("series_uid: 1.2.3.4", content)
			self.assertIn("sop_instance_uid: 1.2.3.4.5", content)
			self.assertIn("warnings: bad file | missing content", content)

	def test_processing_workflow_handles_outputs_and_failures(self):
		with tempfile.TemporaryDirectory() as tmp_dir:
			root = Path(tmp_dir)
			config_path = _write_config(root)
			good_path = root / "good.dcm"
			bad_path = root / "bad.dcm"
			good_path.write_text("1", encoding="utf-8")
			bad_path.write_text("2", encoding="utf-8")

			class MixedProcessor(ReportProcessor):
				def __init__(self):
					super().__init__(
						parser=FakeParser(patient_id="RAW-001"),
						anonymization_config_path=config_path,
						dataset_loader=_dataset_loader,
					)

				def _process_file_path(self, path):
					if Path(path).name == "bad.dcm":
						raise RuntimeError("boom")
					return super()._process_file_path(path)

			workflow = ProcessingWorkflow(
				processor=MixedProcessor(),
				repository_factory=WorkflowRepositoryStub,
			)
			result = workflow.run_paths(
				[good_path, bad_path],
				{
					"csv": root / "out" / "reports.csv",
					"database": root / "out" / "reports.db",
				},
			)

			self.assertEqual(len(result.results), 1)
			self.assertEqual(len(result.failures), 1)
			self.assertEqual(result.failures[0].path, bad_path)
			self.assertEqual(result.output_paths["csv"], root / "out" / "reports.csv")
			self.assertEqual(result.output_paths["database"], root / "out" / "reports.db")
			self.assertEqual(result.ingestion_run.source, "folder")
			self.assertIsNone(result.ingestion_run.query_from)
			self.assertIsNone(result.ingestion_run.query_to)
			self.assertEqual(result.ingestion_run.status, "partial_success")
			self.assertEqual(result.ingestion_run.total_found, 2)
			self.assertEqual(result.ingestion_run.total_processed, 1)
			self.assertEqual(result.ingestion_run.total_inserted, 0)
			self.assertEqual(result.ingestion_run.total_skipped_duplicate, 0)
			self.assertEqual(result.ingestion_run.total_failed, 1)
			self.assertIn("processing_failed=1 (boom)", result.ingestion_run.error_summary or "")
			self.assertTrue((root / "out" / "reports.csv").exists())
			self.assertTrue((root / "out" / "reports.db").exists())

	def test_processing_workflow_run_pacs_builds_ingestion_summary(self):
		with tempfile.TemporaryDirectory() as tmp_dir:
			root = Path(tmp_dir)
			config_path = _write_config(root)
			workflow = ProcessingWorkflow(
				processor=ReportProcessor(
					parser=FakeParser(patient_id="RAW-PACS-1"),
					anonymization_config_path=config_path,
				),
			)
			dicom_config = DicomConfig(
				remote_ae_title="REMOTEAE",
				remote_ip="pacs.example.local",
				remote_port=104,
				local_ae_title="LOCALAE",
			)
			query_config = QueryConfig(modality="SR", study_date_from="2026-03-01", study_date_to="2026-03-31")

			dataset = _dataset_for_path()
			dataset.source_name = "retrieved-report.dcm"
			dataset.SOPInstanceUID = "1.2.840.10008.31"

			with patch(
				"rdsr_pacs.query_series",
				return_value=[SeriesRef(study_uid="1.2.3", series_uid="1.2.3.4")],
			), patch(
				"rdsr_pacs.retrieve",
				return_value=iter([dataset]),
			):
				result = workflow.run_pacs(
					dicom_config,
					query_config,
					{"json": root / "out" / "reports.json"},
				)

			self.assertEqual(len(result.results), 1)
			self.assertEqual(result.failures, [])
			self.assertEqual(result.output_paths["json"], root / "out" / "reports.json")
			self.assertEqual(result.ingestion_run.source, "PACS")
			self.assertEqual(result.ingestion_run.query_from, "2026-03-01")
			self.assertEqual(result.ingestion_run.query_to, "2026-03-31")
			self.assertEqual(result.ingestion_run.total_found, 1)
			self.assertEqual(result.ingestion_run.total_processed, 1)
			self.assertEqual(result.ingestion_run.total_inserted, 0)
			self.assertEqual(result.ingestion_run.total_skipped_duplicate, 0)
			self.assertEqual(result.ingestion_run.total_failed, 0)
			self.assertEqual(result.ingestion_run.status, "success")
			self.assertIsNone(result.ingestion_run.error_summary)
			self.assertTrue((root / "out" / "reports.json").exists())

	def test_processing_workflow_persists_ingestion_run_with_database_output(self):
		with tempfile.TemporaryDirectory() as tmp_dir:
			root = Path(tmp_dir)
			config_path = _write_config(root)
			input_path = root / "good.dcm"
			input_path.write_text("1", encoding="utf-8")

			workflow = ProcessingWorkflow(
				processor=ReportProcessor(
					parser=FakeParser(patient_id="RAW-DB-1"),
					anonymization_config_path=config_path,
					dataset_loader=_dataset_loader,
				),
			)

			result = workflow.run_paths(
				[input_path],
				{"database": root / "out" / "reports.db"},
			)

			with closing(sqlite3.connect(root / "out" / "reports.db")) as connection:
				connection.row_factory = sqlite3.Row
				row = connection.execute(
					"SELECT status, source, total_found, total_processed, total_inserted, total_skipped_duplicate, total_failed FROM ingestion_runs"
				).fetchone()

			self.assertEqual(result.ingestion_run.status, "success")
			self.assertEqual(result.ingestion_run.total_inserted, 1)
			self.assertEqual(result.ingestion_run.total_skipped_duplicate, 0)
			self.assertEqual(row["status"], "success")
			self.assertEqual(row["source"], "folder")
			self.assertEqual(row["total_found"], 1)
			self.assertEqual(row["total_processed"], 1)
			self.assertEqual(row["total_inserted"], 1)
			self.assertEqual(row["total_skipped_duplicate"], 0)
			self.assertEqual(row["total_failed"], 0)

	def test_processing_workflow_marks_duplicate_database_write_in_ingestion_summary(self):
		with tempfile.TemporaryDirectory() as tmp_dir:
			root = Path(tmp_dir)
			config_path = _write_config(root)
			input_path = root / "good.dcm"
			input_path.write_text("1", encoding="utf-8")

			workflow = ProcessingWorkflow(
				processor=ReportProcessor(
					parser=FakeParser(patient_id="RAW-DB-2"),
					anonymization_config_path=config_path,
					dataset_loader=_dataset_loader,
				),
			)

			first_result = workflow.run_paths(
				[input_path],
				{"database": root / "out" / "reports.db"},
			)
			second_result = workflow.run_paths(
				[input_path],
				{"database": root / "out" / "reports.db"},
			)

			with closing(sqlite3.connect(root / "out" / "reports.db")) as connection:
				connection.row_factory = sqlite3.Row
				rows = connection.execute(
					"SELECT total_inserted, total_skipped_duplicate FROM ingestion_runs ORDER BY id"
				).fetchall()

			self.assertEqual(first_result.ingestion_run.total_inserted, 1)
			self.assertEqual(first_result.ingestion_run.total_skipped_duplicate, 0)
			self.assertEqual(second_result.ingestion_run.total_inserted, 0)
			self.assertEqual(second_result.ingestion_run.total_skipped_duplicate, 1)
			self.assertEqual(rows[0]["total_inserted"], 1)
			self.assertEqual(rows[0]["total_skipped_duplicate"], 0)
			self.assertEqual(rows[1]["total_inserted"], 0)
			self.assertEqual(rows[1]["total_skipped_duplicate"], 1)

	def test_build_ingestion_run_summary_supports_pacs_style_inputs(self):
		started_at = datetime(2026, 5, 7, 8, 0, tzinfo=UTC)
		finished_at = datetime(2026, 5, 7, 8, 5, tzinfo=UTC)

		ok_report = DoseReport.empty()
		ok_report.parse_status = "ok"
		ok_report.sop_instance_uid = "1.2.3"

		failed_report = DoseReport.empty()
		failed_report.parse_status = "parse_error"
		failed_report.parse_warnings = ["Failed to parse RDSR dataset"]
		failed_report.sop_instance_uid = "1.2.4"

		summary = build_ingestion_run_summary(
			started_at=started_at,
			finished_at=finished_at,
			source="PACS",
			query_from="2026-03-01",
			query_to="2026-03-31",
			results=[
				ProcessedReport(path=None, report=ok_report, source="dataset:1.2.3"),
				ProcessedReport(path=None, report=failed_report, source="dataset:1.2.4"),
			],
			failures=[IngestionFailure(source="retrieve", error="C-MOVE failed")],
			total_found=3,
		)

		self.assertEqual(summary.source, "PACS")
		self.assertEqual(summary.query_from, "2026-03-01")
		self.assertEqual(summary.query_to, "2026-03-31")
		self.assertEqual(summary.status, "partial_success")
		self.assertEqual(summary.total_found, 3)
		self.assertEqual(summary.total_processed, 2)
		self.assertEqual(summary.total_failed, 2)
		self.assertIn("processing_failed=1 (C-MOVE failed)", summary.error_summary or "")
		self.assertIn("parse_error=1 (Failed to parse RDSR dataset)", summary.error_summary or "")

	def test_processing_workflow_accepts_services_config(self):
		with tempfile.TemporaryDirectory() as tmp_dir:
			root = Path(tmp_dir)
			config_path = _write_config(root)
			input_path = root / "good.dcm"
			input_path.write_text("1", encoding="utf-8")

			workflow = ProcessingWorkflow(
				service_config=ServiceProcessingConfig(
					anonymize_patient_id=True,
					anonymization_config_path=config_path,
					strict_parsing=False,
				),
			)

			results, failures = workflow.process_paths([input_path])

			self.assertEqual(len(results), 1)
			self.assertEqual(failures, [])

	def test_process_datasets_uses_same_pipeline_for_retrieved_datasets(self):
		with tempfile.TemporaryDirectory() as tmp_dir:
			root = Path(tmp_dir)
			config_path = _write_config(root)
			dataset = _dataset_for_path()
			dataset.source_name = "retrieved-report.dcm"
			dataset.SOPInstanceUID = "1.2.840.10008.1"

			processor = ReportProcessor(
				parser=FakeParser(patient_id="RAW-DATASET-1"),
				anonymization_config_path=config_path,
			)
			results = processor.process_datasets(dataset)
			expected_patient_id = PatientAnonymizer.from_config(config_path).anonymize("RAW-DATASET-1")

			self.assertEqual(len(results), 1)
			self.assertIsNone(results[0].path)
			self.assertEqual(results[0].source, "dataset:1.2.840.10008.1")
			self.assertEqual(results[0].report.study_description, "retrieved-report.dcm")
			self.assertEqual(results[0].report.patient_id, expected_patient_id)

	def test_process_datasets_accepts_streamed_generator(self):
		with tempfile.TemporaryDirectory() as tmp_dir:
			root = Path(tmp_dir)
			config_path = _write_config(root)
			first = _dataset_for_path()
			first.source_name = "first-streamed.dcm"
			first.SOPInstanceUID = "1.2.840.10008.11"
			second = _dataset_for_path()
			second.source_name = "second-streamed.dcm"
			second.SOPInstanceUID = "1.2.840.10008.12"

			processor = ReportProcessor(
				parser=FakeParser(patient_id="RAW-STREAM-1"),
				anonymization_config_path=config_path,
			)
			results = processor.process_datasets(dataset for dataset in (first, second))

			self.assertEqual(len(results), 2)
			self.assertEqual(results[0].source, "dataset:1.2.840.10008.11")
			self.assertEqual(results[1].source, "dataset:1.2.840.10008.12")

	def test_process_datasets_skips_non_rdsr_inputs(self):
		valid_dataset = _dataset_for_path()
		valid_dataset.source_name = "valid-report.dcm"
		valid_dataset.SOPInstanceUID = "1.2.840.10008.21"
		non_rdsr_dataset = Dataset()
		non_rdsr_dataset.source_name = "ct-image.dcm"
		non_rdsr_dataset.SOPClassUID = "1.2.840.10008.5.1.4.1.1.2"
		parser = CountingParser()
		processor = ReportProcessor(
			parser=parser,
			service_config=ServiceProcessingConfig(anonymize_patient_id=False),
		)

		results = processor.process_datasets([non_rdsr_dataset, valid_dataset])

		self.assertEqual(len(results), 1)
		self.assertEqual(results[0].report.study_description, "valid-report.dcm")
		self.assertEqual(parser.seen_sources, ["valid-report.dcm"])

	def test_process_files_skips_non_rdsr_inputs(self):
		with tempfile.TemporaryDirectory() as tmp_dir:
			root = Path(tmp_dir)
			config_path = _write_config(root)
			(root / "skip.dcm").write_text("skip", encoding="utf-8")
			(root / "keep.dcm").write_text("keep", encoding="utf-8")

			def selective_loader(path: str | Path) -> Dataset:
				dataset = _dataset_for_path(path)
				if Path(path).name == "skip.dcm":
					dataset.SOPClassUID = "1.2.840.10008.5.1.4.1.1.2"
				return dataset

			parser = CountingParser()
			processor = ReportProcessor(
				parser=parser,
				anonymization_config_path=config_path,
				dataset_loader=selective_loader,
			)

			results = processor.process_files(root)

			self.assertEqual(len(results), 1)
			self.assertEqual(results[0].path, root / "keep.dcm")
			self.assertEqual(parser.seen_sources, ["keep.dcm"])

	def test_iter_processed_datasets_is_lazy(self):
		first = _dataset_for_path()
		first.source_name = "first-streamed.dcm"
		second = _dataset_for_path()
		second.source_name = "second-streamed.dcm"
		parser = CountingParser()
		processor = ReportProcessor(
			parser=parser,
			service_config=ServiceProcessingConfig(anonymize_patient_id=False),
		)

		results = processor.iter_processed_datasets(dataset for dataset in (first, second))

		self.assertEqual(parser.seen_sources, [])
		first_result = next(results)
		self.assertEqual(first_result.report.study_description, "first-streamed.dcm")
		self.assertEqual(parser.seen_sources, ["first-streamed.dcm"])
		second_result = next(results)
		self.assertEqual(second_result.report.study_description, "second-streamed.dcm")
		self.assertEqual(parser.seen_sources, ["first-streamed.dcm", "second-streamed.dcm"])
		with self.assertRaises(StopIteration):
			next(results)

	def test_process_files_accepts_single_directory_path(self):
		with tempfile.TemporaryDirectory() as tmp_dir:
			root = Path(tmp_dir)
			config_path = _write_config(root)
			(root / "one.dcm").write_text("1", encoding="utf-8")

			processor = ReportProcessor(
				parser=FakeParser(patient_id="RAW-FOLDER-1"),
				anonymization_config_path=config_path,
				dataset_loader=_dataset_loader,
			)
			results = processor.process_files(root)

			self.assertEqual(len(results), 1)
			self.assertEqual(results[0].path, root / "one.dcm")

	def test_iter_processed_files_is_lazy(self):
		with tempfile.TemporaryDirectory() as tmp_dir:
			root = Path(tmp_dir)
			(root / "one.dcm").write_text("1", encoding="utf-8")
			(root / "two.dcm").write_text("2", encoding="utf-8")
			parser = CountingParser()
			processor = ReportProcessor(
				parser=parser,
				dataset_loader=_dataset_loader,
				service_config=ServiceProcessingConfig(anonymize_patient_id=False),
			)

			results = processor.iter_processed_files(root)

			self.assertEqual(parser.seen_sources, [])
			first_result = next(results)
			self.assertEqual(first_result.path, root / "one.dcm")
			self.assertEqual(parser.seen_sources, ["one.dcm"])
			second_result = next(results)
			self.assertEqual(second_result.path, root / "two.dcm")
			self.assertEqual(parser.seen_sources, ["one.dcm", "two.dcm"])
			with self.assertRaises(StopIteration):
				next(results)


if __name__ == "__main__":
	unittest.main()