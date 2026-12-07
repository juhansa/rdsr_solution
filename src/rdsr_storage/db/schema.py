"""Database schema definitions."""

SCHEMA_STATEMENTS = [
	"""
	CREATE TABLE IF NOT EXISTS parsed_reports (
		id INTEGER PRIMARY KEY AUTOINCREMENT,
		sop_instance_uid TEXT,
		series_uid TEXT,
		parse_status TEXT NOT NULL,
		warning_text TEXT,
		patient_id TEXT,
		patient_sex TEXT,
		patient_age TEXT,
		patient_age_years REAL,
		patient_weight REAL,
		patient_size REAL,
		study_uid TEXT,
		modality TEXT,
		created_at TEXT DEFAULT CURRENT_TIMESTAMP,
		UNIQUE(sop_instance_uid)
	)
	""",
	"""
	CREATE TABLE IF NOT EXISTS parsed_events (
		id INTEGER PRIMARY KEY AUTOINCREMENT,
		parsed_report_id INTEGER NOT NULL,
		event_index INTEGER NOT NULL,
		event_uid TEXT,
		event_type TEXT,
		payload_json TEXT,
		created_at TEXT DEFAULT CURRENT_TIMESTAMP,
		FOREIGN KEY (parsed_report_id) REFERENCES parsed_reports(id)
	)
	""",
	"""
	CREATE INDEX IF NOT EXISTS idx_parsed_reports_parse_status ON parsed_reports(parse_status)
	""",
	"""
	CREATE INDEX IF NOT EXISTS idx_parsed_events_report_id ON parsed_events(parsed_report_id)
	""",
	# Operational metadata for end-to-end ingestion jobs; unlike staging tables,
	# this tracks run execution outcomes rather than parsed report payloads.
	"""
	CREATE TABLE IF NOT EXISTS ingestion_runs (
		id INTEGER PRIMARY KEY AUTOINCREMENT,
		started_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
		finished_at TEXT,
		status TEXT NOT NULL,
		source TEXT,
		query_from TEXT,
		query_to TEXT,
		total_found INTEGER DEFAULT 0,
		total_processed INTEGER DEFAULT 0,
		total_inserted INTEGER DEFAULT 0,
		total_skipped_duplicate INTEGER DEFAULT 0,
		total_failed INTEGER DEFAULT 0,
		error_summary TEXT
	)
	""",
	"""
	CREATE TABLE IF NOT EXISTS patients (
		id INTEGER PRIMARY KEY AUTOINCREMENT,
		patient_id TEXT NOT NULL,
		patient_sex TEXT,
		UNIQUE(patient_id)
	)
	""",
	"""
	CREATE INDEX IF NOT EXISTS idx_patients_patient_id ON patients(patient_id)
	""",
	"""
	CREATE TABLE IF NOT EXISTS studies (
		id INTEGER PRIMARY KEY AUTOINCREMENT,
		study_uid TEXT NOT NULL,
		patient_id INTEGER NOT NULL,
		study_date TEXT,
		study_time TEXT,
		study_description TEXT,
		accession_number TEXT,
		FOREIGN KEY (patient_id) REFERENCES patients(id),
		UNIQUE(study_uid)
	)
	""",
	"""
	CREATE INDEX IF NOT EXISTS idx_studies_patient_id ON studies(patient_id)
	""",
	"""
	CREATE INDEX IF NOT EXISTS idx_studies_accession_number ON studies(accession_number)
	""",
	"""
	CREATE TABLE IF NOT EXISTS devices (
		id INTEGER PRIMARY KEY AUTOINCREMENT,
		name TEXT,
		manufacturer TEXT,
		model TEXT,
		serial_number TEXT,
		UNIQUE(serial_number)
	)
	""",
	"""
	CREATE INDEX IF NOT EXISTS idx_devices_name ON devices(name)
	""",
	"""
	CREATE TABLE IF NOT EXISTS series (
		id INTEGER PRIMARY KEY AUTOINCREMENT,
		series_uid TEXT NOT NULL,
		study_id INTEGER NOT NULL,
		device_id INTEGER,
		modality TEXT,
		is_rdsr INTEGER NOT NULL DEFAULT 0,
		FOREIGN KEY (study_id) REFERENCES studies(id),
		FOREIGN KEY (device_id) REFERENCES devices(id),
		UNIQUE(series_uid)
	)
	""",
	"""
	CREATE INDEX IF NOT EXISTS idx_series_study_id ON series(study_id)
	""",
	"""
	CREATE INDEX IF NOT EXISTS idx_series_device_id ON series(device_id)
	""",
	"""
	CREATE TABLE IF NOT EXISTS reports (
		id INTEGER PRIMARY KEY AUTOINCREMENT,
		series_id INTEGER NOT NULL,
		sop_instance_uid TEXT NOT NULL,
		patient_age TEXT,
		patient_age_years REAL,
		patient_weight REAL,
		patient_size REAL,
		modality_parser TEXT,
		parse_status TEXT NOT NULL,
		warning_text TEXT,
		created_at TEXT DEFAULT CURRENT_TIMESTAMP,
		FOREIGN KEY (series_id) REFERENCES series(id),
		UNIQUE(sop_instance_uid)
	)
	""",
	"""
	CREATE INDEX IF NOT EXISTS idx_reports_series_id ON reports(series_id)
	""",
	"""
	CREATE TABLE IF NOT EXISTS report_totals (
		id INTEGER PRIMARY KEY AUTOINCREMENT,
		report_id INTEGER NOT NULL,
		name TEXT NOT NULL,
		value_real REAL,
		unit TEXT,
		FOREIGN KEY (report_id) REFERENCES reports(id),
		UNIQUE(report_id, name)
	)
	""",
	"""
	CREATE INDEX IF NOT EXISTS idx_report_totals_report_id ON report_totals(report_id)
	""",
	"""
	CREATE TABLE IF NOT EXISTS events (
		id INTEGER PRIMARY KEY AUTOINCREMENT,
		report_id INTEGER NOT NULL,
		event_index INTEGER NOT NULL,
		event_uid TEXT,
		event_type TEXT NOT NULL,
		modality TEXT,
		FOREIGN KEY (report_id) REFERENCES reports(id)
	)
	""",
	"""
	CREATE INDEX IF NOT EXISTS idx_events_report_id ON events(report_id)
	""",
	"""
	CREATE INDEX IF NOT EXISTS idx_events_event_uid ON events(event_uid)
	""",
	"""
	CREATE UNIQUE INDEX IF NOT EXISTS idx_events_report_event_index ON events(report_id, event_index)
	""",
	"""
	CREATE TABLE IF NOT EXISTS ct_events (
		id INTEGER PRIMARY KEY AUTOINCREMENT,
		event_id INTEGER NOT NULL UNIQUE,
		acquisition_type TEXT,
		protocol TEXT,
		label TEXT,
		kvp REAL,
		tube_current REAL,
		exposure_time REAL,
		ctdivol REAL,
		dlp REAL,
		iec_phantom TEXT,
		FOREIGN KEY (event_id) REFERENCES events(id)
	)
	""",
	"""
	CREATE INDEX IF NOT EXISTS idx_ct_events_event_id ON ct_events(event_id)
	""",
	"""
	CREATE INDEX IF NOT EXISTS idx_ct_events_protocol ON ct_events(protocol)
	""",
]
