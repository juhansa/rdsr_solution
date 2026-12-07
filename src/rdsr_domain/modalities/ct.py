"""CT-specific domain structures and shared projections."""

from __future__ import annotations

from dataclasses import dataclass

from ..event import IrradiationEvent


@dataclass
class CTIrradiationEvent(IrradiationEvent):
	"""CT-specific irradiation event.

	Attributes
	----------
	uid:
		Irradiation event UID inherited from :class:`IrradiationEvent`.
	acquisition_type:
		Human-readable CT acquisition type.
	protocol:
		Acquisition protocol or exam protocol label.
	label:
		Irradiation event label from the SR tree.
	kvp:
		Tube voltage in kilovolts.
	xray_tube_current:
		Tube current in milliamperes.
	exposure_time_per_rotation:
		Exposure time per rotation when provided by the report.
	ctdivol:
		CTDIvol value for the event.
	dlp:
		Dose Length Product for the event.
	iec_phantom:
		IEC phantom type text when present.
	"""

	acquisition_type: str | None = None
	protocol: str | None = None
	label: str | None = None

	kvp: float | None = None
	xray_tube_current: float | None = None
	exposure_time_per_rotation: float | None = None
	ctdivol: float | None = None
	dlp: float | None = None
	iec_phantom: str | None = None
