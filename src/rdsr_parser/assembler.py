"""Build domain reports from DICOM datasets."""

from __future__ import annotations

from rdsr_domain.report import DoseReport

from .codes.common import C_DEVICE_OBSERVER_NAME
from .modalities.registry import ModalityParserRegistry
from .sr.node import SRNode


def build_report(ds, parser_registry: ModalityParserRegistry | None = None) -> DoseReport:
	"""Build a :class:`DoseReport` from an already-loaded pydicom dataset.

	Parameters
	----------
	ds:
		Loaded pydicom dataset representing an RDSR instance.
	parser_registry:
		Optional modality parser registry. When omitted, a default
		:class:`ModalityParserRegistry` is created for the call.

	Returns
	-------
	DoseReport
		Parsed domain report containing common metadata, modality summary,
		and irradiation events when a matching modality parser is available.

	Notes
	-----
	Unsupported modalities and not-yet-implemented modality parsers do not
	raise here. Instead, the returned report records the condition in
	``parse_status`` and ``parse_warnings``.
	"""
	report = DoseReport(
		patient_id=_str(ds, "PatientID"),
		patient_sex=_str(ds, "PatientSex"),
		study_uid=_str(ds, "StudyInstanceUID"),
		series_uid=_str(ds, "SeriesInstanceUID"),
		sop_instance_uid=_str(ds, "SOPInstanceUID"),
		study_date=_format_date(_str(ds, "StudyDate") or ""),
		study_time=_format_time(_str(ds, "StudyTime") or ""),
		study_description=_str(ds, "StudyDescription"),
		accession_number=_str(ds, "AccessionNumber"),
		patient_age=_str(ds, "PatientAge"),
		patient_weight=_float(ds, "PatientWeight"),
		patient_size=_float(ds, "PatientSize"),
		modality=_str(ds, "Modality"),
	)

	root = SRNode(ds)
	registry = parser_registry or ModalityParserRegistry()

	device_nodes = root.find_all(C_DEVICE_OBSERVER_NAME)
	if device_nodes:
		report.device = device_nodes[0].text_value

	parser = registry.resolve(ds, root)
	if parser is not None:
		report.modality_parser = parser.__class__.__name__
		try:
			report.modality_summary = parser.extract_dose_summary(root)
			report.events = parser.parse_events(root)
		except NotImplementedError as exc:
			report.parse_status = "not_implemented"
			report.parse_warnings.append(str(exc))
	else:
		report.parse_status = "unsupported_modality"
		report.parse_warnings.append("No modality parser matched this dataset")

	return report


def _str(ds, tag: str) -> str | None:
	val = getattr(ds, tag, None)
	return str(val) if val is not None else None


def _float(ds, tag: str) -> float | None:
	val = getattr(ds, tag, None)
	if val is None:
		return None
	try:
		return float(val)
	except (TypeError, ValueError):
		return None


def _format_date(raw: str) -> str:
	if len(raw) == 8 and raw.isdigit():
		return f"{raw[0:4]}-{raw[4:6]}-{raw[6:8]}"
	return raw


def _format_time(raw: str) -> str:
	main = raw.split(".", 1)[0]
	if len(main) >= 2 and main.isdigit():
		hours = main[0:2]
		minutes = main[2:4] if len(main) >= 4 else "00"
		seconds = main[4:6] if len(main) >= 6 else "00"
		return f"{hours}:{minutes}:{seconds}"
	return raw