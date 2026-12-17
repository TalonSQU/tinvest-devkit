from datetime import datetime, timedelta, timezone

import pytest
from t_tech.invest.grpc import orders_pb2

from tinvest_devkit.order_reads import (
    OrderStatus, OrderWindowLimitError, map_order_window, order_window,
)

START = datetime(2026, 1, 1, tzinfo=timezone.utc)
END = START + timedelta(hours=1)
STATUSES = (OrderStatus.FILL, OrderStatus.CANCELLED)


def response(count=1):
    result = orders_pb2.GetOrdersResponse()
    for i in range(count):
        row = result.orders.add(order_id=f"order-{i}", execution_report_status=1,
                                lots_requested=1, lots_executed=1)
        row.order_date.FromDatetime(START)
    return result


@pytest.mark.parametrize("start,end,statuses", [
    (START.replace(tzinfo=None), END, STATUSES), (START, START, STATUSES),
    (START, END + timedelta(microseconds=1), STATUSES), (START, END, ()),
    (START, END, (1,)), (START, END, (OrderStatus.FILL, OrderStatus.FILL)),
])
def test_bad_windows(start, end, statuses):
    with pytest.raises(ValueError):
        order_window(start, end, statuses)


def test_offset_normalizes_to_utc():
    start = START.astimezone(timezone(timedelta(hours=3)))
    assert order_window(start, END, STATUSES) == (START, END)


@pytest.mark.parametrize("count", [100, 101])
def test_full_cap_is_not_complete(count):
    with pytest.raises(OrderWindowLimitError):
        map_order_window(response(count), "account", START, END, STATUSES)


@pytest.mark.parametrize("case", ["missing-time", "wrong-status", "before", "after-nano", "duplicate"])
def test_bad_response(case):
    value = response()
    row = value.orders[0]
    if case == "missing-time":
        row.ClearField("order_date")
    elif case == "wrong-status":
        row.execution_report_status = 5
    elif case == "before":
        row.order_date.FromDatetime(START - timedelta(seconds=1))
    elif case == "after-nano":
        row.order_date.FromDatetime(END)
        row.order_date.nanos = 1
    else:
        value.orders.add().CopyFrom(row)
    with pytest.raises(ValueError):
        map_order_window(value, "account", START, END, STATUSES)


def test_empty_and_below_cap():
    assert map_order_window(response(0), "account", START, END, STATUSES).orders == ()
    result = map_order_window(response(99), "account", START, END, STATUSES)
    assert len(result.orders) == 99 and result.statuses == STATUSES
