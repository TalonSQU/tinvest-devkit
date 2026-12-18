from dataclasses import replace
from decimal import Decimal
import pytest
from t_tech.invest.grpc import stoporders_pb2
from tinvest_devkit.order_reads import map_stop_orders, OrderMoney
from tinvest_devkit.stop_observation_store import open_stop_observation_store, StopHistoryError
from tinvest_devkit.stream_reconciliation import compare_stop_event, ComparisonStatus
from test_account_stream_journal import STOP


def test_stop_restart(tmp_path):
    path = tmp_path / "stop.sqlite"
    wire = stoporders_pb2.StopOrder(stop_order_id=STOP.stop_order_id,
                                    instrument_uid=STOP.instrument_uid, direction=2,
                                    lots_requested=1, status=2, exchange_order_type=1)
    row = map_stop_orders([wire], "synthetic")[0]
    row = replace(row, price=OrderMoney(Decimal("1.234567890"), "rub"))
    with open_stop_observation_store(path) as store:
        first = store.append(row, observed_ns=10)
        assert store.append(row, observed_ns=11) == first
        store.append(replace(row, status=3), observed_ns=12)
        with pytest.raises(StopHistoryError):
            store.append(replace(row, direction=1), observed_ns=13)
    with open_stop_observation_store(path) as store:
        page = store.page("synthetic", STOP.stop_order_id, limit=1)
        assert page.records[0].snapshot == row
        assert str(page.records[0].snapshot.price.value) == "1.234567890"
        assert compare_stop_event(STOP, page.records[0].snapshot).status is ComparisonStatus.EQUAL_OBSERVED_FIELDS
        assert store.page("synthetic", STOP.stop_order_id, after_id=page.next_after_id).records[0].snapshot.status == 3
        assert not store.page("other", STOP.stop_order_id).records
