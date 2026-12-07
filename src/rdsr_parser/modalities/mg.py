"""Placeholder parser for mammography (MG) RDSR files."""

from __future__ import annotations

from .base import BaseModalityParser


class MGParser(BaseModalityParser):
	"""Placeholder parser for future MG-specific dose extraction."""

	SUPPORTED_SOP_CLASS_UIDS = {BaseModalityParser.XRAY_RDSR_SOP_CLASS_UID}

	def can_parse(self, root) -> bool:
		return False

	def parse_events(self, root):
		raise NotImplementedError("MG modality parser is not implemented yet")
