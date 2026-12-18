from contextlib import closing
from dataclasses import replace
from pathlib import Path
import sqlite3
import tempfile
import unittest

from t_tech.invest.grpc import orders_pb2

from tinvest_devkit.order_reads import map_order
from tinvest_devkit.order_observation_store import (
    ObservationSource as Source, OrderHistoryError, open_order_observation_store,
)

UID = "00000000-0000-0000-0000-000000000003"
REQ = "00000000-0000-0000-0000-000000000002"


def snapshot(account="synthetic"):
    wire = orders_pb2.OrderState(order_id="exchange-1", order_request_id=REQ,
                                 instrument_uid=UID, direction=1, lots_requested=3,
                                 execution_report_status=4)
    return map_order(wire, account)


class OrderObservationStoreTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "orders.sqlite"

    def test_persistence_dedup_pagination_and_scope(self):
        initial = snapshot()
        partial = replace(initial, status=5, lots_executed=1)
        with open_order_observation_store(self.path) as store:
            first = store.append(initial, observed_at_ns=10, source=Source.ORDER_STATE)
            self.assertEqual(store.append(initial, observed_at_ns=11, source=Source.ORDER_STATE), first)
            store.append(partial, observed_at_ns=12, source=Source.ORDER_STATE)
            store.append(snapshot("other"), observed_at_ns=13, source=Source.ACTIVE_ORDERS)
        with open_order_observation_store(self.path) as store:
            page = store.page("synthetic", "exchange-1", limit=1)
            self.assertEqual(page.records, (first,))
            self.assertIsNotNone(page.next_after_id)
            last = store.page("synthetic", "exchange-1", after_id=page.next_after_id, limit=1)
            self.assertEqual(len(last.records), 1)
            self.assertIsNone(last.next_after_id)
            self.assertEqual(len(store.page("other", "exchange-1").records), 1)
            self.assertEqual(store.page("unknown", "exchange-1").records, ())
        self.assertNotIn(b"synthetic", self.path.read_bytes())

    def test_identity_conflicts_and_budget(self):
        initial = snapshot()
        with open_order_observation_store(self.path, max_records=2) as store:
            store.append(replace(initial, request_id=None), observed_at_ns=1, source=Source.ORDER_STATE)
            store.append(initial, observed_at_ns=2, source=Source.ORDER_STATE)
            with self.assertRaises(OrderHistoryError):
                store.append(replace(initial, request_id="other"), observed_at_ns=3, source=Source.ORDER_STATE)
            with self.assertRaises(OrderHistoryError):
                store.append(replace(initial, exchange_order_id="other"), observed_at_ns=3, source=Source.ORDER_STATE)
            with self.assertRaises(OrderHistoryError):
                store.append(replace(initial, lots_executed=1), observed_at_ns=3, source=Source.ORDER_STATE)
            with self.assertRaises(ValueError):
                store.page("synthetic", "exchange-1", limit=0)

    def test_foreign_database_and_corruption(self):
        with closing(sqlite3.connect(self.path)) as conn:
            conn.execute("CREATE TABLE foreign_data (value TEXT)")
            conn.commit()
        with self.assertRaises(OrderHistoryError):
            with open_order_observation_store(self.path):
                pass
        self.path.unlink()
        with open_order_observation_store(self.path) as store:
            store.append(snapshot(), observed_at_ns=1, source=Source.ORDER_STATE)
        with closing(sqlite3.connect(self.path)) as conn:
            conn.execute("UPDATE order_observations SET payload_json = '{}'")
            conn.commit()
        with open_order_observation_store(self.path) as store:
            with self.assertRaises(OrderHistoryError):
                store.page("synthetic", "exchange-1")

    def test_invalid_inputs(self):
        with open_order_observation_store(self.path) as store:
            for changes in ({"exchange_order_id": None}, {"instrument_uid": None},
                            {"lots_executed": 4}, {"direction": 0}):
                with self.subTest(changes=changes), self.assertRaises(ValueError):
                    store.append(replace(snapshot(), **changes), observed_at_ns=1, source=Source.ORDER_STATE)
            with self.assertRaises(ValueError):
                store.append(snapshot(), observed_at_ns=1, source="ORDER_STATE")


if __name__ == "__main__":
    unittest.main()
