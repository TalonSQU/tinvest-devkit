import os
import shutil

import grpc
import pytest

from tools.benchmark_rpc_tls import POOLS, SyntheticTLS, run_benchmark, validate_bounds


@pytest.mark.parametrize("samples,repetitions", [(0, 1), (501, 1), (True, 1), (1, 0), (1, 4)])
def test_tls_bounds(samples, repetitions):
    with pytest.raises(ValueError):
        validate_bounds(samples, repetitions)


@pytest.mark.parametrize("pool", POOLS)
def test_tls_guard_scope(monkeypatch, tmp_path, pool):
    calls = []
    sentinel = object()

    def capture(target, credentials, options, compression):
        calls.append((target, options))
        return sentinel

    monkeypatch.setattr(grpc, "secure_channel", capture)
    target = "127.0.0.1:12345"
    transport = SyntheticTLS(tmp_path, tmp_path, pool)
    with transport.guard(target):
        assert grpc.secure_channel(target, sentinel, [("grpc.enable_retries", 0)]) is sentinel
        assert ("grpc.enable_http_proxy", 0) in calls[0][1]
        assert (("grpc.use_local_subchannel_pool", 1) in calls[0][1]) == (pool == "local")
        with pytest.raises(RuntimeError):
            grpc.secure_channel("192.0.2.1:12345", sentinel, [("grpc.enable_retries", 0)])
        with pytest.raises(RuntimeError):
            grpc.secure_channel(target, sentinel, [("grpc.enable_retries", 0),
                                                    ("grpc.ssl_target_name_override", "other")])
        with pytest.raises(RuntimeError):
            grpc.insecure_channel(target)


def test_real_sdk_tls_benchmark():
    if not shutil.which("openssl"):
        if os.environ.get("GITHUB_ACTIONS") == "true":
            pytest.fail("OpenSSL required for CI TLS benchmark")
        pytest.skip("OpenSSL required for TLS benchmark")
    result = run_benchmark(samples=3, repetitions=1)
    assert result["tls"] is True
    assert result["broker"] is result["handshakes_counted"] is False
    assert set(result["runs"]) == set(POOLS)
    for pool in POOLS:
        row = result["runs"][pool][0]
        assert row["scope"] == "SYNTHETIC_TLS_LOOPBACK_GET_ACCOUNTS_NO_BROKER"
        assert row["rpc_count_including_warmups"] == 8
        assert row["channel_count_including_warmups"] == 5
        assert row["all_channels_closed"]
        for mode in ("per_call", "reused"):
            assert row[mode]["samples"] == 3
            assert row[mode]["p99_ms"] >= row[mode]["p95_ms"] >= row[mode]["median_ms"] > 0
