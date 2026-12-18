"""Durable local observations of read-only order snapshots. Coverage is not guaranteed."""
from __future__ import annotations

from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass, fields
from types import UnionType
from typing import get_args, get_origin, get_type_hints
from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3

from .history_store import _schema, _transaction
from .offline_execution import MAX_INT64, _account, _integer, _uuid
from .order_reads import OrderSnapshot, OrderMoney, OrderFill, OrderPriceKind, StopOrderSnapshot, TrailingSnapshot

_APP_ID = 1413761844
_MAX_PAYLOAD = 128 * 1024
_SQL = """CREATE TABLE order_observations (
    observation_id INTEGER PRIMARY KEY,
    account_hash TEXT NOT NULL,
    exchange_id TEXT NOT NULL,
    request_id TEXT,
    instrument_uid TEXT NOT NULL,
    direction INTEGER NOT NULL,
    lots_requested INTEGER NOT NULL,
    observed_at_ns INTEGER NOT NULL,
    source TEXT NOT NULL,
    payload_sha256 TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    UNIQUE(account_hash, exchange_id, source, payload_sha256)
)"""
_INDEX = "CREATE INDEX order_observations_scope ON order_observations(account_hash, exchange_id, observation_id)"
_REQUEST_INDEX = "CREATE INDEX order_observations_request ON order_observations(account_hash, request_id)"


class ObservationSource(str, Enum):
    ORDER_STATE = "ORDER_STATE"
    ACTIVE_ORDERS = "ACTIVE_ORDERS"


class OrderHistoryError(RuntimeError):
    """Foreign database, inconsistent identity or invalid stored observation."""


@dataclass(frozen=True, repr=False)
class StoredOrderObservation:
    observation_id: int
    exchange_id: str
    observed_at_ns: int
    source: ObservationSource
    payload_sha256: str
    payload_json: str


@dataclass(frozen=True, repr=False)
class OrderObservationPage:
    records: tuple[StoredOrderObservation, ...]
    next_after_id: int | None


@dataclass(frozen=True, repr=False)
class TypedOrderObservation:
    evidence: StoredOrderObservation
    snapshot: OrderSnapshot


@dataclass(frozen=True, repr=False)
class TypedOrderPage:
    records: tuple[TypedOrderObservation, ...]
    next_after_id: int | None


def _decode(value, annotation):
    origin, args = get_origin(annotation), get_args(annotation)
    if origin is UnionType and type(None) in args and len(args) == 2:
        return None if value is None else _decode(value, next(a for a in args if a is not type(None)))
    if origin is tuple and len(args) == 2 and args[1] is Ellipsis:
        if type(value) is not list:
            raise ValueError
        return tuple(_decode(item, args[0]) for item in value)
    if annotation in (str, int, bool):
        if type(value) is not annotation:
            raise ValueError
        return value
    if annotation is OrderPriceKind:
        if type(value) is not int:
            raise ValueError
        return OrderPriceKind(value)
    if annotation is Decimal:
        if type(value) is not str:
            raise ValueError
        result = Decimal(value)
        if not result.is_finite():
            raise ValueError
        return result
    if annotation is datetime:
        if type(value) is not str:
            raise ValueError
        result = datetime.fromisoformat(value)
        if result.utcoffset() is None:
            raise ValueError
        return result.astimezone(timezone.utc)
    if annotation in (OrderSnapshot, OrderMoney, OrderFill, StopOrderSnapshot, TrailingSnapshot):
        if type(value) is not dict or set(value) != {f.name for f in fields(annotation)}:
            raise ValueError
        hints = get_type_hints(annotation)
        result = annotation(**{key: _decode(item, hints[key]) for key, item in value.items()})
        if annotation in (OrderSnapshot, OrderFill):
            stamp, nanos = ((result.order_date, result.order_date_nanos)
                            if annotation is OrderSnapshot else
                            (result.execution_time, result.execution_time_nanos))
            if nanos is not None and (stamp is None or not 0 <= nanos < 1000000000
                                      or stamp.microsecond != nanos // 1000):
                raise ValueError
        return result
    raise ValueError


def _typed(record, account_id):
    try:
        data = json.loads(record.payload_json)
        if type(data) is not dict or "requested_account_id" in data:
            raise ValueError
        snapshot = _decode(dict(data, requested_account_id=account_id), OrderSnapshot)
        if snapshot.exchange_order_id != record.exchange_id or _payload(snapshot) != record.payload_json:
            raise ValueError
        _integer(snapshot.lots_requested, 1, MAX_INT64, "requested lots")
        _integer(snapshot.lots_executed, 0, snapshot.lots_requested, "executed lots")
        _integer(snapshot.direction, 1, 2, "order direction")
        _uuid(snapshot.instrument_uid)
        if snapshot.request_id is not None:
            _account(snapshot.request_id)
        return TypedOrderObservation(record, snapshot)
    except (ValueError, TypeError, KeyError, ArithmeticError, RecursionError):
        raise OrderHistoryError("invalid typed order observation") from None


def _hash(value: str) -> str:
    return sha256(value.encode("utf-8")).hexdigest()


def _account_hash(account_id):
    _account(account_id)
    return _hash("order-history-account-v1:" + account_id)


def _encode(value):
    if isinstance(value, Decimal) and value.is_finite():
        return str(value)
    if isinstance(value, datetime) and value.tzinfo is not None and value.utcoffset() is not None:
        return value.astimezone(timezone.utc).isoformat()
    raise ValueError("unsupported order observation value")


def _payload(snapshot):
    data = asdict(snapshot)
    del data["requested_account_id"]

    def validate(value):
        if isinstance(value, dict):
            for key, item in value.items():
                if type(key) is not str:
                    raise ValueError("invalid order observation key")
                validate(item)
        elif isinstance(value, (tuple, list)):
            for item in value:
                validate(item)
        elif value is not None and not isinstance(value, (str, int, Decimal, datetime)):
            raise ValueError("unsupported order observation value")

    validate(data)
    result = json.dumps(data, sort_keys=True, separators=(",", ":"), default=_encode, allow_nan=False)
    if len(result.encode("utf-8")) > _MAX_PAYLOAD:
        raise ValueError("order observation payload exceeds local budget")
    return result


def _prepare(connection):
    connection.execute("PRAGMA trusted_schema = OFF")
    if connection.execute("PRAGMA trusted_schema").fetchone() != (0,):
        raise OrderHistoryError("trusted schema not disabled")
    if connection.execute("PRAGMA journal_mode").fetchone() != ("delete",):
        raise OrderHistoryError("dedicated rollback-journal database required")
    connection.execute("PRAGMA synchronous = FULL")
    if connection.execute("PRAGMA synchronous").fetchone() != (2,):
        raise OrderHistoryError("FULL SQLite synchronization required")
    expected = {("table", "order_observations"): _SQL,
                ("index", "order_observations_scope"): _INDEX,
                ("index", "order_observations_request"): _REQUEST_INDEX}
    with _transaction(connection, write=True):
        app = connection.execute("PRAGMA application_id").fetchone()[0]
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        actual = _schema(connection)
        if app == version == 0 and not actual:
            for statement in (_SQL, _INDEX, _REQUEST_INDEX):
                connection.execute(statement)
            connection.execute("PRAGMA application_id = 1413761844")
            connection.execute("PRAGMA user_version = 1")
        elif app != _APP_ID or version != 1 or actual != expected:
            raise OrderHistoryError("foreign or unsupported order history database")
        if _schema(connection) != expected:
            raise OrderHistoryError("order history schema mismatch")


def _stored(row):
    number, exchange_id, stamp, source, digest, payload = row
    try:
        _integer(number, 1, MAX_INT64, "observation ID")
        _account(exchange_id)
        _integer(stamp, 0, MAX_INT64, "observation time")
        source = ObservationSource(source)
        if (type(payload) is not str or len(payload.encode("utf-8")) > _MAX_PAYLOAD
                or type(digest) is not str or not re.fullmatch(r"[0-9a-f]{64}", digest)
                or _hash(payload) != digest or not isinstance(json.loads(payload), dict)):
            raise ValueError
    except (ValueError, TypeError, UnicodeError, RecursionError):
        raise OrderHistoryError("invalid stored order observation") from None
    return StoredOrderObservation(number, exchange_id, stamp, source, digest, payload)


_SELECT = ("SELECT observation_id, exchange_id, observed_at_ns, source, payload_sha256, payload_json "
           "FROM order_observations")


class OrderObservationStore:
    """One connection per thread. Repeated identical observations are idempotent."""
    def __init__(self, connection, max_records):
        self._connection = connection
        self._max_records = max_records

    def append(self, snapshot: OrderSnapshot, *, observed_at_ns: int,
               source: ObservationSource) -> StoredOrderObservation:
        if type(snapshot) is not OrderSnapshot or not isinstance(source, ObservationSource):
            raise ValueError("explicit order snapshot and source required")
        account = _account_hash(snapshot.requested_account_id)
        _account(snapshot.exchange_order_id)
        _uuid(snapshot.instrument_uid)
        if snapshot.request_id is not None:
            _account(snapshot.request_id)
        _integer(snapshot.lots_requested, 1, MAX_INT64, "requested lots")
        _integer(snapshot.lots_executed, 0, snapshot.lots_requested, "executed lots")
        _integer(snapshot.direction, 1, 2, "order direction")
        _integer(observed_at_ns, 0, MAX_INT64, "observation time")
        payload = _payload(snapshot)
        digest = _hash(payload)
        with _transaction(self._connection, write=True):
            rows = self._connection.execute(
                "SELECT request_id, instrument_uid, direction, lots_requested FROM order_observations "
                "WHERE account_hash = ? AND exchange_id = ? ORDER BY (request_id IS NULL), observation_id LIMIT 1",
                (account, snapshot.exchange_order_id)).fetchone()
            if rows is not None:
                request, uid, direction, lots = rows
                if (uid != snapshot.instrument_uid or direction != snapshot.direction
                        or lots != snapshot.lots_requested
                        or (request is not None and snapshot.request_id is not None
                            and request != snapshot.request_id)):
                    raise OrderHistoryError("exchange order identity changed")
            if snapshot.request_id is not None:
                conflict = self._connection.execute(
                    "SELECT 1 FROM order_observations WHERE account_hash = ? AND request_id = ? "
                    "AND exchange_id <> ? LIMIT 1",
                    (account, snapshot.request_id, snapshot.exchange_order_id)).fetchone()
                if conflict:
                    raise OrderHistoryError("request ID linked to another exchange order")
            existing = self._connection.execute(
                _SELECT + " WHERE account_hash = ? AND exchange_id = ? AND source = ? AND payload_sha256 = ?",
                (account, snapshot.exchange_order_id, source.value, digest)).fetchone()
            if existing is not None:
                return _stored(existing)
            count = self._connection.execute("SELECT COUNT(*) FROM order_observations").fetchone()[0]
            if count >= self._max_records:
                raise OrderHistoryError("order observation budget exhausted")
            cursor = self._connection.execute(
                "INSERT INTO order_observations(account_hash, exchange_id, request_id, instrument_uid, "
                "direction, lots_requested, observed_at_ns, source, payload_sha256, payload_json) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (account, snapshot.exchange_order_id, snapshot.request_id, snapshot.instrument_uid,
                 snapshot.direction, snapshot.lots_requested, observed_at_ns, source.value, digest, payload))
            return _stored(self._connection.execute(
                _SELECT + " WHERE observation_id = ?", (cursor.lastrowid,)).fetchone())

    def page(self, account_id: str, exchange_id: str, *, after_id: int = 0,
             limit: int = 100) -> OrderObservationPage:
        account = _account_hash(account_id)
        _account(exchange_id)
        _integer(after_id, 0, MAX_INT64, "observation cursor")
        _integer(limit, 1, 1000, "page size")
        with _transaction(self._connection):
            rows = self._connection.execute(
                _SELECT + " WHERE account_hash = ? AND exchange_id = ? AND observation_id > ? "
                "ORDER BY observation_id LIMIT ?", (account, exchange_id, after_id, limit + 1)).fetchall()
            records = tuple(_stored(row) for row in rows[:limit])
            return OrderObservationPage(records, records[-1].observation_id if len(rows) > limit else None)


    def typed_page(self, account_id: str, exchange_id: str, *, after_id: int = 0,
                   limit: int = 100) -> TypedOrderPage:
        """Restore typed snapshots in the checked account and exchange scope."""
        account = _account_hash(account_id)
        _account(exchange_id)
        _integer(after_id, 0, MAX_INT64, "observation cursor")
        _integer(limit, 1, 1000, "page size")
        with _transaction(self._connection):
            rows = self._connection.execute(
                "SELECT observation_id, exchange_id, observed_at_ns, source, payload_sha256, payload_json,"
                " request_id, instrument_uid, direction, lots_requested FROM order_observations"
                " WHERE account_hash=? AND exchange_id=? AND observation_id>? ORDER BY observation_id LIMIT ?",
                (account, exchange_id, after_id, limit + 1)).fetchall()
            records = []
            for row in rows[:limit]:
                restored = _typed(_stored(row[:6]), account_id)
                snapshot = restored.snapshot
                if row[6:] != (snapshot.request_id, snapshot.instrument_uid,
                               snapshot.direction, snapshot.lots_requested):
                    raise OrderHistoryError("order observation metadata mismatch")
                records.append(restored)
            return TypedOrderPage(tuple(records), records[-1].evidence.observation_id
                                  if len(rows) > limit else None)


@contextmanager
def open_order_observation_store(path: str | Path, *, max_records: int = 100_000):
    _integer(max_records, 1, 1_000_000, "observation budget")
    with closing(sqlite3.connect(str(Path(path).absolute()), isolation_level=None, timeout=5.0)) as connection:
        _prepare(connection)
        yield OrderObservationStore(connection, max_records)
