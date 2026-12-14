"""Observe a wheel-only hash-lock candidate for the separate SCA toolchain.

No packages installed or executed by this tool. A resolver report is an
observation, not a preapproved lock, provenance attestation, or SCA result.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit

ROOTS = {"pip-audit": "2.10.1", "pip": "26.3.1", "setuptools": "84.2.1"}
MAX_REPORT = 8 * 1024 * 1024
DIGEST = re.compile(r"[a-f0-9]{64}")
NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
VERSION = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9.!+_-]*")


def target_environment():
    python = f"{sys.version_info.major}.{sys.version_info.minor}"
    machine = platform.machine().lower()
    if (sys.platform not in {"linux", "win32"} or python not in {"3.11", "3.12", "3.13", "3.14"}
            or machine not in {"amd64", "x86_64"} or platform.python_implementation() != "CPython"):
        raise ValueError("unsupported target")
    return {"sys_platform": sys.platform, "python_version": python,
            "platform_machine": platform.machine(), "implementation_name": "cpython"}


def review_report(report: dict, target: dict) -> dict:
    if report["version"] != "1":
        raise ValueError("unsupported resolver report")
    if any(report["environment"][key] != value for key, value in target.items()):
        raise ValueError("target marker environment differs")
    rows = {}
    requested = set()
    for item in report["install"]:
        name = re.sub(r"[-_.]+", "-", item["metadata"]["name"]).lower()
        version = item["metadata"]["version"]
        if (not NAME.fullmatch(name) or not VERSION.fullmatch(version) or name in rows
                or item["is_yanked"] is not False or item["is_direct"] is not False
                or type(item["requested"]) is not bool):
            raise ValueError("unexpected distribution")
        if item["requested"]:
            requested.add(name)
        info = item["download_info"]
        url = urlsplit(info["url"])
        filename = url.path.rsplit("/", 1)[-1]
        digest = info["archive_info"]["hashes"]["sha256"]
        if (url.scheme != "https" or url.netloc != "files.pythonhosted.org"
                or url.query or url.fragment or not filename.endswith(".whl")
                or not re.fullmatch(r"[a-zA-Z0-9_.+!-]+\.whl", filename)
                or not DIGEST.fullmatch(digest) or digest == "0" * 64):
            raise ValueError("invalid wheel origin, format or digest")
        rows[name] = {"version": version, "sha256": digest, "filename": filename}
    if requested != ROOTS.keys() or any(rows.get(name, {}).get("version") != version
                                       for name, version in ROOTS.items()):
        raise ValueError("missing or changed toolchain root")
    if len(rows) <= len(ROOTS):
        raise ValueError("incomplete dependency observation")
    lock = "".join(f'{name}=={row["version"]} --hash=sha256:{row["sha256"]}\n'
                   for name, row in sorted(rows.items()))
    return {"status": "LOCK_CANDIDATE_OBSERVED", "target": target,
            "resolver_pip_version": report["pip_version"], "packages": len(rows),
            "roots": ROOTS, "items": rows, "lock_text": lock,
            "lock_sha256": hashlib.sha256(lock.encode("ascii")).hexdigest(),
            "installed": False, "approved_lock": False, "sca": "NOT_VERIFIED"}


def observe(target: dict) -> dict:
    env = {key: value for key, value in os.environ.items()
           if not key.upper().startswith("PIP_")}
    env["PIP_CONFIG_FILE"] = os.devnull
    with tempfile.TemporaryDirectory(prefix="tdk-sca-lock-") as directory:
        path = Path(directory) / "report.json"
        command = [sys.executable, "-m", "pip", "--disable-pip-version-check", "--no-input",
                   "--no-cache-dir", "install", "--dry-run", "--ignore-installed",
                   "--only-binary=:all:", "--index-url", "https://pypi.org/simple",
                   "--timeout", "15", "--retries", "1", "--report", str(path),
                   *(f"{name}=={version}" for name, version in ROOTS.items())]
        completed = subprocess.run(command, env=env, capture_output=True, timeout=300, check=False)
        if completed.returncode != 0:
            raise RuntimeError("resolver failed")
        with path.open("rb") as stream:
            raw = stream.read(MAX_REPORT + 1)
        if len(raw) > MAX_REPORT:
            raise ValueError("oversized resolver report")
        return review_report(json.loads(raw), target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--observe", action="store_true", required=True,
                        help="explicitly permit public PyPI dry-run without installation")
    parser.parse_args()
    try:
        result = observe(target_environment())
    except (ValueError, KeyError, TypeError, OSError, RuntimeError, subprocess.SubprocessError) as error:
        print("SCA_TOOLCHAIN_PLAN " + json.dumps({"status": "BLOCKED", "error_type": type(error).__name__}))
        return 1
    print("SCA_TOOLCHAIN_PLAN " + json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
