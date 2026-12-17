import hashlib
import http.client
import io
import ssl
from email.message import Message
import zipfile

import pytest

from tinvest_devkit import history_download as download
from tinvest_devkit.history_csv import HistoryCsvError
from tinvest_devkit.history_zip import iter_zip_minute_candles

UID = "e6123145-9665-43e0-8413-cd61b8aa9b13"
TOKEN = "synthetic-token"
CANDLE = f"{UID};2025-01-02T04:00:00Z;1;2;2;1;10;\n"


def archive_bytes(text=CANDLE):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("day.csv", text)
    return stream.getvalue()


class Response(io.BytesIO):
    def __init__(self, data, status, headers):
        super().__init__(data)
        self.status = status
        self.headers = Message()
        for key, value in headers:
            self.headers[key] = value


class Connection:
    def __init__(self, response):
        self.response = response
        self.requests = []
        self.closed = False

    def request(self, method, path, *, headers):
        self.requests.append((method, path, headers))

    def getresponse(self):
        return self.response

    def close(self):
        self.closed = True


def setup(monkeypatch, data, *, status=200, headers=()):
    connection = Connection(Response(data, status, headers))
    monkeypatch.setattr(download, "_new_connection", lambda: connection)
    return connection


def test_download_validates_then_rewinds_and_closes(monkeypatch):
    data = archive_bytes(CANDLE * 2)
    connection = setup(monkeypatch, data, headers=[("Content-Length", str(len(data)))])
    with download.download_minute_archive(UID, 2025, token=TOKEN) as receipt:
        assert receipt.instrument_uid == UID and receipt.requested_year == 2025
        assert receipt.byte_count == len(data) and receipt.row_count == 2
        assert receipt.sha256 == hashlib.sha256(data).hexdigest()
        assert connection.closed and connection.response.closed
        assert receipt.stream.read() == data
        receipt.stream.seek(0)
        assert len(list(iter_zip_minute_candles(receipt.stream, expected_uid=UID))) == 2
        stream = receipt.stream
    assert stream.closed
    assert connection.requests == [(
        "GET", f"/history-data?instrument_id={UID}&year=2025",
        {"Authorization": f"Bearer {TOKEN}", "Accept": "application/zip, application/octet-stream",
         "Accept-Encoding": "identity", "Connection": "close"},
    )]


@pytest.mark.parametrize("status", [301, 302, 307, 401, 403, 404, 429, 500])
def test_http_errors_no_redirect_retry_or_body(monkeypatch, status):
    connection = setup(monkeypatch, TOKEN.encode(), status=status,
                       headers=[("Location", "https://example.invalid/")])
    with pytest.raises(download.HistoryDownloadError) as error:
        with download.download_minute_archive(UID, 2025, token=TOKEN):
            pytest.fail("HTTP error must not yield")
    assert error.value.status == status
    assert TOKEN not in str(error.value)
    assert len(connection.requests) == 1 and connection.closed


@pytest.mark.parametrize("headers", [
    [("Content-Length", "1000000000")],
    [("Content-Length", "0")],
    [("Content-Length", "-1")],
    [("Content-Length", "1"), ("Content-Length", "1")],
    [("Transfer-Encoding", "chunked"), ("Content-Length", "1")],
    [("Transfer-Encoding", "gzip")],
    [("Content-Encoding", "gzip")],
    [("Content-Length", "1, 1")],
])
def test_bad_framing_is_rejected(monkeypatch, headers):
    connection = setup(monkeypatch, archive_bytes(), headers=headers)
    with pytest.raises(download.HistoryDownloadError):
        with download.download_minute_archive(UID, 2025, token=TOKEN):
            pytest.fail("invalid framing must not yield")
    assert connection.closed


def test_truncated_oversized_and_empty_body(monkeypatch):
    data = archive_bytes()
    for payload, headers in ((data, [("Content-Length", str(len(data) + 1))]),
                             (b"", [])):
        setup(monkeypatch, payload, headers=headers)
        with pytest.raises(download.HistoryDownloadError):
            with download.download_minute_archive(UID, 2025, token=TOKEN):
                pytest.fail("incomplete body must not yield")
    monkeypatch.setattr(download, "MAX_ZIP_BYTES", len(data) - 1)
    setup(monkeypatch, data)
    with pytest.raises(download.HistoryDownloadError, match="byte budget"):
        with download.download_minute_archive(UID, 2025, token=TOKEN):
            pytest.fail("oversized body must not yield")


@pytest.mark.parametrize("payload", [b"not a zip", archive_bytes("bad csv"),
                                    archive_bytes(CANDLE.replace(UID, "bad"))])
def test_invalid_archive_never_yields(monkeypatch, payload):
    connection = setup(monkeypatch, payload)
    with pytest.raises(HistoryCsvError):
        with download.download_minute_archive(UID, 2025, token=TOKEN):
            pytest.fail("invalid archive must not yield")
    assert connection.closed


@pytest.mark.parametrize("uid,year,token,rows", [
    ("bad", 2025, TOKEN, 1), (UID, True, TOKEN, 1), (UID, 0, TOKEN, 1),
    (UID, 2025, "token\r\nX: bad", 1), (UID, 2025, "", 1), (UID, 2025, TOKEN, True),
])
def test_invalid_arguments_never_connect(monkeypatch, uid, year, token, rows):
    def forbidden():
        pytest.fail("invalid argument reached network")
    monkeypatch.setattr(download, "_new_connection", forbidden)
    with pytest.raises(ValueError):
        with download.download_minute_archive(uid, year, token=token, max_rows=rows):
            pytest.fail("invalid argument must not yield")


def test_fixed_host_verified_tls_without_key_logging(monkeypatch):
    observed = {}
    monkeypatch.setenv("SSLKEYLOGFILE", "should-not-be-created")
    def capture(host, *, timeout, context):
        observed.update(host=host, timeout=timeout, context=context)
        return object()
    monkeypatch.setattr(http.client, "HTTPSConnection", capture)
    download._new_connection()
    assert observed["host"] == "invest-public-api.tbank.ru"
    assert observed["timeout"] == download.TIMEOUT_SECONDS
    assert observed["context"].verify_mode == ssl.CERT_REQUIRED
    assert observed["context"].check_hostname
    assert observed["context"].keylog_filename is None


def test_network_error_is_sanitized(monkeypatch):
    def fail():
        raise OSError(TOKEN)
    monkeypatch.setattr(download, "_new_connection", fail)
    with pytest.raises(download.HistoryDownloadError) as error:
        with download.download_minute_archive(UID, 2025, token=TOKEN):
            pytest.fail("network error must not yield")
    assert TOKEN not in str(error.value) and error.value.__cause__ is None


TRADE = (f"TRADE_TS,TICKER_CC,DIRECTION,PRICE,QUANTITY,TRADE_SOURCE,INSTRUMENT_UID\n"
         f"2025-01-02T04:00:00.123456789Z,TEST_TQBR,BUY,1.000000001,2,EXCHANGE,{UID}\n")


@pytest.mark.parametrize("zipped", [False, True])
def test_public_trade_download_no_token_and_exact_bytes(monkeypatch, zipped):
    from datetime import date
    from tinvest_devkit.history_trade_payload import TradePayloadFormat
    data = archive_bytes(TRADE) if zipped else TRADE.encode()
    connection = setup(monkeypatch, data)
    with download.download_trade_archive("TEST_TQBR", date(2025, 1, 2), expected_uid=UID) as receipt:
        assert receipt.row_count == 1 and receipt.sha256 == hashlib.sha256(data).hexdigest()
        assert receipt.stream.read() == data
        assert receipt.payload_format is (TradePayloadFormat.ZIP if zipped else TradePayloadFormat.CSV)
        assert receipt.requested_date == date(2025, 1, 2)
        assert receipt.instrument_uid == UID
    assert connection.requests == [("GET", "/history-trades/2025-01-02?instrumentId=TEST_TQBR",
        {"Accept": "application/zip, text/csv, application/octet-stream",
         "Accept-Encoding": "identity", "Connection": "close"})]
    assert receipt.stream.closed and connection.closed


@pytest.mark.parametrize("data", [b"<html>not an archive</html>", b"\xff", TRADE.replace(UID, "bad").encode(),
                                  archive_bytes(TRADE + "broken\n"), TRADE.encode() + b"bad\n"])
def test_public_trade_rejects_bad_payload(monkeypatch, data):
    from datetime import date
    connection = setup(monkeypatch, data)
    with pytest.raises(HistoryCsvError):
        with download.download_trade_archive("TEST_TQBR", date(2025, 1, 2), expected_uid=UID):
            pytest.fail("invalid payload yielded")
    assert connection.closed


@pytest.mark.parametrize("status", [302, 404, 429])
def test_public_trade_no_redirect_or_retry(monkeypatch, status):
    from datetime import date
    connection = setup(monkeypatch, b"error", status=status)
    with pytest.raises(download.HistoryDownloadError) as error:
        with download.download_trade_archive("TEST_TQBR", date(2025, 1, 2), expected_uid=UID):
            pytest.fail("unexpected response")
    assert error.value.status == status and len(connection.requests) == 1


@pytest.mark.parametrize("ticker", ["TEST", "_TQBR", "TEST_", "TEST_TQBR&x=1", "TEST/TQBR"])
def test_public_trade_bad_ticker_no_connection(monkeypatch, ticker):
    from datetime import date
    def forbidden():
        pytest.fail("invalid request reached network")
    monkeypatch.setattr(download, "_new_connection", forbidden)
    with pytest.raises(ValueError):
        with download.download_trade_archive(ticker, date(2025, 1, 2), expected_uid=UID):
            pytest.fail("invalid request")
