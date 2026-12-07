"""DX-specific domain structures and shared projections."""

from __future__ import annotations

from dataclasses import dataclass

from ..event import IrradiationEvent


@dataclass
class DXIrradiationEvent(IrradiationEvent):
	"""Placeholder DX-specific irradiation event model.

	This class currently acts as the domain ownership anchor for future DX
	field definitions. It intentionally has no DX-specific fields yet because
	the DX parser is not implemented.
	"""
