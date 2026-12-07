"""CLI entry point for processing RDSR inputs."""

from __future__ import annotations

import argparse
import importlib
import sys
from pathlib import Path


def _configure_src_path() -> None:
    project_root = Path(__file__).resolve().parents[2]
    src_path = project_root / "src"
    if str(src_path) not in sys.path:
        sys.path.insert(0, str(src_path))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Process RDSR DICOM files.")
    parser.add_argument("inputs", nargs="+", help="Input DICOM files or directories")
    parser.add_argument(
        "--anonymization-config",
        help="Path to a JSON config file containing the anonymization key.",
    )
    parser.add_argument(
        "--no-anonymization",
        action="store_true",
        help="Skip patient ID anonymization and allow processing without an anonymization config.",
    )
    parser.add_argument("--recursive", action="store_true", help="Search directories recursively")
    parser.add_argument("--strict", action="store_true", help="Fail immediately on parse errors")
    parser.add_argument("--csv-out", help="Optional path for CSV summary output")
    parser.add_argument("--csv-events-out", help="Optional path for event-oriented CSV output")
    parser.add_argument("--json-out", help="Optional path for JSON summary output")
    parser.add_argument("--log-out", help="Optional path for warning/failure text log output")
    parser.add_argument("--sqlite-db", help="Optional path for SQLite persistence")
    parser.add_argument(
        "--staging-policy",
        choices=["always", "warnings_or_failures", "failures_only", "disabled"],
        default="warnings_or_failures",
        help="Control when thin staging rows are retained alongside normalized storage.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    _configure_src_path()

    args = build_parser().parse_args(argv)
    if not args.no_anonymization and not args.anonymization_config:
        raise SystemExit("--anonymization-config is required unless --no-anonymization is used")

    # Use the package-level public API rather than internal service submodules.
    services = importlib.import_module("rdsr_services")
    ProcessingWorkflow = services.ProcessingWorkflow
    ServiceProcessingConfig = services.ServiceProcessingConfig
    ReportProcessor = services.ReportProcessor

    # Build workflow output paths from the selected CLI options.
    output_paths = {}
    if args.csv_out:
        output_paths["csv"] = Path(args.csv_out)
    if args.csv_events_out:
        output_paths["csv_events"] = Path(args.csv_events_out)
    if args.json_out:
        output_paths["json"] = Path(args.json_out)
    if args.sqlite_db:
        output_paths["database"] = Path(args.sqlite_db)

    # Reuse the processor's public file-discovery behavior before running the workflow.
    service_config = ServiceProcessingConfig(
        anonymize_patient_id=not args.no_anonymization,
        anonymization_config_path=Path(args.anonymization_config) if args.anonymization_config else None,
        strict_parsing=args.strict,
    )
    processor = ReportProcessor(
        service_config=service_config,
    )
    input_files = processor.iter_input_files(args.inputs, recursive=args.recursive)

    workflow = ProcessingWorkflow(
        processor=processor,
    )
    result = workflow.run_paths(
        input_files,
        output_paths,
        staging_policy=args.staging_policy,
    )

    # Optionally write log output
    if args.log_out:
        log_path = processor.export_log(result.results, args.log_out)
        print(f"Log written: {log_path}")

    # Print output artifact paths
    for name, path in sorted(result.output_paths.items()):
        print(f"{name} written: {path}")

    print(f"Processed files: {len(result.results)}")
    statuses = processor.summarize_statuses(result.results)
    for status, count in statuses.items():
        print(f"{status}: {count}")

    return 0 if result.results else 1


if __name__ == "__main__":
    raise SystemExit(main())
