"""Measure process residency for synthetic GetAccounts in fresh child processes.

Current RSS/working set includes client, server, interpreter and shared pages.
Checkpoint sampling is not a continuous peak or a leak detector.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, nullcontext
import json
import mmap
import os
from pathlib import Path
import platform
import re
import statistics
import subprocess
import sys
from unittest.mock import patch

MIB = 1024 * 1024
CONTROL_BYTES = 32 * MIB
MODES = ("per_call", "session")
PREFIX = "RPC_MEMORY_CHILD "


def parse_linux_rss(text):
    rows = [line for line in text.splitlines() if line.startswith("Rss:")]
    if len(rows) != 1:
        raise ValueError("expected exactly one Rss field")
    match = re.fullmatch(r"Rss:\s+([0-9]+)\s+kB\s*", rows[0])
    if not match or int(match[1]) <= 0:
        raise ValueError("invalid Rss field")
    return int(match[1]) * 1024


def make_reader():
    if sys.platform == "linux":
        def read():
            return parse_linux_rss(Path("/proc/self/smaps_rollup").read_text(
                encoding="ascii"))
        return "linux_smaps_rollup_rss", read
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [
                ("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                *[(name, ctypes.c_size_t) for name in (
                    "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
                    "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage",
                    "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage",
                )],
            ]

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        psapi = ctypes.WinDLL("psapi", use_last_error=True)
        current = kernel.GetCurrentProcess
        current.argtypes = []
        current.restype = wintypes.HANDLE
        query = psapi.GetProcessMemoryInfo
        query.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
        query.restype = wintypes.BOOL
        process = current()

        def read():
            counters = Counters()
            counters.cb = ctypes.sizeof(counters)
            if not query(process, ctypes.byref(counters), counters.cb):
                raise ctypes.WinError(ctypes.get_last_error())
            if not counters.WorkingSetSize:
                raise RuntimeError("empty working set")
            return int(counters.WorkingSetSize)
        return "windows_process_working_set", read
    raise RuntimeError("memory reader supports Linux and Windows only")


def positive_control():
    method, read = make_reader()
    before = read()
    with mmap.mmap(-1, CONTROL_BYTES) as block:
        for index in range(0, CONTROL_BYTES, mmap.PAGESIZE):
            block[index] = 1
        touched = read()
    # Avoid exact equality: unrelated resident pages and OS trimming can vary.
    # This is a minimum detectable signal, not a calibration of absolute accuracy.
    if touched - before < CONTROL_BYTES // 2:
        raise RuntimeError("resident memory positive control failed")
    return {"method": method, "allocated_bytes": CONTROL_BYTES,
            "before_bytes": before, "touched_bytes": touched,
            "delta_bytes": touched - before, "minimum_delta_bytes": CONTROL_BYTES // 2}


def validate_bounds(samples, repetitions):
    if (type(samples) is not int or not 1 <= samples <= 400
            or type(repetitions) is not int or not 1 <= repetitions <= 5):
        raise ValueError("samples must be 1..400 and repetitions 1..5")


def run_mode(mode, samples):
    validate_bounds(samples, 1)
    return _run_mode(mode, samples)


def _run_mode(mode, samples, *, sample_every=10, observe=None):
    # Internal shared workload; each caller validates its own bounded sample count.
    if mode not in MODES:
        raise ValueError("unsupported mode")

    import grpc
    from importlib.metadata import version
    from t_tech.invest.grpc import users_pb2
    from tinvest_devkit import _transport
    from tinvest_devkit.client import TInvestReadClient
    from tinvest_devkit.config import Settings
    from tools.benchmark_rpc import TOKEN, ACCOUNT

    method, read = make_reader()

    def measure(phase, completed):
        return read() if observe is None else observe(phase, completed)

    calls = created = closed = 0

    def respond(request, context):
        nonlocal calls
        if dict(context.invocation_metadata()).get("authorization") != f"Bearer {TOKEN}":
            context.abort(grpc.StatusCode.UNAUTHENTICATED, "synthetic credentials required")
        calls += 1
        response = users_pb2.GetAccountsResponse()
        response.accounts.add(id=ACCOUNT, name="Synthetic", type=1, status=2)
        return response

    def forbid_network(*args, **kwargs):
        raise RuntimeError("secure broker channel forbidden")

    def get_accounts(client):
        accounts = client.get_accounts()
        if (len(accounts) != 1 or accounts[0].account_id != ACCOUNT
                or accounts[0].name != "Synthetic"
                or accounts[0].account_type != 1 or accounts[0].status != 2):
            raise RuntimeError("unexpected mapped response")

    @contextmanager
    def create_local_channel(*, options):
        nonlocal created, closed
        if ("grpc.enable_retries", 0) not in options:
            raise RuntimeError("unexpected retry policy")
        channel = grpc.insecure_channel(f"127.0.0.1:{port}", options=options)
        created += 1
        try:
            yield channel
        finally:
            channel.close()
            try:
                channel.unary_unary("/unused")(b"", timeout=0.1)
            except ValueError:
                closed += 1
            else:
                raise RuntimeError("channel remained usable")
        # Do not keep a collection of closed channel objects.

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
        port = server.add_insecure_port("127.0.0.1:0")
        if not port:
            raise RuntimeError("loopback bind failed")
        server.start()
        try:
            with patch.object(_transport, "create_channel", create_local_channel), patch.object(
                    grpc, "secure_channel", forbid_network):
                parent = TInvestReadClient(Settings(token=TOKEN, account_id=None),
                                           retry_attempts=1, rpc_timeout_seconds=2.0)
                baseline = measure("baseline", 0)
                scope = parent.session() if mode == "session" else nullcontext(parent)
                checkpoints = []
                with scope as client:
                    get_accounts(client)
                    warm = measure("warmup", 0)
                    for index in range(1, samples + 1):
                        get_accounts(client)
                        if index % sample_every == 0 or index == samples:
                            checkpoints.append({"completed": index,
                                                "resident_bytes": measure("sample", index)})
                del client, scope
                after_session = measure("after_session", samples)
        finally:
            if not server.stop(0).wait(timeout=5):
                raise RuntimeError("loopback server did not stop")

    after_cleanup = measure("after_cleanup", samples)
    expected = samples + 1 if mode == "per_call" else 1
    if calls != samples + 1 or created != expected or closed != created:
        raise RuntimeError("unexpected RPC/channel lifecycle")
    sampled_max = max(baseline, warm, after_session, after_cleanup,
                      *(row["resident_bytes"] for row in checkpoints))
    return {"mode": mode, "method": method, "samples": samples,
            "rpc_count_including_warmup": calls, "channels_created": created,
            "channels_closed": closed, "baseline_bytes": baseline,
            "after_warmup_bytes": warm, "checkpoints": checkpoints,
            "after_session_bytes": after_session, "after_cleanup_bytes": after_cleanup,
            "sampled_max_bytes": sampled_max,
            "sampled_growth_bytes": sampled_max - baseline,
            "python": platform.python_version(), "grpc": grpc.__version__,
            "sdk": version("t-tech-investments"), "devkit": version("tinvest-devkit")}


def child_result(mode, samples):
    proc = subprocess.run(
        [sys.executable, "-m", "tools.benchmark_rpc_memory", "--child", mode,
         "--samples", str(samples)], capture_output=True, text=True, timeout=90,
        check=False,
    )
    if proc.returncode:
        raise RuntimeError(f"memory child {mode} failed (exit {proc.returncode})")
    lines = [line.removeprefix(PREFIX) for line in proc.stdout.splitlines()
             if line.startswith(PREFIX)]
    if len(lines) != 1:
        raise RuntimeError("expected one memory child result")
    value = json.loads(lines[0])
    if not isinstance(value, dict):
        raise RuntimeError("invalid memory child result")
    return value


def run_benchmark(samples=100, repetitions=3):
    validate_bounds(samples, repetitions)
    control = child_result("control", samples)
    rows = {mode: [] for mode in MODES}
    for repeat in range(repetitions):
        # Balance order effects; every mode runs in a newly launched interpreter.
        modes = MODES if repeat % 2 == 0 else MODES[::-1]
        for mode in modes:
            row = child_result(mode, samples)
            if row["mode"] != mode or row["samples"] != samples or row["method"] != control["method"]:
                raise RuntimeError("memory child scope mismatch")
            rows[mode].append(row)
    summary = {mode: {
        "median_sampled_growth_bytes": statistics.median(
            row["sampled_growth_bytes"] for row in values),
        "median_after_cleanup_bytes": statistics.median(
            row["after_cleanup_bytes"] for row in values),
    } for mode, values in rows.items()}
    return {"scope": "SYNTHETIC_SEQUENTIAL_LOOPBACK_PROCESS_RESIDENCY",
            "method": control["method"], "samples_per_mode": samples,
            "repetitions": repetitions, "separate_process_per_run": True,
            "includes_server_and_interpreter": True, "tls": False, "broker": False,
            "continuous_peak_measured": False, "leak_test": False,
            "control": control, "runs": rows, "summary": summary}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=100)
    parser.add_argument("--repetitions", type=int, default=3)
    parser.add_argument("--child", choices=(*MODES, "control"), help=argparse.SUPPRESS)
    args = parser.parse_args()
    validate_bounds(args.samples, args.repetitions)
    if args.child:
        value = positive_control() if args.child == "control" else run_mode(args.child, args.samples)
        print(PREFIX + json.dumps(value, sort_keys=True), flush=True)
    else:
        print("RPC_MEMORY " + json.dumps(run_benchmark(args.samples, args.repetitions),
                                        sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
