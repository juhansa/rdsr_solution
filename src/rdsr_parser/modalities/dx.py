"""Placeholder parser for projection radiography (DX) RDSR files."""

from __future__ import annotations

from .base import BaseModalityParser


class DXParser(BaseModalityParser):
	"""Placeholder parser for future DX-specific dose extraction."""

	SUPPORTED_SOP_CLASS_UIDS = {BaseModalityParser.XRAY_RDSR_SOP_CLASS_UID}

	def can_parse(self, root) -> bool:
		return bool(root.find_all("113706"))

	def parse_events(self, root):
		raise NotImplementedError("DX modality parser is not implemented yet")
