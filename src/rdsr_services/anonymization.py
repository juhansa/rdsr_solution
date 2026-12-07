"""Patient identity anonymization helpers."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import hmac
import json
from pathlib import Path


class AnonymizationConfigError(ValueError):
	"""Raised when anonymization configuration is missing or invalid."""


@dataclass(frozen=True)
class PatientAnonymizer:
	"""Deterministically pseudonymize patient identifiers.

	Parameters
	----------
	key:
		Secret key bytes used as the HMAC input.
	patient_id_length:
		Length of the returned hexadecimal pseudonym. The default is 16.
	"""

	key: bytes
	patient_id_length: int = 16

	@classmethod
	def from_config(cls, config_path: str | Path) -> "PatientAnonymizer":
		"""Create an anonymizer from a JSON config file.

		Parameters
		----------
		config_path:
			Path to a JSON file containing an ``anonymization_key`` field.

		Returns
		-------
		PatientAnonymizer
			Configured anonymizer instance.

		Raises
		------
		FileNotFoundError
			If the config file does not exist.
		AnonymizationConfigError
			If the file is not valid JSON or does not contain a usable
			``anonymization_key`` value.
		"""
		path = Path(config_path)
		if not path.is_file():
			raise FileNotFoundError(f"Anonymization config file not found: {path}")

		try:
			payload = json.loads(path.read_text(encoding="utf-8"))
		except json.JSONDecodeError as exc:
			raise AnonymizationConfigError(
				f"Anonymization config file is not valid JSON: {path}"
			) from exc

		key = payload.get("anonymization_key")
		if not isinstance(key, str) or not key.strip():
			raise AnonymizationConfigError(
				f"Anonymization config must contain a non-empty 'anonymization_key': {path}"
			)

		return cls(key=key.encode("utf-8"), patient_id_length=16)

	def anonymize(self, patient_id: str | None) -> str | None:
		"""Return a deterministic pseudonym for ``patient_id``.

		Parameters
		----------
		patient_id:
			Original patient identifier. ``None`` and empty strings are returned
			unchanged.

		Returns
		-------
		str | None
			Hexadecimal pseudonym truncated to ``patient_id_length``, or the
			original empty value when no identifier is present.
		"""
		if patient_id is None or patient_id == "":
			return patient_id
		digest = hmac.new(self.key, patient_id.encode("utf-8"), hashlib.sha256).hexdigest()
		return digest[: self.patient_id_length]