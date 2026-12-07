"""Modality-specific domain structures."""

from .ct import CTIrradiationEvent
from .dx import DXIrradiationEvent
from .mg import MGIrradiationEvent
from .xa import XAIrradiationEvent

__all__ = [
	"CTIrradiationEvent",
	"DXIrradiationEvent",
	"MGIrradiationEvent",
	"XAIrradiationEvent",
]