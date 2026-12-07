from __future__ import annotations

from queue import Queue
from threading import Thread
from time import sleep
import unittest
from unittest.mock import MagicMock, patch

from pydicom.dataset import Dataset
from pynetdicom.sop_class import StudyRootQueryRetrieveInformationModelMove

from rdsr_pacs import DicomConfig, RetrievalError, SeriesRef, retrieve


def _status(code: int | None):
	if code is None:
		return None
	status = MagicMock()
	status.Status = code
	return status


class RetrieveTests(unittest.TestCase):
	def setUp(self):
		self.config = DicomConfig(
			remote_ae_title="REMOTEAE",
			remote_ip="pacs.example.local",
			remote_port=104,
			local_ae_title="LOCALAE",
			local_port=11112,
		)
		self.series = [SeriesRef(study_uid="1.2.3", series_uid="1.2.3.4")]

	def test_retrieve_uses_series_level_uids_in_move_request(self):
		storage_server = MagicMock()
		association = MagicMock()
		association.send_c_move.return_value = [(_status(0x0000), None)]

		with patch("rdsr_pacs.retrieve.client._start_storage_scp", return_value=storage_server), patch(
			"rdsr_pacs.retrieve.client.open_association"
		) as open_assoc:
			open_assoc.return_value.__enter__.return_value = association

			list(retrieve(self.series, self.config))

		query = association.send_c_move.call_args.args[0]

		self.assertEqual(query.QueryRetrieveLevel, "SERIES")
		self.assertEqual(query.StudyInstanceUID, "1.2.3")
		self.assertEqual(query.SeriesInstanceUID, "1.2.3.4")

	def test_retrieve_requires_local_port(self):
		config = DicomConfig(
			remote_ae_title="REMOTEAE",
			remote_ip="pacs.example.local",
			remote_port=104,
			local_ae_title="LOCALAE",
		)

		with self.assertRaisesRegex(RetrievalError, "local_port"):
			list(retrieve(self.series, config))

	def test_retrieve_streams_datasets_and_shuts_down_server(self):
		storage_server = MagicMock()
		association = MagicMock()
		dataset = Dataset()
		dataset.SOPInstanceUID = "1.2.3.4.5"
		association.send_c_move.side_effect = [
			[
				(_status(0xFF00), None),
				(_status(0x0000), None),
			]
		]

		def start_storage_scp(_config, dataset_queue: Queue[Dataset]):
			dataset_queue.put(dataset)
			return storage_server

		with patch("rdsr_pacs.retrieve.client._start_storage_scp", side_effect=start_storage_scp), patch(
			"rdsr_pacs.retrieve.client.open_association"
		) as open_assoc:
			open_assoc.return_value.__enter__.return_value = association

			results = list(retrieve(self.series, self.config))

		self.assertEqual(results, [dataset])
		open_assoc.assert_called_once()
		self.assertIs(open_assoc.call_args.kwargs["requested_contexts"][0], StudyRootQueryRetrieveInformationModelMove)
		query = association.send_c_move.call_args.args[0]
		association.send_c_move.assert_called_once_with(query, "LOCALAE", StudyRootQueryRetrieveInformationModelMove)
		self.assertEqual(query.QueryRetrieveLevel, "SERIES")
		self.assertEqual(query.StudyInstanceUID, "1.2.3")
		self.assertEqual(query.SeriesInstanceUID, "1.2.3.4")
		storage_server.shutdown.assert_called_once_with()

	def test_retrieve_uses_local_ae_title_as_move_destination(self):
		storage_server = MagicMock()
		association = MagicMock()
		association.send_c_move.return_value = [(_status(0x0000), None)]
		config = DicomConfig(
			remote_ae_title="REMOTEAE",
			remote_ip="pacs.example.local",
			remote_port=104,
			local_ae_title="STOREAE",
			local_port=11112,
		)

		with patch("rdsr_pacs.retrieve.client._start_storage_scp", return_value=storage_server), patch(
			"rdsr_pacs.retrieve.client.open_association"
		) as open_assoc:
			open_assoc.return_value.__enter__.return_value = association

			list(retrieve(self.series, config))

		query = association.send_c_move.call_args.args[0]
		association.send_c_move.assert_called_once_with(query, "STOREAE", StudyRootQueryRetrieveInformationModelMove)

	def test_retrieve_raises_on_failed_move_status(self):
		storage_server = MagicMock()
		association = MagicMock()
		association.send_c_move.return_value = [(_status(0xA702), None)]

		with patch("rdsr_pacs.retrieve.client._start_storage_scp", return_value=storage_server), patch(
			"rdsr_pacs.retrieve.client.open_association"
		) as open_assoc:
			open_assoc.return_value.__enter__.return_value = association

			with self.assertRaisesRegex(RetrievalError, "0xA702"):
				list(retrieve(self.series, self.config))

		storage_server.shutdown.assert_called_once_with()

	def test_retrieve_continues_after_series_failure_and_raises_aggregate_error(self):
		storage_server = MagicMock()
		association = MagicMock()
		series = [
			SeriesRef(study_uid="1.2.3", series_uid="1.2.3.4"),
			SeriesRef(study_uid="1.2.3", series_uid="1.2.3.5"),
		]
		association.send_c_move.side_effect = [
			[(_status(0xA702), None)],
			[(_status(0x0000), None)],
		]

		with patch("rdsr_pacs.retrieve.client._start_storage_scp", return_value=storage_server), patch(
			"rdsr_pacs.retrieve.client.open_association"
		) as open_assoc:
			open_assoc.return_value.__enter__.return_value = association

			with self.assertRaisesRegex(RetrievalError, "1.2.3.4"):
				list(retrieve(series, self.config))

		self.assertEqual(association.send_c_move.call_count, 2)
		storage_server.shutdown.assert_called_once_with()

	def test_retrieve_treats_warning_status_as_non_fatal(self):
		storage_server = MagicMock()
		association = MagicMock()
		warning_status = _status(0xB000)
		warning_status.NumberOfCompletedSuboperations = 1
		warning_status.NumberOfFailedSuboperations = 0
		warning_status.NumberOfWarningSuboperations = 1
		association.send_c_move.return_value = [(warning_status, None)]

		with patch("rdsr_pacs.retrieve.client._start_storage_scp", return_value=storage_server), patch(
			"rdsr_pacs.retrieve.client.open_association"
		) as open_assoc:
			open_assoc.return_value.__enter__.return_value = association

			results = list(retrieve(self.series, self.config))

		self.assertEqual(results, [])

	def test_retrieve_returns_empty_iterator_for_no_series(self):
		results = list(retrieve([], self.config))

		self.assertEqual(results, [])

	def test_retrieve_captures_late_arriving_dataset_before_finishing(self):
		dataset = Dataset()
		dataset.SOPInstanceUID = "1.2.3.4.5"
		storage_server = MagicMock()
		association = MagicMock()
		association.send_c_move.return_value = [(_status(0x0000), None)]
		workers: list[Thread] = []

		def start_storage_scp(_config, dataset_queue: Queue[Dataset]):
			def put_late_dataset():
				sleep(0.01)
				dataset_queue.put(dataset)

			worker = Thread(target=put_late_dataset)
			workers.append(worker)
			worker.start()
			return storage_server

		try:
			with patch("rdsr_pacs.retrieve.client._start_storage_scp", side_effect=start_storage_scp), patch(
				"rdsr_pacs.retrieve.client.open_association"
			) as open_assoc:
				open_assoc.return_value.__enter__.return_value = association

				results = list(retrieve(self.series, self.config))
		finally:
			for worker in workers:
				worker.join()

		self.assertEqual(results, [dataset])