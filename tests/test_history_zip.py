import io
import stat
import struct
import zipfile

import pytest

from tinvest_devkit import history_zip
from tinvest_devkit.history_csv import HistoryCsvError, TRADE_HEADER
from tinvest_devkit.history_zip import iter_zip_minute_candles, iter_zip_trades

UID = "e6123145-9665-43e0-8413-cd61b8aa9b13"
HEADER = ",".join(TRADE_HEADER) + "\n"
TRADE = f"2025-01-02T04:00:00.123456789Z,SYN_TQBR,BUY,110.123456789,10,EXCHANGE,{UID}\n"
CANDLE = f"{UID};2025-01-02T04:00:00Z;281.67;281.66;281.67;280.1;22;\n"


def make_zip(entries, compression=zipfile.ZIP_DEFLATED):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", compression=compression) as archive:
        for name, value in entries:
            archive.writestr(name, value)
    return stream


@pytest.mark.parametrize("compression", [zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED])
def test_trades_preserve_duplicates_and_stream_ownership(compression):
    stream = make_zip([("day.csv", HEADER + TRADE * 2)], compression)
    rows = list(iter_zip_trades(stream, expected_uid=UID))
    assert len(rows) == 2 and rows[0] == rows[1]
    assert rows[0].timestamp_utc.endswith(".123456789Z")
    assert not stream.closed


def test_candles_global_budget_and_order():
    second = CANDLE.replace("04:00:00", "04:01:00")
    stream = make_zip([("b.csv", CANDLE), ("a.csv", second), ("empty.csv", "")])
    rows = list(iter_zip_minute_candles(stream, expected_uid=UID, max_rows=2))
    assert [row.timestamp_utc for row in rows] == [
        "2025-01-02T04:00:00Z", "2025-01-02T04:01:00Z"
    ]
    rows = iter_zip_minute_candles(stream, expected_uid=UID, max_rows=1)
    assert next(rows).instrument_uid == UID
    with pytest.raises(HistoryCsvError, match="row budget"):
        next(rows)
    assert not stream.closed


@pytest.mark.parametrize("name", ["../a.csv", "/a.csv", "C:a.csv",
                                  "a/../b.csv", "a.txt", "a/"])
def test_unsupported_members(name):
    with pytest.raises(HistoryCsvError):
        list(iter_zip_trades(make_zip([(name, HEADER)])))


def test_backslash_member_is_rejected_on_every_platform():
    # The standard writer normalizes Windows separators. Mutate the exact
    # local and central filename bytes instead, without changing their length.
    original = make_zip([("x/a.csv", HEADER)]).getvalue()
    assert original.count(b"x/a.csv") == 2
    raw = original.replace(b"x/a.csv", b"x\\a.csv")
    assert raw.count(b"x\\a.csv") == 2
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        assert archive.infolist()[0].orig_filename == "x\\a.csv"
    with pytest.raises(HistoryCsvError, match="unsupported"):
        list(iter_zip_trades(io.BytesIO(raw)))


def test_duplicate_case_alias_and_multiple_trade_members():
    stream = make_zip([("a.csv", CANDLE), ("A.csv", CANDLE)])
    with pytest.raises(HistoryCsvError, match="duplicate"):
        list(iter_zip_minute_candles(stream, expected_uid=UID))
    with pytest.raises(HistoryCsvError, match="member budget"):
        list(iter_zip_trades(stream))


def test_symlink_and_unsupported_compression():
    entry = zipfile.ZipInfo("link.csv")
    entry.create_system = 3
    entry.external_attr = (stat.S_IFLNK | 0o777) << 16
    with pytest.raises(HistoryCsvError):
        list(iter_zip_trades(make_zip([(entry, HEADER)])))
    with pytest.raises(HistoryCsvError):
        list(iter_zip_trades(make_zip([("a.csv", HEADER)], zipfile.ZIP_BZIP2)))


def test_size_and_directory_budgets(monkeypatch):
    stream = make_zip([("a.csv", HEADER)])
    with monkeypatch.context() as patch:
        patch.setattr(history_zip, "MAX_ZIP_BYTES", 1)
        with pytest.raises(HistoryCsvError, match="ZIP size"):
            list(iter_zip_trades(stream))
    with monkeypatch.context() as patch:
        patch.setattr(history_zip, "MAX_DIRECTORY_BYTES", 1)
        with pytest.raises(HistoryCsvError, match="directory"):
            list(iter_zip_trades(stream))
    with monkeypatch.context() as patch:
        patch.setattr(history_zip, "MAX_UNCOMPRESSED_BYTES", 1)
        with pytest.raises(HistoryCsvError, match="uncompressed"):
            list(iter_zip_trades(stream))


def test_crc_truncation_and_invalid_utf8():
    stream = make_zip([("a.csv", HEADER + TRADE)], zipfile.ZIP_STORED)
    data = bytearray(stream.getvalue())
    local_header_size = 30 + struct.unpack_from("<H", data, 26)[0] + struct.unpack_from("<H", data, 28)[0]
    data[local_header_size] ^= 1
    for corrupt in (data, stream.getvalue()[:-1], b"not a zip"):
        with pytest.raises(HistoryCsvError):
            list(iter_zip_trades(io.BytesIO(corrupt)))
    with pytest.raises(HistoryCsvError):
        list(iter_zip_trades(make_zip([("a.csv", b"\xff")])))


def test_invalid_row_budget_and_empty_zip():
    with pytest.raises(HistoryCsvError):
        list(iter_zip_trades(make_zip([])))
    for limit in (True, 0, -1):
        with pytest.raises(HistoryCsvError):
            list(iter_zip_trades(make_zip([("a.csv", HEADER)]), max_rows=limit))


def test_zip64_locator_rejected_before_zipfile_open(monkeypatch):
    data = make_zip([("a.csv", HEADER)]).getvalue()
    end = bytearray(data[-22:])
    locator = struct.pack("<4sLQL", b"PK\x06\x07", 0, 0, 1)
    directory_size, = struct.unpack_from("<L", end, 12)
    struct.pack_into("<L", end, 12, directory_size + len(locator))
    stream = io.BytesIO(data[:-22] + locator + end)

    def forbidden(*args, **kwargs):
        pytest.fail("directory parser reached before ZIP64 rejection")

    monkeypatch.setattr(history_zip.zipfile, "ZipFile", forbidden)
    with pytest.raises(HistoryCsvError, match="ZIP64"):
        list(iter_zip_trades(stream))
