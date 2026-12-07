# rdsr_solution

`rdsr_solution` is a layered Python project for DICOM Radiation Dose Structured Report retrieval, parsing, anonymization, export, and SQLite persistence.

The repository is organized around five concerns:

- `rdsr_domain`: typed report and event models
- `rdsr_parser`: DICOM SR parsing into domain objects
- `rdsr_pacs`: PACS query and retrieval helpers built on DICOM networking
- `rdsr_services`: anonymization, batch processing, and output writing
- `rdsr_storage`: normalized and staging SQLite persistence

## Data Flow

```text
Local DICOM files -----------------> rdsr_services -> rdsr_parser -> rdsr_domain -> CSV / JSON / SQLite
PACS query/retrieve -> rdsr_pacs -^
```

For package boundaries and public symbols, see [docs/package_guide.md](docs/package_guide.md), [docs/public_api_reference.md](docs/public_api_reference.md), [docs/source_file_guide.md](docs/source_file_guide.md), and [docs/storage_schema.md](docs/storage_schema.md).

## Public Import Style

The supported API is exposed at the package level. Prefer imports such as:

```python
from rdsr_pacs import DicomConfig, QueryConfig, query_series, retrieve
from rdsr_parser import RDSRParser, build_report
from rdsr_services import ProcessingWorkflow, ReportProcessor, ServiceProcessingConfig
from rdsr_storage import SQLiteReportRepository, StagingPolicy
```

Avoid importing from internal submodules unless you are deliberately working on package internals.

## Scope

The project supports:

- CT RDSR parsing
- PACS series discovery and retrieval through `rdsr_pacs`
- local-file processing through `ReportProcessor` and `ProcessingWorkflow`
- deterministic patient ID pseudonymization
- CSV, event CSV, JSON, and SQLite outputs

Report exports normalize study-level temporal fields as ISO-like strings:

- `study_date`: `YYYY-MM-DD`
- `study_time`: `HH:MM:SS`

The project defines DX, XA, and MG modality placeholders in the domain and parser layers. CT is the implemented modality pipeline.

## Repository Layout

```text
rdsr_solution/
	apps/
		process_cli/
	config/
	docs/
	src/
		rdsr_domain/
		rdsr_pacs/
		rdsr_parser/
		rdsr_services/
		rdsr_storage/
	tests/
```

## Package Responsibilities

### `rdsr_domain`

Owns the canonical data model for parsed reports and events.

Main types include:

- `DoseReport`
- `IrradiationEvent`
- `CTIrradiationEvent`
- `DXIrradiationEvent`
- `XAIrradiationEvent`
- `MGIrradiationEvent`
- `ModalitySummary`

### `rdsr_parser`

Owns SR parsing for already-loaded DICOM datasets.

Main responsibilities:

- traverse SR content trees
- map DICOM concepts into domain objects
- dispatch modality-specific parsing

Main entry points:

- `RDSRParser`
- `build_report(...)`
- `RDSRParseError`

### `rdsr_pacs`

Owns PACS query and retrieval for already-network-accessible DICOM studies.

Main responsibilities:

- build SERIES-level C-FIND requests
- query PACS for matching study/series identifiers
- retrieve matching series by C-MOVE
- expose lightweight transport configuration and series reference models

Main entry points:

- `DicomConfig`
- `QueryConfig`
- `SeriesRef`
- `query_series(...)`
- `retrieve(...)`

### `rdsr_services`

Owns processing of local DICOM files and already-loaded DICOM datasets.

Main responsibilities:

- load local DICOM files into `pydicom.Dataset` objects when needed
- anonymize patient identifiers
- parse one file, many files, or retrieved datasets
- write CSV, event CSV, JSON, and log outputs
- coordinate persistence to SQLite

Main entry points:

- `PatientAnonymizer`
- `ReportProcessor`
- `ProcessingWorkflow`

Operational metadata is exposed through `ProcessingWorkflowResult.ingestion_run`.
The workflow builds run-level fields such as timing, source, totals found,
processing failures, and summary status. When SQLite output is enabled,
`rdsr_storage` enriches that same object in place with database-only counters
such as `total_inserted` and `total_skipped_duplicate` before persisting the
`ingestion_runs` row.

### `rdsr_storage`

Owns SQLite persistence.

Main responsibilities:

- persist normalized report and event data
- optionally persist staging rows for debugging and ingestion diagnostics
- keep modality-specific persistence separate from generic tables

Main entry points:

- `SQLiteReportRepository`
- `NormalizedDoseRepository`
- `ParsedStagingRepository`
- `StagingPolicy`

## Installation

Python `>=3.10` is required.

Main dependencies:

- `pydicom>=3.0`
- `pynetdicom>=3.0`

Install in editable mode:

```powershell
pip install -e .
```

## CLI Entry Points

### Process local files

Use [apps/process_cli/main.py](apps/process_cli/main.py) when the DICOM files are already on disk.

Examples:

```powershell
python apps/process_cli/main.py path\to\input.dcm --anonymization-config config\anonymization.json
```

```powershell
python apps/process_cli/main.py data\rdsr --recursive --anonymization-config config\anonymization.json --csv-out out\reports.csv --csv-events-out out\report_events.csv --json-out out\reports.json --log-out out\issues.log --sqlite-db out\reports.db
```

Example report-level export fields written by the CLI include:

```text
parse_status,patient_id,patient_sex,patient_age,patient_age_years,patient_weight,patient_size,study_uid,study_description,accession_number,series_uid,sop_instance_uid,study_date,study_time,modality,modality_parser,device,event_count,warning_text
ok,7f4a1c9d9f0c5e21,F,045Y,45.0,72.5,1.74,1.2.3,CT Chest,ACC-001,1.2.3.4,1.2.3.4.5,2026-01-30,10:37:41,CT,CTParser,TUKAPEX1,5,
```

The JSON export carries the same normalized temporal fields:

```json
[
	{
		"parse_status": "ok",
		"study_uid": "1.2.3",
		"study_date": "2026-01-30",
		"study_time": "10:37:41",
		"study_description": "CT Chest",
		"accession_number": "ACC-001",
		"series_uid": "1.2.3.4",
		"sop_instance_uid": "1.2.3.4.5",
		"modality": "CT",
		"events": []
	}
]
```


## Python API Examples

### Parse one file

```python
from rdsr_services import ReportProcessor, ServiceProcessingConfig

processor = ReportProcessor(
	service_config=ServiceProcessingConfig(
		anonymization_config_path="config/anonymization.json",
		anonymize_patient_id=True,
	)
)
result = processor.process_files("path/to/report.dcm")[0]

print(result.report.parse_status)
print(result.report.patient_id)
print(result.report.study_date)
print(result.report.study_time)
```

### Parse one dataset

```python
from pydicom import dcmread

from rdsr_parser import RDSRParser

dataset = dcmread("path/to/report.dcm")
report = RDSRParser(strict=False).parse(dataset)

print(report.parse_status)
print(report.total_events)
```

### Process retrieved datasets

```python
from rdsr_pacs import DicomConfig, QueryConfig, query_series, retrieve
from rdsr_services import ReportProcessor, ServiceProcessingConfig

dicom_config = DicomConfig(
	remote_ae_title="REMOTE",
	remote_ip="127.0.0.1",
	remote_port=104,
	local_ae_title="LOCAL",
	local_ip="",
	local_port=11112,
)
query_config = QueryConfig(modality="SR")
series = query_series(dicom_config, query_config)
datasets = retrieve(series, dicom_config)

processor = ReportProcessor(
	service_config=ServiceProcessingConfig(
		anonymization_config_path="config/anonymization.json",
		anonymize_patient_id=True,
	)
)
results = processor.process_datasets(datasets)

print(len(results))
```

### Stream processed datasets lazily

```python
from rdsr_pacs import DicomConfig, QueryConfig, query_series, retrieve
from rdsr_services import ReportProcessor

dicom_config = DicomConfig(
	remote_ae_title="REMOTE",
	remote_ip="127.0.0.1",
	remote_port=104,
	local_ae_title="LOCAL",
	local_ip="",
	local_port=11112,
)
query_config = QueryConfig(modality="SR")
series = query_series(dicom_config, query_config)

processor = ReportProcessor()
for result in processor.iter_processed_datasets(retrieve(series, dicom_config)):
	print(result.report.sop_instance_uid)
```

### Process files or folders directly with the processor

```python
from rdsr_services import ReportProcessor, ServiceProcessingConfig

processor = ReportProcessor(
	service_config=ServiceProcessingConfig(
		anonymization_config_path="config/anonymization.json",
		anonymize_patient_id=True,
	)
)
results = processor.process_files("data/rdsr", recursive=True)

print(len(results))
```

### Process files with workflow metadata

Use `ProcessingWorkflow` when you want both outputs and run-level ingestion
metadata for logging, auditing, or downstream decisions.

```python
from pathlib import Path

from rdsr_services import ProcessingWorkflow, ServiceProcessingConfig

workflow = ProcessingWorkflow(
	service_config=ServiceProcessingConfig(
		anonymization_config_path="config/anonymization.json",
		anonymize_patient_id=True,
	)
)

result = workflow.run_paths(
	["data/rdsr/one.dcm", "data/rdsr/two.dcm"],
	{
		"json": Path("out/reports.json"),
		"database": Path("out/reports.db"),
	},
)

run = result.ingestion_run
print(run.status)
print(run.total_found)
print(run.total_processed)
print(run.total_failed)
print(run.total_inserted)
print(run.total_skipped_duplicate)
print(run.error_summary)
```

Metadata semantics in that example:

- `total_found`, `total_processed`, `total_failed`, `status`, and `error_summary` come from workflow processing
- `total_inserted` and `total_skipped_duplicate` are populated only when the database output path is used
- after the database write returns, `result.ingestion_run` already contains the enriched database counters and matches the persisted `ingestion_runs` row

That means the returned `ingestion_run` object can be used directly for a file log:

```python
log_line = (
	f"status={run.status} found={run.total_found} processed={run.total_processed} "
	f"inserted={run.total_inserted} duplicates={run.total_skipped_duplicate} "
	f"failed={run.total_failed}"
)
Path("out/ingestion.log").write_text(log_line + "\n", encoding="utf-8")
```

### Stream processed files lazily

```python
from rdsr_services import ReportProcessor

processor = ReportProcessor()
for result in processor.iter_processed_files("data/rdsr", recursive=True):
	print(result.path)
```

### Process a batch of local files

```python
from rdsr_services import ProcessingWorkflow, ServiceProcessingConfig

workflow = ProcessingWorkflow(
	service_config=ServiceProcessingConfig(
		anonymization_config_path="config/anonymization.json",
		anonymize_patient_id=True,
	)
)
result = workflow.run_paths(
	["data/rdsr/report1.dcm", "data/rdsr/report2.dcm"],
	{
		"csv": "out/reports.csv",
		"csv_events": "out/report_events.csv",
		"json": "out/reports.json",
		"database": "out/reports.db",
	},
)

print(len(result.results))
print(len(result.failures))
```

### Process local files without anonymization

```python
from rdsr_services import ProcessingWorkflow, ServiceProcessingConfig

workflow = ProcessingWorkflow(
	service_config=ServiceProcessingConfig(
		anonymize_patient_id=False,
	)
)
result = workflow.run_paths(
	["data/rdsr/report1.dcm"],
	{"database": "out/reports.db"},
)

print(result.results[0].report.patient_id)
```


## Data Model Summary

### `DoseReport`

Important fields include:

- patient metadata
- study, series, and SOP identifiers
- normalized `study_date` (`YYYY-MM-DD`) and `study_time` (`HH:MM:SS`)
- modality summary
- parsed events
- parse status and warnings

Compatibility helpers include:

- `total_events`
- `total_dlp`

### `CTIrradiationEvent`

The CT-specific event model is the canonical source for CT event fields used by parser, services, and storage.

Representative CT fields include:

- `uid`
- `acquisition_type`
- `protocol`
- `kvp`
- `ctdivol`
- `dlp`
- `iec_phantom`

## Storage Model

The SQLite layer has two views of the data:

- staging tables for ingestion/debugging
- normalized tables for application queries

Normalized core tables include:

- `patients`
- `studies`
- `devices`
- `series`
- `reports`
- `report_totals`
- `events`
- `ct_events`

Identity rules are based on DICOM identifiers:

- patient key: pseudonymized `patient_id`
- study key: `study_uid`
- series key: `series_uid`
- report key: `sop_instance_uid`
- event key: `(report_id, event_index)` within one report

## Testing

The test suite covers:

- parser assembly from synthetic datasets
- batch processing and export
- SQLite persistence
- PACS retrieval workflow behavior
- integration-style processing flows
- a real file-based parse of a synthetic DICOM SR written to disk

Run the full suite with:

```powershell
python -m pytest
```

## Limitations

- CT is the implemented modality pipeline
- DX, XA, and MG remain defined but are not parsed into full report content
- retrieval does not implement retry/backoff policy
- storage focuses on report/event analytics rather than full clinical normalization
