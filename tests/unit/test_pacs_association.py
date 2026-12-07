from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch

from rdsr_pacs import AssociationError, DicomConfig, open_association


class OpenAssociationTests(unittest.TestCase):
	def setUp(self):
		self.config = DicomConfig(
			remote_ae_title="REMOTEAE",
			remote_ip="pacs.example.local",
			remote_port=104,
			local_ae_title="LOCALAE",
		)

	def test_open_association_connects_and_releases(self):
		association = MagicMock()
		association.is_established = True

		with patch("rdsr_pacs.dicom.association.AE") as ae_class:
			ae_instance = ae_class.return_value
			ae_instance.associate.return_value = association

			with open_association(self.config) as active_association:
				self.assertIs(active_association, association)

		ae_class.assert_called_once_with(ae_title="LOCALAE")
		ae_instance.associate.assert_called_once_with(
			"pacs.example.local",
			104,
			ae_title="REMOTEAE",
		)
		association.release.assert_called_once_with()

	def test_open_association_raises_when_connection_fails(self):
		association = MagicMock()
		association.is_established = False

		with patch("rdsr_pacs.dicom.association.AE") as ae_class:
			ae_class.return_value.associate.return_value = association

			with self.assertRaises(AssociationError):
				with open_association(self.config):
					self.fail("Association should not be yielded when connection fails")

		association.release.assert_not_called()

	def test_open_association_releases_on_exception(self):
		association = MagicMock()
		association.is_established = True

		with patch("rdsr_pacs.dicom.association.AE") as ae_class:
			ae_class.return_value.associate.return_value = association

			with self.assertRaisesRegex(RuntimeError, "boom"):
				with open_association(self.config):
					raise RuntimeError("boom")

		association.release.assert_called_once_with()

	def test_open_association_adds_requested_contexts(self):
		association = MagicMock()
		association.is_established = True

		with patch("rdsr_pacs.dicom.association.AE") as ae_class:
			ae_instance = ae_class.return_value
			ae_instance.associate.return_value = association

			with open_association(self.config, requested_contexts=["ctx-a", "ctx-b"]):
				pass

		ae_instance.add_requested_context.assert_any_call("ctx-a")
		ae_instance.add_requested_context.assert_any_call("ctx-b")