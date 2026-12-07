from __future__ import annotations

from dataclasses import FrozenInstanceError
import unittest

from rdsr_pacs import DicomConfig, SeriesRef


class PacsContractTests(unittest.TestCase):
	def test_series_ref_contains_uids_and_optional_metadata(self):
		series_ref = SeriesRef(
			study_uid="1.2.3",
			series_uid="1.2.3.4",
			study_description="CT Chest",
			series_description="Dose Report",
			station_name="CT-01",
		)

		self.assertEqual(series_ref.study_uid, "1.2.3")
		self.assertEqual(series_ref.series_uid, "1.2.3.4")
		self.assertEqual(series_ref.study_description, "CT Chest")
		self.assertEqual(series_ref.series_description, "Dose Report")
		self.assertEqual(series_ref.station_name, "CT-01")

	def test_dicom_config_is_immutable(self):
		config = DicomConfig(
			remote_ae_title="REMOTEAE",
			remote_ip="pacs.example.local",
			remote_port=104,
			local_ae_title="LOCALAE",
		)

		with self.assertRaises(FrozenInstanceError):
			config.remote_ip = "other-host"