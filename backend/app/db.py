import hashlib
import json
import sqlite3
import threading
from datetime import datetime, timezone
from app.config import DB_PATH

_lock = threading.Lock()


def _conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _lock, _conn() as c:
        c.execute("PRAGMA journal_mode=WAL;")
        c.execute("PRAGMA synchronous=NORMAL;")
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS reports (
                input_hash TEXT PRIMARY KEY,
                case_type TEXT NOT NULL,
                report_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS search_cache (
                cache_key TEXT PRIMARY KEY,
                payload_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        c.commit()


def make_input_hash(case_type: str, summary: str, incident_date: str, evidence: list[str]) -> str:
    norm = json.dumps(
        {
            "v": "geval-v5",
            "case_type": case_type.strip().lower(),
            "summary": " ".join(summary.split()).lower(),
            "incident_date": incident_date.strip(),
            "evidence": sorted(e.strip().lower() for e in evidence),
        },
        sort_keys=True,
    )
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()


def get_cached_report(input_hash: str) -> dict | None:
    with _lock, _conn() as c:
        row = c.execute("SELECT report_json FROM reports WHERE input_hash = ?", (input_hash,)).fetchone()
        if row:
            return json.loads(row["report_json"])
    return None


def save_report(input_hash: str, case_type: str, report_dict: dict) -> None:
    with _lock, _conn() as c:
        c.execute(
            """
            INSERT OR REPLACE INTO reports (input_hash, case_type, report_json, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (input_hash, case_type, json.dumps(report_dict, ensure_ascii=False), datetime.now(timezone.utc).isoformat()),
        )
        c.commit()


def get_search_cache(cache_key: str) -> dict | list | None:
    with _lock, _conn() as c:
        row = c.execute("SELECT payload_json FROM search_cache WHERE cache_key = ?", (cache_key,)).fetchone()
        if row:
            return json.loads(row["payload_json"])
    return None


def set_search_cache(cache_key: str, payload: dict | list) -> None:
    with _lock, _conn() as c:
        c.execute(
            """
            INSERT OR REPLACE INTO search_cache (cache_key, payload_json, created_at)
            VALUES (?, ?, ?)
            """,
            (cache_key, json.dumps(payload, ensure_ascii=False), datetime.now(timezone.utc).isoformat()),
        )
        c.commit()


init_db()
