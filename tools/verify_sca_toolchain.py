"""Verify the frozen public SCA toolchain before its adoption.

OSV checks package names/versions, not wheel bytes or exploitability. A clean
response is NO_KNOWN_FINDINGS, not a proof of safety. Only the repository's
observed public candidate is sent. Never use private/application locks here.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess

from tools.audit_environment import summarize
from tools.sca_lock import (CONTROL_ID, MAX, load_lock, query_osv, review_osv,
                            select_lock, verify_inventory)

def run_json(python: Path, args: list[str], timeout: int, check: bool = True):
    process = subprocess.run([str(python.absolute()), "-I", *args],
                             capture_output=True, timeout=timeout, check=check)
    if len(process.stdout) > MAX:
        raise ValueError("oversized tool output")
    return json.loads(process.stdout), process.returncode


def verify_installed(python: Path, pins: dict[str, str], lock: Path) -> dict:
    before, _ = run_json(python, ["-m", "pip", "--isolated", "--disable-pip-version-check",
                                 "list", "--format=json"], 60)
    verify_inventory(pins, before)
    report, code = run_json(python, ["-m", "pip_audit", "--requirement", str(lock),
                                     "--no-deps", "--disable-pip", "--require-hashes", "--strict",
                                     "--vulnerability-service", "pypi", "--format", "json",
                                     "--desc=off", "--aliases=off", "--progress-spinner=off",
                                     "--timeout", "15"], 300, check=False)
    result = summarize(before, report, code)
    after, _ = run_json(python, ["-m", "pip", "--isolated", "--disable-pip-version-check",
                                "list", "--format=json"], 60)
    verify_inventory(pins, after)
    result.update(source="PYPI_ADVISORIES", inventory_match=True)
    if result["status"] != "NO_KNOWN_FINDINGS":
        result["status"] = "FAIL"
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--query-public", action="store_true")
    mode.add_argument("--verify-python", type=Path)
    args = parser.parse_args()
    try:
        target, lock, pins, digest = select_lock(Path("locks/sca"))
        result = query_osv(pins) if args.query_public else verify_installed(args.verify_python, pins, lock)
        result.update(target=target, lock_sha256=digest, approved_lock=False)
        print("SCA_TOOLCHAIN_VERIFY " + json.dumps(result, sort_keys=True))
        return int(result["status"] == "FAIL")
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as error:
        print("SCA_TOOLCHAIN_VERIFY " + json.dumps({"status": "BLOCKED", "error_type": type(error).__name__}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
