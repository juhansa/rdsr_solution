# Source File Guide

This document maps the `rdsr_solution` source tree at file level.

It is intended for contributors who need a quick answer to three questions:

- where a piece of behavior lives
- which models/classes a file owns
- which functions or methods are the main entry points

Scope notes:

- this guide focuses on handwritten Python source under `src/` and `apps/process_cli/`
- tests, build metadata, and generated `*.egg-info` files are intentionally omitted
- `__init__.py` files are included when they define or document public import surfaces

## Top-Level Structure

```text
rdsr_solution/
  apps/
    process_cli/
      main.py
  docs/
    package_guide.md
    public_api_reference.md
    source_file_guide.md
    storage_schema.md
  src/
    rdsr_domain/
    rdsr_pacs/
    rdsr_parser/
    rdsr_services/
    rdsr_storage/
  tests/
```

## Source Tree

```text
src/
  rdsr_domain/
    __init__.py
    event.py
    report.py
    summary.py
    modalities/
      __init__.py
      ct.py
      dx.py
      mg.py
      xa.py
  rdsr_parser/
    __init__.py
    assembler.py
    event.py
    exceptions.py
    parser.py
    report.py
    summary.py
    codes/
      __init__.py
      common.py
      ct.py
    modalities/
      __init__.py
      base.py
      ct.py
      dx.py
      mg.py
      registry.py
      xa.py
    sr/
      __init__.py
      node.py
  rdsr_pacs/
    __init__.py
    api.py
    config.py
    models.py
    dicom/
      __init__.py
      association.py
    query/
      __init__.py
      client.py
    retrieve/
      __init__.py
      client.py
  rdsr_services/
    __init__.py
    anonymization.py
    config.py
    ingestion.py
    processor.py
    workflow.py
    serializers/
      __init__.py
      report.py
      registry.py
      modalities/
        ct.py
  rdsr_storage/
    __init__.py
    base.py
    coordinator.py
    normalized.py
    policies.py
    repository.py
    staging.py
    db/
      __init__.py
      engine.py
      schema.py
    modalities/
      __init__.py
      base.py
      ct.py
      registry.py
```

## apps

### `apps/process_cli/main.py`

Purpose:
CLI entry point for end-to-end local-file processing.

Models and classes:
- None

Main functions:
- `_configure_src_path()`: adds `src/` to `sys.path` for direct CLI execution from the repo
- `build_parser()`: defines CLI arguments for inputs, anonymization, outputs, and staging policy
- `main(argv=None)`: builds the workflow, discovers files, runs processing, writes outputs, and prints summary information

## rdsr_domain

### `src/rdsr_domain/__init__.py`

Purpose:
Public re-export surface for the domain package.

Models and classes:
- `DoseReport`
- `IrradiationEvent`
- `CTIrradiationEvent`
- `DXIrradiationEvent`
- `XAIrradiationEvent`
- `MGIrradiationEvent`
- `ModalitySummary`

Main functions:
- None

### `src/rdsr_domain/event.py`

Purpose:
Base irradiation-event model shared across modalities.

Models and classes:
- `IrradiationEvent`: minimal event base with shared UID field

Main functions:
- None

### `src/rdsr_domain/report.py`

Purpose:
Top-level parsed report model for one RDSR instance.

Models and classes:
- `DoseReport`: report container for patient, study, series, device, parse status, warnings, events, and modality summary

Main functions:
- `DoseReport.empty()`: constructs a minimal placeholder report used by parser and services paths

### `src/rdsr_domain/summary.py`

Purpose:
Container for report-level modality aggregates.

Models and classes:
- `ModalitySummary`: stores modality label plus totals and details dictionaries

Main functions:
- `get_total(name, default=None)`: returns a named aggregate such as `event_count` or `total_dlp`

### `src/rdsr_domain/modalities/__init__.py`

Purpose:
Public re-exports for modality-specific event types.

Models and classes:
- `CTIrradiationEvent`
- `DXIrradiationEvent`
- `XAIrradiationEvent`
- `MGIrradiationEvent`

Main functions:
- None

### `src/rdsr_domain/modalities/ct.py`

Purpose:
CT-specific domain event model.

Models and classes:
- `CTIrradiationEvent`: typed CT event with acquisition and dose fields such as protocol, kvp, ctdivol, dlp, and phantom

Main functions:
- None

### `src/rdsr_domain/modalities/dx.py`

Purpose:
DX modality placeholder event model.

Models and classes:
- `DXIrradiationEvent`

Main functions:
- None

### `src/rdsr_domain/modalities/mg.py`

Purpose:
MG modality placeholder event model.

Models and classes:
- `MGIrradiationEvent`

Main functions:
- None

### `src/rdsr_domain/modalities/xa.py`

Purpose:
XA modality placeholder event model.

Models and classes:
- `XAIrradiationEvent`

Main functions:
- None

## rdsr_parser

### `src/rdsr_parser/__init__.py`

Purpose:
Public re-export surface for parser entry points.

Models and classes:
- `RDSRParser`
- `RDSRParseError`
- `CTParser`
- `DXParser`
- `XAParser`
- `MGParser`
- `ModalityParserRegistry`

Main functions:
- `build_report(...)`
- `is_rdsr_dataset(...)`

### `src/rdsr_parser/assembler.py`

Purpose:
Builds a `DoseReport` from a loaded DICOM dataset.

Models and classes:
- None

Main functions:
- `build_report(ds, parser_registry=None)`: extracts common metadata, resolves the modality parser, parses events, and fills the report summary
- `_str(ds, tag)`: safe string extraction helper
- `_float(ds, tag)`: safe float extraction helper
- `_format_date(raw)`: normalizes DICOM date strings to `YYYY-MM-DD`
- `_format_time(raw)`: normalizes DICOM time strings to `HH:MM:SS`

### `src/rdsr_parser/event.py`

Purpose:
Compatibility bridge that re-exports domain event models from parser-facing imports.

Models and classes:
- re-exported domain event types

Main functions:
- None

### `src/rdsr_parser/exceptions.py`

Purpose:
Parser-specific exception types.

Models and classes:
- `RDSRParseError`: raised when strict parsing fails

Main functions:
- None

### `src/rdsr_parser/parser.py`

Purpose:
Top-level parser entry point and RDSR dataset detection helpers.

Models and classes:
- `RDSRParser`: parser wrapper with strict or lenient failure behavior

Main functions:
- `is_rdsr_dataset(dataset)`: checks whether a dataset advertises the X-Ray Radiation Dose SR SOP class
- `RDSRParser.parse(dataset)`: converts a dataset into a `DoseReport`

### `src/rdsr_parser/report.py`

Purpose:
Compatibility bridge that re-exports the domain report model.

Models and classes:
- re-exported `DoseReport`

Main functions:
- None

### `src/rdsr_parser/summary.py`

Purpose:
Compatibility bridge that re-exports the domain summary model.

Models and classes:
- re-exported `ModalitySummary`

Main functions:
- None

### `src/rdsr_parser/codes/__init__.py`

Purpose:
Namespace package for DICOM concept-code constants.

Models and classes:
- None

Main functions:
- None

### `src/rdsr_parser/codes/common.py`

Purpose:
Common concept-code and SOP-class constants used across parsers.

Models and classes:
- None

Main functions:
- None

### `src/rdsr_parser/codes/ct.py`

Purpose:
CT-specific concept-code constants for TID 10011 parsing.

Models and classes:
- None

Main functions:
- None

### `src/rdsr_parser/modalities/__init__.py`

Purpose:
Re-export surface for modality parser implementations.

Models and classes:
- `BaseModalityParser`
- `CTParser`
- `DXParser`
- `XAParser`
- `MGParser`
- `ModalityParserRegistry`

Main functions:
- None

### `src/rdsr_parser/modalities/base.py`

Purpose:
Abstract parser contract for modality-specific implementations.

Models and classes:
- `BaseModalityParser`: abstract base class for modality detection, event parsing, and summary extraction

Main functions:
- `supports_dataset(dataset)`: fast SOP-class-level filter
- `can_parse(root)`: semantic modality detection against the SR tree
- `parse_events(root)`: abstract event extraction hook
- `extract_dose_summary(root)`: abstract summary extraction hook

### `src/rdsr_parser/modalities/ct.py`

Purpose:
Fully implemented CT modality parser.

Models and classes:
- `CTParser`

Main functions:
- `can_parse(root)`: detects whether the SR tree contains CT concepts
- `extract_dose_summary(root)`: extracts totals such as event count and DLP
- `parse_events(root)`: builds `CTIrradiationEvent` instances from the SR content tree

### `src/rdsr_parser/modalities/dx.py`

Purpose:
DX modality parser placeholder.

Models and classes:
- `DXParser`

Main functions:
- `can_parse(root)`: limited detection logic for DX content
- `parse_events(root)`: currently not implemented

### `src/rdsr_parser/modalities/mg.py`

Purpose:
MG modality parser placeholder.

Models and classes:
- `MGParser`

Main functions:
- `can_parse(root)`: currently returns no supported content
- `parse_events(root)`: currently not implemented

### `src/rdsr_parser/modalities/registry.py`

Purpose:
Selects the correct modality parser for a dataset/tree.

Models and classes:
- `ModalityParserRegistry`: registry of modality parser instances

Main functions:
- `resolve(dataset, root=None)`: returns the first parser that supports and can parse the input

### `src/rdsr_parser/modalities/xa.py`

Purpose:
XA modality parser placeholder.

Models and classes:
- `XAParser`

Main functions:
- `can_parse(root)`: currently returns no supported content
- `parse_events(root)`: currently not implemented

### `src/rdsr_parser/sr/__init__.py`

Purpose:
Namespace package for SR tree helpers.

Models and classes:
- `SRNode`

Main functions:
- None

### `src/rdsr_parser/sr/node.py`

Purpose:
Semantic wrapper around the DICOM SR content tree.

Models and classes:
- `SRNode`: wrapper exposing concept code, typed values, and child traversal helpers

Main functions:
- `find_child(code)`: returns the first matching child node
- `find_children(code)`: returns all matching direct children
- `find_all(code)`: recursively finds matching nodes
- `child_value(code, default=None)`: convenience lookup for a child semantic value
- `child_numeric_value(code, default=None)`: convenience lookup for numeric child values

## rdsr_pacs

### `src/rdsr_pacs/__init__.py`

Purpose:
Public re-export surface for PACS query and retrieval APIs.

Models and classes:
- `DicomConfig`
- `QueryConfig`
- `SeriesRef`
- `AssociationError`
- `QueryError`
- `RetrievalError`

Main functions:
- `query_series(...)`
- `retrieve(...)`
- `open_association(...)`

### `src/rdsr_pacs/api.py`

Purpose:
Thin public facade for PACS operations.

Models and classes:
- None

Main functions:
- `query_series(dicom_config, query_config)`: delegates to the query client and returns `SeriesRef` items
- `retrieve(series, config)`: delegates to the retrieval client and yields datasets as they arrive

### `src/rdsr_pacs/config.py`

Purpose:
Configuration models for PACS communication.

Models and classes:
- `DicomConfig`: network settings for remote PACS and local AE/storage SCP
- `QueryConfig`: SERIES-level PACS query filters such as modality, patient ID, accession number, study date bounds, and patient DOB bounds

Main functions:
- None

### `src/rdsr_pacs/models.py`

Purpose:
Transport models shared by query and retrieval.

Models and classes:
- `SeriesRef`: minimal study and series identifier bundle, plus optional descriptive metadata

Main functions:
- None

### `src/rdsr_pacs/dicom/__init__.py`

Purpose:
Namespace package for DICOM transport helpers.

Models and classes:
- `AssociationError`

Main functions:
- `open_association(...)`

### `src/rdsr_pacs/dicom/association.py`

Purpose:
Low-level pynetdicom association management.

Models and classes:
- `AssociationError`: raised when association setup fails

Main functions:
- `open_association(config, requested_contexts=None)`: context manager for opening and releasing a DICOM association

### `src/rdsr_pacs/query/__init__.py`

Purpose:
Namespace package for PACS query helpers.

Models and classes:
- `QueryError`

Main functions:
- `query_series(...)`

### `src/rdsr_pacs/query/client.py`

Purpose:
SERIES-level PACS query implementation.

Models and classes:
- `QueryError`

Main functions:
- `build_series_query_dataset(query_config)`: constructs the C-FIND request dataset
- `query_series(dicom_config, query_config)`: performs the C-FIND and returns deduplicated `SeriesRef` objects
- `_matches_query(identifier, query_config)`: client-side filter check for response identifiers
- `_matches_string_filter(actual, expected)`: helper for text matching
- `_series_ref_from_identifier(identifier)`: converts one response identifier into `SeriesRef`
- `format_status(status_code)`: renders DICOM status codes into readable strings
- `_build_study_date_range(query_config)`: formats date-range filters for the query dataset

### `src/rdsr_pacs/retrieve/__init__.py`

Purpose:
Namespace package for PACS retrieval helpers.

Models and classes:
- `RetrievalError`

Main functions:
- `retrieve(...)`

### `src/rdsr_pacs/retrieve/client.py`

Purpose:
C-MOVE retrieval implementation that streams incoming datasets.

Models and classes:
- `_MoveStatusSnapshot`: lightweight status snapshot used during retrieval bookkeeping
- `RetrievalError`: raised when retrieval cannot complete successfully

Main functions:
- `retrieve(series, config)`: public retrieval entry point yielding datasets
- `_retrieve_series(series_refs, config)`: loops over series retrieval requests
- `_retrieve_one_series(association, series_ref, config, dataset_queue)`: issues one move request
- `_snapshot_status(status)`: normalizes a move response status object
- `_log_series_completion(...)`: formats retrieval completion logging
- `_format_series_failures(series_failures)`: formats aggregated series-failure text
- `_describe_identifier(identifier)`: describes one DICOM identifier for logs/errors
- `build_move_dataset(series_ref)`: builds the move request dataset
- `_start_storage_scp(config, dataset_queue)`: starts the local storage SCP that receives moved instances
- `_drain_ready_queue(dataset_queue)`: drains immediately available datasets
- `_grace_drain_queue(...)`: drains remaining queue items during shutdown

## rdsr_services

### `src/rdsr_services/__init__.py`

Purpose:
Public re-export surface for service-layer APIs.

Models and classes:
- `PatientAnonymizer`
- `AnonymizationConfigError`
- `ServiceProcessingConfig`
- `ProcessedReport`
- `ReportProcessor`
- `IngestionFailure`
- `IngestionRunSummary`
- `ProcessingWorkflow`
- `ProcessingWorkflowResult`
- `ReportSerializer`
- `SerializationRegistry`

Main functions:
- `build_ingestion_run_summary(...)`

### `src/rdsr_services/anonymization.py`

Purpose:
Patient pseudonymization helpers.

Models and classes:
- `AnonymizationConfigError`: invalid or missing config error
- `PatientAnonymizer`: deterministic HMAC-based patient-ID pseudonymizer

Main functions:
- `PatientAnonymizer.from_config(config_path)`: loads the anonymization key from JSON
- `PatientAnonymizer.anonymize(patient_id)`: pseudonymizes one patient identifier

### `src/rdsr_services/config.py`

Purpose:
Configuration model for processing services.

Models and classes:
- `ServiceProcessingConfig`: immutable settings for anonymization and strict parsing

Main functions:
- None

### `src/rdsr_services/ingestion.py`

Purpose:
Operational ingestion metadata models and summary builder.

Models and classes:
- `IngestionRunSummary`: run-level metadata for workflow execution and optional persistence
- `IngestionFailure`: one ingestion-step failure independent of input source type

Main functions:
- `build_ingestion_run_summary(...)`: derives workflow-owned run metadata from results and failures
- `_build_error_summary(...)`: builds the human-readable error summary string
- `_truncate_summary(text, limit=120)`: shortens summary text to a bounded size

### `src/rdsr_services/processor.py`

Purpose:
High-level processing service for local files and in-memory datasets.

Models and classes:
- `ProcessedReport`: wraps a source path/label together with its parsed `DoseReport`
- `ReportProcessor`: orchestrates loading, parsing, anonymization, and export serialization

Main functions:
- `ReportProcessor.process_files(inputs, recursive=False)`: processes file and directory inputs eagerly
- `ReportProcessor.iter_processed_files(inputs, recursive=False)`: lazy local-file processing iterator
- `ReportProcessor.process_datasets(inputs)`: eagerly processes in-memory datasets
- `ReportProcessor.iter_processed_datasets(inputs)`: lazy dataset-processing iterator
- `ReportProcessor.iter_input_files(inputs, recursive=False)`: resolves files from directories and paths
- `ReportProcessor.export_csv(results, output_path)`: writes flat report rows
- `ReportProcessor.export_csv_events(results, output_path)`: writes one CSV row per event
- `ReportProcessor.export_json(results, output_path)`: writes nested JSON export
- `ReportProcessor.export_log(results, output_path)`: writes warning/failure-oriented text logs
- `ReportProcessor.summarize_statuses(results)`: counts parse statuses across processed reports

### `src/rdsr_services/workflow.py`

Purpose:
End-to-end processing workflows for files and PACS-driven runs.

Models and classes:
- `ProcessingWorkflowResult`: return container for results, failures, output paths, and ingestion metadata
- `ProcessingWorkflow`: orchestrator that coordinates processing and output writing

Main functions:
- `process_paths(paths)`: processes explicit local file paths and collects ingestion failures
- `write_outputs(results, output_paths, staging_policy=..., ingestion_run=None)`: dispatches CSV, JSON, and SQLite output writing
- `run_paths(paths, output_paths, staging_policy=..., source="folder")`: local-file workflow with ingestion summary population
- `run_pacs(dicom_config, query_config, output_paths, staging_policy=...)`: PACS query, retrieve, process, and output workflow

Implementation note:
- the workflow builds `ingestion_run` before output writing starts
- when SQLite output is requested, storage enriches that same object in place with `total_inserted` and `total_skipped_duplicate`
- callers can use `result.ingestion_run` directly for logs, auditing, or UI summaries after the workflow returns

### `src/rdsr_services/serializers/__init__.py`

Purpose:
Public re-export surface for serialization helpers.

Models and classes:
- `ReportSerializer`
- `SerializationRegistry`

Main functions:
- None

### `src/rdsr_services/serializers/report.py`

Purpose:
Generic report and event export serialization.

Models and classes:
- `ReportSerializer`: converts `ProcessedReport` instances into flat CSV rows, event rows, and nested JSON payloads

Main functions:
- `csv_row(processed)`: builds one flat report row
- `csv_event_rows(processed)`: builds one output row per event
- `json_row(processed)`: builds one nested JSON-ready payload
- `event_payload(processed, event_index, event)`: builds one event payload with report context
- `csv_fieldnames()`: returns ordered CSV column names

### `src/rdsr_services/serializers/registry.py`

Purpose:
Registry for modality-aware export enrichers.

Models and classes:
- `SerializationRegistry`: resolves report and event enrichers based on modality or event type

Main functions:
- methods that enrich generic payloads with modality-specific fields

### `src/rdsr_services/serializers/modalities/ct.py`

Purpose:
CT-specific export enrichment.

Models and classes:
- `CTExportSerializer`

Main functions:
- `enrich_report_payload(report, payload)`: adds CT report aggregates such as `total_dlp`
- `enrich_event_payload(event, payload)`: adds CT event fields to event exports

## rdsr_storage

### `src/rdsr_storage/__init__.py`

Purpose:
Public re-export surface for storage APIs.

Models and classes:
- `SQLiteReportRepository`
- `NormalizedDoseRepository`
- `ParsedStagingRepository`
- `StagingPolicy`

Main functions:
- None

### `src/rdsr_storage/base.py`

Purpose:
Base class for SQLite-backed repositories.

Models and classes:
- `SQLiteRepositoryBase`: stores the database path and initializes schema on demand

Main functions:
- `initialize()`: ensures schema statements have been applied to the database

### `src/rdsr_storage/coordinator.py`

Purpose:
Main storage facade used by callers and workflows.

Models and classes:
- `SQLiteReportRepository`: coordinates normalized, staging, and ingestion-run persistence

Main functions:
- `save_processed_reports(results)`: convenience wrapper for persisting reports without a run summary
- `save_processing_result(results, run=None)`: persists reports and optionally enriches/persists the same `IngestionRunSummary` object
- `_persist_processed_reports(results)`: internal storage-write path returning write-outcome counters
- `save_ingestion_run(run)`: inserts one row into `ingestion_runs`
- `list_ingestion_runs()`: returns persisted ingestion-run rows
- `list_reports()`: reads normalized report rows enriched with modality-specific fields
- `list_events()`: reads normalized event rows enriched with modality-specific fields
- `list_staged_reports()`: reads thin staging report rows
- `list_staged_events()`: reads thin staging event rows

### `src/rdsr_storage/normalized.py`

Purpose:
Normalized relational persistence for canonical report and event data.

Models and classes:
- `NormalizedWriteSummary`: batch outcome counters for processed report persistence
- `NormalizedWriteStatus`: per-report outcome enum with `INSERTED`, `DUPLICATE`, and `REJECTED`
- `NormalizedDoseRepository`: normalized persistence implementation

Main functions:
- `save_processed_reports(results)`: convenience wrapper returning only processed count
- `save_processed_reports_with_summary(results)`: persists reports and returns insert/duplicate/rejected counters
- `list_reports()`: returns assembled normalized report rows via joins
- `list_events()`: returns normalized event rows

Implementation note:
- this file is the source of truth for DB-specific metadata used to enrich ingestion summaries
- `INSERTED` means a new `reports` row was written
- `DUPLICATE` means an existing `sop_instance_uid` row was reused
- `REJECTED` means the processed report could not be written to normalized storage at all

### `src/rdsr_storage/policies.py`

Purpose:
Policy enum controlling when staging rows are retained.

Models and classes:
- `StagingPolicy`: `ALWAYS`, `WARNINGS_OR_FAILURES`, `FAILURES_ONLY`, `DISABLED`

Main functions:
- None

### `src/rdsr_storage/repository.py`

Purpose:
Compatibility and convenience re-export module for storage entry points.

Models and classes:
- re-exported `SQLiteReportRepository`, `NormalizedDoseRepository`, `ParsedStagingRepository`, and `StagingPolicy`

Main functions:
- None

### `src/rdsr_storage/staging.py`

Purpose:
Thin staging persistence for debugging and ingestion inspection.

Models and classes:
- `ParsedStagingRepository`: stores lightweight parsed report and event snapshots

Main functions:
- `save_processed_reports(results)`: writes thin staging rows and generic event payload JSON
- `list_reports()`: returns stored staging report rows
- `list_events()`: returns stored staging event rows with decoded payloads

### `src/rdsr_storage/db/__init__.py`

Purpose:
Namespace package for database engine and schema helpers.

Models and classes:
- None

Main functions:
- None

### `src/rdsr_storage/db/engine.py`

Purpose:
SQLite connection configuration.

Models and classes:
- None

Main functions:
- `connect_sqlite(path)`: opens a connection with row factory and foreign keys enabled

### `src/rdsr_storage/db/schema.py`

Purpose:
Authoritative runtime schema definition.

Models and classes:
- None

Main functions:
- None

Key contents:
- `SCHEMA_STATEMENTS`: ordered SQL statements creating staging tables, `ingestion_runs`, normalized tables, and CT detail tables

### `src/rdsr_storage/modalities/__init__.py`

Purpose:
Re-export surface for modality-specific storage helpers.

Models and classes:
- `ModalityEventWriter`
- `CTEventWriter`
- `ModalityStorageRegistry`

Main functions:
- None

### `src/rdsr_storage/modalities/base.py`

Purpose:
Protocol definition for modality-specific storage writers.

Models and classes:
- `ModalityEventWriter`: protocol for event-detail persistence implementations

Main functions:
- `save_event_details(connection, event_id, event)`: protocol method for writing detail rows

### `src/rdsr_storage/modalities/ct.py`

Purpose:
CT-specific storage implementation.

Models and classes:
- `CTEventWriter`

Main functions:
- `save_event_details(connection, event_id, event)`: writes CT detail rows into `ct_events`
- `enrich_event_rows(database_path, rows)`: augments generic event rows with CT detail fields
- `enrich_report_rows(database_path, rows)`: augments report rows with CT aggregates and derived data

### `src/rdsr_storage/modalities/registry.py`

Purpose:
Registry for modality-specific storage enrichers and event writers.

Models and classes:
- `ModalityStorageRegistry`

Main functions:
- `event_writer_for(modality)`: resolves a writer by modality label
- `event_writer_for_event(event, modality)`: resolves a writer based on both event object and modality label
- `enrich_event_rows(database_path, rows)`: applies modality-aware event enrichment
- `enrich_report_rows(database_path, rows)`: applies modality-aware report enrichment

## Related Documents

- [README.md](../README.md): project overview and usage examples
- [package_guide.md](package_guide.md): package boundaries and recommended public entry points
- [public_api_reference.md](public_api_reference.md): supported public import surface
- [storage_schema.md](storage_schema.md): human-readable database schema overview