"""Typed irradiation event models."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class IrradiationEvent:
	"""Base irradiation event fields shared across modalities.

	Attributes
	----------
	uid:
		DICOM irradiation event UID when present.
	"""

	uid: str | None = None


from .modalities.ct import CTIrradiationEvent

__all__ = ["IrradiationEvent", "CTIrradiationEvent"]
