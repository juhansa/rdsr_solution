"""Query client for discovering series in a PACS."""

from __future__ import annotations

from fnmatch import fnmatchcase
import logging

from pydicom.dataset import Dataset
from pynetdicom.sop_class import StudyRootQueryRetrieveInformationModelFind

from rdsr_pacs.config import DicomConfig, QueryConfig
from rdsr_pacs.dicom.association import open_association
from rdsr_pacs.models import SeriesRef


logger = logging.getLogger(__name__)
PENDING_FIND_STATUSES = {0xFF00, 0xFF01}
SUCCESS_FIND_STATUS = 0x0000


class QueryError(RuntimeError):
	"""Raised when SERIES-level C-FIND results cannot be used safely."""


def build_series_query_dataset(query_config: QueryConfig) -> Dataset:
	"""Build the outbound SERIES-level C-FIND identifier.

	The dataset always includes empty UID placeholders required for result
	matches and applies any configured modality, patient ID, accession number,
	study and series descriptions, station name, study date filters, and
	patient date of birth filters.

	Parameters
	----------
	query_config:
		SERIES-level query filters to encode into the outgoing identifier.

	Returns
	-------
	Dataset
		C-FIND identifier dataset ready to send to the PACS.
	"""

	query = Dataset()
	query.QueryRetrieveLevel = "SERIES"
	query.StudyInstanceUID = ""
	query.SeriesInstanceUID = ""
	query.PatientID = ""
	query.AccessionNumber = ""
	query.StudyDescription = ""
	query.SeriesDescription = ""
	query.StationName = ""
	query.StudyDate = ""
	query.PatientBirthDate = ""

	if query_config.modality is not None:
		query.Modality = query_config.modality
	if query_config.patient_id is not None:
		query.PatientID = query_config.patient_id
	if query_config.accession_number is not None:
		query.AccessionNumber = query_config.accession_number
	if query_config.study_description is not None:
		query.StudyDescription = query_config.study_description
	if query_config.series_description is not None:
		query.SeriesDescription = query_config.series_description
	if query_config.station_name is not None:
		query.StationName = query_config.station_name

	study_date = _build_study_date_range(query_config)
	if study_date is not None:
		query.StudyDate = study_date

	patient_birth_date = _build_patient_birth_date_range(query_config)
	if patient_birth_date is not None:
		query.PatientBirthDate = patient_birth_date

	return query


def query_series(dicom_config: DicomConfig, query_config: QueryConfig) -> list[SeriesRef]:
	"""Run a SERIES-level C-FIND query and return unique matching series.

	Responses are deduplicated by ``(StudyInstanceUID, SeriesInstanceUID)`` and
	filtered again client-side because PACS servers may omit or broaden matching
	attributes in pending responses. String filters are passed through as
	provided, including DICOM wildcard patterns such as ``*12345*``.

	Parameters
	----------
	dicom_config:
		DICOM network settings for the PACS association.
	query_config:
		SERIES-level filters to apply to the query.

	Returns
	-------
	list[SeriesRef]
		Unique series references extracted from matching C-FIND responses.

	Raises
	------
	QueryError
		If the query fails or a response is missing the required study or series
		instance UID.
	"""

	query = build_series_query_dataset(query_config)
	results: list[SeriesRef] = []
	seen: set[tuple[str, str]] = set()
	logger.debug("Starting SERIES-level C-FIND query with filters %s", query_config)

	with open_association(
		dicom_config,
		requested_contexts=[StudyRootQueryRetrieveInformationModelFind],
	) as association:
		for status, identifier in association.send_c_find(
			query,
			StudyRootQueryRetrieveInformationModelFind,
		):
			status_code = getattr(status, "Status", None)
			if status_code in PENDING_FIND_STATUSES:
				if not _matches_query(identifier, query_config):
					logger.debug(
						"Ignoring non-matching or empty C-FIND match with status %s",
						format_status(status_code),
					)
					continue

				series_ref = _series_ref_from_identifier(identifier)
				series_key = (series_ref.study_uid, series_ref.series_uid)
				if series_key not in seen:
					seen.add(series_key)
					results.append(series_ref)
					logger.debug(
						"Accepted series match study=%s series=%s",
						series_ref.study_uid,
						series_ref.series_uid,
					)
			elif status_code == SUCCESS_FIND_STATUS:
				logger.debug("C-FIND query completed successfully")
				continue
			else:
				logger.warning(
					"C-FIND query failed with status %s",
					format_status(status_code),
				)
				raise QueryError(
					f"C-FIND failed with status {format_status(status_code)}"
				)

	logger.debug("SERIES-level C-FIND returned %s unique series", len(results))
	return results
def _matches_query(identifier: Dataset | None, query_config: QueryConfig) -> bool:
	if identifier is None:
		return False
	if query_config.modality is not None and getattr(identifier, "Modality", "") not in ("", query_config.modality):
		return False
	if query_config.patient_id is not None and getattr(identifier, "PatientID", "") not in ("", query_config.patient_id):
		return False
	if not _matches_string_filter(getattr(identifier, "AccessionNumber", ""), query_config.accession_number):
		return False
	if not _matches_string_filter(getattr(identifier, "StudyDescription", ""), query_config.study_description):
		return False
	if not _matches_string_filter(getattr(identifier, "SeriesDescription", ""), query_config.series_description):
		return False
	if not _matches_string_filter(getattr(identifier, "StationName", ""), query_config.station_name):
		return False
	if not _matches_date_range(
		getattr(identifier, "PatientBirthDate", ""),
		query_config.patient_dob_from,
		query_config.patient_dob_to,
	):
		return False
	return True


def _matches_string_filter(actual: str, expected: str | None) -> bool:
	if expected is None:
		return True
	if actual == "":
		return True
	if "*" in expected or "?" in expected:
		return fnmatchcase(actual, expected)
	return actual == expected


def _series_ref_from_identifier(identifier: Dataset) -> SeriesRef:
	study_uid = getattr(identifier, "StudyInstanceUID", "")
	series_uid = getattr(identifier, "SeriesInstanceUID", "")
	if not study_uid or not series_uid:
		raise QueryError("C-FIND response missing study or series instance UID")
	return SeriesRef(
		study_uid=study_uid,
		series_uid=series_uid,
		study_description=_optional_str(getattr(identifier, "StudyDescription", "")),
		series_description=_optional_str(getattr(identifier, "SeriesDescription", "")),
		station_name=_optional_str(getattr(identifier, "StationName", "")),
	)


def _optional_str(value: object) -> str | None:
	if isinstance(value, str) and value != "":
		return value
	return None


def format_status(status_code: int | None) -> str:
	"""Format a DICOM status code for logs and exception messages.

	Parameters
	----------
	status_code:
		Raw DICOM status code, or ``None`` when no usable status was returned.

	Returns
	-------
	str
		Uppercase hexadecimal text such as ``0x0000``, or ``<unknown>`` when the
		status code is missing.
	"""

	if status_code is None:
		return "<unknown>"
	return f"0x{status_code:04X}"


def _build_study_date_range(query_config: QueryConfig) -> str | None:
	start = query_config.study_date_from
	end = query_config.study_date_to
	if start is None and end is None:
		return None
	if start is not None and end is not None:
		return f"{start}-{end}"
	if start is not None:
		return f"{start}-"
	return f"-{end}"


def _build_patient_birth_date_range(query_config: QueryConfig) -> str | None:
	start = query_config.patient_dob_from
	end = query_config.patient_dob_to
	if start is None and end is None:
		return None
	if start is not None and end is not None:
		return f"{start}-{end}"
	if start is not None:
		return f"{start}-"
	return f"-{end}"


def _matches_date_range(actual: str, start: str | None, end: str | None) -> bool:
	if start is None and end is None:
		return True
	if actual == "":
		return True
	actual_date = _normalize_date(actual)
	if actual_date is None:
		return True
	if start is not None:
		start_date = _normalize_date(start)
		if start_date is not None and actual_date < start_date:
			return False
	if end is not None:
		end_date = _normalize_date(end)
		if end_date is not None and actual_date > end_date:
			return False
	return True


def _normalize_date(value: str) -> str | None:
	digits_only = "".join(char for char in value if char.isdigit())
	if len(digits_only) != 8:
		return None
	return digits_only