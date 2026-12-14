"""Prepare an exact local build-tool wheelhouse; no installation.

The outer SDK download remains a separate pinned direct URL. --no-index
restricts index lookup, not all network or backend code execution.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PIN = re.compile(r"([a-z][a-z-]+)==([0-9]+\.[0-9]+\.[0-9]+) --hash=sha256:([a-f0-9]{64})")
TOOLS = {"pip", "setuptools", "poetry-core"}


def parse_lock(text):
    pins = {}
    for line in text.splitlines():
        if not line or line.startswith("#"):
            continue
        match = PIN.fullmatch(line)
        if not match:
            raise ValueError("invalid build lock row")
        name, version, digest = match.groups()
        if name in pins or digest == "0" * 64:
            raise ValueError("duplicate or invalid build pin")
        pins[name] = (version, digest)
    if pins.keys() != TOOLS:
        raise ValueError("unexpected build tool set")
    return pins


def verify_wheelhouse(directory, pins):
    expected = {f"{name.replace('-', '_')}-{version}-py3-none-any.whl": digest
                for name, (version, digest) in pins.items()}
    files = list(directory.iterdir())
    if {p.name for p in files} != expected.keys():
        raise ValueError("wheelhouse membership differs")
    for path in files:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 32 * 1024 * 1024:
            raise ValueError("invalid wheelhouse file")
        with path.open("rb") as stream:
            actual = hashlib.file_digest(stream, "sha256").hexdigest()
        if actual != expected[path.name]:
            raise ValueError("wheelhouse digest mismatch")
    return expected


def clean_env():
    env = {k: v for k, v in os.environ.items()
           if not k.upper().startswith("PIP_") and k.upper() not in
           {"PYTHONPATH", "PYTHONHOME", "SSLKEYLOGFILE"}}
    env["PIP_CONFIG_FILE"] = os.devnull
    return env


def run_pip(args, *, cwd, timeout=120):
    return subprocess.run([sys.executable, "-I", "-m", "pip", "--isolated",
                           "--disable-pip-version-check", "--no-input", *args],
                          cwd=cwd, env=clean_env(), capture_output=True, text=True,
                          timeout=timeout, check=False)


def controls(directory, pins):
    with tempfile.TemporaryDirectory(prefix="tdk-build-controls-") as work:
        root = Path(work)
        empty = root / "empty"
        empty.mkdir()
        source = root / "fixture"
        source.mkdir()
        (source / "fixture.py").write_text("VALUE = 1\n", encoding="ascii")
        version = pins["setuptools"][0]
        (source / "pyproject.toml").write_text(
            f'[build-system]\nrequires = ["setuptools=={version}"]\n'
            'build-backend = "setuptools.build_meta"\n'
            '[project]\nname = "tdk-build-control"\nversion = "0.0.1"\n'
            '[tool.setuptools]\npy-modules = ["fixture"]\n', encoding="ascii")
        out = root / "out"
        out.mkdir()
        args = ["wheel", "--no-deps", "--no-index", "--no-cache-dir",
                "--wheel-dir", str(out), "--find-links"]
        denied = run_pip([*args, str(empty), str(source)], cwd=root)
        if (denied.returncode == 0 or "No matching distribution found" not in denied.stderr
                or list(out.iterdir())):
            raise ValueError("missing backend negative control failed")
        allowed = run_pip([*args, str(directory), str(source)], cwd=root)
        if allowed.returncode or [p.name for p in out.iterdir()] != ["tdk_build_control-0.0.1-py3-none-any.whl"]:
            raise ValueError("pinned backend positive control failed")
    return {"missing_backend_rejected": True, "pinned_backend_build": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--destination", type=Path, required=True)
    args = parser.parse_args()
    try:
        # This helper is a CI operation, not a local environment installer.
        if (os.environ.get("GITHUB_ACTIONS") != "true"
                or os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted"):
            raise ValueError("requires disposable GitHub-hosted runner")
        root = Path(os.environ["RUNNER_TEMP"]).resolve(strict=True)
        directory = args.destination.resolve()
        if directory.parent != root or directory.exists():
            raise ValueError("requires fresh direct runner-temp directory")
        lock = ROOT / "locks" / "build-tools.txt"
        pins = parse_lock(lock.read_text(encoding="utf-8"))
        directory.mkdir()
        result = run_pip(["download", "--index-url", "https://pypi.org/simple",
                          "--no-cache-dir", "--only-binary=:all:", "--require-hashes",
                          "--no-deps", "--dest", str(directory), "-r", str(lock)], cwd=ROOT)
        if result.returncode:
            raise RuntimeError("hash-pinned download failed")
        files = verify_wheelhouse(directory, pins)
        checks = controls(directory, pins)
        if verify_wheelhouse(directory, pins) != files:
            raise ValueError("wheelhouse changed during controls")
        print("BUILD_WHEELHOUSE " + json.dumps({
            "status": "PASS", "wheels": files, "controls": checks,
            "scope": "PINNED_INDEX_BUILD_TOOLS", "general_network_sandbox": False
        }, sort_keys=True))
        return 0
    except (ValueError, KeyError, TypeError, OSError, RuntimeError, subprocess.SubprocessError) as error:
        print("BUILD_WHEELHOUSE " + json.dumps({"status": "BLOCKED", "error_type": type(error).__name__}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
