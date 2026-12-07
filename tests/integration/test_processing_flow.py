from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path

from pydicom.dataset import Dataset

from rdsr_domain import DoseReport
from rdsr_services import PatientAnonymizer, ReportProcessor
from rdsr_storage import SQLiteReportRepository


def _dataset_loader(path: str | Path) -> Dataset:
	dataset = Dataset()
	dataset.filename = str(path)
	dataset.SOPClassUID = "1.2.840.10008.5.1.4.1.1.88.67"
	dataset.SOPInstanceUID = "1.2.840.113619.2"
	return dataset


class FakeParser:
	def parse(self, dataset):
		report = DoseReport.empty()
		report.patient_id = "PX-1"
		report.study_uid = "1.2.3.4"
		report.series_uid = "1.2.3.4.5"
		report.sop_instance_uid = "1.2.3.4.5.6"
		report.study_date = "2026-03-23"
		report.study_time = "09:15:30"
		report.patient_sex = "M"
		report.patient_age = "052Y"
		report.patient_weight = 70.5
		report.patient_size = 1.68
		report.modality = "CT"
		report.modality_parser = "CTParser"
		report.parse_status = "ok"
		report.modality_summary.totals["total_dlp"] = 222.5
		return report


def _write_config(root: Path) -> Path:
	config_path = root / "anonymization.json"
	config_path.write_text('{"anonymization_key": "integration-test-secret"}', encoding="utf-8")
	return config_path


class ProcessingFlowIntegrationTests(unittest.TestCase):
	def test_process_export_and_store_flow(self):
		with tempfile.TemporaryDirectory() as tmp_dir:
			root = Path(tmp_dir)
			config_path = _write_config(root)
			input_path = root / "report.dcm"
			input_path.write_text("stub", encoding="utf-8")
			csv_path = root / "exports" / "reports.csv"
			json_path = root / "exports" / "reports.json"
			db_path = root / "db" / "reports.db"
			expected_patient_id = PatientAnonymizer.from_config(config_path).anonymize("PX-1")

			processor = ReportProcessor(
				parser=FakeParser(),
				anonymization_config_path=config_path,
				dataset_loader=_dataset_loader,
			)
			results = processor.process_files(input_path)
			processor.export_csv(results, csv_path)
			processor.export_json(results, json_path)

			repository = SQLiteReportRepository(db_path)
			stored = repository.save_processed_reports(results)
			rows = repository.list_reports()
			events = repository.list_events()
			staged_rows = repository.list_staged_reports()

			self.assertEqual(stored, 1)
			self.assertEqual(len(rows), 1)
			self.assertEqual(len(events), 0)
			self.assertEqual(len(staged_rows), 0)
			self.assertEqual(rows[0]["parse_status"], "ok")
			self.assertEqual(rows[0]["total_dlp"], 222.5)
			self.assertEqual(rows[0]["patient_sex"], "M")
			self.assertEqual(rows[0]["patient_age"], "052Y")
			self.assertEqual(rows[0]["patient_age_years"], 52.0)
			self.assertEqual(rows[0]["patient_weight"], 70.5)
			self.assertEqual(rows[0]["patient_size"], 1.68)

			with csv_path.open("r", newline="", encoding="utf-8") as handle:
				csv_rows = list(csv.DictReader(handle))
			with json_path.open("r", encoding="utf-8") as handle:
				json_rows = json.load(handle)

			self.assertEqual(len(csv_rows), 1)
			self.assertEqual(csv_rows[0]["patient_id"], expected_patient_id)
			self.assertEqual(csv_rows[0]["patient_sex"], "M")
			self.assertEqual(csv_rows[0]["patient_age"], "052Y")
			self.assertEqual(csv_rows[0]["patient_age_years"], "52.0")
			self.assertEqual(csv_rows[0]["patient_weight"], "70.5")
			self.assertEqual(csv_rows[0]["patient_size"], "1.68")
			self.assertEqual(csv_rows[0]["study_date"], "2026-03-23")
			self.assertEqual(csv_rows[0]["study_time"], "09:15:30")
			self.assertEqual(csv_rows[0]["modality_parser"], "CTParser")
			self.assertEqual(len(json_rows), 1)
			self.assertEqual(json_rows[0]["patient_id"], expected_patient_id)
			self.assertEqual(json_rows[0]["patient_sex"], "M")
			self.assertEqual(json_rows[0]["patient_age"], "052Y")
			self.assertEqual(json_rows[0]["patient_age_years"], 52.0)
			self.assertEqual(json_rows[0]["patient_weight"], 70.5)
			self.assertEqual(json_rows[0]["patient_size"], 1.68)
			self.assertEqual(json_rows[0]["study_date"], "2026-03-23")
			self.assertEqual(json_rows[0]["study_time"], "09:15:30")
			self.assertEqual(rows[0]["patient_id"], expected_patient_id)


if __name__ == "__main__":
	unittest.main()