"""Custom exceptions for rdsr-parser."""


class RDSRParseError(Exception):
	"""Raised when an RDSR file cannot be parsed.

	Only raised in strict mode (``RDSRParser(strict=True)``).
	In lenient mode, failures are recorded in ``DoseReport.parse_warnings``
	and ``DoseReport.parse_status`` instead.
	"""
