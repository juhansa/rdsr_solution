# Public API Reference

This document lists the supported public API exposed by `rdsr_solution`.

Prefer package-level imports. The implementation may live in submodules, but the stable import surface is:

```python
from rdsr_domain import DoseReport, IrradiationEvent, CTIrradiationEvent, DXIrradiationEvent, XAIrradiationEvent, MGIrradiationEvent, ModalitySummary
from rdsr_parser import RDSRParser, build_report, RDSRParseError, is_rdsr_dataset
from rdsr_pacs import DicomConfig, QueryConfig, SeriesRef, query_series, retrieve, AssociationError, QueryError, RetrievalError, open_association
from rdsr_services import PatientAnonymizer, AnonymizationConfigError, ServiceProcessingConfig, ProcessedReport, ReportProcessor, ProcessingFailure, ProcessingWorkflow, ProcessingWorkflowResult, ReportSerializer, SerializationRegistry
from rdsr_storage import SQLiteReportRepository, NormalizedDoseRepository, ParsedStagingRepository, StagingPolicy
```

## `rdsr_domain`

### Primary Symbols

#### `DoseReport`

Top-level parsed report model.

Use it for patient, study, series, SOP, modality, event, and parse-status data.

Key helpers:

- `DoseReport.empty()`
- `patient_age_years`
- `total_events`
- `total_dlp`

#### `IrradiationEvent`

Base event model shared across modalities.

#### `CTIrradiationEvent`

CT-specific irradiation event model.

#### `ModalitySummary`

Aggregate summary for modality totals such as event count or total DLP.

#### `DXIrradiationEvent`

DX modality event shape.

#### `XAIrradiationEvent`

XA modality event shape.

#### `MGIrradiationEvent`

MG modality event shape.

## `rdsr_parser`

### Primary Symbols

#### `RDSRParser`

Main parser entry point for converting one in-memory DICOM dataset into a report.

Key method:

- `parse(dataset)`

#### `build_report(...)`

Builds a `DoseReport` from an in-memory DICOM dataset.

#### `RDSRParseError`

Raised when strict parsing fails.

#### `is_rdsr_dataset(dataset)`

Returns `True` when a dataset declares the X-Ray Radiation Dose SR SOP class.

### Advanced Extension Points

#### `CTParser`

CT modality parser.

#### `DXParser`

DX modality parser type.

#### `XAParser`

XA modality parser type.

#### `MGParser`

MG modality parser type.

#### `ModalityParserRegistry`

Selects the modality-specific parser for a dataset.

## `rdsr_pacs`

### Primary Symbols

#### `DicomConfig`

Connection settings for PACS query and retrieval.

#### `QueryConfig`

SERIES-level PACS query filters such as modality, patient ID, accession number, study date bounds, and patient DOB bounds.

### `rdsr_pacs.models`

#### `SeriesRef`

Minimal study/series identifier passed from query to retrieval.

#### `query_series`

Queries the PACS for matching series references.

#### `retrieve`

Retrieves matching series and yields datasets as they arrive.

#### `open_association`

Context manager for opening and releasing a DICOM association.

#### `AssociationError`

Raised when a DICOM association cannot be established.

#### `QueryError`

Raised when a PACS query fails or returns unusable results.

#### `RetrievalError`

Raised when PACS retrieval cannot complete successfully.

## `rdsr_services`

### Primary Symbols

#### `PatientAnonymizer`

Deterministically pseudonymizes patient identifiers with HMAC-SHA256.

Key methods:

- `from_config(config_path)`
- `anonymize(patient_id)`

#### `AnonymizationConfigError`

Raised when anonymization config content is missing or invalid.

#### `ServiceProcessingConfig`

Services-owned runtime settings for local-file processing.

Controls:

- whether patient IDs are anonymized
- where the anonymization config is loaded from when anonymization is enabled
- whether parsing runs in strict mode

#### `ProcessedReport`

Wrapper for one source file path and its parsed `DoseReport`.

#### `ReportProcessor`

High-level service for local-file parsing, retrieved-dataset processing, and export.

Key methods:

- `process_files(inputs, recursive=False)`
- `process_datasets(inputs)`
- `iter_processed_files(inputs, recursive=False)`
- `iter_processed_datasets(inputs)`
- `iter_input_files(inputs, recursive=False)`
- `export_csv(results, output_path)`
- `export_csv_events(results, output_path)`
- `export_json(results, output_path)`
- `export_log(results, output_path)`
- `summarize_statuses(results)`

#### `ProcessingFailure`

Represents one input path that failed before a `ProcessedReport` could be produced.

#### `ProcessingWorkflowResult`

Container for successful results, failures, and written output artifact paths.

#### `ProcessingWorkflow`

Service-layer workflow for local files.

Key methods:

- `process_paths(paths)`
- `write_outputs(results, output_paths, staging_policy=...)`
- `run_paths(paths, output_paths, staging_policy=...)`

### Advanced Export APIs

#### `ReportSerializer`

Serializes processed reports into flattened CSV rows, event rows, and nested JSON payloads.

Report-level payloads include normalized study temporal fields:

- `study_date` as `YYYY-MM-DD`
- `study_time` as `HH:MM:SS`

#### `SerializationRegistry`

Resolves modality-aware export serializers.

## `rdsr_storage`

### Primary Symbols

#### `SQLiteReportRepository`

Main storage facade for callers.

### Advanced Storage APIs

#### `NormalizedDoseRepository`

Lower-level normalized relational repository.

#### `ParsedStagingRepository`

Staging repository for ingestion/debugging rows.

#### `StagingPolicy`

Controls when thin staging rows are retained alongside normalized storage.

Policy controlling when staging rows are retained.

## Recommended Entry Points

- use `query_series(...)` and `retrieve(...)` for PACS-driven ingestion
- use `ReportProcessor` for direct local-file processing and export
- use `ProcessingWorkflow` for local-file processing plus output dispatch
- use `SQLiteReportRepository` for direct persistence access
