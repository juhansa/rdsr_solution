"""Connection configuration for PACS communication."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class DicomConfig:
	"""Immutable DICOM network settings for PACS query and retrieval.

	Attributes
	----------
	remote_ae_title, remote_ip, remote_port:
		AE title, host/IP, and port for the remote PACS.
	local_ae_title, local_ip, local_port:
		AE title, bind address, and listening port for the local storage SCP used
		to receive C-STORE requests during C-MOVE retrieval.
	"""

	remote_ae_title: str
	remote_ip: str
	remote_port: int
	local_ae_title: str
	local_ip: str = ""
	local_port: int | None = None


@dataclass(frozen=True)
class QueryConfig:
	"""Optional filters applied to a SERIES-level C-FIND query.

	The study date bounds are converted into a DICOM date range string and sent
	as ``StudyDate`` while patient date of birth bounds are sent as
	``PatientBirthDate`` and the query retrieve level remains ``SERIES``.
	String filters such as ``accession_number`` are passed through as provided,
	so callers can use DICOM wildcard matching like ``*12345*`` when supported
	by the PACS.
	"""

	modality: str | None = None
	patient_id: str | None = None
	accession_number: str | None = None
	study_description: str | None = None
	series_description: str | None = None
	station_name: str | None = None
	study_date_from: str | None = None
	study_date_to: str | None = None
	patient_dob_from: str | None = None
	patient_dob_to: str | None = None
