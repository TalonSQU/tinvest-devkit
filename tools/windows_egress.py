"""Classify narrowly scoped Windows WFP connection events; synthetic workers.

The Windows harness must establish and verify its own firewall containment
before invoking the controls. This module is not a network sandbox.
"""
from __future__ import annotations

import argparse
import ipaddress
import json
import os
from pathlib import Path
import socket
import sys

CONTROL_IP = "192.0.2.1"
CONTROL_PORT = 9
TEST_FILES = ("tests/test_transport.py", "tests/test_sdk_logging.py", "tests/test_benchmark_rpc.py")


def address(value):
    parsed = ipaddress.ip_address(value)
    return getattr(parsed, "ipv4_mapped", None) or parsed


def classify(rows: list[dict], pid: int) -> dict:
    if type(pid) is not int or pid <= 0 or len(rows) > 10000:
        raise ValueError("invalid event scope")
    result = {"events": 0, "loopback_allowed": 0, "loopback_blocked": 0,
              "non_loopback_allowed": 0, "non_loopback_blocked": 0,
              "control_blocked": 0}
    records = set()
    apps = set()
    for row in rows:
        event_pid = str(row["ProcessID"])
        actual_pid = int(event_pid, 16 if event_pid.lower().startswith("0x") else 10)
        if actual_pid != pid:
            raise ValueError("unexpected process")
        record = int(row["RecordID"])
        if record <= 0 or record in records:
            raise ValueError("invalid or duplicate record")
        records.add(record)
        event_id = int(row["EventID"])
        if event_id not in (5156, 5157):
            raise ValueError("unexpected event ID")
        app = row["Application"].casefold()
        if not app.endswith("\\python.exe"):
            raise ValueError("unexpected application")
        apps.add(app)
        direction = row["Direction"]
        if direction not in ("%%14592", "%%14593"):
            raise ValueError("unknown direction")
        source, dest = address(row["SourceAddress"]), address(row["DestAddress"])
        loopback = source.is_loopback and dest.is_loopback
        # A non-loopback local endpoint also fails the narrow loopback-only scope.
        key = ("loopback" if loopback else "non_loopback") + ("_allowed" if event_id == 5156 else "_blocked")
        result[key] += 1
        result["events"] += 1
        if (event_id == 5157 and direction == "%%14593"
                and str(dest) == CONTROL_IP and int(row["DestPort"]) == CONTROL_PORT
                and int(row["Protocol"]) == 6):
            result["control_blocked"] += 1
    if len(apps) != 1:
        raise ValueError("missing or ambiguous application observation")
    return result | {"application": apps.pop()}


def evaluate(control: dict, sdk: dict | None = None) -> dict:
    if (not control["loopback_allowed"] or not control["control_blocked"]
            or control["non_loopback_allowed"] or control["loopback_blocked"]
            or control["non_loopback_blocked"] != control["control_blocked"]):
        raise ValueError("control evidence failed")
    if sdk is not None and (sdk["application"] != control["application"]
                            or not sdk["loopback_allowed"] or sdk["loopback_blocked"]
                            or sdk["non_loopback_allowed"] or sdk["non_loopback_blocked"]):
        raise ValueError("SDK network observation failed")
    safe = lambda data: {k: v for k, v in data.items() if k != "application"}
    return {"status": "CONTROL_VERIFIED" if sdk is None else "PASS",
            "scope": "SYNTHETIC_WINDOWS_WFP_SINGLE_PROCESS",
            "control": safe(control), "sdk": None if sdk is None else safe(sdk),
            "ipv4_control": True, "ipv6_control": False, "broker_tls": False,
            "child_process_coverage": False, "general_sandbox": False}


def control_worker():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        with socket.create_connection(listener.getsockname(), timeout=3) as client:
            conn, _ = listener.accept()
            with conn:
                client.sendall(b"x")
                if conn.recv(1) != b"x":
                    raise RuntimeError("loopback control failed")
    with socket.socket() as client:
        client.settimeout(3)
        # No credentials/data; WSAEACCES must be observed, not a timeout.
        if client.connect_ex((CONTROL_IP, CONTROL_PORT)) != 10013:
            raise RuntimeError("expected Windows firewall denial")


def read_rows(path: Path):
    with path.open("rb") as stream:
        raw = stream.read(8 * 1024 * 1024 + 1)
    if len(raw) > 8 * 1024 * 1024:
        raise ValueError("oversized event report")
    rows = json.loads(raw.decode("utf-8-sig"))
    if not isinstance(rows, list):
        raise ValueError("expected event list")
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    sub.add_parser("control")
    sub.add_parser("sdk")
    check = sub.add_parser("check")
    check.add_argument("--control", type=Path, required=True)
    check.add_argument("--control-pid", type=int, required=True)
    check.add_argument("--sdk", type=Path)
    check.add_argument("--sdk-pid", type=int)
    args = parser.parse_args()
    try:
        if args.mode in ("control", "sdk"):
            if (sys.platform != "win32" or os.environ.get("TDK_DISPOSABLE_WFP_WORKER") != "1"):
                raise ValueError("requires explicit disposable Windows harness")
            if args.mode == "control":
                control_worker()
                return 0
            import pytest
            return int(pytest.main(["-q", *TEST_FILES]))
        if (args.sdk is None) != (args.sdk_pid is None):
            raise ValueError("incomplete SDK scope")
        control = classify(read_rows(args.control), args.control_pid)
        sdk = classify(read_rows(args.sdk), args.sdk_pid) if args.sdk else None
        print("WINDOWS_EGRESS " + json.dumps(evaluate(control, sdk), sort_keys=True))
        return 0
    except (ValueError, KeyError, TypeError, OSError, RuntimeError) as error:
        print("WINDOWS_EGRESS " + json.dumps({"status": "BLOCKED_OR_FAIL",
              "error_type": type(error).__name__}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
