"""Audit an explicitly selected CI environment without changing its packages."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import venv
from pathlib import Path
from tempfile import TemporaryDirectory

if __package__:
    from .sca_lock import query_osv, select_lock, verify_inventory
else:
    from sca_lock import query_osv, select_lock, verify_inventory
# These are local/source-distributed packages, not necessarily indexed by PyPI.
EXPECTED_UNINDEXED = {"tinvest-devkit", "t-tech-investments"}


def canonical(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def index_rows(rows: list[dict]) -> dict[str, dict]:
    result = {}
    for row in rows:
        key = canonical(row["name"])
        if key in result:
            raise ValueError(f"duplicate distribution: {key}")
        result[key] = row
    if not result:
        raise ValueError("empty dependency snapshot")
    return result


def snapshot_fingerprint(snapshot: list[dict]) -> str:
    """Version inventory digest, not a wheel hash or a lockfile."""
    indexed = index_rows(snapshot)
    versions = {name: row["version"] for name, row in indexed.items()}
    raw = json.dumps(versions, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")
    return hashlib.sha256(raw).hexdigest()


def summarize(snapshot: list[dict], report: dict, returncode: int) -> dict:
    expected = index_rows(snapshot)
    actual = index_rows(report["dependencies"])
    if expected.keys() != actual.keys():
        raise ValueError(f"dependency coverage mismatch: missing={sorted(expected.keys()-actual.keys())}; extra={sorted(actual.keys()-expected.keys())}")
    skipped = {}
    findings = {}
    duplicates = 0
    for name, row in actual.items():
        if "skip_reason" in row:
            skipped[name] = row["skip_reason"]
        else:
            if row["version"] != expected[name]["version"]:
                raise ValueError(f"version mismatch: {name}")
            for vuln in row["vulns"]:
                key = (name, row["version"], vuln["id"])
                if key in findings:
                    duplicates += 1
                entry = findings.setdefault(key, {"name": name, "version": row["version"],
                                                  "id": vuln["id"], "fix_versions": [], "aliases": []})
                for field in ("fix_versions", "aliases"):
                    entry[field] = sorted(set(entry[field]) | set(vuln.get(field, [])))
    if returncode not in (0, 1) or (returncode == 1) != bool(findings):
        raise ValueError("auditor exit code inconsistent with report")
    # A missing advisory entry is not a clean bill of health. Unexpected skips
    # fail the gate; known source-only packages remain explicitly unverified.
    unexpected = sorted(set(skipped) - EXPECTED_UNINDEXED)
    status = ("FAIL" if findings or unexpected else "PARTIAL" if skipped else "NO_KNOWN_FINDINGS")
    return {"status": status, "installed": len(expected), "audited": len(actual)-len(skipped),
            "skipped": skipped, "unexpected_skips": unexpected,
            "duplicate_advisories": duplicates, "findings": list(findings.values())}


def run(python: str, *args: str, timeout: int = 180, check: bool = True, env=None):
    return subprocess.run([python, *args], capture_output=True, text=True,
                          timeout=timeout, check=check, env=env)


def prepare_scanner(scanner: str, lock: Path, pins: dict[str, str]) -> None:
    env = {key: value for key, value in os.environ.items()
           if not key.upper().startswith(("PIP_", "PIP_AUDIT_"))}
    env["PIP_CONFIG_FILE"] = os.devnull
    run(scanner, "-I", "-m", "pip", "--isolated", "install", "--index-url", "https://pypi.org/simple",
        "--disable-pip-version-check", "--no-input", "--no-cache-dir", "--force-reinstall",
        "--only-binary=:all:", "--require-hashes", "--no-deps", "-r", str(lock),
        timeout=300, env=env)
    run(scanner, "-I", "-m", "pip", "--isolated", "check", env=env)
    verify_inventory(pins, json.loads(run(scanner, "-I", "-m", "pip", "--isolated",
                                          "list", "--format=json", env=env).stdout))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target-python", required=True, help="Python in the disposable CI target venv")
    args = parser.parse_args()
    target = str(Path(args.target_python).absolute())
    try:
        # Restrict to actual target site-packages, not the host or scanner environment.
        paths = json.loads(run(target, "-c", "import json,sysconfig; print(json.dumps(sorted({sysconfig.get_path(k) for k in ('purelib','platlib')})))").stdout)
        if not paths or not all(Path(p).is_dir() for p in paths):
            raise ValueError("target installation paths unavailable")
        path_args = [item for path in paths for item in ("--path", path)]
        before = json.loads(run(target, "-m", "pip", "list", "--format=json", *path_args).stdout)
        print("STACK_SNAPSHOT " + json.dumps(before, sort_keys=True), flush=True)
        print("STACK_INVENTORY_SHA256 " + snapshot_fingerprint(before), flush=True)
        scanner_target, lock, pins, lock_digest = select_lock(
            Path(__file__).resolve().parents[1] / "locks" / "sca", require_verified=True)
        toolchain_audit = query_osv(pins)
        print("STACK_SCANNER " + json.dumps(toolchain_audit | {"target": scanner_target,
              "lock_sha256": lock_digest}, sort_keys=True), flush=True)
        if toolchain_audit["status"] != "NO_KNOWN_FINDINGS":
            return 1
        with TemporaryDirectory(prefix="tinvest-auditor-") as directory:
            venv.EnvBuilder(with_pip=True).create(directory)
            scanner = str(Path(directory) / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python"))
            prepare_scanner(scanner, lock, pins)
            audit = run(scanner, "-I", "-m", "pip_audit", "--format=json", "--desc=off",
                        "--aliases=on", "--progress-spinner=off", "--timeout=15",
                        *path_args, timeout=300, check=False)
            try:
                report = json.loads(audit.stdout)
            except json.JSONDecodeError:
                print(f"STACK_AUDIT_ERROR invalid or missing JSON; exit={audit.returncode}", file=sys.stderr)
                return 1
            verify_inventory(pins, json.loads(run(scanner, "-I", "-m", "pip", "--isolated",
                                                   "list", "--format=json").stdout))
        after = json.loads(run(target, "-m", "pip", "list", "--format=json", *path_args).stdout)
        if index_rows(before) != index_rows(after):
            raise ValueError("target environment changed during scan")
        result = summarize(before, report, audit.returncode)
        print("STACK_AUDIT " + json.dumps(result, sort_keys=True), flush=True)
        return int(result["status"] == "FAIL")
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        print(f"STACK_AUDIT_ERROR {type(error).__name__}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
