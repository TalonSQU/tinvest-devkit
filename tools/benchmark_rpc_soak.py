"""Observe bounded sequential RPC resource growth in isolated synthetic processes.

Not a leak detector: no arbitrary growth threshold, no live or TLS claim.
Linux private resident bytes and Windows private commit bytes are distinct.
"""
from __future__ import annotations

import argparse
from contextlib import ExitStack
import json
import mmap
import os
from pathlib import Path
import re
import statistics
import subprocess
import sys
import time

from tools.benchmark_rpc_memory import MODES, _run_mode, parse_linux_rss

CONTROL_BYTES = 32 * 1024 * 1024
CONTROL_HANDLES = 16
PREFIX = "RPC_SOAK_CHILD "
METRICS = ("resident_bytes", "private_bytes", "open_resources")


def parse_linux_private(text):
    total = 0
    for field in ("Private_Clean", "Private_Dirty"):
        rows = [line for line in text.splitlines() if line.startswith(field + ":")]
        if len(rows) != 1:
            raise ValueError("missing or duplicate private memory field")
        match = re.fullmatch(rf"{field}:\s+([0-9]+)\s+kB\s*", rows[0])
        if not match:
            raise ValueError("invalid private memory field")
        total += int(match[1]) * 1024
    return total


def make_resource_reader():
    if sys.platform == "linux":
        def read():
            raw = Path("/proc/self/smaps_rollup").read_text(encoding="ascii")
            return {"resident_bytes": parse_linux_rss(raw),
                    "private_bytes": parse_linux_private(raw),
                    # listdir includes its own transient directory descriptor.
                    "open_resources": len(os.listdir("/proc/self/fd"))}
        return "linux_private_resident_and_fd_count", read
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
                    "PrivateUsage",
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
        handles = kernel.GetProcessHandleCount
        handles.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        handles.restype = wintypes.BOOL
        process = current()

        def read():
            counters, count = Counters(), wintypes.DWORD()
            counters.cb = ctypes.sizeof(counters)
            if not query(process, ctypes.byref(counters), counters.cb):
                raise ctypes.WinError(ctypes.get_last_error())
            if not handles(process, ctypes.byref(count)):
                raise ctypes.WinError(ctypes.get_last_error())
            return {"resident_bytes": int(counters.WorkingSetSize),
                    "private_bytes": int(counters.PrivateUsage),
                    "open_resources": int(count.value)}
        return "windows_private_commit_and_handle_count", read
    raise RuntimeError("resource reader supports Linux and Windows only")


def validate_snapshot(row):
    if (not isinstance(row, dict) or set(row) != set(METRICS)
            or any(type(row[key]) is not int or row[key] <= 0 for key in METRICS)):
        raise ValueError("invalid resource snapshot")
    return row


def delta(a, b):
    return {key: b[key] - a[key] for key in METRICS}


def positive_control():
    method, read = make_resource_reader()
    before = validate_snapshot(read())
    # bytearray is private memory on both systems; touch each page.
    block = bytearray(CONTROL_BYTES)
    for index in range(0, CONTROL_BYTES, mmap.PAGESIZE):
        block[index] = 1
    with ExitStack() as stack:
        for _ in range(CONTROL_HANDLES):
            stack.enter_context(open(os.devnull, "rb"))
        loaded = validate_snapshot(read())
    released = validate_snapshot(read())
    growth = delta(before, loaded)
    if (growth["private_bytes"] < CONTROL_BYTES // 2
            or growth["resident_bytes"] < CONTROL_BYTES // 2
            or growth["open_resources"] < CONTROL_HANDLES
            or loaded["open_resources"] - released["open_resources"] < CONTROL_HANDLES):
        raise RuntimeError("resource positive control failed")
    del block
    return {"method": method, "before": before, "loaded": loaded,
            "after_handle_release": released, "growth": growth,
            "allocated_bytes": CONTROL_BYTES, "opened_resources": CONTROL_HANDLES}


def validate_bounds(samples, repetitions):
    if (type(samples) is not int or not 1 <= samples <= 10000
            or type(repetitions) is not int or not 1 <= repetitions <= 3):
        raise ValueError("samples must be 1..10000 and repetitions 1..3")


def run_mode(mode, samples):
    validate_bounds(samples, 1)
    method, read = make_resource_reader()
    rows = []
    stride = max(1, samples // 20)

    def observe(phase, completed):
        snapshot = validate_snapshot(read())
        rows.append({"phase": phase, "completed": completed, "metrics": snapshot})
        return snapshot["resident_bytes"]

    started = time.monotonic()
    workload = _run_mode(mode, samples, sample_every=stride, observe=observe)
    # Allow asynchronous transport cleanup to settle, without claiming quiescence.
    time.sleep(0.25)
    observe("after_settle", samples)
    warm, last = rows[1]["metrics"], rows[-1]["metrics"]
    return {"mode": mode, "samples": samples, "method": method, "stride": stride,
            "rpc_count_including_warmup": workload["rpc_count_including_warmup"],
            "channels_created": workload["channels_created"],
            "channels_closed": workload["channels_closed"], "snapshots": rows,
            "after_warmup_to_settle": delta(warm, last),
            "elapsed_seconds": round(time.monotonic() - started, 3),
            "python": workload["python"], "grpc": workload["grpc"],
            "sdk": workload["sdk"], "devkit": workload["devkit"]}


def child_result(mode, samples):
    proc = subprocess.run(
        [sys.executable, "-m", "tools.benchmark_rpc_soak", "--child", mode,
         "--samples", str(samples)], capture_output=True, text=True, timeout=180,
        check=False)
    if proc.returncode:
        raise RuntimeError(f"resource child {mode} failed (exit {proc.returncode})")
    lines = [line.removeprefix(PREFIX) for line in proc.stdout.splitlines()
             if line.startswith(PREFIX)]
    if len(lines) != 1:
        raise RuntimeError("expected one resource child result")
    value = json.loads(lines[0])
    if not isinstance(value, dict):
        raise RuntimeError("invalid child result")
    return value


def validate_run(row, mode, samples, method):
    expected = samples + 1 if mode == "per_call" else 1
    stride = max(1, samples // 20)
    counts = list(range(stride, samples + 1, stride))
    if counts[-1:] != [samples]:
        counts.append(samples)
    phases = [("baseline", 0), ("warmup", 0),
              *(("sample", n) for n in counts),
              ("after_session", samples), ("after_cleanup", samples), ("after_settle", samples)]
    if (row["mode"] != mode or row["samples"] != samples or row["method"] != method
            or row["stride"] != stride or row["rpc_count_including_warmup"] != samples + 1
            or row["channels_created"] != expected or row["channels_closed"] != expected
            or [(s["phase"], s["completed"]) for s in row["snapshots"]] != phases):
        raise ValueError("resource workload scope mismatch")
    for item in row["snapshots"]:
        validate_snapshot(item["metrics"])
    if row["after_warmup_to_settle"] != delta(row["snapshots"][1]["metrics"],
                                             row["snapshots"][-1]["metrics"]):
        raise ValueError("resource delta mismatch")


def run_benchmark(samples=2000, repetitions=2):
    validate_bounds(samples, repetitions)
    control = child_result("control", samples)
    rows = {mode: [] for mode in MODES}
    for repeat in range(repetitions):
        for mode in MODES if repeat % 2 == 0 else MODES[::-1]:
            row = child_result(mode, samples)
            validate_run(row, mode, samples, control["method"])
            rows[mode].append(row)
    summary = {mode: {key: statistics.median(
        row["after_warmup_to_settle"][key] for row in values) for key in METRICS}
        for mode, values in rows.items()}
    return {"scope": "SYNTHETIC_BOUNDED_RPC_RESOURCE_ENDURANCE",
            "method": control["method"], "samples_per_run": samples,
            "repetitions": repetitions, "separate_process_per_run": True,
            "tls": False, "broker": False, "leak_free_proven": False,
            "includes_server_and_interpreter": True, "control": control,
            "runs": rows, "median_warmup_to_settle_delta": summary}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=2000)
    parser.add_argument("--repetitions", type=int, default=2)
    parser.add_argument("--child", choices=(*MODES, "control"), help=argparse.SUPPRESS)
    args = parser.parse_args()
    validate_bounds(args.samples, args.repetitions)
    if args.child:
        value = positive_control() if args.child == "control" else run_mode(args.child, args.samples)
        print(PREFIX + json.dumps(value, sort_keys=True), flush=True)
    else:
        print("RPC_SOAK " + json.dumps(run_benchmark(args.samples, args.repetitions),
                                      sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
