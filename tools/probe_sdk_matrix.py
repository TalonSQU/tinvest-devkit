"""Bounded read-only registry discovery and full wheel RECORD evidence.

A failed index is not evidence that a release is absent. No SDK installation.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
from urllib.parse import urljoin, urlsplit

from tools.audit_sdk_wheel import audit
from tools.compare_sdk_source import read_archive, ComparisonRejected
from tools.probe_sdk import (
    INDEX, MAX_INDEX, MAX_WHEEL, Links, ProbeBlocked, ProbeRejected,
    get_bytes, inspect_wheel, select_wheel, windows_native_fetcher,
)

BASE = "1.49.3"
KNOWN = (BASE, "1.51.0", "1.51.1", "1.55.0", "1.55.1")
WHEEL_NAME = re.compile(r"t_tech_investments-([0-9]+\.[0-9]+\.[0-9]+)-py3-none-any\.whl\Z")
CERT = "t_tech/invest/certs/RussianTrustedRootCA.pem"
PEM = re.compile(rb"-----BEGIN CERTIFICATE-----\s+([A-Za-z0-9+/=\r\n]+)-----END CERTIFICATE-----")


def key(version):
    return tuple(int(part) for part in version.split("."))


def discover(page):
    parser = Links()
    parser.feed(page.decode("utf-8"))
    observed = set()
    for href in parser.links:
        name = urlsplit(urljoin(INDEX, href)).path.rsplit("/", 1)[-1]
        match = WHEEL_NAME.fullmatch(name)
        if match and key(match[1]) >= key(BASE):
            observed.add(match[1])
    versions = sorted(set(KNOWN) | observed, key=key)
    if len(versions) > 32:
        raise ProbeRejected("stable candidate count exceeds budget")
    return versions, sorted(observed, key=key)


def pem_fingerprints(raw):
    """Fingerprint strict PEM certificate blocks; no certificate trust decision."""
    if len(raw) > 65536:
        raise ProbeRejected("certificate bundle exceeds budget")
    fingerprints = []
    position = 0
    for match in PEM.finditer(raw):
        if raw[position:match.start()].strip():
            raise ProbeRejected("unexpected PEM content")
        try:
            der = base64.b64decode(b"".join(match[1].split()), validate=True)
        except ValueError as exc:
            raise ProbeRejected("invalid PEM base64") from exc
        if not der or der[0] != 0x30:
            raise ProbeRejected("invalid certificate envelope")
        fingerprints.append(hashlib.sha256(der).hexdigest())
        position = match.end()
    if not fingerprints or raw[position:].strip() or len(fingerprints) > 32:
        raise ProbeRejected("invalid certificate bundle")
    return fingerprints


def sweep(fetch):
    try:
        page = fetch(INDEX, MAX_INDEX, "text/html")
        versions, discovered = discover(page)
    except ProbeBlocked as exc:
        return {"index_status": "BLOCKED", "discovered": None,
                "rows": [{"version": v, "status": "INDEX_UNAVAILABLE"} for v in KNOWN],
                "error_type": type(exc).__name__, "reason": str(exc)}
    except (ProbeRejected, UnicodeError, ValueError) as exc:
        return {"index_status": "REJECTED", "discovered": None,
                "rows": [{"version": v, "status": "INDEX_REJECTED"} for v in KNOWN],
                "error_type": type(exc).__name__,
                "reason": str(exc) if isinstance(exc, ProbeRejected) else "invalid index"}
    rows = []
    for version in versions:
        row = {"version": version, "installed": False}
        try:
            try:
                url, digest, _ = select_wheel(page, version)
            except ProbeBlocked as exc:
                row.update(status="NOT_LISTED", reason=str(exc))
                rows.append(row)
                continue
            raw = fetch(url, MAX_WHEEL, "application/octet-stream")
            row.update(metadata=inspect_wheel(raw, digest, version),
                       record=audit(raw, version, digest))
            files = read_archive(raw, digest)
            row.update(status="REGISTRY_RECORD_OBSERVED",
                       tls_pem_sha256=hashlib.sha256(files[CERT]).hexdigest(),
                       tls_der_sha256=pem_fingerprints(files[CERT]))
        except ProbeBlocked as exc:
            row.update(status="BLOCKED", reason=str(exc))
        except (ProbeRejected, ComparisonRejected, UnicodeError, ValueError, KeyError) as exc:
            row.update(status="REJECTED", reason=str(exc) if isinstance(exc, (ProbeRejected, ComparisonRejected)) else "invalid wheel evidence")
        rows.append(row)
    return {"index_status": "OBSERVED", "index_sha256": hashlib.sha256(page).hexdigest(),
            "discovered": discovered, "rows": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--windows-native", action="store_true")
    args = parser.parse_args()
    try:
        fetch = windows_native_fetcher() if args.windows_native else get_bytes
        report = sweep(fetch)
    except ProbeBlocked as exc:
        report = sweep(lambda *_: (_ for _ in ()).throw(exc))
    report.update(transport="WINDOWS_SCHANNEL" if args.windows_native else "PYTHON_OPENSSL",
                  security_approval="NOT_VERIFIED", runtime_compatibility="NOT_RUN",
                  installed=False)
    print("SDK_MATRIX " + json.dumps(report, sort_keys=True), flush=True)
    # A transport block is diagnostic; rejected evidence is an integrity failure.
    return int(report["index_status"] == "REJECTED"
               or any(row["status"] == "REJECTED" for row in report["rows"]))


if __name__ == "__main__":
    raise SystemExit(main())
