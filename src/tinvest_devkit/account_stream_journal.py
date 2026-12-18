"""Local private stream evidence with explicit discontinuities. No stream is opened here."""
from __future__ import annotations

from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass, fields
from decimal import Decimal
from types import UnionType
from typing import get_args, get_origin, get_type_hints
from enum import Enum
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

from .account_stream import AccountOrderUpdate, AccountStopUpdate, AccountStreamReady, AccountTrades, AccountTrade
from .broker_reports import ReportTime
from .order_reads import OrderMoney
from .history_store import _schema, _transaction
from .offline_execution import MAX_INT64, _account, _integer, _uuid
from .order_observation_store import _encode, _account_hash

_APP_ID = 1413761845
_LIMIT = 128 * 1024
_SESSIONS = """CREATE TABLE stream_sessions (
    session_id TEXT PRIMARY KEY NOT NULL,
    account_hash TEXT NOT NULL,
    ready_hash TEXT NOT NULL,
    kind TEXT NOT NULL,
    started_ns INTEGER NOT NULL,
    ended_ns INTEGER,
    gap_reason TEXT
)"""
_EVENTS = """CREATE TABLE stream_events (
    event_id INTEGER PRIMARY KEY,
    session_id TEXT NOT NULL,
    observed_ns INTEGER NOT NULL,
    kind TEXT NOT NULL,
    payload_hash TEXT NOT NULL,
    payload TEXT NOT NULL,
    UNIQUE(session_id, kind, payload_hash)
)"""
_INDEX = "CREATE INDEX stream_events_session ON stream_events(session_id, event_id)"


class StreamKind(str, Enum):
    ORDERS = "ORDERS"
    TRADES = "TRADES"


class GapReason(str, Enum):
    DISCONNECTED = "DISCONNECTED"
    LIMIT_REACHED = "LIMIT_REACHED"
    CANCELLED = "CANCELLED"
    PROCESS_RESTART = "PROCESS_RESTART"
    ERROR = "ERROR"


class StreamJournalError(RuntimeError):
    """Invalid session, conflicting scope or foreign database."""


@dataclass(frozen=True)
class OpenStreamSession:
    session_id: str
    kind: StreamKind
    started_ns: int


@dataclass(frozen=True, repr=False)
class StreamEvidence:
    event_id: int
    observed_ns: int
    kind: str
    payload_hash: str
    payload: str


@dataclass(frozen=True, repr=False)
class StreamEvidencePage:
    records: tuple[StreamEvidence, ...]
    next_after_id: int | None


@dataclass(frozen=True, repr=False)
class TypedStreamEvidence:
    evidence: StreamEvidence
    event: AccountOrderUpdate | AccountStopUpdate | AccountTrades


@dataclass(frozen=True, repr=False)
class TypedStreamPage:
    records: tuple[TypedStreamEvidence, ...]
    next_after_id: int | None


def _decode(value, annotation):
    origin = get_origin(annotation)
    args = get_args(annotation)
    if origin is UnionType and type(None) in args and len(args) == 2:
        return None if value is None else _decode(value, next(a for a in args if a is not type(None)))
    if origin is tuple and len(args) == 2 and args[1] is Ellipsis:
        if type(value) is not list:
            raise ValueError
        return tuple(_decode(item, args[0]) for item in value)
    if annotation in (str, int):
        if type(value) is not annotation:
            raise ValueError
        return value
    if annotation is Decimal:
        if type(value) is not str:
            raise ValueError
        result = Decimal(value)
        if not result.is_finite():
            raise ValueError
        return result
    if annotation in (AccountOrderUpdate, AccountStopUpdate, AccountTrades,
                      AccountTrade, OrderMoney, ReportTime):
        if type(value) is not dict or set(value) != {f.name for f in fields(annotation)}:
            raise ValueError
        hints = get_type_hints(annotation)
        result = annotation(**{key: _decode(item, hints[key]) for key, item in value.items()})
        if annotation is ReportTime and not (
                -62135596800 <= result.seconds <= 253402300799 and 0 <= result.nanos < 1000000000):
            raise ValueError
        return result
    raise ValueError


def _typed(record, account_id):
    try:
        cls = {"ORDER": AccountOrderUpdate, "STOP": AccountStopUpdate, "TRADES": AccountTrades}[record.kind]
        data = json.loads(record.payload)
        if type(data) is not dict or "account_id" in data:
            raise ValueError
        event = _decode(dict(data, account_id=account_id), cls)
        encoded = asdict(event)
        del encoded["account_id"]
        if json.dumps(encoded, sort_keys=True, separators=(",", ":"), default=_encode,
                      allow_nan=False) != record.payload:
            raise ValueError
        return TypedStreamEvidence(record, event)
    except (ValueError, TypeError, KeyError, ArithmeticError, RecursionError):
        raise StreamJournalError("invalid typed stream evidence") from None


def _uuid_value(value):
    _uuid(value)
    return value


def _hash(value):
    return sha256(value.encode("utf-8")).hexdigest()


def _prepare(connection):
    connection.execute("PRAGMA trusted_schema = OFF")
    if connection.execute("PRAGMA trusted_schema").fetchone() != (0,):
        raise StreamJournalError("trusted schema not disabled")
    if connection.execute("PRAGMA journal_mode").fetchone() != ("delete",):
        raise StreamJournalError("dedicated rollback-journal database required")
    connection.execute("PRAGMA synchronous = FULL")
    if connection.execute("PRAGMA synchronous").fetchone() != (2,):
        raise StreamJournalError("FULL SQLite synchronization required")
    expected = {("table", "stream_sessions"): _SESSIONS, ("table", "stream_events"): _EVENTS,
                ("index", "stream_events_session"): _INDEX}
    with _transaction(connection, write=True):
        app = connection.execute("PRAGMA application_id").fetchone()[0]
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        actual = _schema(connection)
        if app == version == 0 and not actual:
            for statement in (_SESSIONS, _EVENTS, _INDEX):
                connection.execute(statement)
            connection.execute("PRAGMA application_id = 1413761845")
            connection.execute("PRAGMA user_version = 1")
        elif app != _APP_ID or version != 1 or actual != expected:
            raise StreamJournalError("foreign or unsupported stream database")
        if _schema(connection) != expected:
            raise StreamJournalError("stream schema mismatch")


def _event(row):
    number, stamp, kind, digest, payload = row
    if (kind not in ("ORDER", "STOP", "TRADES") or type(payload) is not str
            or len(payload.encode("utf-8")) > _LIMIT or _hash(payload) != digest):
        raise StreamJournalError("invalid stored stream evidence")
    _integer(number, 1, MAX_INT64, "event ID")
    _integer(stamp, 0, MAX_INT64, "event time")
    return StreamEvidence(number, stamp, kind, digest, payload)


_SELECT = "SELECT event_id, observed_ns, kind, payload_hash, payload FROM stream_events"


class AccountStreamJournal:
    """One connection per thread. An open session must be marked ended before restarting."""
    def __init__(self, connection, max_events):
        self._connection = connection
        self._max_events = max_events

    def _session(self, account_id, session_id):
        account = _account_hash(account_id)
        _uuid(session_id)
        row = self._connection.execute(
            "SELECT account_hash, started_ns, ended_ns, gap_reason, kind FROM stream_sessions WHERE session_id = ?",
            (session_id,)).fetchone()
        if row is None or row[0] != account:
            raise StreamJournalError("unknown or mismatched stream session")
        return row

    def begin(self, session_id: str, ready: AccountStreamReady, *, kind: StreamKind, started_ns: int):
        if type(ready) is not AccountStreamReady or not isinstance(kind, StreamKind):
            raise ValueError("acknowledged stream and explicit kind required")
        _uuid(session_id)
        _account(ready.stream_id)
        _account(ready.tracking_id)
        account = _account_hash(ready.account_id)
        _integer(started_ns, 0, MAX_INT64, "session start")
        ready_hash = _hash(json.dumps([ready.stream_id, ready.tracking_id], separators=(",", ":")))
        with _transaction(self._connection, write=True):
            if self._connection.execute(
                    "SELECT 1 FROM stream_sessions WHERE session_id = ? OR "
                    "(account_hash = ? AND kind = ? AND ended_ns IS NULL) LIMIT 1", (session_id, account, kind.value)).fetchone():
                raise StreamJournalError("session exists or previous stream has an unmarked gap")
            latest = self._connection.execute(
                "SELECT MAX(ended_ns) FROM stream_sessions WHERE account_hash = ? AND kind = ?",
                (account, kind.value)).fetchone()[0]
            if latest is not None and started_ns < latest:
                raise StreamJournalError("new stream overlaps a recorded gap boundary")
            if self._connection.execute("SELECT COUNT(*) FROM stream_sessions").fetchone()[0] >= self._max_events:
                raise StreamJournalError("stream session budget exhausted")
            self._connection.execute("INSERT INTO stream_sessions VALUES (?, ?, ?, ?, ?, NULL, NULL)",
                                     (session_id, account, ready_hash, kind.value, started_ns))

    def append(self, session_id: str, event, *, observed_ns: int) -> StreamEvidence:
        kinds = {AccountOrderUpdate: "ORDER", AccountStopUpdate: "STOP", AccountTrades: "TRADES"}
        kind = kinds.get(type(event))
        if kind is None:
            raise ValueError("private order, stop or trade event required")
        _integer(observed_ns, 0, MAX_INT64, "event time")
        data = asdict(event)
        account_id = data.pop("account_id")
        payload = json.dumps(data, sort_keys=True, separators=(",", ":"), default=_encode, allow_nan=False)
        if len(payload.encode("utf-8")) > _LIMIT:
            raise ValueError("stream event exceeds local budget")
        digest = _hash(payload)
        with _transaction(self._connection, write=True):
            _, start, end, _, session_kind = self._session(account_id, session_id)
            if (session_kind == StreamKind.TRADES.value) != (kind == "TRADES"):
                raise StreamJournalError("event does not match stream kind")
            if end is not None or observed_ns < start:
                raise StreamJournalError("stream session ended or event predates session")
            row = self._connection.execute(
                _SELECT + " WHERE session_id = ? AND kind = ? AND payload_hash = ?",
                (session_id, kind, digest)).fetchone()
            if row:
                return _event(row)
            if self._connection.execute("SELECT COUNT(*) FROM stream_events").fetchone()[0] >= self._max_events:
                raise StreamJournalError("stream event budget exhausted")
            cursor = self._connection.execute(
                "INSERT INTO stream_events(session_id, observed_ns, kind, payload_hash, payload) VALUES (?, ?, ?, ?, ?)",
                (session_id, observed_ns, kind, digest, payload))
            return _event(self._connection.execute(_SELECT + " WHERE event_id = ?",
                                                   (cursor.lastrowid,)).fetchone())

    def mark_gap(self, account_id: str, session_id: str, *, ended_ns: int, reason: GapReason):
        """Close a session with an explicit discontinuity, including after process restart."""
        _integer(ended_ns, 0, MAX_INT64, "session end")
        if not isinstance(reason, GapReason):
            raise ValueError("explicit gap reason required")
        with _transaction(self._connection, write=True):
            _, start, end, _, _ = self._session(account_id, session_id)
            latest = self._connection.execute(
                "SELECT MAX(observed_ns) FROM stream_events WHERE session_id = ?", (session_id,)).fetchone()[0]
            if end is not None or ended_ns < max(start, latest if latest is not None else start):
                raise StreamJournalError("invalid stream gap transition")
            self._connection.execute("UPDATE stream_sessions SET ended_ns = ?, gap_reason = ? WHERE session_id = ?",
                                     (ended_ns, reason.value, session_id))

    def page(self, account_id: str, session_id: str, *, after_id: int = 0, limit: int = 100):
        _integer(after_id, 0, MAX_INT64, "event cursor")
        _integer(limit, 1, 1000, "page size")
        with _transaction(self._connection):
            self._session(account_id, session_id)
            rows = self._connection.execute(
                _SELECT + " WHERE session_id = ? AND event_id > ? ORDER BY event_id LIMIT ?",
                (session_id, after_id, limit + 1)).fetchall()
            records = tuple(_event(row) for row in rows[:limit])
            return StreamEvidencePage(records, records[-1].event_id if len(rows) > limit else None)

    def typed_page(self, account_id: str, session_id: str, *, after_id: int = 0,
                   limit: int = 100) -> TypedStreamPage:
        """Restore exact stored event types within the checked account scope."""
        page = self.page(account_id, session_id, after_id=after_id, limit=limit)
        return TypedStreamPage(tuple(_typed(row, account_id) for row in page.records),
                               page.next_after_id)

    def open_sessions(self, account_id: str) -> tuple[OpenStreamSession, ...]:
        """Find sessions requiring explicit gap marking after a process restart."""
        account = _account_hash(account_id)
        with _transaction(self._connection):
            rows = self._connection.execute(
                "SELECT session_id, kind, started_ns FROM stream_sessions "
                "WHERE account_hash = ? AND ended_ns IS NULL ORDER BY started_ns, session_id",
                (account,)).fetchall()
            return tuple(OpenStreamSession(_uuid_value(sid), StreamKind(kind), started)
                         for sid, kind, started in rows)

    def session_status(self, account_id: str, session_id: str):
        with _transaction(self._connection):
            _, start, end, reason, _ = self._session(account_id, session_id)
            return start, end, GapReason(reason) if reason is not None else None


@contextmanager
def open_account_stream_journal(path: str | Path, *, max_events: int = 100_000):
    _integer(max_events, 1, 1_000_000, "stream event budget")
    with closing(sqlite3.connect(str(Path(path).absolute()), isolation_level=None, timeout=5.0)) as connection:
        _prepare(connection)
        yield AccountStreamJournal(connection, max_events)
