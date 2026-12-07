"""Public API facade for PACS query and retrieval."""

from __future__ import annotations

from collections.abc import Iterable

from pydicom.dataset import Dataset

from .config import DicomConfig, QueryConfig
from .models import SeriesRef
from .query.client import query_series as _query_series
from .retrieve.client import retrieve as _retrieve


def query_series(dicom_config: DicomConfig, query_config: QueryConfig) -> list[SeriesRef]:
	"""Return unique series references that match a SERIES-level C-FIND query.

	This facade delegates to :mod:`rdsr_pacs.query` and returns only the
	study and series instance UIDs needed for subsequent retrieval.

	Parameters
	----------
	dicom_config:
		DICOM network settings for the target PACS.
	query_config:
		SERIES-level query filters such as modality, patient ID, study date
		range, and patient date-of-birth range.

	Returns
	-------
	list[SeriesRef]
		Unique series references suitable for :func:`retrieve`.
	"""

	return _query_series(dicom_config, query_config)


def retrieve(series: Iterable[SeriesRef], config: DicomConfig) -> Iterable[Dataset]:
	"""Stream datasets returned by C-MOVE for the referenced series.

	The returned iterable yields datasets as they are received by the local
	storage SCP configured through ``config``.

	Parameters
	----------
	series:
		Series references to retrieve.
	config:
		DICOM network settings, including the local bind address and port used
		for incoming C-STORE requests.

	Returns
	-------
	Iterable[Dataset]
		Iterator yielding datasets as they arrive from the PACS.
	"""

	return _retrieve(series, config)