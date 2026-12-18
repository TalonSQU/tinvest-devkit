from dataclasses import replace
from decimal import Decimal
import unittest

from tinvest_devkit.offline_execution import Side
from tinvest_devkit.sandbox_stops import (
    SandboxStopCommand, SandboxStopTarget, StopCommandKind as C, StopExpiry as E,
    StopIntent, StopKind as K,
)

INTENT = StopIntent("00000000-0000-0000-0000-000000000001",
                    "00000000-0000-0000-0000-000000000002", "synthetic",
                    "00000000-0000-0000-0000-000000000003", Side.SELL, 2,
                    K.STOP_LIMIT, Decimal("99"), E.GOOD_TILL_CANCEL, limit_price=Decimal("98"))


class StopIntentTests(unittest.TestCase):
    def test_supported_kinds_and_expiry(self):
        for kind in (K.STOP_LOSS, K.TAKE_PROFIT):
            self.assertIsNone(replace(INTENT, kind=kind, limit_price=None).limit_price)
        dated = replace(INTENT, expiry=E.GOOD_TILL_DATE, expires_at_seconds=2000000000)
        self.assertEqual(dated.expires_at_seconds, 2000000000)

    def test_invalid_inputs(self):
        for changes in ({"stop_price": Decimal("NaN")}, {"limit_price": None}, {"quantity_lots": True},
                        {"kind": K.STOP_LOSS}, {"expiry": E.GOOD_TILL_DATE},
                        {"expires_at_seconds": 1}, {"side": "SELL"}, {"request_id": "bad"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                replace(INTENT, **changes)

    def test_command_identity_and_target(self):
        command = SandboxStopCommand(C.SUBMIT, INTENT.request_id, INTENT.account_id, intent=INTENT)
        self.assertEqual(command.digest, replace(command).digest)
        self.assertNotEqual(command.digest, replace(command, intent=replace(INTENT, quantity_lots=3)).digest)
        with self.assertRaises(ValueError):
            replace(command, account_id="other")
        with self.assertRaises(ValueError):
            SandboxStopCommand(C.CANCEL, INTENT.request_id, "synthetic", "stop-1", INTENT)
        with self.assertRaises(ValueError):
            SandboxStopTarget("synthetic", "stop-1", 1)


if __name__ == "__main__":
    unittest.main()
