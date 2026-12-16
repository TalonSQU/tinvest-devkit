"""Bounded offline readers for the documented T-Invest historical CSV formats.

The caller supplies decoded text (UTF-8, newline="") and owns the stream.
No HTTP, token, ZIP extraction, disk writes, deduplication or global CSV settings.
Consume the iterator fully before treating validation as successful.
"""
from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Iterator, TextIO
from uuid import UUID

TRADE_HEADER = (
    "TRADE_TS", "TICKER_CC", "DIRECTION", "PRICE", "QUANTITY",
    "TRADE_SOURCE", "INSTRUMENT_UID",
)
DEFAULT_MAX_ROWS = 1_000_000
MAX_LINE_CHARS = 4096
_UTC = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,9})?Z")
_NUMBER = re.compile(r"-?[0-9]+(?:\.[0-9]+)?")
_INTEGER = re.compile(r"[0-9]+")


class HistoryCsvError(ValueError):
    """Malformed or over-budget archive; previously yielded rows are not committed."""


@dataclass(frozen=True)
class ArchivedTrade:
    timestamp_utc: str
    ticker_class_code: str
    direction: str
    price: Decimal
    quantity_lots: int
    source: str
    instrument_uid: str


@dataclass(frozen=True)
class ArchivedMinuteCandle:
    instrument_uid: str
    timestamp_utc: str
    open: Decimal
    close: Decimal
    high: Decimal
    low: Decimal
    volume_lots: int


def _uid(value: str) -> str:
    try:
        if str(UUID(value)) != value:
            raise ValueError
    except (ValueError, TypeError, AttributeError) as error:
        raise HistoryCsvError("expected canonical UUID") from error
    return value


def _timestamp(value: str) -> str:
    if not _UTC.fullmatch(value):
        raise HistoryCsvError("expected UTC timestamp ending in Z")
    try:
        datetime.fromisoformat(value)
    except ValueError as error:
        raise HistoryCsvError("invalid UTC timestamp") from error
    # Retain exact fractional digits; datetime alone truncates sub-microseconds.
    return value


def _decimal(value: str) -> Decimal:
    if len(value) > 80 or not _NUMBER.fullmatch(value):
        raise HistoryCsvError("invalid decimal quotation")
    return Decimal(value)


def _quantity(value: str, *, positive: bool) -> int:
    if len(value) > 19 or not _INTEGER.fullmatch(value):
        raise HistoryCsvError("invalid lot quantity")
    result = int(value)
    if result > 2**63 - 1 or (positive and result == 0):
        raise HistoryCsvError("lot quantity out of range")
    return result


def _lines(stream: TextIO, delimiter: str, max_rows: int, *,
           header: bool) -> Iterator[tuple[int, list[str]]]:
    if type(max_rows) is not int or max_rows <= 0:
        raise HistoryCsvError("max_rows must be a positive integer")
    limit = max_rows + int(header)
    for line_no in range(1, limit + 2):
        line = stream.readline(MAX_LINE_CHARS + 1)
        if line == "":
            return
        if not isinstance(line, str) or len(line) > MAX_LINE_CHARS:
            raise HistoryCsvError(f"line {line_no}: text line exceeds local budget or is not text")
        if line_no > limit:
            raise HistoryCsvError("archive exceeds local row budget")
        if line_no == 1:
            line = line.removeprefix("\ufeff")
        try:
            row = next(csv.reader([line], delimiter=delimiter, strict=True))
        except (csv.Error, StopIteration) as error:
            raise HistoryCsvError(f"line {line_no}: malformed CSV") from error
        yield line_no, row


def iter_archived_trades(stream: TextIO, *, expected_uid: str | None = None,
                         max_rows: int = DEFAULT_MAX_ROWS) -> Iterator[ArchivedTrade]:
    """Trade archives: comma-delimited with exact header; retain multiplicity."""
    if expected_uid is not None:
        _uid(expected_uid)
    lines = _lines(stream, ",", max_rows, header=True)
    first = next(lines, None)
    if first is None or tuple(first[1]) != TRADE_HEADER:
        raise HistoryCsvError("missing or unexpected trade CSV header")
    for line_no, row in lines:
        try:
            if len(row) != 7:
                raise HistoryCsvError("unexpected trade column count")
            timestamp, ticker, direction, price, quantity, source, uid = row
            _uid(uid)
            if expected_uid is not None and uid != expected_uid:
                raise HistoryCsvError("unexpected instrument UID")
            if not ticker or any(c.isspace() for c in ticker):
                raise HistoryCsvError("invalid ticker/class code")
            if direction not in ("BUY", "SELL") or source not in ("EXCHANGE", "DEALER"):
                raise HistoryCsvError("unknown trade direction or source")
            yield ArchivedTrade(_timestamp(timestamp), ticker, direction, _decimal(price),
                                _quantity(quantity, positive=True), source, uid)
        except HistoryCsvError as error:
            raise HistoryCsvError(f"line {line_no}: {error}") from error


def iter_archived_minute_candles(stream: TextIO, *, expected_uid: str,
                                max_rows: int = DEFAULT_MAX_ROWS) -> Iterator[ArchivedMinuteCandle]:
    """Minute CSV: no header; semicolon-delimited open, close, high, low, volume."""
    _uid(expected_uid)
    for line_no, row in _lines(stream, ";", max_rows, header=False):
        try:
            if len(row) == 8 and row[-1] == "":
                row = row[:-1]
            if len(row) != 7:
                raise HistoryCsvError("unexpected candle column count")
            uid, timestamp, opening, closing, high, low, volume = row
            if _uid(uid) != expected_uid:
                raise HistoryCsvError("unexpected instrument UID")
            o, c, h, l = map(_decimal, (opening, closing, high, low))
            if h < max(o, c, l) or l > min(o, c, h):
                raise HistoryCsvError("inconsistent OHLC")
            yield ArchivedMinuteCandle(uid, _timestamp(timestamp), o, c, h, l,
                                       _quantity(volume, positive=False))
        except HistoryCsvError as error:
            raise HistoryCsvError(f"line {line_no}: {error}") from error
