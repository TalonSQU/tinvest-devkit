"""Explicit local durable audit of confirmed offline simulations, not broker orders."""
from __future__ import annotations

from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3

from .history_store import _schema, _transaction
from .offline_execution import (
    MAX_INT64, Outcome, SimulationRecord, _encode, _integer, _uuid, preview_order,
)

APPLICATION_ID = 1413761842  # 0x54444B32
SCHEMA_VERSION = 1
MAX_PAGE = 1000
MAX_PAYLOAD = 128 * 1024
_SQL = """CREATE TABLE simulation_records (
    record_id INTEGER PRIMARY KEY,
    intent_id TEXT NOT NULL UNIQUE,
    request_id TEXT NOT NULL UNIQUE,
    input_digest TEXT NOT NULL,
    result_sha256 TEXT NOT NULL,
    result_json TEXT NOT NULL
)"""


class SimulationJournalError(RuntimeError):
    """Foreign database, conflicting ID or invalid audit record."""


@dataclass(frozen=True, repr=False)
class StoredSimulationAudit:
    record_id: int
    intent_id: str
    request_id: str
    input_digest: str
    result_sha256: str
    result_json: str


@dataclass(frozen=True, repr=False)
class SimulationAuditPage:
    records: tuple[StoredSimulationAudit, ...]
    next_after_id: int | None


def _prepare(connection):
    connection.execute("PRAGMA trusted_schema = OFF")
    if connection.execute("PRAGMA trusted_schema").fetchone() != (0,):
        raise SimulationJournalError("trusted schema not disabled")
    if connection.execute("PRAGMA journal_mode").fetchone() != ("delete",):
        raise SimulationJournalError("dedicated rollback-journal database required")
    connection.execute("PRAGMA synchronous = FULL")
    if connection.execute("PRAGMA synchronous").fetchone() != (2,):
        raise SimulationJournalError("FULL SQLite synchronization required")
    expected = {("table", "simulation_records"): _SQL}
    with _transaction(connection, write=True):
        app_id = connection.execute("PRAGMA application_id").fetchone()[0]
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        actual = _schema(connection)
        if app_id == version == 0 and not actual:
            connection.execute(_SQL)
            connection.execute("PRAGMA application_id = 1413761842")
            connection.execute("PRAGMA user_version = 1")
        elif app_id != APPLICATION_ID or version != SCHEMA_VERSION or actual != expected:
            raise SimulationJournalError("foreign or unsupported simulation database")
        if _schema(connection) != expected:
            raise SimulationJournalError("simulation database schema mismatch")


def _hash(payload):
    return sha256(payload.encode("utf-8")).hexdigest()


def _result_json(preview):
    # Decimal output is exact integer nanounits, not JSON binary64 numbers.
    return json.dumps(asdict(preview), sort_keys=True, separators=(",", ":"), default=_encode)


def _stored(row):
    record_id, intent_id, request_id, digest, result_sha, payload = row
    try:
        _integer(record_id, 1, MAX_INT64, "record ID")
        _uuid(intent_id)
        _uuid(request_id)
        if intent_id == request_id:
            raise ValueError
        if not all(isinstance(value, str) and re.fullmatch(r"[a-f0-9]{64}", value)
                   for value in (digest, result_sha)):
            raise ValueError
        if (not isinstance(payload, str) or not 1 <= len(payload) <= MAX_PAYLOAD
                or _hash(payload) != result_sha):
            raise ValueError
        body = json.loads(payload)
        if (not isinstance(body, dict) or body.get("digest") != digest
                or body.get("outcome") not in ("FULL", "PARTIAL", "NO_FILL")
                or json.dumps(body, sort_keys=True, separators=(",", ":")) != payload):
            raise ValueError
    except (ValueError, TypeError, RecursionError, UnicodeError):
        raise SimulationJournalError("invalid stored simulation audit") from None
    return StoredSimulationAudit(record_id, intent_id, request_id, digest, result_sha, payload)


_SELECT = ("SELECT record_id, intent_id, request_id, input_digest, result_sha256, result_json "
           "FROM simulation_records")


class SimulationJournal:
    """One SQLite connection per caller thread. DB transactions serialize writers."""
    def __init__(self, connection, max_records):
        self._connection = connection
        self._max_records = max_records

    def confirm(self, intent, instrument, book, limits, *, as_of_ns, approved_digest):
        """Recompute exact inputs, commit one local audit, never send a broker order."""
        preview = preview_order(intent, instrument, book, limits, as_of_ns=as_of_ns)
        if type(approved_digest) is not str or approved_digest != preview.digest:
            raise ValueError("confirmation does not match exact simulation inputs")
        if preview.outcome is Outcome.REJECTED:
            raise ValueError("rejected simulation cannot be confirmed")
        payload = _result_json(preview)
        if len(payload) > MAX_PAYLOAD:
            raise SimulationJournalError("simulation payload budget exceeded")
        result_sha = _hash(payload)
        with _transaction(self._connection, write=True):
            rows = self._connection.execute(
                _SELECT + " WHERE request_id = ? OR intent_id = ?",
                (intent.request_id, intent.intent_id)).fetchall()
            if rows:
                if len(rows) != 1:
                    raise SimulationJournalError("conflicting simulation identities")
                stored = _stored(rows[0])
                if (stored.request_id != intent.request_id or stored.intent_id != intent.intent_id
                        or stored.input_digest != preview.digest or stored.result_sha256 != result_sha
                        or stored.result_json != payload):
                    raise SimulationJournalError("simulation identity or result conflict")
                return SimulationRecord(intent.intent_id, intent.request_id, preview)
            count = self._connection.execute("SELECT COUNT(*) FROM simulation_records").fetchone()[0]
            if count >= self._max_records:
                raise SimulationJournalError("simulation journal budget exhausted")
            self._connection.execute(
                "INSERT INTO simulation_records(intent_id, request_id, input_digest, result_sha256, result_json) "
                "VALUES (?, ?, ?, ?, ?)", (intent.intent_id, intent.request_id, preview.digest, result_sha, payload))
            return SimulationRecord(intent.intent_id, intent.request_id, preview)

    def list_records(self, *, after_id: int = 0, limit: int = 100) -> SimulationAuditPage:
        """Bounded keyset page; audit JSON uses integer nanounits and no raw inputs."""
        _integer(after_id, 0, MAX_INT64, "audit cursor")
        _integer(limit, 1, MAX_PAGE, "audit page size")
        with _transaction(self._connection):
            rows = self._connection.execute(
                _SELECT + " WHERE record_id > ? ORDER BY record_id LIMIT ?",
                (after_id, limit + 1)).fetchall()
            records = tuple(_stored(row) for row in rows[:limit])
            return SimulationAuditPage(records, records[-1].record_id if len(rows) > limit else None)


@contextmanager
def open_simulation_journal(path: str | Path, *, max_records: int = 10000):
    """Dedicated trusted local file. No network, migration, tokens or raw account data."""
    _integer(max_records, 1, 1_000_000, "simulation journal budget")
    with closing(sqlite3.connect(str(Path(path).absolute()), isolation_level=None, timeout=5.0)) as connection:
        _prepare(connection)
        yield SimulationJournal(connection, max_records)
