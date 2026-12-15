"""Linux-only synthetic test runner in a fresh loopback-only network namespace.

Run as an ordinary user after namespace setup. Never use real tokens. Trace
only destination-bearing syscalls; this is not a general process sandbox.
"""
from __future__ import annotations

import argparse
import ipaddress
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile

ADDRESS = re.compile(r'inet_addr\("([^"]+)"\)|inet_pton\(AF_INET6, "([^"]+)"')
FAMILY = re.compile(r"sa_family=AF_INET6?\b")


def classify_trace(trace: str) -> dict:
    loopback = external = unknown = 0
    for line in trace.splitlines():
        if not FAMILY.search(line):
            continue
        found = ADDRESS.findall(line)
        if not found:
            unknown += 1
        for ipv4, ipv6 in found:
            try:
                address = ipaddress.ip_address(ipv4 or ipv6)
                mapped = getattr(address, "ipv4_mapped", None)
                if (mapped or address).is_loopback:
                    loopback += 1
                else:
                    external += 1
            except ValueError:
                unknown += 1
    return {"loopback_destinations": loopback, "non_loopback_destinations": external,
            "undecoded_inet_lines": unknown}


def trace_command(output: Path, *command: str):
    subprocess.run(["strace", "-f", "-qq", "-s", "0",
                    "-e", "trace=connect,sendto,sendmsg,sendmmsg",
                    "-o", str(output), *command], check=True, timeout=120)
    return classify_trace(output.read_text(encoding="utf-8", errors="replace"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host-netns", required=True)
    args = parser.parse_args()
    if sys.platform != "linux" or os.geteuid() == 0:
        raise RuntimeError("requires Linux and an unprivileged user")
    if os.readlink("/proc/self/ns/net") == args.host_netns:
        raise RuntimeError("network namespace was not isolated")
    if {name for _, name in socket.if_nameindex()} != {"lo"}:
        raise RuntimeError("expected only loopback interface")
    for family in ("-4", "-6"):
        routes = json.loads(subprocess.check_output(
            ["ip", "-j", family, "route", "show", "table", "all"], text=True))
        if any(route.get("dev") not in ("lo", None) or route.get("dst") == "default"
               for route in routes):
            raise RuntimeError("unexpected network route")
    with tempfile.TemporaryDirectory(prefix="tdk-egress-") as directory:
        path = Path(directory)
        # RFC 5737 documentation address: prove a non-loopback attempt is
        # rejected by the isolated kernel, and detected by the tracer.
        control = trace_command(path / "control.log", sys.executable, "-c",
            "import socket; s=socket.socket(); s.settimeout(1); "
            "assert s.connect_ex(('192.0.2.1',9)) != 0; s.close()")
        if control["non_loopback_destinations"] < 1 or control["undecoded_inet_lines"]:
            raise RuntimeError("external-attempt negative control not observed")
        cert_dir = path / "certs"
        prep = trace_command(path / "tls-prep.log", sys.executable,
                             "-m", "tools.synthetic_tls", str(cert_dir))
        if prep["non_loopback_destinations"] or prep["undecoded_inet_lines"]:
            raise RuntimeError("unexpected TLS preparation network observation")
        result = trace_command(path / "sdk.log", sys.executable, "-m", "tools.egress_suite",
                               "--cert-dir", str(cert_dir))
        if not result["loopback_destinations"] or result["non_loopback_destinations"] or result["undecoded_inet_lines"]:
            raise RuntimeError("unexpected network observation: " + json.dumps(result))
    print("EGRESS_AUDIT " + json.dumps({"status": "PASS", "scope": "SYNTHETIC_LINUX_LOOPBACK",
          "isolated_namespace": True, "non_root": True, "negative_control": control,
          "sdk_trace": result, "tls_preparation_trace": prep}, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
