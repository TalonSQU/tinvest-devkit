from dataclasses import replace
from decimal import Decimal
from unittest.mock import MagicMock, Mock, patch
from pathlib import Path
import tempfile
import unittest

from t_tech.invest.grpc import orders_pb2, stoporders_pb2

from tinvest_devkit.offline_execution import Kind, OrderIntent, Side, TimeInForce
from tinvest_devkit.order_reads import OrderIdKind
from tinvest_devkit.sandbox_adapter import (
    SandboxOutcomeUnknown, _SandboxClient, open_sandbox_client,
)
from tinvest_devkit.sandbox_command_journal import (
    CommandKind as K, CommandState as S, SandboxCommand, open_sandbox_command_journal,
)
from tinvest_devkit.sandbox_observation import OrderStatus, SandboxObservation
from tinvest_devkit.sandbox_stops import (SandboxStopCommand, StopCommandKind as SK,
                                         StopExpiry, StopIntent, StopKind)

UID = "00000000-0000-0000-0000-000000000003"
REQ = "00000000-0000-0000-0000-000000000002"
INTENT = OrderIntent("00000000-0000-0000-0000-000000000001", REQ, "synthetic",
                     UID, Side.BUY, Kind.LIMIT, 3, Decimal("100.123456789"), TimeInForce.DAY)
SUBMIT = SandboxCommand(K.SUBMIT, REQ, "synthetic", intent=INTENT)
TARGET = SandboxObservation("synthetic", REQ, "exchange-1", UID, Side.BUY, 3, 0, OrderStatus.NEW)


class SandboxAdapterTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "commands.sqlite"
        self.stub = Mock()
        self.client = _SandboxClient(self.stub, (("authorization", "Bearer synthetic"),), 2)

    def test_submit_once_and_exact_wire(self):
        self.stub.PostSandboxOrder.return_value = orders_pb2.PostOrderResponse(
            order_id="exchange-1", order_request_id=REQ)
        with open_sandbox_command_journal(self.path) as journal:
            self.client.execute(SUBMIT, journal, approved_digest=SUBMIT.digest)
            self.assertEqual(journal.get(SUBMIT).state, S.ACKNOWLEDGED)
            with self.assertRaises(SandboxOutcomeUnknown):
                self.client.execute(SUBMIT, journal, approved_digest=SUBMIT.digest)
        self.stub.PostSandboxOrder.assert_called_once()
        request = self.stub.PostSandboxOrder.call_args.args[0]
        self.assertEqual((request.account_id, request.order_id, request.instrument_id),
                         ("synthetic", REQ, UID))
        self.assertEqual((request.price.units, request.price.nano, request.quantity), (100, 123456789, 3))
        self.assertEqual(request.time_in_force, 1)
        self.assertEqual(self.stub.PostSandboxOrder.call_args.kwargs["timeout"], 2)

    def test_timeout_and_mismatched_response_are_unknown(self):
        self.stub.PostSandboxOrder.side_effect = TimeoutError()
        with open_sandbox_command_journal(self.path) as journal:
            with self.assertRaises(SandboxOutcomeUnknown):
                self.client.execute(SUBMIT, journal, approved_digest=SUBMIT.digest)
            self.assertEqual(journal.get(SUBMIT).state, S.UNKNOWN)
            with self.assertRaises(SandboxOutcomeUnknown):
                self.client.execute(SUBMIT, journal, approved_digest=SUBMIT.digest)
        self.stub.PostSandboxOrder.assert_called_once()
        self.stub.PostSandboxOrder.side_effect = None
        self.stub.PostSandboxOrder.return_value = orders_pb2.PostOrderResponse(order_id="wrong")
        other = replace(SUBMIT, request_id="00000000-0000-0000-0000-000000000004",
                        intent=replace(INTENT, request_id="00000000-0000-0000-0000-000000000004"))
        with open_sandbox_command_journal(self.path) as journal:
            with self.assertRaises(SandboxOutcomeUnknown):
                self.client.execute(other, journal, approved_digest=other.digest)
            self.assertEqual(journal.get(other).state, S.UNKNOWN)

    def test_cancel_replace_and_validation(self):
        cancel = SandboxCommand(K.CANCEL, "00000000-0000-0000-0000-000000000005",
                                "synthetic", "exchange-1")
        response = orders_pb2.CancelOrderResponse()
        response.time.seconds = 1
        self.stub.CancelSandboxOrder.return_value = response
        new = replace(INTENT, intent_id="00000000-0000-0000-0000-000000000006",
                      request_id="00000000-0000-0000-0000-000000000007", limit_price=Decimal("101"))
        command = SandboxCommand(K.REPLACE, new.request_id, "synthetic", "exchange-1", new)
        self.stub.ReplaceSandboxOrder.return_value = orders_pb2.PostOrderResponse(
            order_id="exchange-2", order_request_id=new.request_id)
        with open_sandbox_command_journal(self.path) as journal:
            with self.assertRaises(ValueError):
                self.client.execute(cancel, journal, approved_digest=cancel.digest)
            with self.assertRaises(ValueError):
                self.client.execute(cancel, journal, approved_digest="wrong", target=TARGET)
            self.assertIsNone(journal.get(cancel))
            self.client.execute(cancel, journal, approved_digest=cancel.digest, target=TARGET)
            with self.assertRaises(ValueError):
                self.client.execute(command, journal, approved_digest=command.digest,
                                    target=replace(TARGET, status=OrderStatus.PARTIAL, filled_lots=1),
                                    original=INTENT)
            self.client.execute(command, journal, approved_digest=command.digest, target=TARGET, original=INTENT)
        self.assertEqual(self.stub.CancelSandboxOrder.call_args.args[0].order_id_type, 1)
        request = self.stub.ReplaceSandboxOrder.call_args.args[0]
        self.assertEqual((request.idempotency_key, request.price.units), (new.request_id, 101))

    def test_state_identity_and_status(self):
        self.stub.GetSandboxOrderState.return_value = orders_pb2.OrderState(
            order_id="exchange-1", order_request_id=REQ, instrument_uid=UID,
            direction=1, lots_requested=3, lots_executed=1, execution_report_status=5)
        observed = self.client.get_order_state("synthetic", REQ, id_kind=OrderIdKind.REQUEST)
        self.assertEqual((observed.status, observed.filled_lots), (OrderStatus.PARTIAL, 1))
        with self.assertRaises(ValueError):
            self.client.get_order_state("synthetic", "other", id_kind=OrderIdKind.EXCHANGE)
        with self.assertRaises(ValueError):
            self.client.get_order_state("synthetic", REQ, id_kind=2)

    def test_stop_submit_cancel_and_query(self):
        intent = StopIntent("00000000-0000-0000-0000-000000000008",
                            "00000000-0000-0000-0000-000000000009", "synthetic", UID,
                            Side.SELL, 3, StopKind.STOP_LIMIT, Decimal("99"),
                            StopExpiry.GOOD_TILL_CANCEL, limit_price=Decimal("98.5"))
        submit = SandboxStopCommand(SK.SUBMIT, intent.request_id, "synthetic", intent=intent)
        self.stub.PostSandboxStopOrder.return_value = stoporders_pb2.PostStopOrderResponse(
            stop_order_id="stop-1", order_request_id=intent.request_id)
        row = stoporders_pb2.StopOrder(stop_order_id="stop-1", status=2)
        cancel = SandboxStopCommand(SK.CANCEL, "00000000-0000-0000-0000-000000000010",
                                    "synthetic", "stop-1")
        response = stoporders_pb2.CancelStopOrderResponse()
        response.time.seconds = 1
        self.stub.CancelSandboxStopOrder.return_value = response
        self.stub.GetSandboxStopOrders.return_value = stoporders_pb2.GetStopOrdersResponse(stop_orders=[row])
        with open_sandbox_command_journal(self.path) as journal:
            self.client.execute_stop(submit, journal, approved_digest=submit.digest)
            self.assertEqual(journal.get(submit).state, S.ACKNOWLEDGED)
            with self.assertRaises(SandboxOutcomeUnknown):
                self.client.execute_stop(submit, journal, approved_digest=submit.digest)
            result = self.client.get_stop_orders("synthetic", status=2)
            target = self.client.active_stop_target("synthetic", result.stop_orders[0])
            self.client.execute_stop(cancel, journal, approved_digest=cancel.digest, target=target)
            self.assertEqual(journal.get(cancel).state, S.ACKNOWLEDGED)
        request = self.stub.PostSandboxStopOrder.call_args.args[0]
        self.assertEqual((request.stop_order_type, request.stop_price.units, request.price.nano),
                         (3, 99, 500000000))
        self.stub.PostSandboxStopOrder.assert_called_once()
        self.assertEqual(self.stub.CancelSandboxStopOrder.call_args.args[0].stop_order_id, "stop-1")
        with self.assertRaises(ValueError):
            self.client.active_stop_target("synthetic", stoporders_pb2.StopOrder(stop_order_id="stop-1", status=4))
        with self.assertRaises(ValueError):
            self.client.get_stop_orders("synthetic", status=0)
        with self.assertRaises(ValueError):
            self.client.get_stop_orders("synthetic", status=4)
        with self.assertRaises(ValueError):
            self.client.get_stop_orders("synthetic", status=4, from_seconds=1, to_seconds=40 * 86400)
        self.client.get_stop_orders("synthetic", status=4, from_seconds=1, to_seconds=100)
        query = self.stub.GetSandboxStopOrders.call_args.args[0]
        self.assertEqual((getattr(query, "from").seconds, query.to.seconds), (1, 100))

    def test_stop_timeout_is_not_retried(self):
        intent = StopIntent("00000000-0000-0000-0000-000000000008",
                            "00000000-0000-0000-0000-000000000009", "synthetic", UID,
                            Side.SELL, 1, StopKind.STOP_LOSS, Decimal("99"), StopExpiry.GOOD_TILL_CANCEL)
        command = SandboxStopCommand(SK.SUBMIT, intent.request_id, "synthetic", intent=intent)
        self.stub.PostSandboxStopOrder.side_effect = TimeoutError()
        with open_sandbox_command_journal(self.path) as journal:
            for _ in range(2):
                with self.assertRaises(SandboxOutcomeUnknown):
                    self.client.execute_stop(command, journal, approved_digest=command.digest)
            self.assertEqual(journal.get(command).state, S.UNKNOWN)
        self.stub.PostSandboxStopOrder.assert_called_once()

    def test_opt_in_and_fixed_tls_endpoint(self):
        with patch("tinvest_devkit.sandbox_adapter.grpc.secure_channel") as channel:
            with self.assertRaises(ValueError):
                with open_sandbox_client(token="synthetic"):
                    pass
            with self.assertRaises(ValueError):
                with open_sandbox_client(token="bad token", enabled=True):
                    pass
            with self.assertRaises(ValueError):
                with open_sandbox_client(token="synthetic", enabled=True, timeout=float("inf")):
                    pass
            channel.assert_not_called()
            with patch("tinvest_devkit.sandbox_adapter.grpc.ssl_channel_credentials") as credentials, \
                 patch("tinvest_devkit.sandbox_adapter.sandbox_pb2_grpc.SandboxServiceStub"):
                with open_sandbox_client(token="synthetic", enabled=True):
                    pass
                self.assertTrue(credentials.call_args.kwargs["root_certificates"])
            self.assertEqual(channel.call_args.args[0], "sandbox-invest-public-api.tbank.ru:443")
            self.assertEqual(channel.call_args.kwargs["options"], [("grpc.enable_retries", 0)])


if __name__ == "__main__":
    unittest.main()
