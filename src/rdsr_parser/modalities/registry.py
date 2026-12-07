"""Registry that selects the appropriate modality parser for a dataset."""

from __future__ import annotations

from .base import BaseModalityParser
from .ct import CTParser
from .dx import DXParser
from .xa import XAParser
from .mg import MGParser


class ModalityParserRegistry:
	"""Chooses a modality parser based on dataset metadata and SR content."""

	def __init__(
		self,
		parser_classes: list[type[BaseModalityParser] | BaseModalityParser] | None = None,
	):
		if parser_classes is None:
			parser_classes = [CTParser, DXParser, XAParser, MGParser]
		self._parsers = [
			parser_cls() if isinstance(parser_cls, type) else parser_cls
			for parser_cls in parser_classes
		]

	def resolve(self, ds, root):
		"""Return the first registered parser that recognises *ds* and *root*."""
		for parser in self._parsers:
			if parser.supports_dataset(ds) and parser.can_parse(root):
				return parser
		return None
