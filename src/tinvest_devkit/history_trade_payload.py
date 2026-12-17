"""Read the documented trade CSV or single-member ZIP without trusting suffixes."""
from __future__ import annotations

import io
from enum import Enum
from typing import BinaryIO, Iterator

from .history_csv import ArchivedTrade, HistoryCsvError, iter_archived_trades
from .history_zip import MAX_ZIP_BYTES, iter_zip_trades


class TradePayloadFormat(str, Enum):
    ZIP = "ZIP"
    CSV = "CSV"


def trade_payload_format(stream: BinaryIO) -> TradePayloadFormat:
    stream.seek(0, io.SEEK_END)
    if not 1 <= stream.tell() <= MAX_ZIP_BYTES:
        raise HistoryCsvError("trade payload exceeds byte budget or is empty")
    stream.seek(0)
    prefix = stream.read(4)
    stream.seek(0)
    if not isinstance(prefix, bytes):
        raise HistoryCsvError("trade payload must be binary")
    return TradePayloadFormat.ZIP if prefix == b"PK\x03\x04" else TradePayloadFormat.CSV


def iter_trade_payload(stream: BinaryIO, *, expected_uid: str, max_rows: int) -> Iterator[ArchivedTrade]:
    if trade_payload_format(stream) is TradePayloadFormat.ZIP:
        yield from iter_zip_trades(stream, expected_uid=expected_uid, max_rows=max_rows)
        return
    # The caller owns the binary stream; detach even on parser failure.
    wrapper = io.TextIOWrapper(stream, encoding="utf-8", errors="strict", newline="")
    try:
        yield from iter_archived_trades(wrapper, expected_uid=expected_uid, max_rows=max_rows)
    except UnicodeError:
        raise HistoryCsvError("invalid trade CSV encoding") from None
    finally:
        wrapper.detach()
