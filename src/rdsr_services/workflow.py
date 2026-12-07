"""Service-layer workflows for processing local DICOM files."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING
from typing import Iterable

from rdsr_parser import RDSRParser

from .config import ServiceProcessingConfig
from .ingestion import IngestionFailure, IngestionRunSummary, build_ingestion_run_summary
from .processor import ProcessedReport, ReportProcessor

if TYPE_CHECKING:
	from rdsr_pacs import DicomConfig, QueryConfig


@dataclass
class ProcessingWorkflowResult:
	"""Outputs from a service-layer processing workflow.

	Attributes
	----------
	results:
		Successfully produced processed reports, including reports whose
		``parse_status`` is not ``ok``.
	failures:
		Ingestion-step failures recorded during the workflow.
	output_paths:
		Written export or persistence artifact paths keyed by backend name.
	ingestion_run:
		Operational run metadata derived from the workflow outputs. When
		database output is requested, the same object is enriched in place by
		storage with database-only counters such as inserted and duplicate
		report totals.
	"""

	results: list[ProcessedReport]
	failures: list[IngestionFailure]
	output_paths: dict[str, Path]
	ingestion_run: IngestionRunSummary


class ProcessingWorkflow:
	"""Workflow for processing local DICOM files and writing selected outputs.

	Parameters
	----------
	processor:
		Optional preconfigured :class:`ReportProcessor` instance. When omitted,
		one is created from the remaining parameters.
	service_config:
		Optional services-owned processing settings used when ``processor`` is
		not provided.
	repository_factory:
		Optional factory used to create repositories for database output.
		When omitted, :class:`rdsr_storage.SQLiteReportRepository` is used.
		A custom factory must accept ``(database_path, staging_policy=...)``
		and return an object with ``save_processing_result(results, run=None)``.
	"""

	def __init__(
		self,
		processor: ReportProcessor | None = None,
		*,
		service_config: ServiceProcessingConfig | None = None,
		repository_factory=None,
	):
		config = service_config or ServiceProcessingConfig()
		if processor is None:
			self.processor = ReportProcessor(
				parser=RDSRParser(strict=config.strict_parsing),
				service_config=config,
			)
		else:
			self.processor = processor
		self.service_config = config
		self.repository_factory = repository_factory

	def process_paths(self, paths: Iterable[str | Path]) -> tuple[list[ProcessedReport], list[IngestionFailure]]:
		"""Process explicit local file paths.

		Parameters
		----------
		paths:
			Local DICOM file paths that already exist on disk.

		Returns
		-------
		tuple[list[ProcessedReport], list[IngestionFailure]]
			Processed reports and pre-report failures.
		"""
		results: list[ProcessedReport] = []
		failures: list[IngestionFailure] = []
		for path in [Path(item) for item in paths]:
			try:
				results.append(self.processor._process_file_path(path))
			except Exception as exc:
				failures.append(IngestionFailure(source=str(path), error=str(exc), path=path))
		return results, failures

	def write_outputs(
		self,
		results: Iterable[ProcessedReport],
		output_paths: dict[str, Path],
		*,
		staging_policy: str = "warnings_or_failures",
		ingestion_run: IngestionRunSummary | None = None,
	) -> dict[str, Path]:
		"""Write export files and optional database output for processed results.

		Parameters
		----------
		results:
			Processed reports to export or persist.
		output_paths:
			Requested output destinations keyed by backend name.
		staging_policy:
			SQLite staging policy used when database output is enabled.
			Accepts ``"always"``, ``"warnings_or_failures"``,
			``"failures_only"``, or ``"disabled"``. The default is
			``"warnings_or_failures"``.
		ingestion_run:
			Optional run summary to persist alongside database output. When the
			database backend is used, storage updates this same object in place with
			database-only counters before writing the `ingestion_runs` row.

		Returns
		-------
		dict[str, Path]
			Written output artifact paths keyed by backend name.

		Notes
		-----
		When `database` output is requested, callers can inspect the same
		`ingestion_run` object after this method returns to obtain persisted
		database counters such as `total_inserted` and
		`total_skipped_duplicate`.
		"""
		results = list(results)
		written: dict[str, Path] = {}
		if "csv" in output_paths:
			written["csv"] = self.processor.export_csv(results, output_paths["csv"])
		if "csv_events" in output_paths:
			written["csv_events"] = self.processor.export_csv_events(results, output_paths["csv_events"])
		if "json" in output_paths:
			written["json"] = self.processor.export_json(results, output_paths["json"])
		if "database" in output_paths:
			repository_factory = self.repository_factory
			if repository_factory is None:
				from rdsr_storage.repository import SQLiteReportRepository

				repository_factory = SQLiteReportRepository
			repository = repository_factory(output_paths["database"], staging_policy=staging_policy)
			repository.save_processing_result(results, ingestion_run)
			written["database"] = output_paths["database"]
		return written

	def run_paths(
		self,
		paths: Iterable[str | Path],
		output_paths: dict[str, Path],
		*,
		staging_policy: str = "warnings_or_failures",
		source: str = "folder",
	) -> ProcessingWorkflowResult:
		"""Process local file paths and write requested outputs.

		Parameters
		----------
		paths:
			Local DICOM file paths to process.
		output_paths:
			Requested output destinations keyed by backend name.
		staging_policy:
			SQLite staging policy used when database output is enabled.
			Accepts ``"always"``, ``"warnings_or_failures"``,
			``"failures_only"``, or ``"disabled"``. The default is
			``"warnings_or_failures"``.
		source:
			Operational source label for the run metadata. Defaults to
			``"folder"`` for local file workflows.

		Returns
		-------
		ProcessingWorkflowResult
			Processed reports, failures, and written output artifact paths.
		"""
		started_at = datetime.now(UTC)
		path_list = [Path(item) for item in paths]
		results, failures = self.process_paths(path_list)
		finished_at = datetime.now(UTC)
		ingestion_run = build_ingestion_run_summary(
			started_at=started_at,
			finished_at=finished_at,
			source=source,
			results=results,
			failures=failures,
			total_found=len(path_list),
		)
		written = self.write_outputs(
			results,
			output_paths,
			staging_policy=staging_policy,
			ingestion_run=ingestion_run,
		)
		return ProcessingWorkflowResult(
			results=results,
			failures=failures,
			output_paths=written,
			ingestion_run=ingestion_run,
		)

	def run_pacs(
		self,
		dicom_config: DicomConfig,
		query_config: QueryConfig,
		output_paths: dict[str, Path],
		*,
		staging_policy: str = "warnings_or_failures",
	) -> ProcessingWorkflowResult:
		"""Query, retrieve, process, and export one PACS-driven ingestion run.

		Parameters
		----------
		dicom_config:
			DICOM network settings for PACS query and retrieval.
		query_config:
			SERIES-level PACS query filters.
		output_paths:
			Requested output destinations keyed by backend name.
		staging_policy:
			SQLite staging policy used when database output is enabled.

		Returns
		-------
		ProcessingWorkflowResult
			Processed reports, failures, written outputs, and ingestion metadata.
		"""
		from rdsr_pacs import query_series, retrieve

		started_at = datetime.now(UTC)
		results: list[ProcessedReport] = []
		failures: list[IngestionFailure] = []
		total_found = 0

		try:
			series = query_series(dicom_config, query_config)
			total_found = len(series)
		except Exception as exc:
			series = []
			failures.append(IngestionFailure(source="pacs-query", error=str(exc)))

		if series:
			try:
				results = self.processor.process_datasets(retrieve(series, dicom_config))
			except Exception as exc:
				failures.append(IngestionFailure(source="pacs-retrieve", error=str(exc)))

		finished_at = datetime.now(UTC)
		ingestion_run = build_ingestion_run_summary(
			started_at=started_at,
			finished_at=finished_at,
			source="PACS",
			query_from=query_config.study_date_from,
			query_to=query_config.study_date_to,
			results=results,
			failures=failures,
			total_found=total_found,
		)
		written = self.write_outputs(
			results,
			output_paths,
			staging_policy=staging_policy,
			ingestion_run=ingestion_run,
		)
		return ProcessingWorkflowResult(
			results=results,
			failures=failures,
			output_paths=written,
			ingestion_run=ingestion_run,
		)