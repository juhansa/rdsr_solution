"""MG-specific domain structures."""

from __future__ import annotations

from dataclasses import dataclass

from ..event import IrradiationEvent


@dataclass
class MGIrradiationEvent(IrradiationEvent):
	"""Placeholder MG-specific irradiation event model.

	This class currently acts as the domain ownership anchor for future MG
	field definitions. It intentionally has no MG-specific fields yet because
	the MG parser is not implemented.
	"""