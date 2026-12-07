"""Entry point for converting DICOM RDSR datasets into DoseReport objects."""

from pydicom.dataset import Dataset

from rdsr_domain.report import DoseReport

from .assembler import build_report
from .codes.common import XRAY_RDSR_SOP_CLASS_UID
from .exceptions import RDSRParseError


def is_rdsr_dataset(dataset: Dataset) -> bool:
	"""Return ``True`` when *dataset* declares the X-Ray Radiation Dose SR SOP class."""
	sop_class_uid = getattr(dataset, "SOPClassUID", None)
	if sop_class_uid is None:
		file_meta = getattr(dataset, "file_meta", None)
		sop_class_uid = getattr(file_meta, "MediaStorageSOPClassUID", None)
	return str(sop_class_uid) == XRAY_RDSR_SOP_CLASS_UID


class RDSRParser:
	"""Parse a DICOM RDSR dataset into a :class:`DoseReport`.

	Parameters
	----------
	strict:
		When ``True`` (default), any parsing failure raises
		:class:`RDSRParseError`. When ``False``, failures are captured and
		returned as a :class:`DoseReport` with ``parse_status="parse_error"``
		and the exception message in ``parse_warnings``.
	"""

	def __init__(self, strict: bool = True):
		self.strict = strict

	def parse(self, dataset: Dataset, strict: bool | None = None) -> DoseReport:
		"""Parse an RDSR dataset and return a :class:`DoseReport`.

		Parameters
		----------
		dataset:
			Loaded pydicom dataset representing one DICOM RDSR instance.
		strict:
			Overrides the instance-level ``strict`` setting for this call.
			If ``None``, the instance default is used.

		Returns
		-------
		DoseReport
			Populated with patient/study/device metadata, irradiation events
			and a modality-specific dose summary.

		Raises
		------
		RDSRParseError
			When ``strict=True`` and parsing fails for any reason.
		"""
		use_strict = self.strict if strict is None else strict

		try:
			return build_report(dataset)
		except Exception as exc:
			dataset_identifier = getattr(dataset, "SOPInstanceUID", None)
			message = "Failed to parse RDSR dataset"
			if dataset_identifier:
				message = f"{message}: {dataset_identifier}"
			if use_strict:
				raise RDSRParseError(message) from exc

			report = DoseReport.empty()
			report.parse_status = "parse_error"
			report.parse_warnings.append(str(exc))
			return report
