from __future__ import annotations

import unittest
from unittest.mock import patch, sentinel

from rdsr_pacs import DicomConfig, QueryConfig, SeriesRef, query_series, retrieve


class PacsApiTests(unittest.TestCase):
	def setUp(self):
		self.config = DicomConfig(
			remote_ae_title="REMOTEAE",
			remote_ip="pacs.example.local",
			remote_port=104,
			local_ae_title="LOCALAE",
		)

	def test_query_series_delegates_to_query_client(self):
		query_config = QueryConfig(modality="SR", patient_id="PAT-001")

		with patch("rdsr_pacs.api._query_series", return_value=[sentinel.series_ref]) as query_impl:
			result = query_series(self.config, query_config)

		self.assertEqual(result, [sentinel.series_ref])
		query_impl.assert_called_once_with(self.config, query_config)

	def test_retrieve_delegates_to_retrieve_client(self):
		series = [SeriesRef(study_uid="1.2.3", series_uid="1.2.3.4")]
		returned = iter([sentinel.dataset])

		with patch("rdsr_pacs.api._retrieve", return_value=returned) as retrieve_impl:
			result = retrieve(series, self.config)

		self.assertIs(result, returned)
		retrieve_impl.assert_called_once_with(series, self.config)