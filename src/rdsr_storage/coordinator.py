"""Public storage facade coordinating normalized and staging writes."""

from __future__ import annotations

from contextlib import closing
from pathlib import Path
from typing import Iterable

from rdsr_services.ingestion import IngestionRunSummary
from rdsr_services.processor import ProcessedReport

from .base import SQLiteRepositoryBase
from .db.engine import connect_sqlite
from .normalized import NormalizedDoseRepository
from .policies import StagingPolicy
from .staging import ParsedStagingRepository


class SQLiteReportRepository(SQLiteRepositoryBase):
	"""SQLite storage facade for processed reports.

	Parameters
	----------
	database_path:
		Path to the SQLite database file.
	staging_policy:
		Policy controlling when thin staging rows are written in addition to
		normalized tables. Accepts either a :class:`StagingPolicy` value or
		its string form.

	Notes
	-----
	Callers normally use this facade rather than interacting with the
		normalized and staging repositories directly.
	"""

	def __init__(
		self,
		database_path: str | Path,
		staging_policy: StagingPolicy | str = StagingPolicy.WARNINGS_OR_FAILURES,
	):
		super().__init__(database_path)
		self.staging_policy = self._coerce_policy(staging_policy)
		self.normalized = NormalizedDoseRepository(database_path)
		self.staging = ParsedStagingRepository(database_path)

	def initialize(self) -> None:
		"""Ensure the SQLite schema exists."""
		super().initialize()

	def save_processed_reports(self, results: Iterable[ProcessedReport]) -> int:
		"""Persist processed reports into normalized and optional staging tables.

		Parameters
		----------
		results:
			Processed reports to persist.

		Returns
		-------
		int
			Number of input results accepted for persistence.

		Notes
		-----
		Normalized report rows are deduplicated by ``sop_instance_uid``.
		Depending on ``staging_policy``, some or all results may also be
		written to thin staging tables.
		"""
		return self.save_processing_result(results)

	def save_processing_result(
		self,
		results: Iterable[ProcessedReport],
		run: IngestionRunSummary | None = None,
	) -> int:
		"""Persist reports and optionally persist one enriched ingestion run.

		When ``run`` is provided, the same object is updated in place with
		database-specific outcomes before it is written to ``ingestion_runs``.

		The enrichment currently populates database-only counters derived from
		normalized report persistence, specifically `total_inserted` and
		`total_skipped_duplicate`.
		"""
		summary = self._persist_processed_reports(results)
		if run is not None:
			run.total_inserted = summary.total_inserted
			run.total_skipped_duplicate = summary.total_skipped_duplicate
			self.save_ingestion_run(run)
		return summary.total_processed

	def _persist_processed_reports(self, results: Iterable[ProcessedReport]):
		"""Persist reports and return storage write outcomes.

		The returned summary is internal storage metadata used to enrich an
		optional ingestion run before it is persisted.
		"""
		results = list(results)
		if not results:
			return self.normalized.save_processed_reports_with_summary(results)

		self.initialize()
		summary = self.normalized.save_processed_reports_with_summary(results)
		staged_results = [result for result in results if self._should_stage(result)]
		if staged_results:
			self.staging.save_processed_reports(staged_results)
		return summary

	def save_ingestion_run(self, run: IngestionRunSummary) -> int:
		"""Persist one ingestion run summary into operational metadata storage."""
		self.initialize()
		with closing(connect_sqlite(self.database_path)) as connection:
			cursor = connection.execute(
				"""
				INSERT INTO ingestion_runs (
					started_at,
					finished_at,
					status,
					source,
					query_from,
					query_to,
					total_found,
					total_processed,
					total_inserted,
					total_skipped_duplicate,
					total_failed,
					error_summary
				) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
				""",
				(
					run.started_at.isoformat(),
					run.finished_at.isoformat(),
					run.status,
					run.source,
					run.query_from,
					run.query_to,
					run.total_found,
					run.total_processed,
					run.total_inserted,
					run.total_skipped_duplicate,
					run.total_failed,
					run.error_summary,
				),
			)
			connection.commit()
			return int(cursor.lastrowid)

	def list_ingestion_runs(self) -> list[dict[str, object]]:
		"""Return persisted ingestion run rows ordered by insertion id."""
		self.initialize()
		with closing(connect_sqlite(self.database_path)) as connection:
			cursor = connection.execute(
				"""
				SELECT id, started_at, finished_at, status, source,
				       query_from, query_to, total_found, total_processed,
				       total_inserted, total_skipped_duplicate, total_failed,
				       error_summary
				FROM ingestion_runs
				ORDER BY id
				"""
			)
			return [dict(row) for row in cursor.fetchall()]

	def list_reports(self) -> list[dict[str, object]]:
		"""Return normalized report rows enriched with modality-specific fields.

		Returns
		-------
		list[dict[str, object]]
			Report-oriented rows suitable for inspection or downstream querying.
		"""
		rows = self.normalized.list_reports()
		return self.normalized.modality_registry.enrich_report_rows(self.database_path, rows)

	def list_events(self) -> list[dict[str, object]]:
		"""Return normalized event rows enriched with modality-specific fields.

		Returns
		-------
		list[dict[str, object]]
			Event-oriented rows including modality-specific detail when available.
		"""
		rows = self.normalized.list_events()
		return self.normalized.modality_registry.enrich_event_rows(self.database_path, rows)

	def list_staged_reports(self) -> list[dict[str, object]]:
		"""Return rows from the thin staging report table."""
		return self.staging.list_reports()

	def list_staged_events(self) -> list[dict[str, object]]:
		"""Return rows from the thin staging event table."""
		return self.staging.list_events()

	@staticmethod
	def _coerce_policy(policy: StagingPolicy | str) -> StagingPolicy:
		return policy if isinstance(policy, StagingPolicy) else StagingPolicy(policy)

	def _should_stage(self, result: ProcessedReport) -> bool:
		if self.staging_policy is StagingPolicy.ALWAYS:
			return True
		if self.staging_policy is StagingPolicy.DISABLED:
			return False
		if self.staging_policy is StagingPolicy.FAILURES_ONLY:
			return result.report.parse_status != "ok"
		if self.staging_policy is StagingPolicy.WARNINGS_OR_FAILURES:
			return result.report.parse_status != "ok" or bool(result.report.parse_warnings)
		return False
