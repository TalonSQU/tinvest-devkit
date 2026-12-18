"""Bounded correlation of supplied observations; never a completeness proof."""
from dataclasses import dataclass
from enum import Enum

from .account_stream import AccountOrderUpdate, AccountStopUpdate, AccountTrades
from .order_reads import OrderSnapshot, StopOrderSnapshot
from .offline_execution import CashInstrument
from .stream_reconciliation import (
    StreamComparison, TradeStreamComparison, compare_order_event,
    compare_stop_event, compare_trade_event,
)

MAX_BATCH_ROWS = 1000


class MatchStatus(str, Enum):
    MATCHED = "MATCHED"
    UNMATCHED = "UNMATCHED"
    AMBIGUOUS = "AMBIGUOUS"
    MISSING_TERMS = "MISSING_TERMS"


@dataclass(frozen=True)
class BatchMatch:
    event_index: int
    status: MatchStatus
    snapshot_index: int | None = None
    comparison: StreamComparison | TradeStreamComparison | None = None


@dataclass(frozen=True)
class BatchComparison:
    matches: tuple[BatchMatch, ...]
    unmatched_snapshot_indices: tuple[int, ...]


def compare_account_batch(events: tuple, snapshots: tuple,
                          instruments: tuple[CashInstrument, ...] = ()) -> BatchComparison:
    """Match exact account-scoped IDs; preserve input indices and multiplicity.

    No fuzzy matching, RPC, journal mutation, or assertion of complete delivery.
    Trade events require an exact exchange ID and explicit cash terms.
    unmatched_snapshot_indices lists snapshots with no MATCHED result;
    MISSING_TERMS identifies a candidate but does not complete comparison.
    MATCHED itself does not imply equality or sufficient evidence.
    """
    for rows in (events, snapshots, instruments):
        if type(rows) is not tuple or len(rows) > MAX_BATCH_ROWS:
            raise ValueError("explicit bounded tuple required")
    terms = {}
    for item in instruments:
        if type(item) is not CashInstrument or item.instrument_uid in terms:
            raise ValueError("unique cash instrument terms required")
        terms[item.instrument_uid] = item
    index = {}
    for i, row in enumerate(snapshots):
        if type(row) is OrderSnapshot:
            keys = (("exchange", row.exchange_order_id), ("request", row.request_id))
        elif type(row) is StopOrderSnapshot:
            keys = (("stop", row.stop_order_id),)
        else:
            raise ValueError("explicit REST snapshot required")
        for kind, value in keys:
            if row.requested_account_id and value:
                index.setdefault((row.requested_account_id, kind, value), set()).add(i)
    results, matched = [], set()
    for i, event in enumerate(events):
        if type(event) is AccountOrderUpdate:
            keys = (("exchange", event.reported_order_id), ("request", event.order_request_id))
        elif type(event) is AccountStopUpdate:
            keys = (("stop", event.stop_order_id),)
        elif type(event) is AccountTrades:
            keys = (("exchange", event.reported_order_id),)
        else:
            raise ValueError("explicit private event required")
        candidates = set()
        for kind, value in keys:
            if event.account_id and value:
                candidates.update(index.get((event.account_id, kind, value), ()))
        if len(candidates) != 1:
            status = MatchStatus.AMBIGUOUS if candidates else MatchStatus.UNMATCHED
            results.append(BatchMatch(i, status))
            continue
        j = next(iter(candidates))
        row = snapshots[j]
        if type(event) is AccountTrades:
            instrument = terms.get(event.instrument_uid)
            if instrument is None:
                results.append(BatchMatch(i, MatchStatus.MISSING_TERMS, j))
                continue
            comparison = compare_trade_event(event, row, instrument)
        elif type(event) is AccountOrderUpdate:
            comparison = compare_order_event(event, row)
        else:
            comparison = compare_stop_event(event, row)
        matched.add(j)
        results.append(BatchMatch(i, MatchStatus.MATCHED, j, comparison))
    return BatchComparison(tuple(results), tuple(i for i in range(len(snapshots)) if i not in matched))
