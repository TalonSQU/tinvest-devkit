"""Measure actual read-only SDK GetAccounts against a synthetic loopback server.

No broker connection, credentials, TLS or concurrent requests. Channel reuse is
the explicit read-session API; default per-call behavior is unchanged.
"""
from __future__ import annotations

import argparse
import json
import math
import platform
import statistics
import time
from concurrent.futures import ThreadPoolExecutor
from importlib.metadata import version
from unittest.mock import patch

import grpc
from t_tech.invest.grpc import users_pb2

from tinvest_devkit import _transport
from tinvest_devkit.client import TInvestReadClient
from tinvest_devkit.config import Settings

TOKEN = "benchmark-synthetic"
ACCOUNT = "benchmark-account"


def summarize(samples_ns: list[int], cpu_ns: int) -> dict:
    if not samples_ns or any(n <= 0 for n in samples_ns) or cpu_ns < 0:
        raise ValueError("invalid timing samples")
    ordered = sorted(samples_ns)
    def percentile(p):
        return ordered[math.ceil(p * len(ordered)) - 1] / 1_000_000
    return {
        "samples": len(ordered),
        "median_ms": round(statistics.median(ordered) / 1_000_000, 6),
        "p95_ms": round(percentile(0.95), 6),
        "p99_ms": round(percentile(0.99), 6),
        "sequential_rpc_per_second": round(len(ordered) * 1_000_000_000 / sum(ordered), 3),
        "process_cpu_ms": round(cpu_ns / 1_000_000, 6),
    }


def run_benchmark(samples: int = 200) -> dict:
    return _run_benchmark(samples)


def _run_benchmark(samples, tls=None):
    if isinstance(samples, bool) or not isinstance(samples, int) or not 1 <= samples <= 1000:
        raise ValueError("samples must be an integer in [1, 1000]")
    calls = 0
    channels = []
    response = users_pb2.GetAccountsResponse()
    response.accounts.add(id=ACCOUNT, name="Synthetic", type=1, status=2)

    def respond(request, context):
        nonlocal calls
        if dict(context.invocation_metadata()).get("authorization") != f"Bearer {TOKEN}":
            context.abort(grpc.StatusCode.UNAUTHENTICATED, "synthetic credentials required")
        if tls is not None and b"ssl" not in context.auth_context().get("transport_security_type", ()):
            context.abort(grpc.StatusCode.UNAUTHENTICATED, "synthetic TLS required")
        calls += 1
        return response

    def forbid_network(*args, **kwargs):
        raise RuntimeError("secure broker channel forbidden in loopback benchmark")

    with ThreadPoolExecutor(max_workers=2) as pool:
        server = grpc.server(pool)
        service = users_pb2.DESCRIPTOR.services_by_name["UsersService"]
        method = grpc.unary_unary_rpc_method_handler(
            respond, request_deserializer=users_pb2.GetAccountsRequest.FromString,
            response_serializer=users_pb2.GetAccountsResponse.SerializeToString,
        )
        server.add_generic_rpc_handlers((
            grpc.method_handlers_generic_handler(service.full_name, {"GetAccounts": method}),
        ))
        port = (server.add_insecure_port("127.0.0.1:0") if tls is None
                else tls.bind(server))
        if not port:
            raise RuntimeError("could not bind loopback server")
        server.start()

        def create_local_channel(*, options):
            if ("grpc.enable_retries", 0) not in options:
                raise RuntimeError("unexpected retry policy")
            channel = (grpc.insecure_channel(f"127.0.0.1:{port}", options=options)
                       if tls is None else tls.channel(f"127.0.0.1:{port}", options))
            channels.append(channel)
            return channel

        durations = {"per_call": [], "reused": []}
        cpu = {"per_call": 0, "reused": 0}
        settings = Settings(token=TOKEN, account_id=None)

        def validate(accounts):
            if (len(accounts) != 1 or accounts[0].account_id != ACCOUNT
                    or accounts[0].name != "Synthetic"
                    or accounts[0].account_type != 1 or accounts[0].status != 2):
                raise RuntimeError("unexpected mapped response")

        try:
            guard = (patch.object(grpc, "secure_channel", forbid_network) if tls is None
                     else tls.guard(f"127.0.0.1:{port}"))
            with patch.object(_transport, "create_channel", create_local_channel), guard:
                cold = TInvestReadClient(settings, retry_attempts=1, rpc_timeout_seconds=2.0)
                validate(cold.get_accounts())  # warm up imports and server; not timed
                with cold.session() as warm:
                    validate(warm.get_accounts())  # establish reusable channel; not timed
                    clients = {"per_call": cold, "reused": warm}
                    for i in range(samples):
                        modes = ("per_call", "reused") if i % 2 == 0 else ("reused", "per_call")
                        for mode in modes:
                            start_cpu = time.process_time_ns()
                            start = time.perf_counter_ns()
                            accounts = clients[mode].get_accounts()
                            elapsed = time.perf_counter_ns() - start
                            cpu[mode] += time.process_time_ns() - start_cpu
                            validate(accounts)
                            durations[mode].append(elapsed)
            if calls != 2 * (samples + 1) or len(channels) != samples + 2:
                raise RuntimeError(f"unexpected RPC/channel count: {calls}/{len(channels)}")
            # Closing the context must invalidate every underlying channel.
            for channel in channels:
                try:
                    channel.unary_unary("/unused")(b"", timeout=0.1)
                except ValueError:
                    continue
                raise RuntimeError("a benchmark channel remained usable")
        finally:
            for channel in channels:
                channel.close()
            if not server.stop(0).wait(timeout=5):
                raise RuntimeError("loopback server did not stop")

    result = {
        "scope": ("SYNTHETIC_LOOPBACK_GET_ACCOUNTS_NO_TLS_NO_BROKER" if tls is None
                  else "SYNTHETIC_TLS_LOOPBACK_GET_ACCOUNTS_NO_BROKER"),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "grpc": grpc.__version__,
        "sdk": version("t-tech-investments"),
        "devkit": version("tinvest-devkit"),
        "rpc_count_including_warmups": calls,
        "channel_count_including_warmups": len(channels),
        "per_call": summarize(durations["per_call"], cpu["per_call"]),
        "reused": summarize(durations["reused"], cpu["reused"]),
        "all_channels_closed": True,
    }
    result["median_ratio_per_call_over_reused"] = round(
        statistics.median(durations["per_call"]) / statistics.median(durations["reused"]), 3)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=200)
    args = parser.parse_args()
    print("RPC_BENCHMARK " + json.dumps(run_benchmark(args.samples), sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
