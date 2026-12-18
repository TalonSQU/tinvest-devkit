from dataclasses import replace
import unittest

from t_tech.invest.grpc import orders_pb2, stoporders_pb2

from tinvest_devkit.account_stream import AccountOrderUpdate, AccountStopUpdate
from tinvest_devkit.order_reads import map_order, map_stop_orders
from tinvest_devkit.stream_reconciliation import (
    ComparisonStatus as S, compare_order_event, compare_stop_event,
)

UID = "00000000-0000-0000-0000-000000000003"
REQ = "00000000-0000-0000-0000-000000000002"


def order_event():
    return AccountOrderUpdate(
        account_id="synthetic", reported_order_id="exchange-1", order_request_id=REQ,
        trade_order_id="trade-order", client_code="", created_at=None, status=4,
        status_info=None, ticker="TEST", class_code="TEST", lot_size=10, direction=1,
        time_in_force=1, order_type=1, initial_order_price=None, order_price=None,
        amount=None, executed_order_price=None, currency="rub", lots_requested=3,
        lots_executed=0, lots_left=3, lots_cancelled=0, marker=None, trades=(),
        completion_time=None, exchange="TEST", instrument_uid=UID)


def order_snapshot():
    wire = orders_pb2.OrderState(order_id="exchange-1", order_request_id=REQ,
                                 instrument_uid=UID, direction=1, lots_requested=3,
                                 execution_report_status=4)
    return map_order(wire, "synthetic")


class StreamReconciliationTests(unittest.TestCase):
    def test_order_fields_and_time_gap(self):
        event, snapshot = order_event(), order_snapshot()
        self.assertEqual(compare_order_event(event, snapshot).status, S.EQUAL_OBSERVED_FIELDS)
        result = compare_order_event(event, replace(snapshot, status=5, lots_executed=1))
        self.assertEqual(result.status, S.DIFFERENT_OBSERVED_FIELDS)
        self.assertEqual(result.different_fields, ("status", "lots_executed"))
        self.assertEqual(compare_order_event(event, replace(snapshot, requested_account_id="other")).status,
                         S.IDENTITY_CONFLICT)
        result = compare_order_event(replace(event, order_request_id=None), snapshot)
        self.assertEqual((result.status, result.unavailable_fields), (S.INSUFFICIENT_FIELDS, ("request_id",)))

    def test_internal_or_reassigned_order_id_requires_exchange_confirmation(self):
        event, snapshot = order_event(), order_snapshot()
        internal = replace(event, reported_order_id="broker-internal")
        result = compare_order_event(internal, snapshot)
        self.assertEqual((result.status, result.unavailable_fields), (S.INSUFFICIENT_FIELDS, ("exchange_id",)))
        result = compare_order_event(replace(internal, order_request_id=None), snapshot)
        self.assertEqual(result.status, S.INSUFFICIENT_FIELDS)
        self.assertEqual(result.unavailable_fields, ("exchange_id", "request_id"))
        self.assertEqual(compare_order_event(replace(event, order_request_id="other"), snapshot).status,
                         S.IDENTITY_CONFLICT)

    def test_stop_identity_and_missing_status(self):
        event = AccountStopUpdate("synthetic", "stop-1", None, 2, None, None, 2, UID, "TEST", "TEST", 2)
        wire = stoporders_pb2.StopOrder(stop_order_id="stop-1", instrument_uid=UID,
                                        direction=2, order_type=2, exchange_order_type=1, status=2)
        snapshot = map_stop_orders([wire], "synthetic")[0]
        self.assertEqual(compare_stop_event(event, snapshot).status, S.EQUAL_OBSERVED_FIELDS)
        self.assertEqual(compare_stop_event(event, replace(snapshot, stop_order_id="other")).status,
                         S.IDENTITY_CONFLICT)
        self.assertEqual(compare_stop_event(replace(event, status=0), snapshot).status, S.INSUFFICIENT_FIELDS)
        result = compare_stop_event(replace(event, order_type=1), snapshot)
        self.assertEqual((result.status, result.different_fields),
                         (S.DIFFERENT_OBSERVED_FIELDS, ("child_order_type",)))
        result = compare_stop_event(event, replace(snapshot, exchange_order_type=0))
        self.assertEqual((result.status, result.unavailable_fields),
                         (S.INSUFFICIENT_FIELDS, ("child_order_type",)))

    def test_explicit_types(self):
        with self.assertRaises(ValueError):
            compare_order_event({}, order_snapshot())
        with self.assertRaises(ValueError):
            compare_stop_event(None, None)


if __name__ == "__main__":
    unittest.main()
