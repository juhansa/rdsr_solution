"""Modality-level aggregate dose summary."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ModalitySummary:
	"""Standardized modality-level aggregate values returned by a parser.

	Attributes
	----------
	modality:
		Modality label the summary belongs to, such as ``CT``.
	totals:
		Named numeric aggregate values such as ``event_count`` or ``total_dlp``.
	details:
		Optional modality-specific structured detail for future expansion.
	"""

	modality: str | None = None
	totals: dict[str, int | float | None] = field(default_factory=dict)
	details: dict[str, object] = field(default_factory=dict)

	def get_total(self, name: str) -> int | float | None:
		"""Return the total value stored under ``name``.

		Parameters
		----------
		name:
			Key in the ``totals`` mapping.

		Returns
		-------
		int | float | None
			Stored numeric value, or ``None`` when the key is absent.
		"""
		return self.totals.get(name)
