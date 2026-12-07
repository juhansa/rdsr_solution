"""Top-level RDSR report model."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .summary import ModalitySummary

if TYPE_CHECKING:
	from .event import IrradiationEvent


class DoseReport:
	"""Top-level representation of a parsed DICOM RDSR.

	Parameters
	----------
	patient_id:
		Patient identifier parsed from the source file. In normal service use,
		this value is pseudonymized before export or persistence.
	patient_sex:
		Administrative patient sex from the source dataset.
	study_uid:
		DICOM Study Instance UID.
	series_uid:
		DICOM Series Instance UID.
	sop_instance_uid:
		DICOM SOP Instance UID for the RDSR object itself.
	study_date:
		Formatted study date string, typically ``YYYY-MM-DD`` when available.
	study_time:
		Formatted study time string, typically ``HH:MM:SS`` when available.
	study_description:
		Study description text from the source dataset.
	accession_number:
		Accession number associated with the study.
	patient_age:
		Raw DICOM age string such as ``045Y``.
	patient_weight:
		Patient weight in kilograms when available.
	patient_size:
		Patient size or height in meters when available.
	modality:
		High-level modality label of the report, such as ``CT``.

	Notes
	-----
	Additional runtime attributes such as ``device``, ``modality_summary``,
	``events``, ``parse_status``, and ``parse_warnings`` are populated after
	construction by the parser and service layers.
	"""

	def __init__(
		self,
		patient_id: str | None,
		patient_sex: str | None,
		study_uid: str | None,
		series_uid: str | None,
		sop_instance_uid: str | None,
		study_date: str | None,
		study_time: str | None,
		study_description: str | None,
		accession_number: str | None,
		patient_age: str | None,
		patient_weight: float | None,
		patient_size: float | None,
		modality: str | None,
	) -> None:
		self.patient_id = patient_id
		self.patient_sex = patient_sex
		self.study_uid = study_uid
		self.series_uid = series_uid
		self.sop_instance_uid = sop_instance_uid
		self.study_date = study_date
		self.study_time = study_time
		self.study_description = study_description
		self.accession_number = accession_number
		self.patient_age = patient_age
		self.patient_weight = patient_weight
		self.patient_size = patient_size
		self.modality = modality

		self.device: str | None = None
		self.modality_summary = ModalitySummary()
		self.events: list[IrradiationEvent] = []
		self.modality_parser: str | None = None
		self.parse_status: str = "ok"
		self.parse_warnings: list[str] = []

	@classmethod
	def empty(cls) -> "DoseReport":
		"""Return an empty report placeholder with all source fields unset.

		This is used for lenient parse-failure cases and for tests that need a
		minimal report object before fields are populated.
		"""
		return cls(
			patient_id=None,
			patient_sex=None,
			study_uid=None,
			series_uid=None,
			sop_instance_uid=None,
			study_date=None,
			study_time=None,
			study_description=None,
			accession_number=None,
			patient_age=None,
			patient_weight=None,
			patient_size=None,
			modality=None,
		)

	@property
	def patient_age_years(self) -> float | None:
		"""Return ``patient_age`` converted into years when possible.

		Recognized DICOM-style units are years (``Y``), months (``M``), weeks
		(``W``), and days (``D``). Invalid or missing values return ``None``.
		"""
		raw = (self.patient_age or "").strip()
		if not raw:
			return None
		unit = raw[-1].upper()
		numeric_part = raw[:-1] if unit.isalpha() else raw
		try:
			value = float(numeric_part)
		except ValueError:
			return None
		if unit.isalpha():
			divisors = {"Y": 1, "M": 12, "W": 52, "D": 365}
			if unit not in divisors:
				return None
			return round(value / divisors[unit], 3)
		return round(value, 3)

	@property
	def total_events(self) -> int | float | None:
		"""Compatibility accessor backed by modality summary totals."""
		return self.modality_summary.get_total("event_count")

	@property
	def total_dlp(self) -> int | float | None:
		"""Compatibility accessor backed by modality summary totals."""
		return self.modality_summary.get_total("total_dlp")

	def __repr__(self) -> str:
		return (
			f"DoseReport(patient_id={self.patient_id!r}, "
			f"study_date={self.study_date!r}, "
			f"study_time={self.study_time!r}, "
			f"sop_instance_uid={self.sop_instance_uid!r}, "
			f"events={len(self.events)})"
		)
