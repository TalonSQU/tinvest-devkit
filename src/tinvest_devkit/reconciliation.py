"""Offline comparison of supplied report and operation trades, not ledger proof."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Sequence

from tinvest_devkit.broker_reports import BrokerReportSnapshot, ReportTime
from tinvest_devkit.models import Operation

MAX_COMPARISON_ROWS = 100_000


class TradeComparisonStatus(str, Enum):
    EQUAL_OBSERVED_FIELDS = "EQUAL_OBSERVED_FIELDS"
    DIFFERENT_OBSERVED_FIELDS = "DIFFERENT_OBSERVED_FIELDS"
    INSUFFICIENT_FIELDS = "INSUFFICIENT_FIELDS"
    AMBIGUOUS_ID = "AMBIGUOUS_ID"
    REPORT_ONLY = "REPORT_ONLY"
    OPERATIONS_ONLY = "OPERATIONS_ONLY"
    MISSING_ID = "MISSING_ID"


@dataclass(frozen=True)
class OperationTradeRef:
    operation_index: int
    trade_index: int


@dataclass(frozen=True)
class TradeComparison:
    trade_id: str | None
    status: TradeComparisonStatus
    report_indices: tuple[int, ...]
    operation_refs: tuple[OperationTradeRef, ...]
    different_fields: tuple[str, ...] = ()
    unavailable_fields: tuple[str, ...] = ()


@dataclass(frozen=True)
class ReportTradeComparison:
    """Only supplied observations; no account or coverage attestation."""
    report_rows: int
    operation_trades: int
    comparisons: tuple[TradeComparison, ...]


def _identity(value):
    return value if isinstance(value, str) and value and not any(
        c.isspace() or ord(c) < 32 for c in value) else None


def _utc(value):
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        return None
    delta = value.astimezone(timezone.utc) - datetime(1970, 1, 1, tzinfo=timezone.utc)
    return ReportTime(delta.days * 86400 + delta.seconds, delta.microseconds * 1000)


def _compare_fields(row, operation, trade):
    different, unavailable = [], []
    def compare(field, a, b, available):
        if not available:
            unavailable.append(field)
        elif a != b:
            different.append(field)

    compare("figi", row.figi, operation.figi,
            _identity(row.figi) is not None and _identity(operation.figi) is not None)
    # Compare raw reported quantities; report quantity unit is not established.
    # This is deliberately labelled raw, not a financial equivalence assertion.
    compare("quantity_raw", row.quantity, trade.quantity, True)
    currency_known = row.price is not None and bool(row.price.currency and trade.currency)
    compare("price_currency", row.price.currency if row.price is not None else None,
            trade.currency, currency_known)
    compare("price_raw", row.price.value if row.price is not None else None, trade.price,
            currency_known and row.price.currency == trade.currency)
    timestamp = _utc(trade.timestamp)
    compare("trade_datetime", row.trade_datetime, timestamp,
            row.trade_datetime is not None and row.trade_datetime.nanos % 1000 == 0
            and timestamp is not None)
    return tuple(different), tuple(unavailable)


def compare_report_trades(report: BrokerReportSnapshot, operations: Sequence[Operation], *,
                          max_rows: int = MAX_COMPARISON_ROWS) -> ReportTradeComparison:
    """Group exact nonblank trade IDs, preserve every occurrence by index.

    Equality means only equality of the supplied fields, not that IDs share
    a namespace, the account is the same, prices/quantities use identical
    units, the provider is complete or decoded operation fields were present.
    No fuzzy matching, deduplication, commission allocation or balance sums.
    """
    if type(max_rows) is not int or not 1 <= max_rows <= MAX_COMPARISON_ROWS:
        raise ValueError("invalid comparison row budget")
    if len(report.rows) != report.reported_items_count:
        raise ValueError("report count mismatch")
    if len(report.rows) > max_rows or len(operations) > max_rows:
        raise ValueError("comparison row budget exceeded")
    reports, trades, missing = {}, {}, []
    for index, row in enumerate(report.rows):
        identity = _identity(row.trade_id)
        if identity is None:
            missing.append(TradeComparison(None, TradeComparisonStatus.MISSING_ID, (index,), ()))
        else:
            reports.setdefault(identity, []).append(index)
    count = 0
    for op_index, operation in enumerate(operations):
        for trade_index, trade in enumerate(operation.trades):
            count += 1
            if count > max_rows:
                raise ValueError("comparison trade budget exceeded")
            ref = OperationTradeRef(op_index, trade_index)
            identity = _identity(trade.trade_id)
            if identity is None:
                missing.append(TradeComparison(None, TradeComparisonStatus.MISSING_ID, (), (ref,)))
            else:
                trades.setdefault(identity, []).append(ref)

    result = []
    # Insertion order: report IDs first, then operation-only IDs, then missing IDs.
    for identity in dict.fromkeys((*reports, *trades)):
        indices, refs = tuple(reports.get(identity, ())), tuple(trades.get(identity, ()))
        different, unavailable = (), ()
        if len(indices) > 1 or len(refs) > 1:
            status = TradeComparisonStatus.AMBIGUOUS_ID
        elif not indices:
            status = TradeComparisonStatus.OPERATIONS_ONLY
        elif not refs:
            status = TradeComparisonStatus.REPORT_ONLY
        else:
            ref = refs[0]
            operation = operations[ref.operation_index]
            different, unavailable = _compare_fields(
                report.rows[indices[0]], operation, operation.trades[ref.trade_index])
            if different:
                status = TradeComparisonStatus.DIFFERENT_OBSERVED_FIELDS
            elif unavailable:
                status = TradeComparisonStatus.INSUFFICIENT_FIELDS
            else:
                status = TradeComparisonStatus.EQUAL_OBSERVED_FIELDS
        result.append(TradeComparison(identity, status, indices, refs, different, unavailable))
    result.extend(missing)
    return ReportTradeComparison(len(report.rows), count, tuple(result))
