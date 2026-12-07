from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch

from pydicom.dataset import Dataset
from pynetdicom.sop_class import StudyRootQueryRetrieveInformationModelFind

from rdsr_pacs import DicomConfig, QueryConfig, QueryError, SeriesRef, query_series


def _status(code: int | None):
	if code is None:
		return None
	status = MagicMock()
	status.Status = code
	return status


def _identifier(
	*,
	study_uid: str = "1.2.3",
	series_uid: str = "1.2.3.4",
	modality: str = "SR",
	patient_id: str = "PAT-001",
	patient_birth_date: str = "19800101",
	accession_number: str = "ACC-001",
	study_description: str = "CT CHEST",
	series_description: str = "DOSE REPORT",
	station_name: str = "CT-SCANNER-01",
):
	identifier = Dataset()
	identifier.StudyInstanceUID = study_uid
	identifier.SeriesInstanceUID = series_uid
	identifier.Modality = modality
	identifier.PatientID = patient_id
	identifier.PatientBirthDate = patient_birth_date
	identifier.AccessionNumber = accession_number
	identifier.StudyDescription = study_description
	identifier.SeriesDescription = series_description
	identifier.StationName = station_name
	return identifier


def _expected_series_ref(series_uid: str = "1.2.3.4"):
	return SeriesRef(
		study_uid="1.2.3",
		series_uid=series_uid,
		study_description="CT CHEST",
		series_description="DOSE REPORT",
		station_name="CT-SCANNER-01",
	)


class QuerySeriesTests(unittest.TestCase):
	def setUp(self):
		self.config = DicomConfig(
			remote_ae_title="REMOTEAE",
			remote_ip="pacs.example.local",
			remote_port=104,
			local_ae_title="LOCALAE",
		)

	def test_query_series_requests_minimal_fields(self):
		association = MagicMock()
		association.send_c_find.return_value = [(_status(0x0000), None)]

		with patch("rdsr_pacs.query.client.open_association") as open_assoc:
			open_assoc.return_value.__enter__.return_value = association

			query_series(self.config, QueryConfig())

		query = association.send_c_find.call_args.args[0]

		self.assertEqual(query.QueryRetrieveLevel, "SERIES")
		self.assertEqual(query.StudyInstanceUID, "")
		self.assertEqual(query.SeriesInstanceUID, "")
		self.assertEqual(query.PatientID, "")
		self.assertEqual(query.AccessionNumber, "")
		self.assertEqual(query.StudyDescription, "")
		self.assertEqual(query.SeriesDescription, "")
		self.assertEqual(query.StationName, "")
		self.assertEqual(query.StudyDate, "")
		self.assertEqual(query.PatientBirthDate, "")

	def test_query_series_applies_generic_filters_to_request(self):
		association = MagicMock()
		association.send_c_find.return_value = [(_status(0x0000), None)]

		with patch("rdsr_pacs.query.client.open_association") as open_assoc:
			open_assoc.return_value.__enter__.return_value = association

			query_series(
				self.config,
				QueryConfig(
					modality="SR",
					patient_id="PAT-123",
					accession_number="ACC-123",
					study_description="CT ABDOMEN",
					series_description="RDSR",
					station_name="CT-ROOM-2",
					study_date_from="20260101",
					study_date_to="20260131",
					patient_dob_from="19700101",
					patient_dob_to="19800101",
				)
			)

		query = association.send_c_find.call_args.args[0]

		self.assertEqual(query.Modality, "SR")
		self.assertEqual(query.PatientID, "PAT-123")
		self.assertEqual(query.AccessionNumber, "ACC-123")
		self.assertEqual(query.StudyDescription, "CT ABDOMEN")
		self.assertEqual(query.SeriesDescription, "RDSR")
		self.assertEqual(query.StationName, "CT-ROOM-2")
		self.assertEqual(query.StudyDate, "20260101-20260131")
		self.assertEqual(query.PatientBirthDate, "19700101-19800101")

	def test_query_series_returns_series_refs_for_matching_results(self):
		association = MagicMock()
		association.send_c_find.return_value = [
			(_status(0xFF00), _identifier()),
			(_status(0x0000), None),
		]

		with patch("rdsr_pacs.query.client.open_association") as open_assoc:
			open_assoc.return_value.__enter__.return_value = association

			results = query_series(self.config, QueryConfig(modality="SR"))

		self.assertEqual(results, [_expected_series_ref()])
		open_assoc.assert_called_once()
		self.assertIs(open_assoc.call_args.kwargs["requested_contexts"][0], StudyRootQueryRetrieveInformationModelFind)
		association.send_c_find.assert_called_once()

	def test_query_series_filters_non_matching_modality(self):
		association = MagicMock()
		association.send_c_find.return_value = [
			(_status(0xFF00), _identifier(modality="CT")),
			(_status(0x0000), None),
		]

		with patch("rdsr_pacs.query.client.open_association") as open_assoc:
			open_assoc.return_value.__enter__.return_value = association

			results = query_series(self.config, QueryConfig(modality="SR"))

		self.assertEqual(results, [])

	def test_query_series_deduplicates_duplicate_series(self):
		association = MagicMock()
		association.send_c_find.return_value = [
			(_status(0xFF00), _identifier()),
			(_status(0xFF01), _identifier()),
			(_status(0x0000), None),
		]

		with patch("rdsr_pacs.query.client.open_association") as open_assoc:
			open_assoc.return_value.__enter__.return_value = association

			results = query_series(self.config, QueryConfig())

		self.assertEqual(results, [_expected_series_ref()])

	def test_query_series_raises_on_failed_status(self):
		association = MagicMock()
		association.send_c_find.return_value = [(_status(0xA700), None)]

		with patch("rdsr_pacs.query.client.open_association") as open_assoc:
			open_assoc.return_value.__enter__.return_value = association

			with self.assertRaisesRegex(QueryError, "0xA700"):
				query_series(self.config, QueryConfig())

	def test_query_series_raises_when_identifier_is_missing_required_uids(self):
		identifier = Dataset()
		association = MagicMock()
		association.send_c_find.return_value = [
			(_status(0xFF00), identifier),
			(_status(0x0000), None),
		]

		with patch("rdsr_pacs.query.client.open_association") as open_assoc:
			open_assoc.return_value.__enter__.return_value = association

			with self.assertRaisesRegex(QueryError, "missing study or series"):
				query_series(self.config, QueryConfig())

	def test_query_series_filters_by_patient_id(self):
		association = MagicMock()
		association.send_c_find.return_value = [
			(_status(0xFF00), _identifier(patient_id="OTHER")),
			(_status(0xFF00), _identifier(patient_id="PAT-001", series_uid="1.2.3.5")),
			(_status(0x0000), None),
		]

		with patch("rdsr_pacs.query.client.open_association") as open_assoc:
			open_assoc.return_value.__enter__.return_value = association

			results = query_series(self.config, QueryConfig(patient_id="PAT-001"))

		self.assertEqual(results, [_expected_series_ref("1.2.3.5")])

	def test_query_series_filters_by_accession_number(self):
		association = MagicMock()
		association.send_c_find.return_value = [
			(_status(0xFF00), _identifier(accession_number="OTHER")),
			(_status(0xFF00), _identifier(accession_number="ACC-001", series_uid="1.2.3.5")),
			(_status(0x0000), None),
		]

		with patch("rdsr_pacs.query.client.open_association") as open_assoc:
			open_assoc.return_value.__enter__.return_value = association

			results = query_series(self.config, QueryConfig(accession_number="ACC-001"))

		self.assertEqual(results, [_expected_series_ref("1.2.3.5")])

	def test_query_series_filters_by_accession_number_with_wildcard(self):
		association = MagicMock()
		association.send_c_find.return_value = [
			(_status(0xFF00), _identifier(accession_number="XYZ-999")),
			(_status(0xFF00), _identifier(accession_number="ACC-001-REV", series_uid="1.2.3.5")),
			(_status(0x0000), None),
		]

		with patch("rdsr_pacs.query.client.open_association") as open_assoc:
			open_assoc.return_value.__enter__.return_value = association

			results = query_series(self.config, QueryConfig(accession_number="ACC-001*"))

		self.assertEqual(results, [_expected_series_ref("1.2.3.5")])

	def test_query_series_filters_by_patient_dob_range(self):
		association = MagicMock()
		association.send_c_find.return_value = [
			(_status(0xFF00), _identifier(patient_birth_date="19691231")),
			(_status(0xFF00), _identifier(patient_birth_date="19750320", series_uid="1.2.3.5")),
			(_status(0x0000), None),
		]

		with patch("rdsr_pacs.query.client.open_association") as open_assoc:
			open_assoc.return_value.__enter__.return_value = association

			results = query_series(
				self.config,
				QueryConfig(patient_dob_from="19700101", patient_dob_to="19800101"),
			)

		self.assertEqual(results, [_expected_series_ref("1.2.3.5")])

	def test_query_series_filters_by_study_series_and_station_metadata(self):
		association = MagicMock()
		association.send_c_find.return_value = [
			(
				_status(0xFF00),
				_identifier(
					study_description="CT HEAD",
					series_description="RDSR",
					station_name="CT-ROOM-9",
				),
			),
			(
				_status(0xFF00),
				_identifier(
					series_uid="1.2.3.5",
					study_description="CT CHEST",
					series_description="DOSE REPORT",
					station_name="CT-SCANNER-01",
				),
			),
			(_status(0x0000), None),
		]

		with patch("rdsr_pacs.query.client.open_association") as open_assoc:
			open_assoc.return_value.__enter__.return_value = association

			results = query_series(
				self.config,
				QueryConfig(
					study_description="CT CHEST",
					series_description="DOSE*",
					station_name="CT-SCANNER-01",
				),
			)

		self.assertEqual(results, [_expected_series_ref("1.2.3.5")])
