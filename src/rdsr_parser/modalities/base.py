"""Abstract base class for modality-specific RDSR parsers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, Any

from ..codes.common import XRAY_RDSR_SOP_CLASS_UID

if TYPE_CHECKING:
    from rdsr_domain.event import IrradiationEvent
    from rdsr_domain.summary import ModalitySummary

    from ..sr.node import SRNode


class BaseModalityParser(ABC):
	"""Base class for modality-specific RDSR parsing.

	Report-level generic demographics/device fields are extracted outside these
	classes. Implementations should focus on modality-specific dose summary
	values and irradiation events.
	"""

	XRAY_RDSR_SOP_CLASS_UID = XRAY_RDSR_SOP_CLASS_UID
	SUPPORTED_SOP_CLASS_UIDS: set[str] = set()

	def supports_dataset(self, ds: Any) -> bool:
		"""Fast filter based on dataset metadata.

		If SOP Class UID is absent, return True so tree-based detection can
		still work for in-memory/synthetic datasets.
		"""
		sop_class_uid = getattr(ds, "SOPClassUID", None)
		if sop_class_uid is None:
			return True
		if not self.SUPPORTED_SOP_CLASS_UIDS:
			return True
		return str(sop_class_uid) in self.SUPPORTED_SOP_CLASS_UIDS

	@abstractmethod
	def can_parse(self, root: "SRNode") -> bool:
		"""Return True if this parser recognizes modality-specific content."""

	@abstractmethod
	def parse_events(self, root: "SRNode") -> "list[IrradiationEvent]":
		"""Extract irradiation events from SR content tree."""

	def extract_dose_summary(self, root: "SRNode") -> "ModalitySummary":
		"""Extract modality-specific report-level dose summary values."""
		from rdsr_domain.summary import ModalitySummary

		return ModalitySummary()
