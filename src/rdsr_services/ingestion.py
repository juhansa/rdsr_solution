"""Operational ingestion run metadata helpers."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Iterable

if TYPE_CHECKING:
	from .processor import ProcessedReport


@dataclass
class IngestionRunSummary:
	"""Workflow-level summary for one ingestion run.

	This model captures operational run metadata independently of any specific
	persistence backend. It can therefore be populated for file, PACS, and
	export-only workflows without requiring SQLite writes.
	"""

	started_at: datetime
	finished_at: datetime
	status: str
	source: str | None
	query_from: str | None = None
	query_to: str | None = None
	total_found: int = 0
	total_processed: int = 0
	total_inserted: int = 0
	total_skipped_duplicate: int = 0
	total_failed: int = 0
	error_summary: str | None = None


@dataclass
class IngestionFailure:
	"""One ingestion-step failure independent of any specific input source."""

	source: str | None
	error: str
	path: Path | None = None


def build_ingestion_run_summary(
	*,
	started_at: datetime,
	finished_at: datetime,
	source: str | None,
	results: Iterable[ProcessedReport],
	failures: Iterable[IngestionFailure],
	query_from: str | None = None,
	query_to: str | None = None,
	total_found: int | None = None,
	total_inserted: int = 0,
	total_skipped_duplicate: int = 0,
) -> IngestionRunSummary:
	"""Build a run summary from existing workflow outputs.

	The helper intentionally derives only cheap metadata that is already
	available in memory from normal workflow execution.
	"""
	results = list(results)
	failures = list(failures)
	report_issue_counter = Counter(result.report.parse_status for result in results if result.report.parse_status != "ok")
	successful_results = sum(1 for result in results if result.report.parse_status == "ok")
	total_processed = len(results)
	total_failed = len(failures) + sum(report_issue_counter.values())
	if total_found is None:
		total_found = total_processed + len(failures)

	if total_failed == 0:
		status = "success"
	elif successful_results > 0:
		status = "partial_success"
	else:
		status = "failed"

	error_summary = _build_error_summary(failures, results, report_issue_counter)
	return IngestionRunSummary(
		started_at=started_at,
		finished_at=finished_at,
		status=status,
		source=source,
		query_from=query_from,
		query_to=query_to,
		total_found=total_found,
		total_processed=total_processed,
		total_inserted=total_inserted,
		total_skipped_duplicate=total_skipped_duplicate,
		total_failed=total_failed,
		error_summary=error_summary,
	)


def _build_error_summary(
	failures: list[IngestionFailure],
	results: list[ProcessedReport],
	report_issue_counter: Counter[str],
) -> str | None:
	parts: list[str] = []
	if failures:
		parts.append(f"processing_failed={len(failures)} ({_truncate_summary(failures[0].error)})")
	for status, count in sorted(report_issue_counter.items()):
		sample = next(
			(
				" | ".join(result.report.parse_warnings[:2])
				for result in results
				if result.report.parse_status == status and result.report.parse_warnings
			),
			None,
		)
		if sample:
			parts.append(f"{status}={count} ({_truncate_summary(sample)})")
		else:
			parts.append(f"{status}={count}")
	return "; ".join(parts) or None


def _truncate_summary(text: str, limit: int = 120) -> str:
	if len(text) <= limit:
		return text
	return text[: limit - 3].rstrip() + "..."