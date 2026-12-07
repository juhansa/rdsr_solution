"""DICOM transport primitives for PACS communication."""

from .association import AssociationError, open_association

__all__ = ["AssociationError", "open_association"]