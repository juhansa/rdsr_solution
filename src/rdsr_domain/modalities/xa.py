"""XA-specific domain structures and shared projections."""

from __future__ import annotations

from dataclasses import dataclass

from ..event import IrradiationEvent


@dataclass
class XAIrradiationEvent(IrradiationEvent):
	"""Placeholder XA-specific irradiation event model.

	This class currently acts as the domain ownership anchor for future XA
	field definitions. It intentionally has no XA-specific fields yet because
	the XA parser is not implemented.
	"""
