"""SR content tree traversal wrapper around pydicom Dataset objects."""

from functools import cached_property


class SRNode:
	"""Wraps a pydicom Dataset item in the DICOM SR content tree."""

	def __init__(self, dataset):
		self.dataset = dataset

	@property
	def concept(self) -> str | None:
		"""CodeValue of the ConceptNameCodeSequence (stable DICOM concept identifier)."""
		seq = getattr(self.dataset, "ConceptNameCodeSequence", None)
		if seq:
			return getattr(seq[0], "CodeValue", None)
		return None

	@property
	def value_type(self) -> str | None:
		"""DICOM ValueType of this node (e.g. ``"NUM"``, ``"TEXT"``, ``"CODE"``, ``"UIDREF"``)."""
		return getattr(self.dataset, "ValueType", None)

	@property
	def relationship_type(self) -> str | None:
		"""DICOM RelationshipType describing how this node relates to its parent."""
		return getattr(self.dataset, "RelationshipType", None)

	@property
	def numeric_value(self) -> float | None:
		"""Float value from MeasuredValueSequence, or ``None`` if absent or unconvertible."""
		seq = getattr(self.dataset, "MeasuredValueSequence", None)
		if seq:
			raw = getattr(seq[0], "NumericValue", None)
			if raw is not None:
				try:
					return float(raw)
				except (TypeError, ValueError):
					return None
		return None

	@property
	def unit(self) -> str | None:
		"""CodeValue (e.g. 'mGy', 'mGy.cm', 'kV') from MeasurementUnitsCodeSequence."""
		seq = getattr(self.dataset, "MeasuredValueSequence", None)
		if seq:
			unit_seq = getattr(seq[0], "MeasurementUnitsCodeSequence", None)
			if unit_seq:
				return getattr(unit_seq[0], "CodeValue", None)
		return None

	@property
	def text_value(self) -> str | None:
		"""TextValue of this node (for TEXT-type nodes)."""
		return getattr(self.dataset, "TextValue", None)

	@property
	def code_value(self) -> str | None:
		"""CodeValue of the ConceptCodeSequence (coded value for CODE-type nodes)."""
		seq = getattr(self.dataset, "ConceptCodeSequence", None)
		if seq:
			return getattr(seq[0], "CodeValue", None)
		return None

	@property
	def code_meaning(self) -> str | None:
		"""CodeMeaning of the ConceptCodeSequence (semantic value for CODE-type nodes)."""
		seq = getattr(self.dataset, "ConceptCodeSequence", None)
		if seq:
			return getattr(seq[0], "CodeMeaning", None)
		return None

	@property
	def uid_value(self) -> str | None:
		"""UID string for UIDREF-type nodes."""
		uid = getattr(self.dataset, "UID", None)
		return str(uid) if uid is not None else None

	@property
	def value(self):
		"""Convenience: returns the semantic value based on this node's DICOM ValueType."""
		vt = self.value_type
		if vt == "NUM":
			return self.numeric_value
		if vt == "TEXT":
			return self.text_value
		if vt == "CODE":
			return self.code_meaning
		if vt == "UIDREF":
			return self.uid_value
		return None

	@cached_property
	def children(self) -> list["SRNode"]:
		"""Direct children from ContentSequence as :class:`SRNode` instances."""
		seq = getattr(self.dataset, "ContentSequence", None)
		if not seq:
			return []
		return [SRNode(item) for item in seq]

	@staticmethod
	def _matches(node: "SRNode", concept: str, relationship_type: str | None = None) -> bool:
		return node.concept == concept and (
			relationship_type is None or node.relationship_type == relationship_type
		)

	def find_child(self, concept: str, relationship_type: str | None = None) -> "SRNode | None":
		"""First direct child whose concept matches *concept* and optional relationship type."""
		for child in self.children:
			if self._matches(child, concept, relationship_type):
				return child
		return None

	def find_children(self, concept: str, relationship_type: str | None = None) -> "list[SRNode]":
		"""All direct children whose concept matches *concept* and optional relationship type."""
		return [child for child in self.children if self._matches(child, concept, relationship_type)]

	def find_all(self, concept: str, relationship_type: str | None = None) -> "list[SRNode]":
		"""Depth-first search for all descendants matching *concept* and optional relationship type."""
		result: list[SRNode] = []
		for child in self.children:
			if self._matches(child, concept, relationship_type):
				result.append(child)
			result.extend(child.find_all(concept, relationship_type=relationship_type))
		return result

	def child_value(self, concept: str, relationship_type: str | None = None):
		"""Semantic value of the first direct child matching *concept* and optional relationship type."""
		child = self.find_child(concept, relationship_type=relationship_type)
		return child.value if child else None

	def child_numeric_value(self, concept: str, relationship_type: str | None = None) -> float | None:
		"""Numeric value of the first direct child matching *concept* and optional relationship type."""
		child = self.find_child(concept, relationship_type=relationship_type)
		return child.numeric_value if child else None

	def __repr__(self) -> str:
		return f"SRNode(concept={self.concept!r}, value_type={self.value_type!r})"
