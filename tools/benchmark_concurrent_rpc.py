"""Concurrent synthetic GetAccounts benchmark with thread-owned read sessions.

Each worker owns its client and (in reused mode) session. Warm-up barriers prove
simultaneous RPC handlers without adding artificial delay to measured samples.
No TLS, live broker, real credentials, shared session or native memory claim.
Run as python -m tools.benchmark_concurrent_rpc.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from importlib.metadata import version
import json
import math
import platform
import statistics
from threading import Barrier, Lock
import time
from unittest.mock import patch

import grpc
from t_tech.invest.grpc import users_pb2

from tinvest_devkit import _transport
from tinvest_devkit.client import TInvestReadClient
from tinvest_devkit.config import Settings
from tools.benchmark_rpc import TOKEN, ACCOUNT


def validate_bounds(workers, samples_per_worker):
    if (type(workers) is not int or not 1 <= workers <= 8
            or type(samples_per_worker) is not int or not 1 <= samples_per_worker <= 100):
        raise ValueError("workers must be 1..8 and samples per worker 1..100")


def summarize_concurrent(samples, wall_ns):
    if not samples or wall_ns <= 0 or any(n <= 0 or n > wall_ns for n in samples):
        raise ValueError("invalid concurrent timing")
    ordered = sorted(samples)
    return {
        "samples": len(ordered),
        "median_ms": round(statistics.median(ordered) / 1_000_000, 6),
        "p95_ms": round(ordered[math.ceil(0.95 * len(ordered)) - 1] / 1_000_000, 6),
        "p99_ms": round(ordered[math.ceil(0.99 * len(ordered)) - 1] / 1_000_000, 6),
        "wall_ms": round(wall_ns / 1_000_000, 6),
        "aggregate_rpc_per_second": round(len(ordered) * 1_000_000_000 / wall_ns, 3),
    }


def run_mode(mode, workers, samples_per_worker):
    validate_bounds(workers, samples_per_worker)
    if mode not in {"per_call", "per_worker_session"}:
        raise ValueError("unsupported mode")
    gate = Barrier(workers, timeout=8)
    start_gate = Barrier(workers, timeout=10)
    lock = Lock()
    channels = []
    calls = active = warmup_peak = measured_peak = 0

    def respond(request, context):
        nonlocal calls, active, warmup_peak, measured_peak
        if dict(context.invocation_metadata()).get("authorization") != f"Bearer {TOKEN}":
            context.abort(grpc.StatusCode.UNAUTHENTICATED, "synthetic credentials required")
        with lock:
            calls += 1
            warmup = calls <= workers
            active += 1
            if warmup:
                warmup_peak = max(warmup_peak, active)
            else:
                measured_peak = max(measured_peak, active)
        try:
            if warmup:
                gate.wait()
            response = users_pb2.GetAccountsResponse()
            response.accounts.add(id=ACCOUNT, name="Synthetic", type=1, status=2)
            return response
        finally:
            with lock:
                active -= 1

    def validate(accounts):
        if (len(accounts) != 1 or accounts[0].account_id != ACCOUNT
                or accounts[0].name != "Synthetic"
                or accounts[0].account_type != 1 or accounts[0].status != 2):
            raise RuntimeError("unexpected mapped response")

    def forbid_network(*args, **kwargs):
        raise RuntimeError("secure broker channel forbidden")

    with ThreadPoolExecutor(max_workers=workers) as server_pool:
        server = grpc.server(server_pool)
        service = users_pb2.DESCRIPTOR.services_by_name["UsersService"]
        method = grpc.unary_unary_rpc_method_handler(
            respond, request_deserializer=users_pb2.GetAccountsRequest.FromString,
            response_serializer=users_pb2.GetAccountsResponse.SerializeToString,
        )
        server.add_generic_rpc_handlers((
            grpc.method_handlers_generic_handler(service.full_name, {"GetAccounts": method}),
        ))
        port = server.add_insecure_port("127.0.0.1:0")
        if not port:
            raise RuntimeError("loopback bind failed")
        server.start()

        def create_local_channel(*, options):
            if ("grpc.enable_retries", 0) not in options:
                raise RuntimeError("unexpected retry policy")
            channel = grpc.insecure_channel(f"127.0.0.1:{port}", options=options)
            with lock:
                channels.append(channel)
            return channel

        def worker():
            # Never share a TInvestReadClient or borrowed session across workers.
            client = TInvestReadClient(Settings(token=TOKEN, account_id=None),
                                       retry_attempts=1, rpc_timeout_seconds=10.0)
            context = client.session() if mode == "per_worker_session" else nullcontext(client)
            try:
                with context as read:
                    validate(read.get_accounts())  # controlled concurrency, not measured
                    start_gate.wait()
                    durations = []
                    first = time.perf_counter_ns()
                    for _ in range(samples_per_worker):
                        start = time.perf_counter_ns()
                        accounts = read.get_accounts()
                        durations.append(time.perf_counter_ns() - start)
                        validate(accounts)
                    last = time.perf_counter_ns()
                    return first, last, durations
            except BaseException:
                # Release waiting workers on error, including warm-up failures.
                gate.abort()
                start_gate.abort()
                raise

        try:
            with patch.object(_transport, "create_channel", create_local_channel), patch.object(
                    grpc, "secure_channel", forbid_network):
                with ThreadPoolExecutor(max_workers=workers) as clients:
                    futures = [clients.submit(worker) for _ in range(workers)]
                    rows = [future.result(timeout=120) for future in futures]
            expected_calls = workers * (samples_per_worker + 1)
            expected_channels = expected_calls if mode == "per_call" else workers
            if (calls != expected_calls or len(channels) != expected_channels
                    or warmup_peak != workers or not 1 <= measured_peak <= workers or active):
                raise RuntimeError("unexpected concurrency, RPC or channel count")
            for channel in channels:
                try:
                    channel.unary_unary("/unused")(b"", timeout=0.1)
                except ValueError:
                    continue
                raise RuntimeError("benchmark channel remained usable")
        finally:
            gate.abort()
            start_gate.abort()
            for channel in channels:
                channel.close()
            if not server.stop(0).wait(timeout=5):
                raise RuntimeError("loopback server did not stop")

    wall_ns = max(row[1] for row in rows) - min(row[0] for row in rows)
    result = summarize_concurrent([n for row in rows for n in row[2]], wall_ns)
    return result | {"warmup_rpc_count": workers, "rpc_count_including_warmups": calls,
                     "channel_count": len(channels), "warmup_peak_inflight": warmup_peak,
                     "measured_peak_inflight": measured_peak, "all_channels_closed": True}


def run_benchmark(workers=4, samples_per_worker=40):
    validate_bounds(workers, samples_per_worker)
    # Modes run serially; no simultaneous monkeypatching or shared sessions.
    return {"scope": "SYNTHETIC_CONCURRENT_LOOPBACK_GET_ACCOUNTS",
            "workers": workers, "samples_per_worker": samples_per_worker,
            "python": platform.python_version(), "platform": platform.platform(),
            "grpc": grpc.__version__, "sdk": version("t-tech-investments"),
            "devkit": version("tinvest-devkit"), "tls": False, "broker": False,
            "native_memory_measured": False, "shared_session": False,
            "per_call": run_mode("per_call", workers, samples_per_worker),
            "per_worker_session": run_mode("per_worker_session", workers, samples_per_worker)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--samples-per-worker", type=int, default=40)
    args = parser.parse_args()
    print("RPC_CONCURRENT " + json.dumps(run_benchmark(args.workers, args.samples_per_worker),
                                         sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
