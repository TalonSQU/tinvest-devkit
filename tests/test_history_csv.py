from decimal import Decimal
from io import BytesIO, StringIO

import pytest

from tinvest_devkit.history_csv import (
    HistoryCsvError, TRADE_HEADER, iter_archived_minute_candles, iter_archived_trades,
)

UID = "e6123145-9665-43e0-8413-cd61b8aa9b13"
OTHER = "be6fac28-7e2e-448c-b29b-8fae74b4f6fb"
HEADER = ",".join(TRADE_HEADER) + "\n"
TRADE = f"2025-01-02T04:00:00.123456789Z,SYN_TQBR,BUY,110.123456789,10,EXCHANGE,{UID}\n"
CANDLE = f"{UID};2025-01-02T04:00:00Z;281.67;281.66;281.67;280.1;22;\n"


def test_trade_csv_exact_values_and_multiplicity():
    rows = list(iter_archived_trades(StringIO("\ufeff" + HEADER + TRADE * 2), expected_uid=UID))
    assert len(rows) == 2 and rows[0] == rows[1]
    row = rows[0]
    assert row.timestamp_utc.endswith(".123456789Z")
    assert row.price == Decimal("110.123456789") and row.quantity_lots == 10
    assert row.source == "EXCHANGE" and row.ticker_class_code == "SYN_TQBR"
    assert row.instrument_uid == UID


def test_candle_csv_documented_column_order():
    row, = iter_archived_minute_candles(StringIO(CANDLE), expected_uid=UID)
    assert (row.open, row.close, row.high, row.low) == tuple(
        map(Decimal, ("281.67", "281.66", "281.67", "280.1")))
    assert row.volume_lots == 22
    assert row.timestamp_utc == "2025-01-02T04:00:00Z"
    assert list(iter_archived_minute_candles(StringIO(CANDLE.replace(";\n", "\n")),
                                           expected_uid=UID)) == [row]


@pytest.mark.parametrize("old,new", [
    (UID, OTHER), (UID, "bad"), ("BUY", "UNKNOWN"), ("EXCHANGE", "OTHER"),
    ("110.123456789", "NaN"), ("110.123456789", "1e9999"), (",10,", ",0,"),
    (",10,", ",9223372036854775808,"), ("2025-01-02", "2025-02-31"),
    ("Z,", "+03:00,"), ("SYN_TQBR", " "),
])
def test_bad_trade_rows(old, new):
    with pytest.raises(HistoryCsvError, match="line 2"):
        list(iter_archived_trades(StringIO(HEADER + TRADE.replace(old, new)), expected_uid=UID))


@pytest.mark.parametrize("old,new", [
    (UID, OTHER), ("281.67;280.1", "279;280.1"),
    (";22;", ";-1;"), (";22;", ";NaN;"),
])
def test_bad_candle_rows(old, new):
    with pytest.raises(HistoryCsvError, match="line 1"):
        list(iter_archived_minute_candles(StringIO(CANDLE.replace(old, new)), expected_uid=UID))


def test_archive_limit_and_no_claim_of_atomic_streaming():
    stream = StringIO(HEADER + TRADE * 2)
    rows = iter_archived_trades(stream, max_rows=1)
    assert next(rows).instrument_uid == UID
    with pytest.raises(HistoryCsvError, match="row budget"):
        next(rows)


def test_archive_line_budget_and_missing_header():
    for value in ("", "wrong\n", HEADER + "x" * 4097, HEADER + '"unclosed\n'):
        with pytest.raises(HistoryCsvError):
            list(iter_archived_trades(StringIO(value)))
    with pytest.raises(HistoryCsvError):
        list(iter_archived_trades(BytesIO(HEADER.encode())))


def test_empty_rows_and_invalid_limits():
    assert list(iter_archived_trades(StringIO(HEADER))) == []
    assert list(iter_archived_minute_candles(StringIO(""), expected_uid=UID)) == []
    for limit in (True, 0, -1):
        with pytest.raises(HistoryCsvError):
            list(iter_archived_trades(StringIO(HEADER), max_rows=limit))
