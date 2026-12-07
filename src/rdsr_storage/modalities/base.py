"""Interfaces for modality-specific storage writers."""

from __future__ import annotations

from typing import Protocol


class ModalityEventWriter(Protocol):
	def save_event_details(self, connection, event_id: int, event: object) -> None:
		... 
