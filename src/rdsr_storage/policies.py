"""Storage policy values."""

from __future__ import annotations

from enum import Enum


class StagingPolicy(str, Enum):
	"""Control when thin staging rows are retained alongside normalized data.

	Values
	------
	ALWAYS:
		Write staging rows for every processed report.
	WARNINGS_OR_FAILURES:
		Write staging rows only when a report has warnings or a non-``ok``
		parse status.
	FAILURES_ONLY:
		Write staging rows only when a report has a non-``ok`` parse status.
	DISABLED:
		Do not write staging rows.
	"""

	ALWAYS = "always"
	WARNINGS_OR_FAILURES = "warnings_or_failures"
	FAILURES_ONLY = "failures_only"
	DISABLED = "disabled"
