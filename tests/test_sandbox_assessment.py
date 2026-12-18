from dataclasses import replace
from decimal import Decimal
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from tinvest_devkit.offline_execution import Kind, OrderIntent, Side, TimeInForce
from tinvest_devkit.sandbox_assessment import Effect as E, assess_command, inspect_uncertain_command
from tinvest_devkit.sandbox_command_journal import CommandState
from tinvest_devkit.sandbox_command_journal import CommandKind as K, SandboxCommand
from tinvest_devkit.sandbox_observation import OrderStatus as S, SandboxObservation

INTENT = OrderIntent("00000000-0000-0000-0000-000000000001",
                     "00000000-0000-0000-0000-000000000002", "synthetic",
                     "00000000-0000-0000-0000-000000000003", Side.BUY, Kind.LIMIT,
                     3, Decimal("100"), TimeInForce.DAY)
NEW = SandboxObservation("synthetic", INTENT.request_id, "exchange-1", INTENT.instrument_uid,
                         Side.BUY, 3, 0, S.NEW)
SUBMIT = SandboxCommand(K.SUBMIT, INTENT.request_id, "synthetic", intent=INTENT)
CANCEL = SandboxCommand(K.CANCEL, "00000000-0000-0000-0000-000000000004", "synthetic", "exchange-1")
NEW_INTENT = replace(INTENT, intent_id="00000000-0000-0000-0000-000000000005",
                     request_id="00000000-0000-0000-0000-000000000006")
REPLACE = SandboxCommand(K.REPLACE, NEW_INTENT.request_id, "synthetic", "exchange-1", NEW_INTENT)


class AssessmentTests(unittest.TestCase):
    def test_submit_requires_correlated_observation(self):
        self.assertEqual(assess_command(SUBMIT).effect, E.INCONCLUSIVE)
        self.assertEqual(assess_command(SUBMIT, current=NEW).effect, E.ORDER_OBSERVED)
        self.assertEqual(assess_command(SUBMIT, current=replace(NEW, account_id="other")).effect, E.CONFLICT)
        rejected = replace(NEW, status=S.REJECTED)
        self.assertEqual(assess_command(SUBMIT, current=rejected).effect, E.ORDER_OBSERVED)

    def test_cancel_does_not_infer_rejection(self):
        for current in (None, NEW, replace(NEW, status=S.FILLED, filled_lots=3)):
            self.assertEqual(assess_command(CANCEL, original=INTENT, prior=NEW,
                                            current=current).effect, E.INCONCLUSIVE)
        cancelled = replace(NEW, status=S.CANCELLED, filled_lots=1)
        self.assertEqual(assess_command(CANCEL, original=INTENT, prior=NEW,
                                        current=cancelled).effect, E.CANCELLATION_OBSERVED)
        self.assertEqual(assess_command(CANCEL, original=INTENT,
                                        current=replace(NEW, exchange_order_id="other")).effect, E.CONFLICT)

    def test_replace_requires_both_observations(self):
        old = replace(NEW, status=S.CANCELLED)
        new = replace(NEW, request_id=NEW_INTENT.request_id, exchange_order_id="exchange-2")
        self.assertEqual(assess_command(REPLACE, original=INTENT, current=old).effect, E.INCONCLUSIVE)
        self.assertEqual(assess_command(REPLACE, original=INTENT, current=NEW,
                                        replacement=new).effect, E.INCONCLUSIVE)
        self.assertEqual(assess_command(REPLACE, original=INTENT, current=old,
                                        replacement=new).effect, E.REPLACEMENT_OBSERVED)
        self.assertEqual(assess_command(REPLACE, original=INTENT, current=old,
                                        replacement=replace(new, status=S.REJECTED)).effect, E.INCONCLUSIVE)
        self.assertEqual(assess_command(REPLACE, original=INTENT, current=old,
                                        replacement=replace(new, exchange_order_id="exchange-1")).effect, E.CONFLICT)

    def test_read_only_inspection(self):
        client = Mock()
        journal = Mock()
        journal.get.return_value = SimpleNamespace(state=CommandState.UNKNOWN)
        client.get_order_state.side_effect = [replace(NEW, status=S.CANCELLED),
            replace(NEW, request_id=NEW_INTENT.request_id, exchange_order_id="exchange-2")]
        result = inspect_uncertain_command(client, journal, REPLACE, original=INTENT, prior=NEW)
        self.assertEqual(result.assessment.effect, E.REPLACEMENT_OBSERVED)
        self.assertEqual(client.get_order_state.call_count, 2)
        journal.record_result.assert_not_called()
        journal.claim.assert_not_called()

    def test_unavailable_and_invalid_inspection(self):
        client = Mock()
        journal = Mock()
        journal.get.return_value = SimpleNamespace(state=CommandState.DISPATCHED)
        client.get_order_state.side_effect = RuntimeError("unavailable")
        result = inspect_uncertain_command(client, journal, SUBMIT)
        self.assertEqual((result.assessment.effect, result.unavailable), (E.INCONCLUSIVE, ("current",)))
        client.reset_mock()
        journal.get.return_value = SimpleNamespace(state=CommandState.PREPARED)
        with self.assertRaises(ValueError):
            inspect_uncertain_command(client, journal, SUBMIT)
        client.get_order_state.assert_not_called()
        journal.get.return_value = SimpleNamespace(state=CommandState.UNKNOWN)
        client.get_order_state.side_effect = ValueError("identity")
        self.assertEqual(inspect_uncertain_command(client, journal, SUBMIT).assessment.effect, E.CONFLICT)

    def test_regression_and_invalid_context(self):
        partial = replace(NEW, status=S.PARTIAL, filled_lots=1)
        self.assertEqual(assess_command(CANCEL, original=INTENT, prior=partial, current=NEW).effect, E.CONFLICT)
        with self.assertRaises(ValueError):
            assess_command(CANCEL)
        with self.assertRaises(ValueError):
            assess_command(SUBMIT, original=INTENT)
        with self.assertRaises(ValueError):
            assess_command(CANCEL, original=INTENT, replacement=NEW)


if __name__ == "__main__":
    unittest.main()
