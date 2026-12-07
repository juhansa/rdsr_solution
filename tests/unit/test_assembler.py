from __future__ import annotations

import unittest

from pydicom.dataset import Dataset

from rdsr_parser import build_report, is_rdsr_dataset


def _code_item(code_value: str, code_meaning: str) -> Dataset:
	item = Dataset()
	item.CodeValue = code_value
	item.CodeMeaning = code_meaning
	return item


def _text_node(concept: str, value: str) -> Dataset:
	node = Dataset()
	node.ValueType = "TEXT"
	node.ConceptNameCodeSequence = [_code_item(concept, concept)]
	node.TextValue = value
	return node


def _num_node(concept: str, value: float, unit: str = "1") -> Dataset:
	node = Dataset()
	node.ValueType = "NUM"
	node.ConceptNameCodeSequence = [_code_item(concept, concept)]
	measured = Dataset()
	measured.NumericValue = value
	measured.MeasurementUnitsCodeSequence = [_code_item(unit, unit)]
	node.MeasuredValueSequence = [measured]
	return node


def _code_node(concept: str, code_value: str, meaning: str) -> Dataset:
	node = Dataset()
	node.ValueType = "CODE"
	node.ConceptNameCodeSequence = [_code_item(concept, concept)]
	node.ConceptCodeSequence = [_code_item(code_value, meaning)]
	return node


def _uidref_node(concept: str, uid: str) -> Dataset:
	node = Dataset()
	node.ValueType = "UIDREF"
	node.ConceptNameCodeSequence = [_code_item(concept, concept)]
	node.UID = uid
	return node


def _container_node(concept: str, children: list[Dataset]) -> Dataset:
	node = Dataset()
	node.ValueType = "CONTAINER"
	node.ConceptNameCodeSequence = [_code_item(concept, concept)]
	node.ContentSequence = children
	return node


def _build_ct_dataset(event_label: str | None = "Event 1") -> Dataset:
	ds = Dataset()
	ds.PatientID = "P001"
	ds.PatientSex = "F"
	ds.StudyInstanceUID = "1.2.3"
	ds.SeriesInstanceUID = "1.2.3.4"
	ds.SOPInstanceUID = "1.2.3.4.5.6"
	ds.StudyDate = "20260323"
	ds.StudyTime = "091530.123"
	ds.StudyDescription = "CT Chest"
	ds.AccessionNumber = "ACC-1"
	ds.PatientAge = "045Y"
	ds.PatientWeight = 72.5
	ds.PatientSize = 1.74
	ds.Modality = "CT"
	ds.SOPClassUID = "1.2.840.10008.5.1.4.1.1.88.67"

	source = _container_node(
		"113831",
		[
			_num_node("113733", 120.0, "kV"),
			_num_node("113734", 240.0, "mA"),
			_num_node("113834", 0.5, "s"),
		],
	)
	acquisition_parameters = _container_node(
		"113822",
		[
			_num_node("113824", 1.0, "s"),
			source,
		],
	)
	ct_dose = _container_node(
		"113829",
		[
			_num_node("113830", 7.1, "mGy"),
			_num_node("113838", 320.4, "mGy.cm"),
			_code_node("113835", "113691", "IEC Body Dosimetry Phantom"),
		],
	)
	acquisition_children = [
		_uidref_node("113769", "1.2.3.4.5"),
		_code_node("113820", "P5-08001", "Spiral Acquisition"),
		_text_node("125203", "Low dose chest"),
	]
	if event_label is not None:
		acquisition_children.append(_text_node("113605", event_label))
	acquisition_children.extend([acquisition_parameters, ct_dose])
	acquisition = _container_node("113819", acquisition_children)
	ds.ContentSequence = [
		_text_node("121013", "Scanner A"),
		_num_node("113812", 1),
		_num_node("113813", 320.4, "mGy.cm"),
		acquisition,
	]
	return ds


class BuildReportTests(unittest.TestCase):
	def test_is_rdsr_dataset_checks_sop_class_uid(self):
		ds = Dataset()
		ds.SOPClassUID = "1.2.840.10008.5.1.4.1.1.88.67"

		self.assertTrue(is_rdsr_dataset(ds))

	def test_is_rdsr_dataset_checks_file_meta_when_dataset_uid_missing(self):
		ds = Dataset()
		ds.file_meta = Dataset()
		ds.file_meta.MediaStorageSOPClassUID = "1.2.840.10008.5.1.4.1.1.88.67"

		self.assertTrue(is_rdsr_dataset(ds))

	def test_is_rdsr_dataset_rejects_other_sop_classes(self):
		ds = Dataset()
		ds.SOPClassUID = "1.2.840.10008.5.1.4.1.1.2"

		self.assertFalse(is_rdsr_dataset(ds))

	def test_build_report_creates_ct_domain_report(self):
		ds = _build_ct_dataset()

		report = build_report(ds)

		self.assertEqual(report.patient_id, "P001")
		self.assertEqual(report.patient_sex, "F")
		self.assertEqual(report.series_uid, "1.2.3.4")
		self.assertEqual(report.sop_instance_uid, "1.2.3.4.5.6")
		self.assertEqual(report.study_date, "2026-03-23")
		self.assertEqual(report.study_time, "09:15:30")
		self.assertEqual(report.device, "Scanner A")
		self.assertEqual(report.modality_parser, "CTParser")
		self.assertEqual(report.modality_summary.totals["event_count"], 1)
		self.assertEqual(report.modality_summary.totals["total_dlp"], 320.4)
		self.assertEqual(report.total_events, 1)
		self.assertEqual(report.total_dlp, 320.4)
		self.assertEqual(len(report.events), 1)

		event = report.events[0]
		self.assertEqual(event.uid, "1.2.3.4.5")
		self.assertEqual(event.acquisition_type, "Spiral Acquisition")
		self.assertEqual(event.protocol, "Low dose chest")
		self.assertEqual(event.label, "Event 1")
		self.assertEqual(event.kvp, 120.0)
		self.assertEqual(event.ctdivol, 7.1)
		self.assertEqual(event.dlp, 320.4)
		self.assertEqual(event.iec_phantom, "IEC Body Dosimetry Phantom")

	def test_build_report_uses_protocol_when_event_label_missing(self):
		ds = _build_ct_dataset(event_label=None)

		report = build_report(ds)

		self.assertEqual(len(report.events), 1)
		self.assertEqual(report.events[0].protocol, "Low dose chest")
		self.assertEqual(report.events[0].label, "Low dose chest")

	def test_build_report_uses_protocol_when_event_label_blank(self):
		ds = _build_ct_dataset(event_label="   ")

		report = build_report(ds)

		self.assertEqual(len(report.events), 1)
		self.assertEqual(report.events[0].protocol, "Low dose chest")
		self.assertEqual(report.events[0].label, "Low dose chest")

	def test_build_report_marks_unsupported_when_no_parser_matches(self):
		ds = Dataset()
		ds.PatientID = "P002"
		ds.Modality = "OT"
		ds.ContentSequence = []

		report = build_report(ds)

		self.assertEqual(report.parse_status, "unsupported_modality")
		self.assertIn("No modality parser matched this dataset", report.parse_warnings)


if __name__ == "__main__":
	unittest.main()