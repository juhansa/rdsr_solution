# Package Guide

This guide describes the package boundaries inside `rdsr_solution` and the main entry points for each layer.

## Import Style

Use package-level imports for the supported public API.

Examples:

- `from rdsr_domain import DoseReport`
- `from rdsr_parser import RDSRParser, build_report`
- `from rdsr_pacs import DicomConfig, QueryConfig, query_series, retrieve`
- `from rdsr_services import ReportProcessor, ProcessingWorkflow`
- `from rdsr_storage import SQLiteReportRepository, StagingPolicy`

Submodules under these packages are implementation details unless this guide explicitly calls them out as advanced extension points.

## API Stability Note

For contributors:

- keep user-facing examples, tests, and CLI entry points on package-level imports
- treat submodules such as `rdsr_pacs.query.client`, `rdsr_pacs.retrieve.client`, `rdsr_services.processor`, and `rdsr_storage.repository` as internal implementation detail unless they are intentionally promoted into the documented public API
- when a helper becomes important enough for external callers, re-export it from the package `__init__.py` and document it before relying on it in examples or tests
- prefer preserving the behavior and signatures of documented package-level symbols over preserving private helper structure

## Package Layout

### `rdsr_domain`

Owns the canonical report and event model.

Main responsibilities:

- represent `DoseReport`
- represent generic irradiation events
- represent CT-specific irradiation events
- provide modality placeholders for DX, XA, and MG
- expose lightweight computed helpers such as `total_events` and `total_dlp`

Primary entry points:

- `DoseReport`
- `IrradiationEvent`
- `CTIrradiationEvent`
- `DXIrradiationEvent`
- `XAIrradiationEvent`
- `MGIrradiationEvent`
- `ModalitySummary`

### `rdsr_parser`

Owns DICOM and SR parsing.

Main responsibilities:

- interpret SR content trees
- map DICOM concepts into domain objects
- select modality-specific parsers

Primary entry points:

- `RDSRParser`
- `build_report(...)`
- `RDSRParseError`
- `is_rdsr_dataset(...)`
- `CTParser`
- `DXParser`
- `XAParser`
- `MGParser`
- `ModalityParserRegistry`

Notes:

- use `RDSRParser`, `build_report(...)`, and `is_rdsr_dataset(...)` for normal calling code
- treat the modality parser classes and registry as advanced extension points

### `rdsr_pacs`

Owns DICOM networking for PACS query and retrieval.

Main responsibilities:

- define PACS connection and query filter models
- perform SERIES-level C-FIND lookups
- retrieve matching series via C-MOVE
- stream retrieved datasets into the services layer

Primary entry points:

- `DicomConfig`
- `QueryConfig`
- `SeriesRef`
- `query_series`
- `retrieve`
- `AssociationError`
- `QueryError`
- `RetrievalError`

### `rdsr_services`

Owns processing of local files.

Main responsibilities:

- anonymize patient identifiers
- process one file or many files
- serialize report and event outputs
- write CSV, event CSV, JSON, and log outputs
- coordinate SQLite persistence through the processing workflow

Primary entry points:

- `PatientAnonymizer`
- `AnonymizationConfigError`
- `ProcessedReport`
- `ReportProcessor`
- `ProcessingFailure`
- `ProcessingWorkflow`
- `ProcessingWorkflowResult`
- `ReportSerializer`
- `SerializationRegistry`

Notes:

- most callers should use `ReportProcessor` or `ProcessingWorkflow`
- `ReportSerializer` and `SerializationRegistry` are advanced export APIs
- report exports normalize `study_date` to `YYYY-MM-DD` and `study_time` to `HH:MM:SS`

### `rdsr_storage`

Owns SQLite persistence.

Main responsibilities:

- persist normalized reports and events
- optionally retain staging rows
- keep modality-specific persistence separate from generic persistence

Primary entry points:

- `SQLiteReportRepository`
- `NormalizedDoseRepository`
- `ParsedStagingRepository`
- `StagingPolicy`

Notes:

- most callers should use `SQLiteReportRepository`
- `NormalizedDoseRepository` and `ParsedStagingRepository` are lower-level storage APIs

## Data Flow

### Local File Processing

1. `ReportProcessor` or `ProcessingWorkflow` receives local DICOM paths.
2. `RDSRParser` parses each file into a `DoseReport`.
3. `PatientAnonymizer` pseudonymizes `patient_id`.
4. `rdsr_services` writes requested outputs.
5. `rdsr_storage` persists normalized data when database output is enabled.

### PACS Retrieval Processing

1. `rdsr_pacs.query_series(...)` discovers matching series in the PACS.
2. `rdsr_pacs.retrieve(...)` streams retrieved datasets via C-MOVE.
3. `ReportProcessor` processes the incoming datasets.
4. `rdsr_services` writes requested outputs.
5. `rdsr_storage` persists normalized data when database output is enabled.

## Common Entry Points

### Parse a single local file

```python
from rdsr_services import ReportProcessor, ServiceProcessingConfig

processor = ReportProcessor(
    service_config=ServiceProcessingConfig(
        anonymization_config_path="config/anonymization.json",
        anonymize_patient_id=True,
    )
)
processed = processor.process_files("data/report.dcm")[0]

print(processed.report.parse_status)
print(processed.report.patient_id)
```

### Run a local-file workflow

```python
from rdsr_services import ProcessingWorkflow, ServiceProcessingConfig

workflow = ProcessingWorkflow(
    service_config=ServiceProcessingConfig(
        anonymization_config_path="config/anonymization.json",
        anonymize_patient_id=True,
    )
)
result = workflow.run_paths(
    ["data/report1.dcm", "data/report2.dcm"],
    {
        "csv": "out/reports.csv",
        "csv_events": "out/report_events.csv",
        "json": "out/reports.json",
        "database": "out/reports.db",
    },
)

print(result.output_paths)
print(len(result.failures))
```

Example flattened CSV columns produced by the workflow include `study_date` and `study_time` as normalized strings:

```text
...,study_uid,study_description,accession_number,series_uid,sop_instance_uid,study_date,study_time,modality,...
...,1.2.3,CT Chest,ACC-001,1.2.3.4,1.2.3.4.5,2026-01-30,10:37:41,CT,...
```

### Run a local-file workflow without anonymization

```python
from rdsr_services import ProcessingWorkflow, ServiceProcessingConfig

workflow = ProcessingWorkflow(
    service_config=ServiceProcessingConfig(
        anonymize_patient_id=False,
    )
)
result = workflow.run_paths(
    ["data/report1.dcm"],
    {"database": "out/reports.db"},
)

print(result.results[0].report.patient_id)
```

## Boundary Rules

- Put report and event shape in `rdsr_domain`.
- Put DICOM SR parsing in `rdsr_parser`.
- Put PACS transport and query/retrieve code in `rdsr_pacs`.
- Put anonymization and output orchestration in `rdsr_services`.
- Put database persistence helpers in `rdsr_storage`.

Avoid these boundary violations:

- do not duplicate CT field definitions outside the domain layer
- do not put PACS networking code into parser, services, or storage
- do not put anonymization policy into parser or storage

## Related Documents

- [README.md](../README.md) for project overview, installation, and CLI usage
- [docs/public_api_reference.md](public_api_reference.md) for symbol-level API notes
- [docs/source_file_guide.md](source_file_guide.md) for file-by-file responsibilities and source-tree layout
- [docs/storage_schema.md](storage_schema.md) for a human-readable overview of the SQLite schema
