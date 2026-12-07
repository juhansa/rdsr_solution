"""CT RDSR parser implementing DICOM TID 10011."""

from __future__ import annotations

from ..codes.ct import (
	C_ACQUISITION,
	C_ACQUISITION_PARAMETERS,
	C_ACQUISITION_TYPE,
	C_CT_DOSE,
	C_CTDIVOL,
	C_DLP,
	C_EVENT_LABEL,
	C_EVENT_UID,
	C_EXPOSURE_TIME_PER_ROTATION,
	C_IEC_PHANTOM,
	C_KVP,
	C_PROTOCOL,
	C_SOURCE_PARAMETERS,
	C_TOTAL_DLP,
	C_TOTAL_EVENTS,
	C_TUBE_CURRENT,
)
from ..sr.node import SRNode
from .base import BaseModalityParser
from rdsr_domain.modalities.ct import CTIrradiationEvent
from rdsr_domain.summary import ModalitySummary


class CTParser(BaseModalityParser):
	"""Parses CT RDSR irradiation events (DICOM TID 10011)."""

	SUPPORTED_SOP_CLASS_UIDS = {BaseModalityParser.XRAY_RDSR_SOP_CLASS_UID}

	def can_parse(self, root: SRNode) -> bool:
		return bool(
			root.find_all(C_ACQUISITION)
			or root.find_all(C_TOTAL_DLP)
			or root.find_all(C_TOTAL_EVENTS)
		)

	def extract_dose_summary(self, root: SRNode) -> ModalitySummary:
		summary = ModalitySummary(
			modality="CT",
			totals={
				"event_count": None,
				"total_dlp": None,
			},
		)

		total_nodes = root.find_all(C_TOTAL_EVENTS)
		if total_nodes and total_nodes[0].numeric_value is not None:
			summary.totals["event_count"] = int(total_nodes[0].numeric_value)

		dlp_nodes = root.find_all(C_TOTAL_DLP)
		if dlp_nodes:
			summary.totals["total_dlp"] = dlp_nodes[0].numeric_value

		return summary

	def parse_events(self, root: SRNode) -> list[CTIrradiationEvent]:
		return [self._parse_acquisition(node) for node in root.find_all(C_ACQUISITION)]

	def _parse_acquisition(self, acq: SRNode) -> CTIrradiationEvent:
		source = self._find_source_parameters(acq)
		ct_dose = acq.find_child(C_CT_DOSE)
		protocol = acq.child_value(C_PROTOCOL)
		label = acq.child_value(C_EVENT_LABEL)
		if label is not None and isinstance(label, str):
			label = label.strip() or None
		if protocol is not None and isinstance(protocol, str):
			protocol = protocol.strip() or None
		if label is None:
			label = protocol

		return CTIrradiationEvent(
			uid=acq.child_value(C_EVENT_UID),
			acquisition_type=acq.child_value(C_ACQUISITION_TYPE),
			protocol=protocol,
			label=label,
			kvp=source.child_numeric_value(C_KVP) if source else None,
			xray_tube_current=source.child_numeric_value(C_TUBE_CURRENT) if source else None,
			exposure_time_per_rotation=(
				source.child_numeric_value(C_EXPOSURE_TIME_PER_ROTATION) if source else None
			),
			ctdivol=ct_dose.child_numeric_value(C_CTDIVOL) if ct_dose else None,
			dlp=ct_dose.child_numeric_value(C_DLP) if ct_dose else None,
			iec_phantom=ct_dose.child_value(C_IEC_PHANTOM) if ct_dose else None,
		)

	def _find_source_parameters(self, acq: SRNode) -> SRNode | None:
		acquisition_parameters = acq.find_child(C_ACQUISITION_PARAMETERS)
		if acquisition_parameters:
			source = acquisition_parameters.find_child(C_SOURCE_PARAMETERS)
			if source:
				return source

		return acq.find_child(C_SOURCE_PARAMETERS)
