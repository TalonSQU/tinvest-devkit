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


def test_stop_wire_precision_and_legacy(tmp_path):
    import json
    import sqlite3
    from contextlib import closing
    from hashlib import sha256
    from tinvest_devkit.stop_observation_store import _OPTIONAL
    wire = stoporders_pb2.StopOrder(stop_order_id=STOP.stop_order_id,
                                    instrument_uid=STOP.instrument_uid, direction=2,
                                    lots_requested=1, status=2)
    wire.create_date.seconds = 1700000000
    wire.create_date.nanos = 123456789
    wire.price.SetInParent()
    row = map_stop_orders([wire], "synthetic")[0]
    assert row.create_date_nanos == 123456789
    assert row.create_date.microsecond == 123456
    assert row.expiration_time is None
    assert "price" not in row.missing_message_fields
    assert "stop_price" in row.missing_message_fields
    path = tmp_path / "legacy.sqlite"
    with open_stop_observation_store(path) as store:
        store.append(row, observed_ns=10)
        assert store.page("synthetic", STOP.stop_order_id).records[0].snapshot == row
    with closing(sqlite3.connect(path)) as conn:
        data = json.loads(conn.execute("SELECT payload FROM stop_observations").fetchone()[0])
        for key in _OPTIONAL:
            del data[key]
        payload = json.dumps(data, sort_keys=True, separators=(",", ":"))
        conn.execute("UPDATE stop_observations SET payload=?, digest=?",
                     (payload, sha256(payload.encode()).hexdigest()))
        conn.commit()
    with open_stop_observation_store(path) as store:
        old = store.page("synthetic", STOP.stop_order_id).records[0].snapshot
        assert old.create_date == row.create_date
        assert old.create_date_nanos is None
        assert old.missing_message_fields is None


def test_stop_store_negative_controls(tmp_path):
    import sqlite3
    from contextlib import closing
    wire = stoporders_pb2.StopOrder(stop_order_id=STOP.stop_order_id,
                                    instrument_uid=STOP.instrument_uid, direction=2,
                                    lots_requested=1, status=2)
    row = map_stop_orders([wire], "synthetic")[0]
    path = tmp_path / "bounded.sqlite"
    with open_stop_observation_store(path, max_records=1) as store:
        first = store.append(row, observed_ns=10)
        assert store.append(row, observed_ns=11) == first
        with pytest.raises(StopHistoryError, match="budget"):
            store.append(replace(row, status=3), observed_ns=12)
        assert store.page("synthetic", STOP.stop_order_id).records == (first,)
    with closing(sqlite3.connect(path)) as conn:
        conn.execute("UPDATE stop_observations SET digest='invalid'")
        conn.commit()
    with open_stop_observation_store(path) as store:
        with pytest.raises(StopHistoryError, match="invalid stored"):
            store.page("synthetic", STOP.stop_order_id)
    foreign = tmp_path / "foreign.sqlite"
    with closing(sqlite3.connect(foreign)) as conn:
        conn.execute("CREATE TABLE unrelated (id INTEGER)")
        conn.commit()
    with pytest.raises(StopHistoryError, match="foreign"):
        with open_stop_observation_store(foreign):
            pytest.fail("foreign database accepted")
    with closing(sqlite3.connect(foreign)) as conn:
        assert conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall() == [("unrelated",)]
