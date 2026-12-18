from dataclasses import replace
from decimal import Decimal
import unittest

from t_tech.invest.grpc import orders_pb2, stoporders_pb2

from tinvest_devkit.account_stream import AccountOrderUpdate, AccountStopUpdate, AccountTrade, AccountTrades
from tinvest_devkit.order_reads import map_order, map_stop_orders
from tinvest_devkit.offline_execution import CashAsset, CashInstrument
from tinvest_devkit.stream_reconciliation import (
    ComparisonStatus as S, compare_order_event, compare_stop_event, compare_trade_event,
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
        for value in (0, 1, 99):
            self.assertEqual(compare_stop_event(replace(event, status=value),
                             replace(snapshot, status=value)).status, S.INSUFFICIENT_FIELDS)
        result = compare_stop_event(event, replace(snapshot, exchange_order_type=0))
        self.assertEqual((result.status, result.unavailable_fields),
                         (S.INSUFFICIENT_FIELDS, ("child_order_type",)))

    def test_stop_optional_comparison(self):
        from tinvest_devkit.order_reads import OrderMoney
        from tinvest_devkit.broker_reports import ReportTime
        money = OrderMoney(Decimal("10"), "rub")
        event = AccountStopUpdate("synthetic", "stop-1", ReportTime(1700000000, 123456789),
                                  2, money, money, 2, UID, "TEST", "TEST", 2)
        wire = stoporders_pb2.StopOrder(stop_order_id="stop-1", instrument_uid=UID,
                                        direction=2, exchange_order_type=1, status=2,
                                        price={"units": 10, "currency": "rub"},
                                        stop_price={"units": 10, "currency": "rub"})
        wire.create_date.seconds = 1700000000
        wire.create_date.nanos = 123456789
        row = map_stop_orders([wire], "synthetic")[0]
        flags = dict(comparable_prices=True, comparable_creation_time=True)
        self.assertEqual(compare_stop_event(event, row, **flags).status, S.EQUAL_OBSERVED_FIELDS)
        changed = replace(row, price=OrderMoney(Decimal("10"), "usd"), create_date_nanos=123456788)
        self.assertEqual(compare_stop_event(event, changed, **flags).different_fields,
                         ("price", "creation_time"))
        self.assertEqual(compare_stop_event(event, changed).status, S.EQUAL_OBSERVED_FIELDS)
        legacy = replace(row, missing_message_fields=None)
        self.assertEqual(compare_stop_event(event, legacy, **flags).unavailable_fields,
                         ("price", "stop_price", "creation_time"))
        wire.ClearField("price")
        self.assertEqual(compare_stop_event(event, map_stop_orders([wire], "synthetic")[0],
                                           **flags).unavailable_fields, ("price",))

    def test_trade_pieces_lots_and_missing_evidence(self):
        wire = orders_pb2.OrderState(
            order_id="exchange-1", order_request_id=REQ, instrument_uid=UID,
            direction=1, lots_requested=3, lots_executed=2, execution_report_status=5,
            stages=[orders_pb2.OrderStage(trade_id="trade-1", quantity=2,
                    price={"units": 100, "currency": "rub"})])
        snapshot = map_order(wire, "synthetic")
        instrument = CashInstrument(UID, CashAsset.SHARE, "rub", 10, Decimal("0.01"))
        event = AccountTrades("synthetic", "exchange-1", None, 1, "figi", UID,
                              (AccountTrade("trade-1", None, Decimal("100"), 20),))
        result = compare_trade_event(event, snapshot, instrument)
        self.assertEqual(result.status, S.EQUAL_OBSERVED_FIELDS)
        absent = replace(snapshot, fills=(replace(snapshot.fills[0], missing_message_fields=("price",)),))
        self.assertEqual(compare_trade_event(event, absent, instrument).status, S.INSUFFICIENT_FIELDS)
        legacy = replace(snapshot, fills=(replace(snapshot.fills[0], missing_message_fields=None),))
        self.assertEqual(compare_trade_event(event, legacy, instrument).status, S.INSUFFICIENT_FIELDS)
        wrong = replace(event, trades=(replace(event.trades[0], quantity_pieces=2),))
        result = compare_trade_event(wrong, snapshot, instrument)
        self.assertEqual(result.trades[0].comparison.different_fields, ("quantity_pieces",))
        unknown = replace(event, reported_order_id="internal")
        self.assertEqual(compare_trade_event(unknown, snapshot, instrument).status, S.INSUFFICIENT_FIELDS)
        missing = replace(event, trades=(replace(event.trades[0], trade_id="absent"),))
        self.assertEqual(compare_trade_event(missing, snapshot, instrument).status, S.INSUFFICIENT_FIELDS)
        duplicate = replace(event, trades=event.trades * 2)
        self.assertEqual(compare_trade_event(duplicate, snapshot, instrument).status, S.IDENTITY_CONFLICT)
        self.assertEqual(compare_trade_event(replace(event, account_id="other"), snapshot, instrument).status,
                         S.IDENTITY_CONFLICT)

    def test_unknown_order_enums_are_not_evidence(self):
        event, snapshot = order_event(), order_snapshot()
        for field in ("status", "direction"):
            for value in (0, 99):
                result = compare_order_event(replace(event, **{field: value}),
                                             replace(snapshot, **{field: value}))
                self.assertEqual(result.status, S.INSUFFICIENT_FIELDS)
                self.assertIn(field, result.unavailable_fields)

    def test_explicit_types(self):
        with self.assertRaises(ValueError):
            compare_order_event({}, order_snapshot())
        with self.assertRaises(ValueError):
            compare_stop_event(None, None)


if __name__ == "__main__":
    unittest.main()
