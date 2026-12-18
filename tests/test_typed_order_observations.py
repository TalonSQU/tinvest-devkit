from dataclasses import replace
from datetime import datetime, timezone
from decimal import Decimal
from contextlib import closing
from hashlib import sha256
import sqlite3
import json

import pytest

from test_stream_reconciliation import order_snapshot, order_event
from tinvest_devkit.order_reads import OrderMoney, OrderFill, OrderPriceKind
from tinvest_devkit.order_observation_store import (
    open_order_observation_store, ObservationSource, OrderHistoryError,
)
from tinvest_devkit.stream_batch import compare_account_batch, MatchStatus


def test_typed_restart(tmp_path):
    path = tmp_path / "orders.sqlite"
    stamp = datetime(2026, 1, 1, 0, 0, 0, 123456, tzinfo=timezone.utc)
    row = replace(order_snapshot(), order_date=stamp, order_date_nanos=123456789,
                  requested_price_kind=OrderPriceKind.CURRENCY,
                  fills=(OrderFill("trade", OrderMoney(Decimal("1.234567890"), "rub"),
                                   1, stamp, 123456789, None),))
    with open_order_observation_store(path) as store:
        store.append(row, observed_at_ns=1, source=ObservationSource.ORDER_STATE)
        store.append(replace(row, status=5), observed_at_ns=2, source=ObservationSource.ORDER_STATE)
    with open_order_observation_store(path) as store:
        page = store.typed_page("synthetic", "exchange-1", limit=1)
        restored = page.records[0].snapshot
        assert restored == row
        assert str(restored.fills[0].price.value) == "1.234567890"
        assert restored.requested_price_kind is OrderPriceKind.CURRENCY
        assert compare_account_batch((order_event(),), (restored,)).matches[0].status is MatchStatus.MATCHED
        assert store.typed_page("synthetic", "exchange-1", after_id=page.next_after_id).records[0].snapshot.status == 5
        assert not store.typed_page("other", "exchange-1").records


@pytest.mark.parametrize("field,value", [("requested_price_kind", 99), ("exchange_order_id", "other"),
                                         ("order_date_nanos", 123), ("direction", True)])
def test_invalid_typed_payload(tmp_path, field, value):
    path = tmp_path / "orders.sqlite"
    with open_order_observation_store(path) as store:
        record = store.append(order_snapshot(), observed_at_ns=1, source=ObservationSource.ORDER_STATE)
    data = json.loads(record.payload_json)
    data[field] = value
    payload = json.dumps(data, sort_keys=True, separators=(",", ":"))
    with closing(sqlite3.connect(path)) as conn:
        conn.execute("UPDATE order_observations SET payload_json=?, payload_sha256=?",
                     (payload, sha256(payload.encode()).hexdigest()))
        conn.commit()
    with open_order_observation_store(path) as store:
        with pytest.raises(OrderHistoryError):
            store.typed_page("synthetic", "exchange-1")


@pytest.mark.parametrize("column,value", [
    ("request_id", "other"), ("instrument_uid", "00000000-0000-0000-0000-000000000099"),
    ("direction", 2), ("lots_requested", 99),
])
def test_index_metadata_mismatch(tmp_path, column, value):
    path = tmp_path / "orders.sqlite"
    with open_order_observation_store(path) as store:
        store.append(order_snapshot(), observed_at_ns=1, source=ObservationSource.ORDER_STATE)
    with closing(sqlite3.connect(path)) as conn:
        conn.execute(f"UPDATE order_observations SET {column}=?", (value,))
        conn.commit()
    with open_order_observation_store(path) as store:
        assert len(store.page("synthetic", "exchange-1").records) == 1
        with pytest.raises(OrderHistoryError):
            store.typed_page("synthetic", "exchange-1")
