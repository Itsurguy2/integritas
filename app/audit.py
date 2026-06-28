"""
Structured SQLite audit log.

Each row records the full attribution result for one content submission.
Appeals are stored on the same row — no separate table — so the relationship
between a classification and its appeal is always visible together.

Status field lifecycle:
  "classified"   — initial state after analysis
  "under_review" — creator has submitted an appeal
"""

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

_DEFAULT_DB = Path("integritas_audit.db")


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


class AuditLog:
    def __init__(self, db_path: Path = _DEFAULT_DB):
        self._db_path = db_path
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS audit_log (
                    id                INTEGER PRIMARY KEY AUTOINCREMENT,
                    content_id        TEXT    UNIQUE NOT NULL,
                    creator_id        TEXT,
                    content_preview   TEXT    NOT NULL,
                    attribution_result TEXT   NOT NULL,
                    ai_probability    REAL    NOT NULL,
                    confidence_score  REAL    NOT NULL,
                    transparency_label TEXT   NOT NULL,
                    signal_scores     TEXT    NOT NULL,
                    timestamp         TEXT    NOT NULL,
                    status            TEXT    NOT NULL DEFAULT 'classified',
                    appeal_reasoning  TEXT,
                    appeal_timestamp  TEXT
                )
            """)

    # ------------------------------------------------------------------
    # Writes
    # ------------------------------------------------------------------

    def add_entry(self, content_id: str, content: str, result: dict, creator_id: Optional[str] = None) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO audit_log
                    (content_id, creator_id, content_preview, attribution_result,
                     ai_probability, confidence_score, transparency_label,
                     signal_scores, timestamp, status)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'classified')
                """,
                (
                    content_id,
                    creator_id,
                    content[:200],
                    result["attribution_result"],
                    result["ai_probability"],
                    result["confidence_score"],
                    result["transparency_label"],
                    json.dumps(result["signal_scores"]),
                    _utcnow(),
                ),
            )

    def add_appeal(self, content_id: str, reasoning: str) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE audit_log
                SET status           = 'under_review',
                    appeal_reasoning = ?,
                    appeal_timestamp = ?
                WHERE content_id = ?
                """,
                (reasoning, _utcnow(), content_id),
            )

    # ------------------------------------------------------------------
    # Reads
    # ------------------------------------------------------------------

    def get_entry(self, content_id: str) -> Optional[dict]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM audit_log WHERE content_id = ?", (content_id,)
            ).fetchone()
        return _row_to_dict(row) if row else None

    def get_entries(self, limit: int = 50) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM audit_log ORDER BY timestamp DESC LIMIT ?", (limit,)
            ).fetchall()
        return [_row_to_dict(r) for r in rows]

    def get_analytics(self) -> dict:
        with self._connect() as conn:
            total = conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0]
            ai_count = conn.execute(
                "SELECT COUNT(*) FROM audit_log WHERE attribution_result = 'AI-Generated'"
            ).fetchone()[0]
            human_count = conn.execute(
                "SELECT COUNT(*) FROM audit_log WHERE attribution_result = 'Human-Written'"
            ).fetchone()[0]
            uncertain_count = conn.execute(
                "SELECT COUNT(*) FROM audit_log WHERE attribution_result = 'Uncertain'"
            ).fetchone()[0]
            appeal_count = conn.execute(
                "SELECT COUNT(*) FROM audit_log WHERE status = 'under_review'"
            ).fetchone()[0]
            avg_confidence = conn.execute(
                "SELECT AVG(confidence_score) FROM audit_log"
            ).fetchone()[0]

        return {
            "total_submissions": total,
            "detection_breakdown": {
                "ai_generated": ai_count,
                "human_written": human_count,
                "uncertain": uncertain_count,
                "ai_ratio": round(ai_count / total, 4) if total else 0.0,
            },
            "appeal_rate": round(appeal_count / total, 4) if total else 0.0,
            "total_appeals": appeal_count,
            "average_confidence_score": round(avg_confidence or 0.0, 4),
        }


def _row_to_dict(row: sqlite3.Row) -> dict:
    d = dict(row)
    d["signal_scores"] = json.loads(d["signal_scores"])
    return d
