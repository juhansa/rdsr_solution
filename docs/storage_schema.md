# Storage Schema

This document is a human-readable overview of the SQLite storage model used by `rdsr_solution`.

The authoritative schema lives in `src/rdsr_storage/db/schema.py`.

`ingestion_runs` is an operational metadata table for automatic or manual ingestion jobs.
It is separate from both the normalized clinical/dose tables and the parsed staging tables,
which store report-level content rather than run-level execution outcomes.

## Current Layout

```text
┌──────────────┐
│   patients   │
├──────────────┤
│ id (PK)      │
│ patient_id   │ (UNIQUE, pseudonymized)
│ patient_sex  │
└──────┬───────┘
       │
       ▼
┌──────────────┐
│   studies    │
├──────────────┤
│ id (PK)      │
│ study_uid    │ (UNIQUE)
│ patient_id FK│
│ study_date   │
│ study_time   │
│ study_desc   │
│ accession_no │
└──────┬───────┘
       │
       ▼
┌──────────────┐        ┌──────────────┐
│    series    │◄───────│   devices    │
├──────────────┤        ├──────────────┤
│ id (PK)      │        │ id (PK)      │
│ series_uid   │ (UNQ)  │ name         │
│ study_id FK  │        │ manufacturer │
│ device_id FK │        │ model        │
│ modality     │        │ serial_no    │ (UNIQUE)
│ is_rdsr      │        └──────────────┘
└──────┬───────┘
       │
       ▼
┌──────────────────────┐
│      reports         │   ← RDSR only
├──────────────────────┤
│ id (PK)              │
│ series_id FK         │
│ sop_instance_uid     │ (UNIQUE)
│ patient_age          │
│ patient_age_years    │
│ patient_weight       │
│ patient_size         │
│ modality_parser      │
│ parse_status         │
│ warning_text         │
│ created_at           │
└──────┬───────────────┘
       │
       ▼
┌──────────────┐
│    events    │   ← FACT TABLE
├──────────────┤
│ id (PK)      │
│ report_id FK │
│ event_index  │
│ event_uid    │
│ event_type   │
│ modality     │
│ UNIQUE(report_id, event_index) │
└──────┬───────┘
       │
       ├───────────────┐
       │               │
       ▼               ▼
┌──────────────┐   ┌──────────────┐
│  ct_events   │   │  dx_events   │   (future)
├──────────────┤   ├──────────────┤
│ id (PK)      │   │ id (PK)      │
│ event_id FK  │   │ event_id FK  │
│ acquisition  │   │ ...          │
│ protocol     │   │              │
│ label        │   │              │
│ kvp          │   │              │
│ tube_current │   │              │
│ exposure_t   │   │              │
│ ctdivol      │   │              │
│ dlp          │   │              │
│ iec_phantom  │   │              │
└──────────────┘   └──────────────┘


┌──────────────────────┐
│   report_totals      │
├──────────────────────┤
│ id (PK)              │
│ report_id FK         │
│ name                 │
│ value_real           │
│ unit                 │
│ UNIQUE(report_id,name)│
└──────────────────────┘
```

## Notes

- `patients.patient_id` stores the 16-character HMAC-based pseudonym written by `ReportProcessor`.
- `studies.study_date` is stored in ISO-like `YYYY-MM-DD` format, and `studies.study_time` is stored as `HH:MM:SS`.
- Missing source patient IDs remain empty and do not create a patient row.
- Existing databases created before anonymization must be rebuilt or migrated if raw IDs are still present.
- Staging tables are also part of the runtime schema; see `parsed_reports` and `parsed_events` in `src/rdsr_storage/db/schema.py`.
- `ingestion_runs` stores run-level counters and status for ingestion jobs; it does not hold parsed report payloads or normalized dose facts.
- `ingestion_runs.total_inserted` counts new normalized `reports` rows written during a run.
- `ingestion_runs.total_skipped_duplicate` counts processed reports skipped because the same `sop_instance_uid` already existed.
- Reports rejected by normalized persistence are not currently stored in a dedicated `ingestion_runs` counter; they are excluded from the duplicate count.

## Ingestion Metadata Flow

`rdsr_services` builds an in-memory `IngestionRunSummary` before output writing starts.
That pre-storage summary includes workflow-owned values such as:

- `started_at`
- `finished_at`
- `status`
- `source`
- `query_from` / `query_to`
- `total_found`
- `total_processed`
- `total_failed`
- `error_summary`

When SQLite output is requested, `rdsr_storage.SQLiteReportRepository.save_processing_result(...)`
persists normalized report rows first, computes database-only counters, mutates the
same run-summary object in place, and then inserts the `ingestion_runs` row.

As a result, the caller sees the enriched counters immediately on the returned
workflow result object, and those values match the persisted database row.