"""Compatibility re-export for domain event models."""

from rdsr_domain.event import IrradiationEvent
from rdsr_domain.modalities import CTIrradiationEvent, DXIrradiationEvent, MGIrradiationEvent, XAIrradiationEvent

__all__ = ["IrradiationEvent", "CTIrradiationEvent", "DXIrradiationEvent", "MGIrradiationEvent", "XAIrradiationEvent"]
