"""Synthetic TLS tests with the actual pinned SDK channel factory.

Only loopback targets and temporary test trust roots; no broker or real tokens.
"""
from concurrent.futures import ThreadPoolExecutor
from importlib.resources import files
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

import grpc
import pytest
from t_tech.invest import channels as sdk_channels
from t_tech.invest.exceptions import RequestError
from t_tech.invest.grpc import users_pb2

from tinvest_devkit import _transport
from tinvest_devkit.client import TInvestReadClient
from tinvest_devkit.config import Settings


@pytest.fixture(scope="module")
def certificates():
    openssl = shutil.which("openssl")
    if not openssl:
        if os.environ.get("GITHUB_ACTIONS") == "true":
            pytest.fail("OpenSSL required for CI TLS integration tests")
        pytest.skip("OpenSSL executable required for synthetic TLS tests")
    openssl = str(Path(openssl).resolve())

    with TemporaryDirectory(prefix="tdk-synthetic-tls-") as directory:
        root = Path(directory)
        config = root / "synthetic.cnf"
        config.write_text(
            "[req]\nprompt = no\ndistinguished_name = dn\n"
            "[dn]\nCN = synthetic-test-only\n"
            "[ca]\nbasicConstraints = critical,CA:TRUE,pathlen:0\n"
            "keyUsage = critical,keyCertSign,cRLSign\nsubjectKeyIdentifier = hash\n"
            "[good]\nbasicConstraints = critical,CA:FALSE\n"
            "keyUsage = critical,digitalSignature,keyEncipherment\n"
            "extendedKeyUsage = serverAuth\nsubjectAltName = IP:127.0.0.1\n"
            "[wrong]\nbasicConstraints = critical,CA:FALSE\n"
            "keyUsage = critical,digitalSignature,keyEncipherment\n"
            "extendedKeyUsage = serverAuth\nsubjectAltName = IP:127.0.0.2\n",
            encoding="ascii",
        )
        env = dict(os.environ, OPENSSL_CONF=str(config))

        def run(*args):
            result = subprocess.run(
                [openssl, *args], cwd=root, env=env, capture_output=True,
                timeout=30, check=False,
            )
            if result.returncode:
                raise RuntimeError(f"OpenSSL {args[0]} failed: {result.returncode}")

        for name in ("trusted", "untrusted"):
            run("req", "-new", "-x509", "-newkey", "rsa:2048", "-nodes",
                "-sha256", "-days", "2", "-config", str(config),
                "-extensions", "ca", "-keyout", f"{name}.key",
                "-out", f"{name}.pem")
        for serial, name in enumerate(("good", "wrong"), start=10):
            run("req", "-new", "-newkey", "rsa:2048", "-nodes", "-sha256",
                "-config", str(config), "-keyout", f"{name}.key",
                "-out", f"{name}.csr")
            run("x509", "-req", "-in", f"{name}.csr", "-CA", "trusted.pem",
                "-CAkey", "trusted.key", "-set_serial", str(serial),
                "-days", "2", "-sha256", "-extfile", str(config),
                "-extensions", name, "-out", f"{name}.pem")
        yield root


@pytest.mark.parametrize("leaf,trust,accepted", [
    ("good", "trusted", True),
    ("good", "untrusted", False),
    ("wrong", "trusted", False),
])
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
