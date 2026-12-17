"""Shared fail-closed synthetic test selection for independent egress audits."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from tools.synthetic_tls import CERT_ENV, validate_directory

TEST_FILES = ("tests/test_transport.py", "tests/test_sdk_logging.py",
              "tests/test_benchmark_rpc.py", "tests/test_transport_tls.py",
              "tests/test_history_download.py", "tests/test_market_stream.py", "tests/test_account_stream.py",
              "tests/test_offline_execution.py", "tests/test_simulation_journal.py",
              "tests/test_offline_market_adapter.py")
TLS_CASES = frozenset(
    f"tests/test_transport_tls.py::test_sdk_tls_certificate_validation[{case}]"
    for case in ("trusted", "untrusted", "wrong-san")
) | {"tests/test_transport_tls.py::test_sdk_default_trust_bundle_passed_without_network"} | frozenset(
    f"tests/test_transport_tls.py::test_history_https_certificate_validation[{kind}-{case}]"
    for kind in ("minute", "trade") for case in ("trusted", "untrusted", "wrong-san")
) | frozenset(
    f"tests/test_transport_tls.py::test_market_stream_tls_validation[{kind}-{case}]"
    for kind in ("market", "account-order", "account-trade") for case in ("trusted", "untrusted", "wrong-san")
)


class SuiteEvidence:
    def __init__(self):
        self.collected = []
        self.passed = []
        self.invalid = False

    def pytest_collection_finish(self, session):
        self.collected = [item.nodeid.replace("\\", "/") for item in session.items]

    def pytest_collectreport(self, report):
        if not report.passed:
            self.invalid = True

    def pytest_runtest_logreport(self, report):
        if not report.passed or getattr(report, "wasxfail", None):
            self.invalid = True
        if report.when == "call" and report.passed:
            self.passed.append(report.nodeid.replace("\\", "/"))

    def verified(self, exit_code):
        collected, passed = set(self.collected), set(self.passed)
        return (exit_code == 0 and not self.invalid
                and len(collected) == len(self.collected) == len(self.passed) == len(passed)
                and passed == collected and TLS_CASES <= passed
                and len(passed - TLS_CASES) >= 30)


def run_suite(cert_dir):
    import pytest

    cert_dir = validate_directory(cert_dir).resolve()
    if CERT_ENV in os.environ:
        raise ValueError("unexpected inherited TLS certificate directory")
    evidence = SuiteEvidence()
    os.environ[CERT_ENV] = str(cert_dir)
    try:
        code = pytest.main(["-q", *TEST_FILES], plugins=[evidence])
    finally:
        del os.environ[CERT_ENV]
    ok = evidence.verified(code)
    print("EGRESS_SUITE " + json.dumps({
        "status": "PASS" if ok else "FAIL",
        "collected": len(evidence.collected), "passed": len(evidence.passed),
        "tls_passed": len(TLS_CASES.intersection(evidence.passed)),
        "prepared_certificates": True, "all_collected_passed": ok,
    }, sort_keys=True), flush=True)
    return 0 if ok else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cert-dir", type=Path, required=True)
    args = parser.parse_args()
    return run_suite(args.cert_dir)


if __name__ == "__main__":
    raise SystemExit(main())
