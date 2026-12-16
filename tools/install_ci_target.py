"""Common hash-locked CI/Stack target setup, hosted runners only.

Creates a fresh venv and report directory beneath RUNNER_TEMP. Never changes
the user's environment. The ordinary bootstrap smoke remains independent.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import venv

if __package__:
    from .prepare_build_wheelhouse import clean_env, parse_lock, verify_wheelhouse
    from .reproduce_wheel import copy_checkout
else:
    from prepare_build_wheelhouse import clean_env, parse_lock, verify_wheelhouse
    from reproduce_wheel import copy_checkout

ROOT = Path(__file__).resolve().parents[1]
PROFILES = {"ci", "stack"}


def target_name(system, version, machine):
    if (system not in {"win32", "linux"} or version not in {"3.11", "3.12", "3.13", "3.14"}
            or machine.lower() not in {"amd64", "x86_64"}):
        raise ValueError("unsupported target")
    return f'{"windows" if system == "win32" else "ubuntu"}-py{version}'


def paths_for(root, profile, system):
    if profile not in PROFILES:
        raise ValueError("unknown CI profile")
    work = root / ("tdk-target-" + profile)
    return work, work / "venv" / ("Scripts/python.exe" if system == "win32" else "bin/python")


def commands(python, lock, work, wheelhouse, source):
    pip = [str(python), "-I", "-m", "pip", "--isolated", "--disable-pip-version-check", "--no-input"]
    build = ["install", "--no-index", "--find-links", str(wheelhouse), "--no-cache-dir",
             "--no-deps", "--build-constraint", str(ROOT / "constraints-build.txt")]
    return [
        ("target_wheels", pip + ["install", "--index-url", "https://pypi.org/simple", "--no-cache-dir",
                                "--force-reinstall", "--only-binary=:all:", "--require-hashes", "--no-deps",
                                "--report", str(work / "wheels.json"), "-r", str(lock)]),
        ("wheelhouse", [str(python), "-B", str(ROOT / "tools/prepare_build_wheelhouse.py"),
                        "--destination", str(wheelhouse)]),
        ("sdk", pip + build + ["--require-hashes", "--report", str(work / "sdk.json"),
                               "-r", str(ROOT / "locks/sdk-source.txt")]),
        ("devkit", pip + build + [str(source)]),
        ("inventory", [str(python), "-B", str(ROOT / "tools/check_inventory.py"),
                       "--report", str(work / "wheels.json"), "--report", str(work / "sdk.json")]),
        ("pip_check", pip + ["check"]),
    ]


def export_path(file, line):
    if "\n" in line or "\r" in line:
        raise ValueError("invalid GitHub export")
    with file.open("a", encoding="utf-8", newline="\n") as stream:
        stream.write(line + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=sorted(PROFILES), required=True)
    args = parser.parse_args()
    stage = "preflight"
    try:
        if (os.environ.get("GITHUB_ACTIONS") != "true" or
                os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted"):
            raise ValueError("requires disposable GitHub-hosted runner")
        if platform.python_implementation() != "CPython":
            raise ValueError("requires CPython")
        target = target_name(sys.platform, f"{sys.version_info.major}.{sys.version_info.minor}", platform.machine())
        if args.profile == "ci" and sys.version_info[:2] != (3, 11):
            raise ValueError("CI requires Python 3.11")
        root = Path(os.environ["RUNNER_TEMP"]).resolve(strict=True)
        work, python = paths_for(root, args.profile, sys.platform)
        wheelhouse = root / ("tdk-build-wheelhouse-" + args.profile)
        if work.exists() or wheelhouse.exists():
            raise ValueError("fresh target directories required")
        lock = ROOT / "locks" / (target + ".txt")
        if not lock.is_file():
            raise ValueError("target lock missing")
        work.mkdir()
        stage = "venv"
        venv.EnvBuilder(with_pip=True).create(work / "venv")
        env = clean_env()
        pins = parse_lock((ROOT / "locks/build-tools.txt").read_text(encoding="utf-8"))
        stage = "source_copy"
        with tempfile.TemporaryDirectory(prefix="tdk-ci-source-", dir=work) as temporary:
            source = Path(temporary) / "source"
            copy_checkout(source)
            for stage, argv in commands(python, lock, work, wheelhouse, source):
                subprocess.run(argv, cwd=ROOT, env=env, check=True, timeout=300)
                if stage in {"wheelhouse", "sdk", "devkit"}:
                    verify_wheelhouse(wheelhouse, pins)
        if source.exists():
            raise RuntimeError("temporary build source retained")
        stage = "export"
        # CI needs the same interpreter for tests, build, and the Linux namespace
        # test; Stack deliberately keeps its separate host-side scanner Python.
        export_path(Path(os.environ["GITHUB_ENV"]), "TDK_TARGET_PYTHON=" + str(python))
        if args.profile == "ci":
            export_path(Path(os.environ["GITHUB_PATH"]), str(python.parent))
        print("CI_TARGET_SETUP " + json.dumps({"status": "PASS", "profile": args.profile,
              "target": target, "hash_locked_target": True, "verified_build_wheelhouse": True,
              "inventory_verified": True, "bootstrap_profile": "SEPARATE",
              "temporary_source_removed": True}, sort_keys=True))
        return 0
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError) as error:
        print("CI_TARGET_SETUP " + json.dumps({"status": "BLOCKED", "stage": stage,
              "error_type": type(error).__name__}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
