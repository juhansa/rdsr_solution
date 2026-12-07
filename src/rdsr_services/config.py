"""Configuration models owned by the services processing layer."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ServiceProcessingConfig:
	"""Runtime settings shared by :mod:`rdsr_services` processing helpers.

	Attributes
	----------
	anonymize_patient_id:
		When ``True``, patient IDs are pseudonymized before results are returned
		or exported.
	anonymization_config_path:
		Path to the JSON file that provides the anonymization key.
	strict_parsing:
		When ``True``, dataset read and parse failures raise instead of producing
		best-effort reports with ``parse_status='parse_error'``.
	"""

	anonymize_patient_id: bool = True
	anonymization_config_path: Path | None = None
	strict_parsing: bool = False