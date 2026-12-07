"""rdsr-parser - DICOM Radiation Dose Structured Report parser.

Public API
----------
RDSRParser
	Entry point. Call ``parse(dataset)`` to get a :class:`DoseReport`.
DoseReport
	Top-level result: patient/study/device metadata, events, and dose summary.
IrradiationEvent
	Base irradiation event model.
CTIrradiationEvent
	CT-specific event model with explicit typed fields (e.g. ``dlp``).
ModalitySummary
	Modality-level aggregate totals (e.g. total DLP, event count).
RDSRParseError
	Raised in strict mode when parsing fails.
CTParser / DXParser / XAParser / MGParser
	Modality-specific parsers (only CTParser is fully implemented).
ModalityParserRegistry
	Resolves the correct parser for a given dataset.
"""

from rdsr_domain import DoseReport, IrradiationEvent, ModalitySummary
from rdsr_domain.modalities import CTIrradiationEvent, DXIrradiationEvent, MGIrradiationEvent, XAIrradiationEvent

from .assembler import build_report
from .parser import RDSRParser, is_rdsr_dataset
from .exceptions import RDSRParseError
from .modalities.ct import CTParser
from .modalities.dx import DXParser
from .modalities.xa import XAParser
from .modalities.mg import MGParser
from .modalities.registry import ModalityParserRegistry

__all__ = [
	"RDSRParser",
	"build_report",
	"DoseReport",
	"IrradiationEvent",
	"CTIrradiationEvent",
	"DXIrradiationEvent",
	"MGIrradiationEvent",
	"XAIrradiationEvent",
	"ModalitySummary",
	"RDSRParseError",
	"is_rdsr_dataset",
	"CTParser",
	"DXParser",
	"XAParser",
	"MGParser",
	"ModalityParserRegistry",
]
