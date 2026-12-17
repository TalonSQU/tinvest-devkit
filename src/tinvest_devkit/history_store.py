"""Transactional SQLite storage for explicitly supplied, validated market ZIPs."""
from __future__ import annotations

from contextlib import contextmanager, closing
from dataclasses import dataclass
from enum import Enum
from hashlib import sha256
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryFile
from typing import BinaryIO

from tinvest_devkit.history_csv import (
    DEFAULT_MAX_ROWS, ArchivedMinuteCandle, ArchivedTrade, HistoryCsvError,
    _uid, _timestamp, _decimal, _quantity,
)
from tinvest_devkit.history_zip import MAX_ZIP_BYTES, iter_zip_minute_candles, iter_zip_trades
from tinvest_devkit.history_trade_payload import iter_trade_payload, trade_payload_format, TradePayloadFormat

APPLICATION_ID = 1413761841  # 0x54444B31
SCHEMA_VERSION = 1
MAX_PAGE_ROWS = 10_000

_SCHEMA = {
    "archive_batches": """CREATE TABLE archive_batches (
        batch_id INTEGER PRIMARY KEY,
        kind TEXT NOT NULL CHECK(kind IN ('trades','minute_candles')),
        instrument_uid TEXT NOT NULL,
        sha256 TEXT NOT NULL,
        byte_count INTEGER NOT NULL CHECK(byte_count > 0),
        row_count INTEGER NOT NULL CHECK(row_count >= 0),
        UNIQUE(kind, instrument_uid, sha256)
    )""",
    "archive_trades": """CREATE TABLE archive_trades (
        batch_id INTEGER NOT NULL REFERENCES archive_batches(batch_id),
        ordinal INTEGER NOT NULL CHECK(ordinal >= 0),
        timestamp_utc TEXT NOT NULL,
        ticker_class_code TEXT NOT NULL,
        direction TEXT NOT NULL,
        price TEXT NOT NULL,
        quantity_lots INTEGER NOT NULL,
        source TEXT NOT NULL,
        PRIMARY KEY(batch_id, ordinal)
    )""",
    "archive_candles": """CREATE TABLE archive_candles (
        batch_id INTEGER NOT NULL REFERENCES archive_batches(batch_id),
        ordinal INTEGER NOT NULL CHECK(ordinal >= 0),
        timestamp_utc TEXT NOT NULL,
        opening TEXT NOT NULL,
        closing TEXT NOT NULL,
        high TEXT NOT NULL,
        low TEXT NOT NULL,
        volume_lots INTEGER NOT NULL,
        PRIMARY KEY(batch_id, ordinal)
    )""",
}


class ArchiveKind(str, Enum):
    TRADES = "trades"
    MINUTE_CANDLES = "minute_candles"


class HistoryStoreError(RuntimeError):
    """Database identity, schema or stored row metadata failed validation."""


@dataclass(frozen=True)
class ArchiveBatch:
    batch_id: int
    kind: ArchiveKind
    instrument_uid: str
    sha256: str
    byte_count: int
    row_count: int


@dataclass(frozen=True)
class ArchiveImport:
    batch: ArchiveBatch
    already_present: bool


@dataclass(frozen=True)
class ArchivePage:
    batch: ArchiveBatch
    offset: int
    rows: tuple[ArchivedTrade | ArchivedMinuteCandle, ...]
    next_offset: int | None


@dataclass(frozen=True)
class ArchiveCatalogPage:
    batches: tuple[ArchiveBatch, ...]
    next_after_id: int | None


@contextmanager
def _transaction(connection, *, write=False):
    connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
    try:
        yield
        connection.execute("COMMIT")
    except BaseException:
        if connection.in_transaction:
            connection.execute("ROLLBACK")
        raise


def _schema(connection):
    rows = connection.execute(
        "SELECT type, name, sql FROM sqlite_schema WHERE name NOT GLOB 'sqlite_*'"
    ).fetchall()
    return {(kind, name): sql for kind, name, sql in rows}


def _prepare(connection):
    connection.execute("PRAGMA trusted_schema = OFF")
    if connection.execute("PRAGMA trusted_schema").fetchone() != (0,):
        raise HistoryStoreError("trusted schema not disabled")
    connection.execute("PRAGMA foreign_keys = ON")
    if connection.execute("PRAGMA foreign_keys").fetchone() != (1,):
        raise HistoryStoreError("foreign keys not enabled")
    if connection.execute("PRAGMA journal_mode").fetchone() != ("delete",):
        raise HistoryStoreError("dedicated rollback-journal database required")
    connection.execute("PRAGMA synchronous = FULL")
    if connection.execute("PRAGMA synchronous").fetchone() != (2,):
        raise HistoryStoreError("FULL SQLite synchronization required")
    expected = {("table", name): sql for name, sql in _SCHEMA.items()}
    with _transaction(connection, write=True):
        app_id = connection.execute("PRAGMA application_id").fetchone()[0]
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        actual = _schema(connection)
        if app_id == version == 0 and not actual:
            for sql in _SCHEMA.values():
                connection.execute(sql)
            connection.execute("PRAGMA application_id = 1413761841")
            connection.execute("PRAGMA user_version = 1")
        elif app_id != APPLICATION_ID or version != SCHEMA_VERSION or actual != expected:
            raise HistoryStoreError("foreign or unsupported database schema")
        if _schema(connection) != expected:
            raise HistoryStoreError("database schema mismatch")


def _batch(row):
    if row is None:
        raise HistoryStoreError("archive batch not found")
    identifier, kind, uid, digest, size, count = row
    if (type(identifier) is not int or identifier <= 0 or not isinstance(digest, str)
            or not re.fullmatch(r"[a-f0-9]{64}", digest)
            or type(size) is not int or not 1 <= size <= MAX_ZIP_BYTES
            or type(count) is not int or not 0 <= count <= DEFAULT_MAX_ROWS):
        raise HistoryStoreError("invalid archive batch metadata")
    return ArchiveBatch(identifier, ArchiveKind(kind), _uid(uid), digest, size, count)


def _copy_archive(stream, target):
    digest = sha256()
    size = 0
    stream.seek(0)
    while True:
        chunk = stream.read(min(65536, MAX_ZIP_BYTES - size + 1))
        if not isinstance(chunk, bytes):
            raise HistoryCsvError("archive must be binary")
        if not chunk:
            break
        size += len(chunk)
        if size > MAX_ZIP_BYTES:
            raise HistoryCsvError("ZIP size exceeds local budget")
        target.write(chunk)
        digest.update(chunk)
    if not size:
        raise HistoryCsvError("empty ZIP archive")
    target.seek(0)
    return digest.hexdigest(), size


class HistoryStore:
    """Use only the dedicated local database chosen by the caller."""
    def __init__(self, connection):
        self._connection = connection

    def _verify_count(self, batch):
        if batch.kind is ArchiveKind.TRADES:
            sql = "SELECT COUNT(*), MIN(ordinal), MAX(ordinal) FROM archive_trades WHERE batch_id = ?"
            other = "SELECT COUNT(*) FROM archive_candles WHERE batch_id = ?"
        else:
            sql = "SELECT COUNT(*), MIN(ordinal), MAX(ordinal) FROM archive_candles WHERE batch_id = ?"
            other = "SELECT COUNT(*) FROM archive_trades WHERE batch_id = ?"
        actual = self._connection.execute(sql, (batch.batch_id,)).fetchone()
        expected = (0, None, None) if batch.row_count == 0 else (batch.row_count, 0, batch.row_count - 1)
        if actual != expected or self._connection.execute(other, (batch.batch_id,)).fetchone() != (0,):
            raise HistoryStoreError("stored archive count or ordinals mismatch")

    def get_batch(self, batch_id: int) -> ArchiveBatch:
        if type(batch_id) is not int or not 1 <= batch_id <= 2**63 - 1:
            raise ValueError("invalid batch ID")
        with _transaction(self._connection):
            batch = self._find_batch(batch_id)
            self._verify_count(batch)
            return batch

    def _find_batch(self, batch_id):
        return _batch(self._connection.execute(
            "SELECT batch_id, kind, instrument_uid, sha256, byte_count, row_count "
            "FROM archive_batches WHERE batch_id = ?", (batch_id,)).fetchone())

    def list_batches(self, *, kind: ArchiveKind | None = None, instrument_uid: str | None = None,
                     after_id: int = 0, limit: int = 100) -> ArchiveCatalogPage:
        """Bounded keyset catalog, metadata only, not a coverage or integrity proof."""
        if kind is not None and not isinstance(kind, ArchiveKind):
            raise ValueError("explicit ArchiveKind required")
        if instrument_uid is not None:
            _uid(instrument_uid)
        if type(after_id) is not int or not 0 <= after_id <= 2**63 - 1:
            raise ValueError("invalid archive cursor")
        if type(limit) is not int or not 1 <= limit <= MAX_PAGE_ROWS:
            raise ValueError("invalid catalog page size")
        with _transaction(self._connection):
            rows = self._connection.execute(
                "SELECT batch_id, kind, instrument_uid, sha256, byte_count, row_count "
                "FROM archive_batches WHERE batch_id > ? AND (? IS NULL OR kind = ?) "
                "AND (? IS NULL OR instrument_uid = ?) ORDER BY batch_id LIMIT ?",
                (after_id, kind.value if kind else None, kind.value if kind else None,
                 instrument_uid, instrument_uid, limit + 1)).fetchall()
            batches = tuple(_batch(row) for row in rows[:limit])
            return ArchiveCatalogPage(batches, batches[-1].batch_id if len(rows) > limit else None)

    def import_zip(self, stream: BinaryIO, *, kind: ArchiveKind, expected_uid: str,
                   max_rows: int = DEFAULT_MAX_ROWS) -> ArchiveImport:
        """Hash and parse the same private copy, then commit all rows or none."""
        return self._import(stream, kind, expected_uid, max_rows, allow_csv=False)

    def import_trade_archive(self, stream: BinaryIO, *, expected_uid: str,
                             max_rows: int = DEFAULT_MAX_ROWS) -> ArchiveImport:
        """Accept actual public trade payload bytes (ZIP or CSV), no re-encoding."""
        return self._import(stream, ArchiveKind.TRADES, expected_uid, max_rows, allow_csv=True)

    def _import(self, stream, kind, expected_uid, max_rows, *, allow_csv):
        if not isinstance(kind, ArchiveKind):
            raise ValueError("explicit ArchiveKind required")
        _uid(expected_uid)
        if type(max_rows) is not int or not 1 <= max_rows <= DEFAULT_MAX_ROWS:
            raise ValueError("invalid import row budget")
        with TemporaryFile(mode="w+b") as copy:
            digest, size = _copy_archive(stream, copy)
            if not allow_csv and trade_payload_format(copy) is not TradePayloadFormat.ZIP:
                raise HistoryCsvError("ZIP archive required")
            with _transaction(self._connection, write=True):
                existing = self._connection.execute(
                    "SELECT batch_id, kind, instrument_uid, sha256, byte_count, row_count "
                    "FROM archive_batches WHERE kind = ? AND instrument_uid = ? AND sha256 = ?",
                    (kind.value, expected_uid, digest)).fetchone()
                if existing is not None:
                    batch = _batch(existing)
                    if batch.byte_count != size or batch.row_count > max_rows:
                        raise HistoryStoreError("stored archive metadata or budget mismatch")
                    self._verify_count(batch)
                    return ArchiveImport(batch, True)
                cursor = self._connection.execute(
                    "INSERT INTO archive_batches(kind, instrument_uid, sha256, byte_count, row_count) "
                    "VALUES (?, ?, ?, ?, 0)", (kind.value, expected_uid, digest, size))
                identifier = cursor.lastrowid
                count = 0
                if kind is ArchiveKind.TRADES:
                    reader = iter_trade_payload if allow_csv else iter_zip_trades
                    for row in reader(copy, expected_uid=expected_uid, max_rows=max_rows):
                        self._connection.execute(
                            "INSERT INTO archive_trades VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                            (identifier, count, row.timestamp_utc, row.ticker_class_code,
                             row.direction, format(row.price, "f"), row.quantity_lots, row.source))
                        count += 1
                else:
                    for row in iter_zip_minute_candles(copy, expected_uid=expected_uid, max_rows=max_rows):
                        self._connection.execute(
                            "INSERT INTO archive_candles VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                            (identifier, count, row.timestamp_utc, format(row.open, "f"),
                             format(row.close, "f"), format(row.high, "f"), format(row.low, "f"), row.volume_lots))
                        count += 1
                self._connection.execute("UPDATE archive_batches SET row_count = ? WHERE batch_id = ?",
                                         (count, identifier))
                batch = self._find_batch(identifier)
                self._verify_count(batch)
                return ArchiveImport(batch, False)

    def read_page(self, batch_id: int, *, offset: int = 0, limit: int = MAX_PAGE_ROWS) -> ArchivePage:
        """Bounded page with exact ordinal and multiplicity, no cross-batch merging."""
        if type(batch_id) is not int or not 1 <= batch_id <= 2**63 - 1:
            raise ValueError("invalid batch ID")
        if type(offset) is not int or not 0 <= offset <= DEFAULT_MAX_ROWS:
            raise ValueError("invalid archive offset")
        if type(limit) is not int or not 1 <= limit <= MAX_PAGE_ROWS:
            raise ValueError("invalid archive page size")
        with _transaction(self._connection):
            batch = self._find_batch(batch_id)
            if offset > batch.row_count:
                raise ValueError("archive offset outside batch")
            if batch.kind is ArchiveKind.TRADES:
                sql = ("SELECT ordinal, timestamp_utc, ticker_class_code, direction, price, quantity_lots, source "
                       "FROM archive_trades WHERE batch_id = ? AND ordinal >= ? ORDER BY ordinal LIMIT ?")
            else:
                sql = ("SELECT ordinal, timestamp_utc, opening, closing, high, low, volume_lots "
                       "FROM archive_candles WHERE batch_id = ? AND ordinal >= ? ORDER BY ordinal LIMIT ?")
            raw = self._connection.execute(sql, (batch_id, offset, limit)).fetchall()
            count = min(limit, batch.row_count - offset)
            if len(raw) != count or any(row[0] != offset + index for index, row in enumerate(raw)):
                raise HistoryStoreError("stored archive page mismatch")
            rows = []
            for row in raw:
                if batch.kind is ArchiveKind.TRADES:
                    _, stamp, ticker, direction, price, quantity, source = row
                    if (not isinstance(ticker, str) or not ticker or any(c.isspace() for c in ticker)
                            or direction not in ("BUY", "SELL") or source not in ("EXCHANGE", "DEALER")):
                        raise HistoryStoreError("invalid stored trade")
                    rows.append(ArchivedTrade(_timestamp(stamp), ticker, direction, _decimal(price),
                                              _quantity(str(quantity), positive=True), source, batch.instrument_uid))
                else:
                    _, stamp, opening, closing_price, high, low, volume = row
                    o, c, h, l = map(_decimal, (opening, closing_price, high, low))
                    if not l <= min(o, c) <= max(o, c) <= h:
                        raise HistoryStoreError("invalid stored candle")
                    rows.append(ArchivedMinuteCandle(batch.instrument_uid, _timestamp(stamp), o, c, h, l,
                                                     _quantity(str(volume), positive=False)))
            end = offset + count
            return ArchivePage(batch, offset, tuple(rows), end if end < batch.row_count else None)


@contextmanager
def open_history_store(path: str | Path):
    """Open or initialize a dedicated trusted local SQLite file, no migrations."""
    target = Path(path).absolute()
    with closing(sqlite3.connect(str(target), isolation_level=None, timeout=5.0)) as connection:
        _prepare(connection)
        yield HistoryStore(connection)
