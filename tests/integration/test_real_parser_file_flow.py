from __future__ import annotations

import csv
import json
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

import sqlite3
from pydicom import dcmread
from pydicom.dataset import Dataset, FileDataset, FileMetaDataset
from pydicom.sequence import Sequence
from pydicom.uid import ExplicitVRLittleEndian, generate_uid

from rdsr_parser import RDSRParser
from rdsr_services import PatientAnonymizer, ReportProcessor
from rdsr_storage import SQLiteReportRepository


def _concept_ds(code: str, meaning: str) -> Dataset:
	ds = Dataset()
	ds.CodeValue = code
	ds.CodeMeaning = meaning
	ds.CodingSchemeDesignator = "DCM"
	return ds


def _make_num_item(code: str, meaning: str, value: float, unit: str) -> Dataset:
	item = Dataset()
	item.ConceptNameCodeSequence = Sequence([_concept_ds(code, meaning)])
	item.ValueType = "NUM"
	mv = Dataset()
	mv.NumericValue = str(value)
	u = Dataset()
	u.CodeValue = unit
	u.CodeMeaning = unit
	u.CodingSchemeDesignator = "UCUM"
	mv.MeasurementUnitsCodeSequence = Sequence([u])
	item.MeasuredValueSequence = Sequence([mv])
	return item


def _make_text_item(code: str, meaning: str, value: str) -> Dataset:
	item = Dataset()
	item.ConceptNameCodeSequence = Sequence([_concept_ds(code, meaning)])
	item.ValueType = "TEXT"
	item.TextValue = value
	return item


def _make_code_item(code: str, meaning: str, val_code: str, val_meaning: str) -> Dataset:
	item = Dataset()
	item.ConceptNameCodeSequence = Sequence([_concept_ds(code, meaning)])
	item.ValueType = "CODE"
	item.ConceptCodeSequence = Sequence([_concept_ds(val_code, val_meaning)])
	return item


def _make_uidref_item(code: str, meaning: str, uid: str) -> Dataset:
	item = Dataset()
	item.ConceptNameCodeSequence = Sequence([_concept_ds(code, meaning)])
	item.ValueType = "UIDREF"
	item.UID = uid
	return item


def _make_container(code: str, meaning: str, children: list[Dataset]) -> Dataset:
	item = Dataset()
	item.ConceptNameCodeSequence = Sequence([_concept_ds(code, meaning)])
	item.ValueType = "CONTAINER"
	item.ContinuityOfContent = "SEPARATE"
	item.ContentSequence = Sequence(children)
	return item


def _build_test_file(path: Path, event_label: str | None = "Event 1") -> None:
	file_meta = FileMetaDataset()
	file_meta.MediaStorageSOPClassUID = "1.2.840.10008.5.1.4.1.1.88.67"
	file_meta.MediaStorageSOPInstanceUID = generate_uid()
	file_meta.TransferSyntaxUID = ExplicitVRLittleEndian
	file_meta.ImplementationClassUID = generate_uid()

	ds = FileDataset(str(path), {}, file_meta=file_meta, preamble=b"\0" * 128)
	ds.SOPClassUID = file_meta.MediaStorageSOPClassUID
	ds.SOPInstanceUID = file_meta.MediaStorageSOPInstanceUID
	ds.Modality = "CT"
	series_instance_uid = generate_uid()
	ds.SeriesInstanceUID = series_instance_uid
	ds.PatientID = "REAL001"
	ds.PatientSex = "F"
	study_instance_uid = generate_uid()
	ds.StudyInstanceUID = study_instance_uid
	ds.StudyDate = "20260323"
	ds.StudyDescription = "CT Lung"
	ds.AccessionNumber = "ACC-REAL"
	ds.PatientAge = "050Y"
	ds.PatientWeight = 80.0
	ds.PatientSize = 1.8

	source_params = _make_container(
		"113831",
		"CT X-Ray Source Parameters",
		[
			_make_num_item("113733", "KVP", 120.0, "kV"),
			_make_num_item("113734", "X-Ray Tube Current", 200.0, "mA"),
			_make_num_item("113834", "Exposure Time per Rotation", 400.0, "ms"),
		],
	)
	ct_dose = _make_container(
		"113829",
		"CT Dose",
		[
			_make_num_item("113830", "Mean CTDIvol", 6.2, "mGy"),
			_make_num_item("113838", "DLP", 145.8, "mGy.cm"),
			_make_code_item("113835", "CTDIw Phantom Type", "113691", "IEC Body Dosimetry Phantom"),
		],
	)
	acquisition_children = [
		_make_uidref_item("113769", "Irradiation Event UID", generate_uid()),
		_make_code_item("113820", "CT Acquisition Type", "P5-08001", "Spiral Acquisition"),
		_make_text_item("125203", "Acquisition Protocol", "Lung screening"),
	]
	if event_label is not None:
		acquisition_children.append(_make_text_item("113605", "Irradiation Event Label", event_label))
	acquisition_children.extend([source_params, ct_dose])
	acquisition = _make_container("113819", "CT Acquisition", acquisition_children)
	ds.ContentSequence = Sequence([
		_make_text_item("121013", "Device Observer Name", "Scanner Real"),
		_make_num_item("113812", "Total Number of Irradiation Events", 1, "1"),
		_make_num_item("113813", "CT Dose Length Product Total", 145.8, "mGy.cm"),
		acquisition,
	])
	ds.save_as(str(path), enforce_file_format=True)
	return {
		"study_uid": study_instance_uid,
		"series_uid": series_instance_uid,
		"sop_instance_uid": file_meta.MediaStorageSOPInstanceUID,
	}


def _write_config(root: Path) -> Path:
	config_path = root / "anonymization.json"
	config_path.write_text('{"anonymization_key": "real-parser-secret"}', encoding="utf-8")
	return config_path


class RealParserFileFlowTests(unittest.TestCase):
	def test_real_file_parse_export_and_store(self):
		with tempfile.TemporaryDirectory() as tmp_dir:
			root = Path(tmp_dir)
			config_path = _write_config(root)
			dicom_path = root / "real_report.dcm"
			csv_path = root / "reports.csv"
			json_path = root / "reports.json"
			db_path = root / "reports.db"
			identifiers = _build_test_file(dicom_path)
			expected_patient_id = PatientAnonymizer.from_config(config_path).anonymize("REAL001")

			parser = RDSRParser(strict=True)
			processor = ReportProcessor(parser=parser, anonymization_config_path=config_path)
			results = processor.process_files(dicom_path)
			processor.export_csv(results, csv_path)
			processor.export_json(results, json_path)
			repository = SQLiteReportRepository(db_path)
			repository.save_processed_reports(results)

			self.assertEqual(len(results), 1)
			report = results[0].report
			self.assertEqual(report.parse_status, "ok")
			self.assertEqual(report.patient_id, expected_patient_id)
			self.assertEqual(report.patient_sex, "F")
			self.assertEqual(report.patient_age, "050Y")
			self.assertEqual(report.patient_age_years, 50.0)
			self.assertEqual(report.patient_weight, 80.0)
			self.assertEqual(report.patient_size, 1.8)
			self.assertEqual(report.study_uid, identifiers["study_uid"])
			self.assertEqual(report.series_uid, identifiers["series_uid"])
			self.assertEqual(report.sop_instance_uid, identifiers["sop_instance_uid"])
			self.assertEqual(report.total_events, 1)
			self.assertEqual(report.total_dlp, 145.8)
			self.assertEqual(len(report.events), 1)

			with csv_path.open("r", newline="", encoding="utf-8") as handle:
				csv_rows = list(csv.DictReader(handle))
			with json_path.open("r", encoding="utf-8") as handle:
				json_rows = json.load(handle)
			normalized_reports = repository.list_reports()
			normalized_events = repository.list_events()
			staged_reports = repository.list_staged_reports()
			staged_events = repository.list_staged_events()

			self.assertEqual(len(csv_rows), 1)
			self.assertEqual(csv_rows[0]["patient_id"], expected_patient_id)
			self.assertEqual(csv_rows[0]["patient_sex"], "F")
			self.assertEqual(csv_rows[0]["patient_age"], "050Y")
			self.assertEqual(csv_rows[0]["patient_age_years"], "50.0")
			self.assertEqual(csv_rows[0]["patient_weight"], "80.0")
			self.assertEqual(csv_rows[0]["patient_size"], "1.8")
			self.assertEqual(json_rows[0]["patient_sex"], "F")
			self.assertEqual(json_rows[0]["patient_id"], expected_patient_id)
			self.assertEqual(json_rows[0]["patient_age"], "050Y")
			self.assertEqual(json_rows[0]["patient_age_years"], 50.0)
			self.assertEqual(json_rows[0]["patient_weight"], 80.0)
			self.assertEqual(json_rows[0]["patient_size"], 1.8)
			self.assertEqual(len(json_rows[0]["events"]), 1)
			self.assertEqual(json_rows[0]["events"][0]["acquisition_type"], "Spiral Acquisition")
			self.assertEqual(len(normalized_reports), 1)
			self.assertEqual(normalized_reports[0]["sop_instance_uid"], report.sop_instance_uid)
			self.assertEqual(normalized_reports[0]["series_uid"], report.series_uid)
			self.assertEqual(normalized_reports[0]["patient_id"], expected_patient_id)
			self.assertEqual(normalized_reports[0]["patient_sex"], "F")
			self.assertEqual(normalized_reports[0]["patient_age"], "050Y")
			self.assertEqual(normalized_reports[0]["patient_age_years"], 50.0)
			self.assertEqual(normalized_reports[0]["patient_weight"], 80.0)
			self.assertEqual(normalized_reports[0]["patient_size"], 1.8)
			self.assertEqual(len(normalized_events), 1)
			self.assertEqual(len(staged_reports), 0)
			self.assertEqual(len(staged_events), 0)

	def test_real_file_parse_uses_protocol_when_event_label_missing(self):
		with tempfile.TemporaryDirectory() as tmp_dir:
			root = Path(tmp_dir)
			config_path = _write_config(root)
			dicom_path = root / "real_report_missing_label.dcm"
			_build_test_file(dicom_path, event_label=None)

			processor = ReportProcessor(
				parser=RDSRParser(strict=True),
				anonymization_config_path=config_path,
			)
			results = processor.process_files(dicom_path)

			self.assertEqual(len(results), 1)
			report = results[0].report
			self.assertEqual(report.parse_status, "ok")
			self.assertEqual(len(report.events), 1)
			self.assertEqual(report.events[0].protocol, "Lung screening")
			self.assertEqual(report.events[0].label, "Lung screening")

	def test_real_dataset_parse_uses_same_processing_pipeline(self):
		with tempfile.TemporaryDirectory() as tmp_dir:
			root = Path(tmp_dir)
			config_path = _write_config(root)
			dicom_path = root / "real_report.dcm"
			json_path = root / "reports.json"
			identifiers = _build_test_file(dicom_path)
			dataset = dcmread(dicom_path)
			expected_patient_id = PatientAnonymizer.from_config(config_path).anonymize("REAL001")

			processor = ReportProcessor(parser=RDSRParser(strict=True), anonymization_config_path=config_path)
			results = processor.process_datasets(dataset)
			processor.export_json(results, json_path)

			self.assertEqual(len(results), 1)
			self.assertIsNone(results[0].path)
			self.assertEqual(results[0].source, f"dataset:{identifiers['sop_instance_uid']}")
			self.assertEqual(results[0].report.patient_id, expected_patient_id)
			self.assertEqual(results[0].report.sop_instance_uid, identifiers["sop_instance_uid"])
			self.assertEqual(results[0].report.total_events, 1)

			with json_path.open("r", encoding="utf-8") as handle:
				json_rows = json.load(handle)

			self.assertEqual(len(json_rows), 1)
			self.assertEqual(json_rows[0]["patient_id"], expected_patient_id)
			self.assertEqual(len(json_rows[0]["events"]), 1)


if __name__ == "__main__":
	unittest.main()