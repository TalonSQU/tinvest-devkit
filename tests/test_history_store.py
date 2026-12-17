from contextlib import closing, contextmanager
import hashlib
import io
import sqlite3
import zipfile
from decimal import Decimal

import pytest

from tinvest_devkit.history_csv import HistoryCsvError
from tinvest_devkit.history_store import (
    ArchiveKind, HistoryStoreError, open_history_store,
)

UID = "e6123145-9665-43e0-8413-cd61b8aa9b13"
OTHER = "e6123145-9665-43e0-8413-cd61b8aa9b14"
STAMP = "2025-01-02T04:00:00.123456789Z"
HEADER = "TRADE_TS,TICKER_CC,DIRECTION,PRICE,QUANTITY,TRADE_SOURCE,INSTRUMENT_UID\n"
TRADE = f"{STAMP},TEST_TQBR,BUY,9007199254740993.000000001,2,EXCHANGE,{UID}\n"
CANDLE = f"{UID};{STAMP};0.000000001;1.0;2;0;10;\n"


@contextmanager
def database(path):
    with closing(sqlite3.connect(path)) as connection, connection:
        yield connection


def archive(contents, *, name="day.csv"):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as out:
        out.writestr(name, contents)
    stream.seek(0)
    return stream


def test_trade_import_reopen_and_preserve_multiplicity(tmp_path):
    path = tmp_path / "market.sqlite"
    data = archive(HEADER + TRADE * 2)
    with open_history_store(path) as store:
        imported = store.import_zip(data, kind=ArchiveKind.TRADES, expected_uid=UID)
        batch = imported.batch
        assert not imported.already_present and batch.row_count == 2
        assert batch.sha256 == hashlib.sha256(data.getvalue()).hexdigest()
        assert batch.byte_count == len(data.getvalue())
        assert store.import_zip(data, kind=ArchiveKind.TRADES, expected_uid=UID).already_present
        first = store.read_page(batch.batch_id, limit=1)
        assert first.next_offset == 1
        assert first.rows[0].price == Decimal("9007199254740993.000000001")
        assert first.rows[0].timestamp_utc == STAMP
    with open_history_store(path) as store:
        assert store.get_batch(batch.batch_id) == batch
        second = store.read_page(batch.batch_id, offset=1)
        assert second.rows == first.rows and second.next_offset is None
        assert store.read_page(batch.batch_id, offset=2).rows == ()
    with database(path) as connection:
        assert connection.execute("SELECT typeof(price) FROM archive_trades").fetchall() == [("text",), ("text",)]


def test_distinct_archive_bytes_do_not_merge(tmp_path):
    with open_history_store(tmp_path / "market.sqlite") as store:
        one = store.import_zip(archive(HEADER + TRADE), kind=ArchiveKind.TRADES, expected_uid=UID)
        two = store.import_zip(archive(HEADER + TRADE, name="different.csv"), kind=ArchiveKind.TRADES, expected_uid=UID)
        assert one.batch.batch_id != two.batch.batch_id and not two.already_present
        assert store.read_page(one.batch.batch_id).rows == store.read_page(two.batch.batch_id).rows


def test_candles_exact_decimal_and_time(tmp_path):
    with open_history_store(tmp_path / "market.sqlite") as store:
        batch = store.import_zip(archive(CANDLE), kind=ArchiveKind.MINUTE_CANDLES, expected_uid=UID).batch
        candle = store.read_page(batch.batch_id).rows[0]
        assert candle.open == Decimal("0.000000001") and candle.close.as_tuple() == Decimal("1.0").as_tuple()
        assert candle.timestamp_utc == STAMP and candle.volume_lots == 10


@pytest.mark.parametrize("kind,text,limit,uid", [
    (ArchiveKind.TRADES, HEADER + TRADE + "broken\n", 10, UID),
    (ArchiveKind.TRADES, HEADER + TRADE * 2, 1, UID),
    (ArchiveKind.TRADES, HEADER + TRADE, 10, OTHER),
    (ArchiveKind.MINUTE_CANDLES, CANDLE + "broken\n", 10, UID),
])
def test_bad_import_rolls_back_all_rows(tmp_path, kind, text, limit, uid):
    path = tmp_path / "market.sqlite"
    with open_history_store(path) as store:
        original = store.import_zip(archive(CANDLE), kind=ArchiveKind.MINUTE_CANDLES, expected_uid=UID).batch
        with pytest.raises(HistoryCsvError):
            store.import_zip(archive(text), kind=kind, expected_uid=uid, max_rows=limit)
        assert store.get_batch(original.batch_id) == original
    with database(path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM archive_batches").fetchone() == (1,)
        assert connection.execute("SELECT COUNT(*) FROM archive_trades").fetchone() == (0,)
        assert connection.execute("SELECT COUNT(*) FROM archive_candles").fetchone() == (1,)


def test_foreign_database_is_not_modified(tmp_path):
    path = tmp_path / "foreign.sqlite"
    with database(path) as connection:
        connection.execute("CREATE TABLE unrelated (value TEXT)")
        connection.execute("INSERT INTO unrelated VALUES ('preserve')")
    original = path.read_bytes()
    with pytest.raises(HistoryStoreError):
        with open_history_store(path):
            pytest.fail("foreign schema accepted")
    assert path.read_bytes() == original


@pytest.mark.parametrize("sql", [
    "CREATE TRIGGER unexpected AFTER INSERT ON archive_batches BEGIN SELECT 1; END",
    "CREATE TABLE sqliteXunexpected (value TEXT)",
])
def test_schema_extra_objects_rejected(tmp_path, sql):
    path = tmp_path / "market.sqlite"
    with open_history_store(path):
        pass
    with database(path) as connection:
        connection.execute(sql)
    with pytest.raises(HistoryStoreError):
        with open_history_store(path):
            pytest.fail("unexpected schema accepted")


def test_corrupt_count_not_reused(tmp_path):
    path = tmp_path / "market.sqlite"
    data = archive(HEADER + TRADE * 2)
    with open_history_store(path) as store:
        batch = store.import_zip(data, kind=ArchiveKind.TRADES, expected_uid=UID).batch
    with database(path) as connection:
        connection.execute("DELETE FROM archive_trades WHERE ordinal = 1")
    with open_history_store(path) as store:
        with pytest.raises(HistoryStoreError):
            store.get_batch(batch.batch_id)
        with pytest.raises(HistoryStoreError):
            store.import_zip(data, kind=ArchiveKind.TRADES, expected_uid=UID)
        with pytest.raises(HistoryStoreError):
            store.read_page(batch.batch_id)


def test_empty_batch_and_page_budget(tmp_path):
    with open_history_store(tmp_path / "market.sqlite") as store:
        batch = store.import_zip(archive(HEADER), kind=ArchiveKind.TRADES, expected_uid=UID).batch
        assert batch.row_count == 0 and store.read_page(batch.batch_id).rows == ()
        with pytest.raises(ValueError):
            store.read_page(batch.batch_id, offset=1)
        with pytest.raises(ValueError):
            store.read_page(batch.batch_id, limit=10001)
        with pytest.raises(ValueError):
            store.import_zip(archive(HEADER), kind=ArchiveKind.TRADES, expected_uid=UID, max_rows=True)


def test_public_csv_import_and_catalog_reopen(tmp_path):
    path = tmp_path / "market.sqlite"
    data = (HEADER + TRADE * 2).encode()
    with open_history_store(path) as store:
        first = store.import_trade_archive(io.BytesIO(data), expected_uid=UID)
        assert first.batch.sha256 == hashlib.sha256(data).hexdigest()
        assert store.import_trade_archive(io.BytesIO(data), expected_uid=UID).already_present
        with pytest.raises(HistoryCsvError):
            store.import_zip(io.BytesIO(data), kind=ArchiveKind.TRADES, expected_uid=UID)
        second = store.import_zip(archive(HEADER + TRADE * 2), kind=ArchiveKind.TRADES, expected_uid=UID)
        third = store.import_zip(archive(CANDLE), kind=ArchiveKind.MINUTE_CANDLES, expected_uid=UID)
        assert second.batch != first.batch
        assert store.read_page(first.batch.batch_id).rows == store.read_page(second.batch.batch_id).rows
    with open_history_store(path) as store:
        page = store.list_batches(limit=1)
        assert page.batches == (first.batch,) and page.next_after_id == first.batch.batch_id
        page = store.list_batches(after_id=page.next_after_id, kind=ArchiveKind.TRADES)
        assert page.batches == (second.batch,) and page.next_after_id is None
        assert store.list_batches(kind=ArchiveKind.MINUTE_CANDLES).batches == (third.batch,)
        assert store.list_batches(instrument_uid=OTHER).batches == ()


def test_public_csv_rollback_after_valid_row(tmp_path):
    with open_history_store(tmp_path / "market.sqlite") as store:
        with pytest.raises(HistoryCsvError):
            store.import_trade_archive(io.BytesIO((HEADER + TRADE + "bad\n").encode()), expected_uid=UID)
        assert store.list_batches().batches == ()
