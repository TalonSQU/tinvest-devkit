"""Read bounded local ZIP archives without extraction or network access.

The caller owns a seekable binary stream and must consume all rows in a
transaction before accepting the archive. Member order is ZIP directory order.
Only ordinary single-disk ZIP (stored/deflated CSV members) is supported.
"""
from __future__ import annotations

import io
import stat
import struct
import zipfile
import zlib
from typing import BinaryIO, Iterator

from .history_csv import (
    DEFAULT_MAX_ROWS, ArchivedMinuteCandle, ArchivedTrade, HistoryCsvError,
    iter_archived_minute_candles, iter_archived_trades,
)

MAX_ZIP_BYTES = 128 * 1024 * 1024
MAX_UNCOMPRESSED_BYTES = 512 * 1024 * 1024
MAX_DIRECTORY_BYTES = 1024 * 1024
MAX_CANDLE_MEMBERS = 366
_EOCD = struct.Struct("<4s4H2LH")


def _preflight(stream: BinaryIO, max_members: int) -> int:
    # Bound central-directory allocation before ZipFile parses it.
    stream.seek(0, io.SEEK_END)
    size = stream.tell()
    if not _EOCD.size <= size <= MAX_ZIP_BYTES:
        raise HistoryCsvError("ZIP size exceeds local budget or is incomplete")
    tail_size = min(size, _EOCD.size + 65535 + 20)
    stream.seek(size - tail_size)
    tail = stream.read(tail_size)
    offset = tail.rfind(b"PK\x05\x06")
    if offset < 0 or len(tail) - offset < _EOCD.size:
        raise HistoryCsvError("missing ZIP directory terminator")
    # zipfile can override ordinary directory fields using a ZIP64 locator.
    # Reject it before the library is allowed to allocate the directory.
    if offset >= 20 and tail[offset - 20:offset - 16] == b"PK\x06\x07":
        raise HistoryCsvError("ZIP64 directory is unsupported")
    _, disk, directory_disk, disk_count, count, directory_size, directory_offset, comment = (
        _EOCD.unpack_from(tail, offset)
    )
    if (disk or directory_disk or disk_count != count or not 1 <= count <= max_members
            or directory_size > MAX_DIRECTORY_BYTES
            or directory_offset + directory_size != size - tail_size + offset
            or offset + _EOCD.size + comment != len(tail)):
        raise HistoryCsvError("unsupported ZIP directory or member budget")
    return count


def _members(archive: zipfile.ZipFile, count: int) -> list[zipfile.ZipInfo]:
    entries = archive.infolist()
    if len(entries) != count:
        raise HistoryCsvError("ZIP directory count mismatch")
    names: set[str] = set()
    total = 0
    for entry in entries:
        name = entry.orig_filename
        parts = name.split("/")
        mode = stat.S_IFMT(entry.external_attr >> 16)
        if (entry.is_dir() or entry.filename != name or mode not in (0, stat.S_IFREG)
                or any(c in name for c in ("\\", ":", "\x00"))
                or any(part in ("", ".", "..") for part in parts)
                or not name.lower().endswith(".csv")
                or name.casefold() in names
                or entry.extract_version >= 45
                or entry.flag_bits & 1
                or entry.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)):
            raise HistoryCsvError("unsupported or duplicate ZIP member")
        names.add(name.casefold())
        total += entry.file_size
        if total > MAX_UNCOMPRESSED_BYTES:
            raise HistoryCsvError("ZIP uncompressed size exceeds local budget")
    return entries


def _rows(stream: BinaryIO, *, expected_uid: str | None,
          max_rows: int, trades: bool) -> Iterator[ArchivedTrade | ArchivedMinuteCandle]:
    if type(max_rows) is not int or max_rows <= 0:
        raise HistoryCsvError("max_rows must be a positive integer")
    try:
        count = _preflight(stream, 1 if trades else MAX_CANDLE_MEMBERS)
        with zipfile.ZipFile(stream) as archive:
            entries = _members(archive, count)
            consumed = 0
            for entry in entries:
                with archive.open(entry) as binary, io.TextIOWrapper(
                    binary, encoding="utf-8", errors="strict", newline=""
                ) as decoded:
                    remaining = max(1, max_rows - consumed)
                    if trades:
                        rows = iter_archived_trades(
                            decoded, expected_uid=expected_uid, max_rows=remaining
                        )
                    else:
                        rows = iter_archived_minute_candles(
                            decoded, expected_uid=expected_uid, max_rows=remaining
                        )
                    for row in rows:
                        consumed += 1
                        if consumed > max_rows:
                            raise HistoryCsvError("archive exceeds local row budget")
                        yield row
    except (zipfile.BadZipFile, UnicodeError, OSError, RuntimeError,
            NotImplementedError, zlib.error, EOFError, struct.error) as error:
        raise HistoryCsvError("invalid or unsupported ZIP archive") from error


def iter_zip_trades(stream: BinaryIO, *, expected_uid: str | None = None,
                    max_rows: int = DEFAULT_MAX_ROWS) -> Iterator[ArchivedTrade]:
    """Read one trade CSV member, retaining order and duplicate rows."""
    for row in _rows(stream, expected_uid=expected_uid, max_rows=max_rows, trades=True):
        assert isinstance(row, ArchivedTrade)
        yield row


def iter_zip_minute_candles(stream: BinaryIO, *, expected_uid: str,
                           max_rows: int = DEFAULT_MAX_ROWS) -> Iterator[ArchivedMinuteCandle]:
    """Read up to 366 CSV members, with a global row budget."""
    for row in _rows(stream, expected_uid=expected_uid, max_rows=max_rows, trades=False):
        assert isinstance(row, ArchivedMinuteCandle)
        yield row
