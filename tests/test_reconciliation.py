from dataclasses import replace
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from t_tech.invest.grpc import operations_pb2

from tinvest_devkit.broker_reports import BrokerReportSnapshot, map_report_page
from tinvest_devkit.models import Operation, Trade
from tinvest_devkit.reconciliation import (
    OperationTradeRef, TradeComparisonStatus as Status, compare_report_trades,
)

NOW = datetime(1970, 1, 1, 0, 0, 1, tzinfo=timezone.utc)


def report(*ids):
    response = operations_pb2.BrokerReportResponse()
    raw = response.get_broker_report_response
    raw.task_id = "synthetic-task"
    raw.itemsCount = len(ids)
    raw.pagesCount = 1
    for identity in ids:
        row = raw.broker_report.add(trade_id=identity, figi="figi", quantity=2)
        row.price.currency = "rub"
        row.price.units = 9007199254740993
        row.price.nano = 1
        row.trade_datetime.seconds = 1
    page = map_report_page(response, "synthetic-task", 0, max_rows=100)
    return BrokerReportSnapshot(page.task_id, page.reported_items_count,
                                page.reported_pages_count, 1, page.rows)


def operation(*ids):
    return Operation(
        cursor="cursor", operation_id="operation", timestamp=NOW, operation_type=15,
        state=1, name="", description="", instrument_uid="uid", figi="figi",
        quantity=Decimal(2), quantity_done=Decimal(2), payment=Decimal(0),
        payment_currency="rub", price=Decimal(0), price_currency="rub",
        commission=Decimal(0), commission_currency="rub",
        trades=tuple(Trade(identity, NOW, Decimal(2),
                           Decimal("9007199254740993.000000001"), "rub")
                     for identity in ids),
    )


def test_unique_equal_observed_and_unmatched_ids():
    result = compare_report_trades(report("a", "b"), [operation("a", "c")])
    assert result.report_rows == result.operation_trades == 2
    assert [row.status for row in result.comparisons] == [
        Status.EQUAL_OBSERVED_FIELDS, Status.REPORT_ONLY, Status.OPERATIONS_ONLY]
    assert result.comparisons[0].report_indices == (0,)
    assert result.comparisons[0].operation_refs == (OperationTradeRef(0, 0),)


def test_duplicates_and_missing_preserve_every_occurrence():
    result = compare_report_trades(report("a", "a", "", "x"),
                                   [operation("a", "", "x"), operation("x")])
    assert [row.status for row in result.comparisons] == [
        Status.AMBIGUOUS_ID, Status.AMBIGUOUS_ID, Status.MISSING_ID, Status.MISSING_ID]
    assert result.comparisons[0].report_indices == (0, 1)
    assert result.comparisons[1].operation_refs == (OperationTradeRef(0, 2), OperationTradeRef(1, 0))
    assert sorted(i for row in result.comparisons for i in row.report_indices) == list(range(4))
    assert sum(len(row.operation_refs) for row in result.comparisons) == 4


def test_currency_mismatch_never_compares_numeric_prices():
    op = operation("a")
    op = replace(op, trades=(replace(op.trades[0], currency="usd"),))
    row = compare_report_trades(report("a"), [op]).comparisons[0]
    assert row.status is Status.DIFFERENT_OBSERVED_FIELDS
    assert row.different_fields == ("price_currency",)
    assert row.unavailable_fields == ("price_raw",)


def test_raw_value_conflicts_are_visible():
    op = operation("a")
    op = replace(op, figi="different", trades=(replace(op.trades[0], quantity=Decimal(3),
                 price=Decimal("9007199254740993.000000002"),
                 timestamp=NOW.replace(second=2)),))
    row = compare_report_trades(report("a"), [op]).comparisons[0]
    assert row.status is Status.DIFFERENT_OBSERVED_FIELDS
    assert row.different_fields == ("figi", "quantity_raw", "price_raw", "trade_datetime")


def test_unknown_presence_and_submicrosecond_timestamp():
    snapshot = report("a")
    item = replace(snapshot.rows[0], price=None,
                   trade_datetime=replace(snapshot.rows[0].trade_datetime, nanos=1))
    row = compare_report_trades(replace(snapshot, rows=(item,)),
                               [replace(operation("a"), figi=None)]).comparisons[0]
    assert row.status is Status.INSUFFICIENT_FIELDS
    assert row.unavailable_fields == ("figi", "price_currency", "price_raw", "trade_datetime")


def test_invalid_counts_and_budget_fail_closed():
    snapshot = report("a", "b")
    with pytest.raises(ValueError):
        compare_report_trades(snapshot, [], max_rows=1)
    with pytest.raises(ValueError):
        compare_report_trades(report("a"), [operation("a", "b")], max_rows=1)
    with pytest.raises(ValueError):
        compare_report_trades(replace(snapshot, reported_items_count=1), [])
    with pytest.raises(ValueError):
        compare_report_trades(snapshot, [], max_rows=True)


def test_empty_is_not_coverage_attestation():
    result = compare_report_trades(report(), [])
    assert result.report_rows == result.operation_trades == 0
    assert result.comparisons == ()
