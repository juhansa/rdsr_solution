"""Processor orchestration service."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable
import csv
import json
from dataclasses import dataclass
from pathlib import Path

from pydicom import dcmread
from pydicom.dataset import Dataset

from rdsr_domain.report import DoseReport
from rdsr_parser import RDSRParseError, RDSRParser, is_rdsr_dataset

from .anonymization import PatientAnonymizer
from .config import ServiceProcessingConfig
from .serializers import ReportSerializer


DatasetLoader = Callable[[str | Path], Dataset]
FileInput = str | Path
FileInputs = FileInput | Iterable[FileInput]
DatasetInputs = Dataset | Iterable[Dataset]


@dataclass
class ProcessedReport:
	"""One processed input and the resulting domain report.

	Attributes
	----------
	path:
		Filesystem path of the source DICOM file when the input came from disk.
	report:
		Parsed :class:`DoseReport` produced for the input. The patient identifier
		is anonymized when the processor is configured to do so.
	source:
		Human-readable source label used for logs and diagnostics when the input
		did not originate from a local file path.
	"""

	path: Path | None
	report: DoseReport
	source: str | None = None

	def __post_init__(self) -> None:
		if self.source is None:
			self.source = str(self.path) if self.path is not None else "dataset"


class ReportProcessor:
	"""High-level processing service for local files and in-memory datasets.

	Parameters
	----------
	parser:
		Optional parser instance to use. When omitted, a lenient
		:class:`rdsr_parser.RDSRParser` is created with ``strict=False``.
		When provided, that parser instance is used as-is even if
		``service_config.strict_parsing`` has a different value.
	service_config:
		Optional services-owned processing settings. When omitted, a default
		:class:`ServiceProcessingConfig` is created.
	dataset_loader:
		Optional callable used to load a :class:`pydicom.dataset.Dataset` from a
		file path. When omitted, :func:`pydicom.dcmread` is used.
	anonymization_config_path:
		Convenience override for ``service_config.anonymization_config_path``.
	anonymize_patient_id:
		Convenience override for ``service_config.anonymize_patient_id``.

	Notes
	-----
	This service orchestrates file discovery, dataset loading, parsing,
	optional patient-ID pseudonymization, and export serialization. Database
	persistence is handled by :class:`rdsr_services.workflow.ProcessingWorkflow`.
	"""

	def __init__(
		self,
		parser: RDSRParser | None = None,
		*,
		service_config: ServiceProcessingConfig | None = None,
		dataset_loader: DatasetLoader | None = None,
		anonymization_config_path: str | Path | None = None,
		anonymize_patient_id: bool | None = None,
	):
		config = service_config or ServiceProcessingConfig()
		if anonymization_config_path is not None:
			config = ServiceProcessingConfig(
				anonymize_patient_id=config.anonymize_patient_id,
				anonymization_config_path=Path(anonymization_config_path),
				strict_parsing=config.strict_parsing,
			)
		if anonymize_patient_id is not None:
			config = ServiceProcessingConfig(
				anonymize_patient_id=anonymize_patient_id,
				anonymization_config_path=config.anonymization_config_path,
				strict_parsing=config.strict_parsing,
			)
		self.service_config = config
		self.parser = parser or RDSRParser(strict=self.service_config.strict_parsing)
		self.dataset_loader = dataset_loader or dcmread
		self.serializer = ReportSerializer()
		self.anonymizer = (
			PatientAnonymizer.from_config(self.service_config.anonymization_config_path)
			if self.service_config.anonymize_patient_id and self.service_config.anonymization_config_path is not None
			else None
		)

	def _require_anonymizer(self) -> PatientAnonymizer:
		if self.anonymizer is None:
			raise RuntimeError(
				"Patient anonymization key must be loaded from a config file before parsing when anonymize_patient_id is enabled."
			)
		return self.anonymizer

	def _anonymize_report(self, report: DoseReport) -> DoseReport:
		if not self.service_config.anonymize_patient_id:
			return report
		anonymizer = self._require_anonymizer()
		report.patient_id = anonymizer.anonymize(report.patient_id)
		return report

	def _ensure_ready_for_processing(self) -> None:
		if self.service_config.anonymize_patient_id:
			self._require_anonymizer()

	def _process_dataset(
		self,
		dataset: Dataset,
		*,
		path: Path | None = None,
		source: str | None = None,
	) -> ProcessedReport | None:
		if not is_rdsr_dataset(dataset):
			return None
		self._ensure_ready_for_processing()
		report = self.parser.parse(dataset)
		report = self._anonymize_report(report)
		return ProcessedReport(
			path=path,
			report=report,
			source=source or self.describe_dataset_source(dataset),
		)

	@staticmethod
	def describe_dataset_source(dataset: Dataset) -> str:
		"""Return a stable source label for an in-memory dataset.

		The label prefers ``SOPInstanceUID``, then ``SeriesInstanceUID``, and
		falls back to the generic string ``dataset`` when neither is present.
		"""
		sop_instance_uid = getattr(dataset, "SOPInstanceUID", None)
		if sop_instance_uid:
			return f"dataset:{sop_instance_uid}"
		series_uid = getattr(dataset, "SeriesInstanceUID", None)
		if series_uid:
			return f"dataset-series:{series_uid}"
		return "dataset"

	def _process_file_path(self, path: str | Path) -> ProcessedReport:
		"""Parse one DICOM file path through the shared processing pipeline.

		Parameters
		----------
		path:
			Path to a single DICOM file.

		Returns
		-------
		ProcessedReport
			Wrapper containing the source path and the resulting
			processed :class:`DoseReport`.

		Raises
		------
		RuntimeError
			If patient anonymization is enabled but no anonymization key has been
			loaded.
		RDSRParseError
			When the configured parser is strict and parsing fails.
		"""
		file_path = Path(path)
		self._ensure_ready_for_processing()
		try:
			dataset = self.dataset_loader(file_path)
		except Exception as exc:
			if self.service_config.strict_parsing:
				raise RDSRParseError(f"Failed to read DICOM dataset: {file_path}") from exc
			report = DoseReport.empty()
			report.parse_status = "parse_error"
			report.parse_warnings.append(str(exc))
			return ProcessedReport(path=file_path, report=report, source=str(file_path))
		return self._process_dataset(dataset, path=file_path, source=str(file_path))

	def iter_input_files(self, inputs: Iterable[str | Path], recursive: bool = False) -> list[Path]:
		"""Resolve input files from paths and directories.

		Parameters
		----------
		inputs:
			Iterable of file and/or directory paths.
		recursive:
			When ``True``, search directories recursively for ``.dcm`` files.
			When ``False``, only search the top level of each directory.

		Returns
		-------
		list[Path]
			Sorted list of discovered DICOM file paths.
		"""
		files: list[Path] = []
		for raw_path in inputs:
			path = Path(raw_path)
			if path.is_dir():
				pattern = "**/*.dcm" if recursive else "*.dcm"
				files.extend(sorted(path.glob(pattern)))
			else:
				files.append(path)
		return sorted(files)

	@staticmethod
	def _iter_dataset_inputs(inputs: DatasetInputs) -> Iterable[Dataset]:
		if isinstance(inputs, Dataset):
			yield inputs
			return
		yield from inputs

	@staticmethod
	def _normalize_file_inputs(inputs: FileInputs) -> list[FileInput]:
		if isinstance(inputs, (str, Path)):
			return [inputs]
		return list(inputs)

	def process_datasets(self, inputs: DatasetInputs) -> list[ProcessedReport]:
		"""Parse one or many already-loaded datasets into a realized list.

		This is a convenience wrapper around :meth:`iter_processed_datasets`
		for callers that want all processed reports collected in memory.

		Parameters
		----------
		inputs:
			One pydicom dataset or an iterable of datasets, such as the output of
			``rdsr_pacs.retrieve(...)``.

		Returns
		-------
		list[ProcessedReport]
			Processed results in input order.
		"""
		return list(self.iter_processed_datasets(inputs))

	def iter_processed_datasets(self, inputs: DatasetInputs) -> Iterable[ProcessedReport]:
		"""Yield processed reports lazily for one or many datasets.

		Parameters
		----------
		inputs:
			One pydicom dataset or an iterable of datasets, such as the output of
			``rdsr_pacs.retrieve(...)``.

		Returns
		-------
		Iterable[ProcessedReport]
			Lazy iterator of processed results in input order. Inputs that do not
			declare the RDSR SOP class are skipped.
		"""
		for dataset in self._iter_dataset_inputs(inputs):
			result = self._process_dataset(dataset)
			if result is not None:
				yield result

	def process_files(self, inputs: FileInputs, recursive: bool = False) -> list[ProcessedReport]:
		"""Parse one or many file-system inputs into a realized list.

		This is a convenience wrapper around :meth:`iter_processed_files` for
		callers that want all processed reports collected in memory.

		Parameters
		----------
		inputs:
			One file path, one directory path, or an iterable of file and/or
			directory paths.
		recursive:
			When ``True``, search directory inputs recursively for ``.dcm`` files.

		Returns
		-------
		list[ProcessedReport]
			Processed results in discovered order.
		"""
		return list(self.iter_processed_files(inputs, recursive=recursive))

	def iter_processed_files(self, inputs: FileInputs, recursive: bool = False) -> Iterable[ProcessedReport]:
		"""Yield processed reports lazily for file and directory inputs.

		Parameters
		----------
		inputs:
			One file path, one directory path, or an iterable of file and/or
			directory paths.
		recursive:
			When ``True``, search directory inputs recursively for ``.dcm`` files.

		Returns
		-------
		Iterable[ProcessedReport]
			Lazy iterator of processed results in discovered order. Inputs that do
			not declare the RDSR SOP class are skipped.
		"""
		paths = self.iter_input_files(self._normalize_file_inputs(inputs), recursive=recursive)
		for path in paths:
			result = self._process_file_path(path)
			if result is not None:
				yield result

	def export_csv(self, results: Iterable[ProcessedReport], output_path: str | Path) -> Path:
		"""Write a flattened CSV summary for processed reports.

		Parameters
		----------
		results:
			Processed results to export.
		output_path:
			Destination path for the CSV file. Parent directories are created
			automatically.

		Returns
		-------
		Path
			Resolved path of the written CSV file.
		"""
		rows = [self.serializer.csv_row(result) for result in results]
		return self._write_csv_rows(rows, output_path)

	def export_csv_events(self, results: Iterable[ProcessedReport], output_path: str | Path) -> Path:
		"""Write an event-oriented CSV with one row per irradiation event.

		Each row contains the standard flattened report columns plus the
		serialized fields for a single event. Reports without events do not
		contribute any data rows.

		Parameters
		----------
		results:
			Processed results to export.
		output_path:
			Destination path for the CSV file. Parent directories are created
			automatically.

		Returns
		-------
		Path
			Resolved path of the written CSV file.
		"""
		rows = [
			row
			for result in results
			for row in self.serializer.csv_event_rows(result)
		]
		return self._write_csv_rows(rows, output_path)

	def export_json(self, results: Iterable[ProcessedReport], output_path: str | Path) -> Path:
		"""Write a nested JSON export for processed reports.

		Parameters
		----------
		results:
			Processed results to export.
		output_path:
			Destination path for the JSON file. Parent directories are created
			automatically.

		Returns
		-------
		Path
			Resolved path of the written JSON file.
		"""
		json_path = Path(output_path)
		json_path.parent.mkdir(parents=True, exist_ok=True)
		payload = [self.serializer.json_row(result) for result in results]
		with json_path.open("w", encoding="utf-8") as handle:
			json.dump(payload, handle, indent=2, ensure_ascii=False)
		return json_path

	def export_log(self, results: Iterable[ProcessedReport], output_path: str | Path) -> Path:
		"""Write a plain-text log for warnings and parse failures.

		Only reports with ``parse_status != "ok"`` or non-empty
		``parse_warnings`` are included.

		Parameters
		----------
		results:
			Processed results to inspect.
		output_path:
			Destination path for the text log. Parent directories are created
			automatically.

		Returns
		-------
		Path
			Resolved path of the written log file.
		"""
		log_path = Path(output_path)
		log_path.parent.mkdir(parents=True, exist_ok=True)
		lines: list[str] = []
		for result in results:
			report = result.report
			if report.parse_status == "ok" and not report.parse_warnings:
				continue
			warning_text = " | ".join(report.parse_warnings) if report.parse_warnings else ""
			lines.append(f"path: {result.source}")
			lines.append(f"parse_status: {report.parse_status}")
			lines.append(f"patient_id: {report.patient_id or ''}")
			lines.append(f"study_uid: {report.study_uid or ''}")
			lines.append(f"series_uid: {report.series_uid or ''}")
			lines.append(f"sop_instance_uid: {report.sop_instance_uid or ''}")
			lines.append(f"warnings: {warning_text}")
			lines.append("")
		with log_path.open("w", encoding="utf-8") as handle:
			handle.write("\n".join(lines))
		return log_path

	def _write_csv_rows(self, rows: list[dict[str, object]], output_path: str | Path) -> Path:
		fieldnames = self.serializer.csv_fieldnames_for_rows(rows)
		csv_path = Path(output_path)
		csv_path.parent.mkdir(parents=True, exist_ok=True)
		with csv_path.open("w", newline="", encoding="utf-8") as handle:
			writer = csv.DictWriter(handle, fieldnames=fieldnames)
			writer.writeheader()
			writer.writerows(rows)
		return csv_path

	@staticmethod
	def summarize_statuses(results: Iterable[ProcessedReport]) -> dict[str, int]:
		"""Count parse statuses across processed results.

		Parameters
		----------
		results:
			Processed results to summarize.

		Returns
		-------
		dict[str, int]
			Mapping from ``parse_status`` value to occurrence count.
		"""
		counter = Counter(result.report.parse_status for result in results)
		return dict(sorted(counter.items()))
