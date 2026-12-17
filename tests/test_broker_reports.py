from dataclasses import fields
from decimal import Decimal, localcontext

import pytest
from t_tech.invest.grpc import operations_pb2

from tinvest_devkit.broker_reports import (
    BrokerReportError, BrokerReportRow, ReportTime, collect_report,
    map_report_page, validate_page,
)

TASK = "synthetic-task"


def wire(page=0, items=2, pages=2, rows=1, task=TASK):
    response = operations_pb2.BrokerReportResponse()
    report = response.get_broker_report_response
    report.task_id = task
    report.page = page
    report.itemsCount = items
    report.pagesCount = pages
    for _ in range(rows):
        report.broker_report.add(trade_id="same-trade", quantity=2)
    return response


def mapped(**kwargs):
    response = wire(**kwargs)
    return map_report_page(response, TASK, kwargs.get("page", 0), max_rows=10)


def test_descriptor_complete_and_exact_presence():
    assert {field.name for field in fields(BrokerReportRow)} == {
        field.name for field in operations_pb2.BrokerReport.DESCRIPTOR.fields}
    response = wire(items=1, pages=1)
    raw = response.get_broker_report_response.broker_report[0]
    raw.price.units = 9007199254740993
    raw.price.nano = 1
    raw.price.currency = "rub"
    raw.trade_datetime.SetInParent()
    raw.repo_rate.SetInParent()
    with localcontext() as context:
        context.prec = 3
        row = map_report_page(response, TASK, 0, max_rows=10).rows[0]
    assert row.price.value == Decimal("9007199254740993.000000001")
    assert row.trade_datetime == ReportTime(0, 0)
    assert row.repo_rate == Decimal(0)
    assert row.clear_value_date is None and row.aci_value is None
    assert row.broker_commission is None


@pytest.mark.parametrize("declared", [1, 2])
def test_collect_both_count_conventions_without_deduplication(declared):
    calls = []
    def fetch(page):
        calls.append(page)
        return mapped(page=page, pages=declared)
    result = collect_report(fetch, TASK, max_pages=3, max_rows=10)
    assert calls == [0, 1]
    assert result.pages_read == 2 and result.reported_items_count == 2
    assert result.rows[0] == result.rows[1]


def test_empty_confirmed_report():
    result = collect_report(lambda page: mapped(items=0, pages=0, rows=0),
                            TASK, max_pages=3, max_rows=10)
    assert result.rows == () and result.pages_read == 1


@pytest.mark.parametrize("case", ["wrong-task", "wrong-page", "variant", "missing-task",
                                  "negative-total", "negative-pages", "row-budget", "bad-time"])
def test_invalid_wire_response(case):
    response = wire()
    report = response.get_broker_report_response
    if case == "wrong-task":
        report.task_id = "different"
    elif case == "wrong-page":
        report.page = 1
    elif case == "variant":
        response.generate_broker_report_response.task_id = TASK
    elif case == "missing-task":
        report.task_id = ""
    elif case == "negative-total":
        report.itemsCount = -1
    elif case == "negative-pages":
        report.pagesCount = -1
    elif case == "row-budget":
        report.itemsCount = 11
    else:
        report.broker_report[0].trade_datetime.nanos = -1
    with pytest.raises(BrokerReportError):
        map_report_page(response, TASK, 0, max_rows=10)


@pytest.mark.parametrize("case", ["changing", "wrong-page", "empty", "over-total",
                                  "early-end", "budget", "inconsistent-total"])
def test_incomplete_report_is_not_returned(case):
    def fetch(page):
        if case == "changing":
            return mapped(page=page, items=2 + page)
        if case == "wrong-page":
            return mapped(page=0)
        if case == "empty":
            return mapped(page=page, rows=0)
        if case == "over-total":
            return mapped(page=page, items=3, rows=2)
        if case == "early-end":
            return mapped(page=page, items=3, pages=0)
        if case == "budget":
            return mapped(page=page, items=5, pages=5)
        return mapped(page=page, items=1, pages=3)
    with pytest.raises(BrokerReportError):
        collect_report(fetch, TASK, max_pages=3, max_rows=10)


@pytest.mark.parametrize("task,page", [("", 0), ("bad task", 0), (TASK, True),
                                        (TASK, -1), (TASK, 2147483648)])
def test_bad_request(task, page):
    with pytest.raises(ValueError):
        validate_page(task, page)
