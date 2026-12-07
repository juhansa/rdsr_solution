"""Association helpers built on top of pynetdicom."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from contextlib import contextmanager
import logging

from pynetdicom import AE

from rdsr_pacs.config import DicomConfig


logger = logging.getLogger(__name__)


class AssociationError(RuntimeError):
	"""Raised when the client cannot establish a DICOM association."""


@contextmanager
def open_association(
	config: DicomConfig,
	*,
	requested_contexts: Iterable[object] | None = None,
) -> Iterator[object]:
	"""Open a client association with the requested presentation contexts.

	Parameters
	----------
	config:
		Network settings for the target PACS and local AE title.
	requested_contexts:
		Presentation contexts to request before associating.

	Yields
	------
	object
		Established pynetdicom association object.

	Raises
	------
	AssociationError
		If the association is rejected or cannot be established.
	"""

	logger.debug(
		"Opening DICOM association to %s:%s as %s -> %s",
		config.remote_ip,
		config.remote_port,
		config.local_ae_title,
		config.remote_ae_title,
	)
	ae = AE(ae_title=config.local_ae_title)
	for context in requested_contexts or ():
		ae.add_requested_context(context)

	association = ae.associate(
		config.remote_ip,
		config.remote_port,
		ae_title=config.remote_ae_title,
	)
	if not association.is_established:
		logger.warning(
			"Failed to establish DICOM association to %s:%s",
			config.remote_ip,
			config.remote_port,
		)
		raise AssociationError(
			f"Failed to establish DICOM association to {config.remote_ip}:{config.remote_port}"
		)

	try:
		logger.debug("DICOM association established")
		yield association
	finally:
		logger.debug("Releasing DICOM association")
		association.release()