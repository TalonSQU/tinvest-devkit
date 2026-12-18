from dataclasses import replace
from decimal import Decimal
import unittest

from tinvest_devkit.offline_execution import Kind, OrderIntent, Side, TimeInForce
from tinvest_devkit.sandbox_observation import OrderStatus as S, SandboxObservation, reconcile_order

INTENT = OrderIntent("00000000-0000-0000-0000-000000000001",
                     "00000000-0000-0000-0000-000000000002", "test-account",
                     "00000000-0000-0000-0000-000000000003", Side.BUY,
                     Kind.LIMIT, 5, Decimal("100"), TimeInForce.DAY)
NEW = SandboxObservation(INTENT.account_id, INTENT.request_id, "exchange-1",
                         INTENT.instrument_uid, Side.BUY, 5, 0, S.NEW)


class SandboxObservationTests(unittest.TestCase):
    def test_progression_and_missing_evidence(self):
        partial = replace(NEW, status=S.PARTIAL, filled_lots=2)
        filled = replace(NEW, status=S.FILLED, filled_lots=5)
        self.assertEqual(reconcile_order(INTENT, NEW), NEW)
        self.assertEqual(reconcile_order(INTENT, partial, NEW), partial)
        self.assertIsNone(reconcile_order(INTENT, None, partial))
        self.assertEqual(reconcile_order(INTENT, filled, partial), filled)
        self.assertEqual(reconcile_order(INTENT, filled, filled), filled)

    def test_scope_mismatch(self):
        for changes in ({"account_id": "other"},
                        {"request_id": "00000000-0000-0000-0000-000000000004"},
                        {"instrument_uid": "00000000-0000-0000-0000-000000000004"},
                        {"side": Side.SELL}, {"quantity_lots": 6}):
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, "match intent"):
                reconcile_order(INTENT, replace(NEW, **changes))

    def test_invalid_status_quantity(self):
        for status, filled in ((S.NEW, 1), (S.REJECTED, 1), (S.PARTIAL, 0), (S.PARTIAL, 5),
                               (S.FILLED, 4), (S.CANCELLED, 5), (S.NEW, -1), (S.NEW, True)):
            with self.subTest(status=status, filled=filled), self.assertRaises(ValueError):
                replace(NEW, status=status, filled_lots=filled)

    def test_regression_and_terminal_conflict(self):
        partial = replace(NEW, status=S.PARTIAL, filled_lots=2)
        cancelled = replace(partial, status=S.CANCELLED)
        self.assertEqual(reconcile_order(INTENT, cancelled, partial), cancelled)
        with self.assertRaisesRegex(ValueError, "regressed"):
            reconcile_order(INTENT, NEW, partial)
        with self.assertRaisesRegex(ValueError, "terminal"):
            reconcile_order(INTENT, replace(partial, status=S.FILLED, filled_lots=5), cancelled)
        with self.assertRaisesRegex(ValueError, "ID changed"):
            reconcile_order(INTENT, replace(NEW, exchange_order_id="other"), NEW)

    def test_invalid_observation(self):
        for changes in ({"exchange_order_id": ""}, {"status": "NEW"}, {"side": "BUY"},
                        {"request_id": "bad"}, {"filled_lots": 6}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                replace(NEW, **changes)

    def test_no_implicit_types(self):
        with self.assertRaises(ValueError):
            reconcile_order(None, None)
        with self.assertRaises(ValueError):
            reconcile_order(INTENT, {})


if __name__ == "__main__":
    unittest.main()
