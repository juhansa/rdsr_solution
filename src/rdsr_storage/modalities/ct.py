"""CT-specific event persistence."""

from __future__ import annotations

from contextlib import closing

from rdsr_domain.modalities.ct import CTIrradiationEvent

from ..db.engine import connect_sqlite


class CTEventWriter:
	def save_event_details(self, connection, event_id: int, event: object) -> None:
		if not isinstance(event, CTIrradiationEvent):
			return
		connection.execute(
			"""
			INSERT INTO ct_events (
				event_id,
				acquisition_type,
				protocol,
				label,
				kvp,
				tube_current,
				exposure_time,
				ctdivol,
				dlp,
				iec_phantom
			) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
			""",
			(
				event_id,
				event.acquisition_type,
				event.protocol,
				event.label,
				event.kvp,
				event.xray_tube_current,
				event.exposure_time_per_rotation,
				event.ctdivol,
				event.dlp,
				event.iec_phantom,
			),
		)

	def enrich_event_rows(self, database_path, rows: list[dict[str, object]]) -> list[dict[str, object]]:
		event_ids = [row["event_id"] for row in rows if row.get("event_id") is not None]
		if not event_ids:
			return rows

		placeholders = ", ".join("?" for _ in event_ids)
		with closing(connect_sqlite(database_path)) as connection:
			cursor = connection.execute(
				f"""
				SELECT event_id,
				       acquisition_type,
				       protocol,
				       label,
				       kvp,
				       tube_current AS xray_tube_current,
				       exposure_time AS exposure_time_per_rotation,
				       ctdivol,
				       dlp,
				       iec_phantom
				FROM ct_events
				WHERE event_id IN ({placeholders})
				""",
				tuple(event_ids),
			)
			details_by_event_id = {row["event_id"]: dict(row) for row in cursor.fetchall()}

		for row in rows:
			details = details_by_event_id.get(row.get("event_id"))
			if details:
				row.update(details)
		return rows

	def enrich_report_rows(self, database_path, rows: list[dict[str, object]]) -> list[dict[str, object]]:
		report_ids = [row["report_id"] for row in rows if row.get("report_id") is not None]
		if not report_ids:
			return rows

		placeholders = ", ".join("?" for _ in report_ids)
		with closing(connect_sqlite(database_path)) as connection:
			cursor = connection.execute(
				f"""
				SELECT report_id, value_real AS total_dlp
				FROM report_totals
				WHERE name = 'total_dlp' AND report_id IN ({placeholders})
				""",
				tuple(report_ids),
			)
			details_by_report_id = {row["report_id"]: dict(row) for row in cursor.fetchall()}

		for row in rows:
			details = details_by_report_id.get(row.get("report_id"))
			if details:
				row.update(details)
			else:
				row.setdefault("total_dlp", None)
		return rows
