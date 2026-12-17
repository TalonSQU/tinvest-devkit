"""Explicit, single-request HTTPS downloads of market history.

No redirects, proxy discovery, retries, SDK Client, or persistent output.
The caller owns rate limiting across requests/IPs and must use a read-only token.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date
import hashlib
import http.client
import re
import ssl
import tempfile
from typing import BinaryIO, Iterator
from urllib.parse import urlencode

from .history_csv import DEFAULT_MAX_ROWS, _uid
from .history_trade_payload import TradePayloadFormat, iter_trade_payload, trade_payload_format
from .history_zip import MAX_ZIP_BYTES, iter_zip_minute_candles

HOST = "invest-public-api.tbank.ru"
TIMEOUT_SECONDS = 10
CHUNK_BYTES = 64 * 1024


class HistoryDownloadError(RuntimeError):
    """Sanitized download failure; status is HTTP status when available."""

    def __init__(self, message: str, *, status: int | None = None):
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class DownloadedMinuteArchive:
    instrument_uid: str
    requested_year: int
    sha256: str
    byte_count: int
    row_count: int
    stream: BinaryIO = field(repr=False, compare=False)


def _new_connection() -> http.client.HTTPSConnection:
    # Do not initialize SSL key logging from SSLKEYLOGFILE. Use the existing
    # platform/OpenSSL trust configuration, with required hostname validation.
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_default_certs()
    return http.client.HTTPSConnection(HOST, timeout=TIMEOUT_SECONDS, context=context)


def _content_length(response: http.client.HTTPResponse) -> int | None:
    lengths = response.headers.get_all("Content-Length", [])
    encodings = response.headers.get_all("Content-Encoding", [])
    transfers = response.headers.get_all("Transfer-Encoding", [])
    if (len(lengths) > 1 or len(encodings) > 1 or len(transfers) > 1
            or (encodings and encodings[0].strip().lower() != "identity")
            or (transfers and (lengths or transfers[0].strip().lower() != "chunked"))):
        raise HistoryDownloadError("unsupported or ambiguous HTTP archive framing")
    if not lengths:
        return None
    raw = lengths[0].strip()
    if not re.fullmatch(r"[0-9]{1,12}", raw):
        raise HistoryDownloadError("invalid HTTP archive length")
    length = int(raw)
    if not 0 < length <= MAX_ZIP_BYTES:
        raise HistoryDownloadError("HTTP archive size exceeds local budget or is empty")
    return length


def _download(path: str, token: str | None, stream: BinaryIO) -> tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    try:
        connection = _new_connection()
        try:
            headers = {
                "Accept": "application/zip, application/octet-stream",
                "Accept-Encoding": "identity",
                "Connection": "close",
            }
            if token is not None:
                headers["Authorization"] = "Bearer " + token
            else:
                headers["Accept"] = "application/zip, text/csv, application/octet-stream"
            connection.request("GET", path, headers=headers)
            with connection.getresponse() as response:
                if response.status != 200:
                    raise HistoryDownloadError(
                        f"archive HTTP status {response.status}", status=response.status)
                expected = _content_length(response)
                while True:
                    chunk = response.read1(min(CHUNK_BYTES, MAX_ZIP_BYTES - size + 1))
                    if not chunk:
                        break
                    size += len(chunk)
                    if size > MAX_ZIP_BYTES:
                        raise HistoryDownloadError("HTTP archive exceeds local byte budget")
                    stream.write(chunk)
                    digest.update(chunk)
                if size == 0 or (expected is not None and size != expected):
                    raise HistoryDownloadError("empty or incomplete HTTP archive")
        finally:
            connection.close()
    except (OSError, http.client.HTTPException, UnicodeError, ValueError):
        # No raw error messages or HTTP bodies that might disclose credentials.
        raise HistoryDownloadError("HTTPS archive transfer failed") from None
    return digest.hexdigest(), size


@contextmanager
def download_minute_archive(instrument_uid: str, year: int, *, token: str,
                            max_rows: int = DEFAULT_MAX_ROWS) -> Iterator[DownloadedMinuteArchive]:
    """Download, fully validate ZIP/CSV/UID and rewind a temporary archive.

    A successful return is not proof of provider coverage or requested-year
    semantics. The stream is available only inside the context. Socket timeout
    is per blocking operation, not a hard wall-clock or DNS deadline.
    """
    _uid(instrument_uid)
    if type(year) is not int or not 1 <= year <= 9999:
        raise ValueError("year must be an integer from 1 to 9999")
    if type(max_rows) is not int or max_rows <= 0:
        raise ValueError("max_rows must be a positive integer")
    if (not isinstance(token, str) or not 1 <= len(token) <= 8192
            or any(not 33 <= ord(char) <= 126 for char in token)):
        raise ValueError("invalid read-only token format")
    path = "/history-data?" + urlencode({"instrument_id": instrument_uid, "year": year})
    with tempfile.TemporaryFile(mode="w+b") as stream:
        digest, size = _download(path, token, stream)
        stream.seek(0)
        count = sum(1 for _ in iter_zip_minute_candles(
            stream, expected_uid=instrument_uid, max_rows=max_rows))
        stream.seek(0)
        yield DownloadedMinuteArchive(instrument_uid, year, digest, size, count, stream)


@dataclass(frozen=True)
class DownloadedTradeArchive:
    instrument_uid: str
    ticker_class_code: str
    requested_date: date
    payload_format: TradePayloadFormat
    sha256: str
    byte_count: int
    row_count: int
    stream: BinaryIO = field(repr=False, compare=False)


@contextmanager
def download_trade_archive(ticker_class_code: str, day: date, *, expected_uid: str,
                           max_rows: int = DEFAULT_MAX_ROWS) -> Iterator[DownloadedTradeArchive]:
    """Fetch one public daily trade file, validate CSV or ZIP by actual bytes.

    The documented query uses ticker_class_code and no token. Check each
    row's canonical UID independently. No claim of trading-day coverage or
    correspondence of the UTC date to the provider's trading day.
    Caller owns the documented aggregate rate limit (30 files/minute/IP).
    """
    _uid(expected_uid)
    if (not isinstance(ticker_class_code, str)
            or not re.fullmatch(r"[A-Za-z0-9._-]{1,128}", ticker_class_code)
            or "_" not in ticker_class_code
            or not all(ticker_class_code.rsplit("_", 1))):
        raise ValueError("explicit ticker_class_code required")
    if type(day) is not date:
        raise ValueError("explicit calendar date required")
    if type(max_rows) is not int or not 1 <= max_rows <= DEFAULT_MAX_ROWS:
        raise ValueError("invalid trade row budget")
    path = "/history-trades/" + day.isoformat() + "?" + urlencode({"instrumentId": ticker_class_code})
    with tempfile.TemporaryFile(mode="w+b") as stream:
        digest, size = _download(path, None, stream)
        payload_format = trade_payload_format(stream)
        count = sum(1 for _ in iter_trade_payload(stream, expected_uid=expected_uid, max_rows=max_rows))
        stream.seek(0)
        yield DownloadedTradeArchive(expected_uid, ticker_class_code, day, payload_format,
                                     digest, size, count, stream)
