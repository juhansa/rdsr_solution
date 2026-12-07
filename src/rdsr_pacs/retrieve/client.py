"""Retrieval client that streams incoming datasets from C-MOVE operations."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
import logging
from queue import Empty, Queue
from time import monotonic

from pydicom.dataset import Dataset, FileMetaDataset
from pynetdicom import AE, AllStoragePresentationContexts, evt
from pynetdicom.sop_class import StudyRootQueryRetrieveInformationModelMove

from rdsr_pacs.config import DicomConfig
from rdsr_pacs.dicom.association import open_association
from rdsr_pacs.models import SeriesRef
from rdsr_pacs.query.client import format_status


PENDING_MOVE_STATUSES = {0xFF00}
SUCCESS_MOVE_STATUS = 0x0000
WARNING_MOVE_STATUSES = {0xB000, 0xB006, 0xB007}
GRACE_DRAIN_SECONDS = 0.1
GRACE_DRAIN_POLL_SECONDS = 0.02


logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class _MoveStatusSnapshot:
	code: int | None
	completed: int | None
	failed: int | None
	warning: int | None
	remaining: int | None


class RetrievalError(RuntimeError):
	"""Raised when a C-MOVE retrieval cannot complete successfully."""


def retrieve(series: Iterable[SeriesRef], config: DicomConfig) -> Iterable[Dataset]:
	"""Yield datasets received while retrieving one or more referenced series.

	An empty input returns an empty iterator. For non-empty input,
	``config.local_port`` must be set so a local storage SCP can accept
	incoming C-STORE requests. If one series fails after others were streamed,
	the iterator can still yield partial results before raising
	:class:`RetrievalError` at the end.

	Parameters
	----------
	series:
		Series references to retrieve by C-MOVE.
	config:
		DICOM network settings for the remote PACS and the local storage SCP.

	Returns
	-------
	Iterable[Dataset]
		Iterator that yields datasets as they are received.

	Raises
	------
	RetrievalError
		If retrieval cannot be started or if one or more series fail during the
		C-MOVE operation.
	"""

	series_refs = list(series)
	if not series_refs:
		return iter(())
	if config.local_port is None:
		raise RetrievalError("DicomConfig.local_port is required for C-MOVE retrieval")

	return _retrieve_series(series_refs, config)


def _retrieve_series(series_refs: list[SeriesRef], config: DicomConfig) -> Iterator[Dataset]:
	dataset_queue: Queue[Dataset] = Queue()
	storage_server = _start_storage_scp(config, dataset_queue)
	move_destination = config.local_ae_title
	series_failures: list[tuple[SeriesRef, str]] = []
	logger.debug("Starting C-MOVE retrieval for %s series", len(series_refs))

	try:
		with open_association(
			config,
			requested_contexts=[StudyRootQueryRetrieveInformationModelMove],
		) as association:
			for series_ref in series_refs:
				try:
					yield from _retrieve_one_series(
						association,
						series_ref,
						move_destination,
						dataset_queue,
					)
				except RetrievalError as exc:
					series_failures.append((series_ref, str(exc)))
					logger.warning(
						"C-MOVE failed for study=%s series=%s: %s",
						series_ref.study_uid,
						series_ref.series_uid,
						exc,
					)

			yield from _drain_ready_queue(dataset_queue)
			yield from _grace_drain_queue(dataset_queue)
	finally:
		logger.debug("Shutting down storage SCP")
		storage_server.shutdown()

	if series_failures:
		raise RetrievalError(_format_series_failures(series_failures))


def _retrieve_one_series(
	association: object,
	series_ref: SeriesRef,
	move_destination: str,
	dataset_queue: Queue[Dataset],
) -> Iterator[Dataset]:
	received_count = 0
	final_status: _MoveStatusSnapshot | None = None
	move_dataset = build_move_dataset(series_ref)
	logger.debug(
		"Starting C-MOVE for study=%s series=%s to destination=%s",
		series_ref.study_uid,
		series_ref.series_uid,
		move_destination,
	)

	for status, identifier in association.send_c_move(
		move_dataset,
		move_destination,
		StudyRootQueryRetrieveInformationModelMove,
	):
		yielded = list(_drain_ready_queue(dataset_queue))
		received_count += len(yielded)
		yield from yielded

		status_snapshot = _snapshot_status(status)
		status_code = status_snapshot.code
		if status_code in PENDING_MOVE_STATUSES:
			logger.debug(
				"C-MOVE pending for study=%s series=%s status=%s remaining=%s completed=%s failed=%s warnings=%s",
				series_ref.study_uid,
				series_ref.series_uid,
				format_status(status_code),
				status_snapshot.remaining,
				status_snapshot.completed,
				status_snapshot.failed,
				status_snapshot.warning,
			)
			continue

		final_status = status_snapshot
		if status_code == SUCCESS_MOVE_STATUS:
			logger.debug(
				"C-MOVE completed for study=%s series=%s status=%s",
				series_ref.study_uid,
				series_ref.series_uid,
				format_status(status_code),
			)
			continue
		if status_code in WARNING_MOVE_STATUSES:
			logger.warning(
				"C-MOVE completed with warnings for study=%s series=%s status=%s failed=%s warnings=%s identifier=%s",
				series_ref.study_uid,
				series_ref.series_uid,
				format_status(status_code),
				status_snapshot.failed,
				status_snapshot.warning,
				_describe_identifier(identifier),
			)
			continue

		yielded = list(_grace_drain_queue(dataset_queue))
		received_count += len(yielded)
		yield from yielded
		raise RetrievalError(
			f"C-MOVE failed with status {format_status(status_code)}"
		)

	yielded = list(_grace_drain_queue(dataset_queue))
	received_count += len(yielded)
	yield from yielded

	if final_status is None:
		raise RetrievalError("C-MOVE returned no final status")

	_log_series_completion(series_ref, final_status, received_count)


def _snapshot_status(status: object | None) -> _MoveStatusSnapshot:
	return _MoveStatusSnapshot(
		code=_optional_int(getattr(status, "Status", None)),
		completed=_optional_int(getattr(status, "NumberOfCompletedSuboperations", None)),
		failed=_optional_int(getattr(status, "NumberOfFailedSuboperations", None)),
		warning=_optional_int(getattr(status, "NumberOfWarningSuboperations", None)),
		remaining=_optional_int(getattr(status, "NumberOfRemainingSuboperations", None)),
	)


def _optional_int(value: object | None) -> int | None:
	if isinstance(value, int):
		return value
	return None


def _log_series_completion(
	series_ref: SeriesRef,
	status: _MoveStatusSnapshot,
	received_count: int,
) -> None:
	if status.completed is not None and status.completed != received_count:
		logger.warning(
			"C-MOVE count mismatch for study=%s series=%s completed=%s received=%s",
			series_ref.study_uid,
			series_ref.series_uid,
			status.completed,
			received_count,
		)

	if status.code in WARNING_MOVE_STATUSES or (status.failed or 0) > 0 or (status.warning or 0) > 0:
		logger.warning(
			"C-MOVE finished with partial issues for study=%s series=%s status=%s completed=%s failed=%s warnings=%s received=%s",
			series_ref.study_uid,
			series_ref.series_uid,
			format_status(status.code),
			status.completed,
			status.failed,
			status.warning,
			received_count,
		)
		return

	logger.debug(
		"C-MOVE finished for study=%s series=%s completed=%s received=%s",
		series_ref.study_uid,
		series_ref.series_uid,
		status.completed,
		received_count,
	)


def _format_series_failures(series_failures: list[tuple[SeriesRef, str]]) -> str:
	parts = [
		f"study={series_ref.study_uid} series={series_ref.series_uid}: {message}"
		for series_ref, message in series_failures
	]
	return "C-MOVE failed for one or more series: " + "; ".join(parts)


def _describe_identifier(identifier: Dataset | None) -> str:
	if identifier is None:
		return "<none>"
	failed_list = getattr(identifier, "FailedSOPInstanceUIDList", None)
	if failed_list:
		return str(failed_list)
	return "<present>"


def build_move_dataset(series_ref: SeriesRef) -> Dataset:
	"""Build the minimal SERIES-level C-MOVE identifier for one series.

	Parameters
	----------
	series_ref:
		Study and series instance UIDs identifying the target series.

	Returns
	-------
	Dataset
		C-MOVE identifier dataset containing ``QueryRetrieveLevel``,
		``StudyInstanceUID``, and ``SeriesInstanceUID``.
	"""

	query = Dataset()
	query.QueryRetrieveLevel = "SERIES"
	query.StudyInstanceUID = series_ref.study_uid
	query.SeriesInstanceUID = series_ref.series_uid
	return query


def _start_storage_scp(config: DicomConfig, dataset_queue: Queue[Dataset]):
	scp_ae = AE(ae_title=config.local_ae_title)
	for context in AllStoragePresentationContexts:
		scp_ae.add_supported_context(context.abstract_syntax)

	def handle_store(event):
		dataset = event.dataset.copy()
		file_meta = event.file_meta
		if not isinstance(file_meta, FileMetaDataset):
			file_meta = FileMetaDataset(file_meta)
		dataset.file_meta = file_meta
		dataset_queue.put(dataset)
		logger.debug(
			"Received C-STORE dataset study=%s series=%s sop=%s",
			getattr(dataset, "StudyInstanceUID", ""),
			getattr(dataset, "SeriesInstanceUID", ""),
			getattr(dataset, "SOPInstanceUID", ""),
		)
		return 0x0000

	return scp_ae.start_server(
		(config.local_ip, config.local_port),
		block=False,
		evt_handlers=[(evt.EVT_C_STORE, handle_store)],
	)


def _drain_ready_queue(dataset_queue: Queue[Dataset]) -> Iterator[Dataset]:
	while True:
		try:
			yield dataset_queue.get_nowait()
		except Empty:
			break


def _grace_drain_queue(
	dataset_queue: Queue[Dataset],
	*,
	grace_period_seconds: float = GRACE_DRAIN_SECONDS,
	poll_interval_seconds: float = GRACE_DRAIN_POLL_SECONDS,
) -> Iterator[Dataset]:
	deadline = monotonic() + grace_period_seconds
	while True:
		remaining = deadline - monotonic()
		if remaining <= 0:
			break
		try:
			yield dataset_queue.get(timeout=min(poll_interval_seconds, remaining))
		except Empty:
			continue