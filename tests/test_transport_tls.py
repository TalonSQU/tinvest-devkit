"""Synthetic TLS tests with the actual pinned SDK channel factory.

Only loopback targets and temporary test trust roots; no broker or real tokens.
"""
from concurrent.futures import ThreadPoolExecutor
from importlib.resources import files
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

import grpc
import pytest
from t_tech.invest import channels as sdk_channels
from t_tech.invest.exceptions import RequestError
from t_tech.invest.grpc import users_pb2

from tinvest_devkit import _transport
from tinvest_devkit.client import TInvestReadClient
from tinvest_devkit.config import Settings
from tools.synthetic_tls import CERT_ENV, generate, validate_directory


@pytest.fixture(scope="module")
def certificates():
    prepared = os.environ.get(CERT_ENV)
    if prepared is not None:
        yield validate_directory(Path(prepared))
        return
    if not shutil.which("openssl"):
        if os.environ.get("GITHUB_ACTIONS") == "true":
            pytest.fail("OpenSSL required for CI TLS integration tests")
        pytest.skip("OpenSSL executable required for synthetic TLS tests")
    with TemporaryDirectory(prefix="tdk-synthetic-tls-") as directory:
        yield generate(Path(directory) / "certs")


@pytest.mark.parametrize("leaf,trust,accepted", [
    ("good", "trusted", True),
    ("good", "untrusted", False),
    ("wrong", "trusted", False),
], ids=["trusted", "untrusted", "wrong-san"])
def test_sdk_tls_certificate_validation(certificates, tmp_path, monkeypatch,
                                        leaf, trust, accepted):
    calls, opened = [], []
    original_secure = grpc.secure_channel
    token = "synthetic-tls-token"

    def respond(request, context):
        calls.append((dict(context.invocation_metadata()), context.auth_context()))
        response = users_pb2.GetAccountsResponse()
        response.accounts.add(id="synthetic-tls", name="Synthetic", type=1, status=2)
        return response

    trust_root = tmp_path / "RussianTrustedRootCA.pem"
    trust_root.write_bytes((certificates / f"{trust}.pem").read_bytes())

    def test_resources(package):
        assert package == "t_tech.invest.certs"
        return tmp_path

    monkeypatch.setattr(sdk_channels, "files", test_resources)
    monkeypatch.setenv("SSL_TBANK_VERIFY", "true")

    with ThreadPoolExecutor(max_workers=1) as pool:
        server = grpc.server(pool)
        service = users_pb2.DESCRIPTOR.services_by_name["UsersService"]
        handler = grpc.unary_unary_rpc_method_handler(
            respond, request_deserializer=users_pb2.GetAccountsRequest.FromString,
            response_serializer=users_pb2.GetAccountsResponse.SerializeToString,
        )
        server.add_generic_rpc_handlers((
            grpc.method_handlers_generic_handler(service.full_name, {"GetAccounts": handler}),
        ))
        credentials = grpc.ssl_server_credentials([(
            (certificates / f"{leaf}.key").read_bytes(),
            (certificates / f"{leaf}.pem").read_bytes(),
        )])
        port = server.add_secure_port("127.0.0.1:0", credentials)
        assert port
        target = f"127.0.0.1:{port}"

        def guarded_secure(address, creds, options=None, compression=None):
            assert address == target
            options = list(options or ())
            assert ("grpc.enable_retries", 0) in options
            assert not any(key in {"grpc.ssl_target_name_override", "grpc.default_authority"}
                           for key, _ in options)
            # Test-only direct loopback routing, never change TLS verification.
            channel = original_secure(address, creds,
                                      [*options, ("grpc.enable_http_proxy", 0)], compression)
            opened.append(channel)
            return channel

        def local_factory(*, options):
            return sdk_channels.create_channel(target=target, options=options)

        def forbid_insecure(*args, **kwargs):
            pytest.fail("insecure client channel forbidden")

        monkeypatch.setattr(grpc, "secure_channel", guarded_secure)
        monkeypatch.setattr(grpc, "insecure_channel", forbid_insecure)
        monkeypatch.setattr(_transport, "create_channel", local_factory)
        server.start()
        try:
            client = TInvestReadClient(Settings(token=token, account_id=None),
                                       retry_attempts=1, rpc_timeout_seconds=5.0)
            if accepted:
                accounts = client.get_accounts()
                assert [account.account_id for account in accounts] == ["synthetic-tls"]
                assert len(calls) == 1
                metadata, auth = calls[0]
                assert metadata["authorization"] == f"Bearer {token}"
                assert b"ssl" in auth["transport_security_type"]
            else:
                with pytest.raises(RequestError) as error:
                    client.get_accounts()
                assert error.value.code == grpc.StatusCode.UNAVAILABLE
                assert calls == []
            assert len(opened) == 1
            with pytest.raises(ValueError):
                opened[0].unary_unary("/unused")(b"", timeout=0.1)
        finally:
            for channel in opened:
                channel.close()
            assert server.stop(0).wait(timeout=5)


def test_sdk_default_trust_bundle_passed_without_network(monkeypatch):
    expected = files("t_tech.invest.certs").joinpath("RussianTrustedRootCA.pem").read_bytes()
    assert expected
    observed = {}
    sentinel = object()

    def capture_credentials(*, root_certificates):
        observed["root"] = root_certificates
        return sentinel

    def capture_channel(target, credentials, options, compression):
        observed["target"] = target
        observed["credentials"] = credentials
        observed["options"] = options
        return sentinel

    monkeypatch.delenv("SSL_TBANK_VERIFY", raising=False)
    monkeypatch.setattr(grpc, "ssl_channel_credentials", capture_credentials)
    monkeypatch.setattr(grpc, "secure_channel", capture_channel)
    assert sdk_channels.create_channel(options=[("grpc.enable_retries", 0)]) is sentinel
    assert observed["root"] == expected
    assert observed["credentials"] is sentinel
    assert observed["target"] == sdk_channels.INVEST_GRPC_API
    assert ("grpc.enable_retries", 0) in observed["options"]


@pytest.mark.parametrize("leaf,trust,accepted", [
    ("good", "trusted", True),
    ("good", "untrusted", False),
    ("wrong", "trusted", False),
], ids=["trusted", "untrusted", "wrong-san"])
@pytest.mark.parametrize("kind", ["minute", "trade"])
def test_history_https_certificate_validation(certificates, monkeypatch, leaf, trust, accepted, kind):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    import io
    import ssl
    from threading import Thread
    import zipfile
    from tinvest_devkit import history_download as download

    uid = "e6123145-9665-43e0-8413-cd61b8aa9b13"
    token = "synthetic-history-token"
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        archive.writestr("day.csv", f"{uid};2025-01-02T04:00:00Z;1;2;2;1;10;\n")
    body = stream.getvalue() if kind == "minute" else (
        "TRADE_TS,TICKER_CC,DIRECTION,PRICE,QUANTITY,TRADE_SOURCE,INSTRUMENT_UID\n"
        f"2025-01-02T04:00:00Z,TEST_TQBR,BUY,1,2,EXCHANGE,{uid}\n").encode()
    from datetime import date
    def opener():
        if kind == "minute":
            return download.download_minute_archive(uid, 2025, token=token)
        return download.download_trade_archive("TEST_TQBR", date(2025, 1, 2), expected_uid=uid)
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            requests.append((self.path, self.headers["Authorization"]))
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_context.minimum_version = ssl.TLSVersion.TLSv1_2
    server_context.load_cert_chain(certificates / f"{leaf}.pem", certificates / f"{leaf}.key")
    server.socket = server_context.wrap_socket(server.socket, server_side=True)
    thread = Thread(target=server.serve_forever, daemon=True)
    # Route only this test to loopback. Keep the actual HTTPSConnection class:
    # older CPython versions resolve it by name in super().
    def test_trust(context, purpose=ssl.Purpose.SERVER_AUTH):
        assert purpose == ssl.Purpose.SERVER_AUTH
        assert context.check_hostname and context.verify_mode == ssl.CERT_REQUIRED
        context.load_verify_locations(cafile=str(certificates / f"{trust}.pem"))

    monkeypatch.setattr(download, "HOST", f"127.0.0.1:{server.server_port}")
    monkeypatch.setattr(ssl.SSLContext, "load_default_certs", test_trust)
    thread.start()
    try:
        if accepted:
            try:
                with opener() as receipt:
                    assert receipt.row_count == 1
            except download.HistoryDownloadError as error:
                cause = error.__context__
                # This is a synthetic loopback fixture; report only diagnostic codes.
                pytest.fail(f"synthetic HTTPS failed: {type(cause).__name__}; "
                            f"verify={getattr(cause, 'verify_code', None)}; "
                            f"reason={getattr(cause, 'reason', None)}; "
                            f"errno={getattr(cause, 'errno', None)}; "
                            f"winerror={getattr(cause, 'winerror', None)}; "
                            f"requests={len(requests)}; {ssl.OPENSSL_VERSION}")
            expected = (f"/history-data?instrument_id={uid}&year=2025", f"Bearer {token}") if kind == "minute" else (
                "/history-trades/2025-01-02?instrumentId=TEST_TQBR", None)
            assert requests == [expected]
        else:
            with pytest.raises(download.HistoryDownloadError) as error:
                with opener():
                    pytest.fail("failed TLS handshake must not yield")
            cause = error.value.__context__
            assert isinstance(cause, ssl.SSLCertVerificationError)
            assert cause.verify_code > 0
            assert requests == []
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
        assert not thread.is_alive()


@pytest.mark.parametrize("leaf,trust,accepted", [
    ("good", "trusted", True), ("good", "untrusted", False), ("wrong", "trusted", False),
], ids=["trusted", "untrusted", "wrong-san"])
@pytest.mark.parametrize("kind", ["market", "account-order", "account-trade"])
def test_market_stream_tls_validation(certificates, tmp_path, monkeypatch, leaf, trust, accepted, kind):
    from t_tech.invest.grpc import marketdata_pb2 as pb
    from tinvest_devkit.market_stream import MarketStreamError, PriceStreamReady, open_last_price_stream
    from t_tech.invest.grpc import orders_pb2 as orders
    from tinvest_devkit.account_stream import AccountStreamReady, open_account_order_stream, open_account_trade_stream

    calls = []
    original = grpc.secure_channel
    (tmp_path / "RussianTrustedRootCA.pem").write_bytes((certificates / f"{trust}.pem").read_bytes())
    monkeypatch.setattr(sdk_channels, "files", lambda package: tmp_path)
    monkeypatch.setenv("SSL_TBANK_VERIFY", "true")

    if kind == "market":
        service = pb.DESCRIPTOR.services_by_name["MarketDataStreamService"]
        method = "MarketDataServerSideStream"
        request_type, response_type = pb.MarketDataServerSideStreamRequest, pb.MarketDataResponse
        opener = lambda: open_last_price_stream(Settings(token="synthetic-stream-token"), ("uid",), duration_seconds=5)
        ready_type = PriceStreamReady
    else:
        service = orders.DESCRIPTOR.services_by_name["OrdersStreamService"]
        if kind == "account-order":
            method = "OrderStateStream"
            request_type, response_type = orders.OrderStateStreamRequest, orders.OrderStateStreamResponse
            open_account = open_account_order_stream
        else:
            method = "TradesStream"
            request_type, response_type = orders.TradesStreamRequest, orders.TradesStreamResponse
            open_account = open_account_trade_stream
        opener = lambda: open_account(Settings(token="synthetic-stream-token"), "account", duration_seconds=5)
        ready_type = AccountStreamReady

    def respond(request, context):
        calls.append((dict(context.invocation_metadata()), context.auth_context()))
        response = response_type()
        if kind == "market":
            response.subscribe_last_price_response.last_price_subscriptions.add(
                instrument_uid="uid", stream_id="stream", subscription_id="sub",
                subscription_status=1, subscription_action=1)
        else:
            assert list(request.accounts) == ["account"]
            response.subscription.accounts.append("account")
            response.subscription.status = 1
            response.subscription.stream_id = "stream"
            response.subscription.tracking_id = "tracking"
        yield response

    with ThreadPoolExecutor(max_workers=1) as pool:
        server = grpc.server(pool)
        server.add_generic_rpc_handlers((grpc.method_handlers_generic_handler(service.full_name, {
            method: grpc.unary_stream_rpc_method_handler(
                respond, request_deserializer=request_type.FromString,
                response_serializer=response_type.SerializeToString)}),))
        credentials = grpc.ssl_server_credentials([(
            (certificates / f"{leaf}.key").read_bytes(), (certificates / f"{leaf}.pem").read_bytes())])
        port = server.add_secure_port("127.0.0.1:0", credentials)
        assert port
        target = f"127.0.0.1:{port}"
        def guarded(address, creds, options=None, compression=None):
            assert address == target
            options = list(options or ())
            assert ("grpc.enable_retries", 0) in options
            assert not any(key in {"grpc.ssl_target_name_override", "grpc.default_authority"} for key, _ in options)
            return original(address, creds, [*options, ("grpc.enable_http_proxy", 0)], compression)
        monkeypatch.setattr(grpc, "secure_channel", guarded)
        monkeypatch.setattr(_transport, "create_channel",
                            lambda *, options: sdk_channels.create_channel(target=target, options=options))
        server.start()
        try:
            with opener() as stream:
                if accepted:
                    assert isinstance(next(stream), ready_type)
                    with pytest.raises(MarketStreamError, match="ended"):
                        next(stream)
                else:
                    with pytest.raises(MarketStreamError, match="UNAVAILABLE"):
                        next(stream)
            if accepted:
                assert len(calls) == 1
                assert calls[0][0]["authorization"] == "Bearer synthetic-stream-token"
                assert b"ssl" in calls[0][1]["transport_security_type"]
            else:
                assert not calls
        finally:
            assert server.stop(0).wait(timeout=5)
