"""Bounded local REST stop observations, not proof of history coverage."""
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path
import json
import sqlite3

from .history_store import _schema, _transaction
from .offline_execution import MAX_INT64, _account, _integer, _uuid
from .order_reads import StopOrderSnapshot
from .order_observation_store import _decode, _payload, _hash, _MAX_PAYLOAD, _encode

_OPTIONAL = ("create_date_nanos", "activation_date_time_nanos", "expiration_time_nanos", "missing_message_fields")

_APP_ID = 1413761846
_SQL = """CREATE TABLE stop_observations (
    observation_id INTEGER PRIMARY KEY,
    account_hash TEXT NOT NULL,
    stop_id TEXT NOT NULL,
    instrument_uid TEXT NOT NULL,
    direction INTEGER NOT NULL,
    lots_requested INTEGER NOT NULL,
    observed_ns INTEGER NOT NULL,
    digest TEXT NOT NULL,
    payload TEXT NOT NULL,
    UNIQUE(account_hash, stop_id, digest)
)"""
_INDEX = "CREATE INDEX stop_scope ON stop_observations(account_hash, stop_id, observation_id)"


class StopHistoryError(RuntimeError):
    """Invalid or inconsistent local stop observation."""


@dataclass(frozen=True, repr=False)
class StopObservation:
    observation_id: int
    observed_ns: int
    digest: str
    snapshot: StopOrderSnapshot


@dataclass(frozen=True, repr=False)
class StopPage:
    records: tuple[StopObservation, ...]
    next_after_id: int | None


def _scope(account):
    _account(account)
    return _hash("stop-history-account-v1:" + account)


def _validate(snapshot):
    _account(snapshot.stop_order_id)
    _uuid(snapshot.instrument_uid)
    _integer(snapshot.direction, 1, 2, "direction")
    _integer(snapshot.lots_requested, 1, MAX_INT64, "lots")
    for name in ("create_date", "activation_date_time", "expiration_time"):
        stamp, nanos = getattr(snapshot, name), getattr(snapshot, name + "_nanos")
        if nanos is not None and (type(nanos) is not int or stamp is None or not 0 <= nanos < 1000000000
                                  or stamp.microsecond != nanos // 1000):
            raise ValueError("invalid stop timestamp precision")


def _restore(row, account, stop_id):
    number, stamp, digest, payload, uid, direction, lots = row
    try:
        _integer(number, 1, MAX_INT64, "observation ID")
        _integer(stamp, 0, MAX_INT64, "observation time")
        if type(payload) is not str or len(payload.encode("utf-8")) > _MAX_PAYLOAD or _hash(payload) != digest:
            raise ValueError
        data = json.loads(payload)
        if type(data) is not dict or "requested_account_id" in data:
            raise ValueError
        legacy = not any(key in data for key in _OPTIONAL)
        if legacy:
            data.update(dict.fromkeys(_OPTIONAL))
        snapshot = _decode(dict(data, requested_account_id=account), StopOrderSnapshot)
        canonical = _payload(snapshot)
        if legacy:
            old = json.loads(canonical)
            for key in _OPTIONAL:
                del old[key]
            canonical = json.dumps(old, sort_keys=True, separators=(",", ":"), default=_encode, allow_nan=False)
        _validate(snapshot)
        if (snapshot.stop_order_id, snapshot.instrument_uid, snapshot.direction, snapshot.lots_requested) != (
                stop_id, uid, direction, lots) or canonical != payload:
            raise ValueError
        return StopObservation(number, stamp, digest, snapshot)
    except (ValueError, TypeError, KeyError, ArithmeticError, RecursionError):
        raise StopHistoryError("invalid stored stop observation") from None


_SELECT = "SELECT observation_id, observed_ns, digest, payload, instrument_uid, direction, lots_requested FROM stop_observations"


class StopObservationStore:
    def __init__(self, connection, max_records):
        self._connection = connection
        self._max_records = max_records

    def append(self, snapshot, *, observed_ns):
        if type(snapshot) is not StopOrderSnapshot:
            raise ValueError("explicit stop snapshot required")
        account = snapshot.requested_account_id
        scope = _scope(account)
        _validate(snapshot)
        _integer(observed_ns, 0, MAX_INT64, "observation time")
        payload = _payload(snapshot)
        digest = _hash(payload)
        stop_id = snapshot.stop_order_id
        with _transaction(self._connection, write=True):
            prior = self._connection.execute(
                _SELECT + " WHERE account_hash=? AND stop_id=? ORDER BY observation_id LIMIT 1",
                (scope, stop_id)).fetchone()
            if prior is not None:
                old = _restore(prior, account, stop_id).snapshot
                if (old.instrument_uid, old.direction, old.lots_requested) != (
                        snapshot.instrument_uid, snapshot.direction, snapshot.lots_requested):
                    raise StopHistoryError("stop identity changed")
            row = self._connection.execute(_SELECT + " WHERE account_hash=? AND stop_id=? AND digest=?",
                                           (scope, stop_id, digest)).fetchone()
            if row is not None:
                return _restore(row, account, stop_id)
            if self._connection.execute("SELECT COUNT(*) FROM stop_observations").fetchone()[0] >= self._max_records:
                raise StopHistoryError("stop observation budget exhausted")
            cursor = self._connection.execute(
                "INSERT INTO stop_observations(account_hash, stop_id, instrument_uid, direction, lots_requested,"
                " observed_ns, digest, payload) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (scope, stop_id, snapshot.instrument_uid, snapshot.direction, snapshot.lots_requested,
                 observed_ns, digest, payload))
            return _restore(self._connection.execute(_SELECT + " WHERE observation_id=?",
                                                     (cursor.lastrowid,)).fetchone(), account, stop_id)

    def page(self, account, stop_id, *, after_id=0, limit=100):
        scope = _scope(account)
        _account(stop_id)
        _integer(after_id, 0, MAX_INT64, "cursor")
        _integer(limit, 1, 1000, "page size")
        with _transaction(self._connection):
            rows = self._connection.execute(
                _SELECT + " WHERE account_hash=? AND stop_id=? AND observation_id>? ORDER BY observation_id LIMIT ?",
                (scope, stop_id, after_id, limit + 1)).fetchall()
            records = tuple(_restore(row, account, stop_id) for row in rows[:limit])
            return StopPage(records, records[-1].observation_id if len(rows) > limit else None)


@contextmanager
def open_stop_observation_store(path, *, max_records=100000):
    _integer(max_records, 1, 1000000, "observation budget")
    with closing(sqlite3.connect(str(Path(path).absolute()), isolation_level=None, timeout=5.0)) as conn:
        conn.execute("PRAGMA trusted_schema=OFF")
        conn.execute("PRAGMA synchronous=FULL")
        if (conn.execute("PRAGMA trusted_schema").fetchone() != (0,)
                or conn.execute("PRAGMA synchronous").fetchone() != (2,)
                or conn.execute("PRAGMA journal_mode").fetchone() != ("delete",)):
            raise StopHistoryError("unsupported SQLite configuration")
        expected = {("table", "stop_observations"): _SQL, ("index", "stop_scope"): _INDEX}
        with _transaction(conn, write=True):
            app = conn.execute("PRAGMA application_id").fetchone()[0]
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            actual = _schema(conn)
            if app == version == 0 and not actual:
                conn.execute(_SQL)
                conn.execute(_INDEX)
                conn.execute("PRAGMA application_id=1413761846")
                conn.execute("PRAGMA user_version=1")
            elif app != _APP_ID or version != 1 or actual != expected:
                raise StopHistoryError("foreign stop observation database")
            if _schema(conn) != expected:
                raise StopHistoryError("stop schema mismatch")
        yield StopObservationStore(conn, max_records)
