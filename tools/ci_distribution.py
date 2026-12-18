"""Build and inspect distributions from a disposable tracked source copy."""
from __future__ import annotations

import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import sys
import tarfile
import tempfile
import zipfile

from tools.reproduce_wheel import ROOT, copy_checkout, only_file, sha256


def forbidden(name):
    parts = name.removesuffix("/").split("/")
    for part in parts:
        if (not part or part in {".", ".."} or part.endswith((" ", "."))
                or any(ord(c) < 32 or c in '<>:"|?*\\' for c in part)
                or part.casefold() == ".env"
                or re.fullmatch(r"(?i:CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])",
                                part.split(".")[0].rstrip(" "))):
            return True
    return PurePosixPath(name).suffix.casefold() in {".db", ".sqlite3"}


def colliding(entries):
    seen = {}
    explicit = set()
    files = set()
    parents = set()
    for name, is_dir in entries:
        parts = name.removesuffix("/").split("/")
        key = tuple(part.casefold() for part in parts)
        if key in explicit:
            return True
        explicit.add(key)
        if not is_dir:
            files.add(key)
        parents.update(key[:i] for i in range(1, len(key)))
        for i in range(1, len(parts) + 1):
            prefix = key[:i]
            spelling = tuple(parts[:i])
            if prefix in seen and seen[prefix] != spelling:
                return True
            seen[prefix] = spelling
    return bool(files & parents)


def inspect_wheel(path):
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        if (colliding((e.filename, e.is_dir()) for e in archive.infolist()) or any(stat.S_IFMT(e.external_attr >> 16) not in (0, stat.S_IFDIR if e.is_dir() else stat.S_IFREG)
                       for e in archive.infolist())
                or archive.testzip() is not None
                or any(forbidden(entry.orig_filename) or forbidden(entry.filename)
                       for entry in archive.infolist())
                or "tinvest_devkit/client.py" not in {e.filename for e in archive.infolist() if not e.is_dir()}):
            raise ValueError("unexpected wheel content")
    return len(names)


def inspect_sdist(path, source):
    expected = {p.relative_to(source).as_posix()
                for p in [*source.glob("*.md"), *(source / "docs").rglob("*.md")]}
    with tarfile.open(path, "r:gz") as archive:
        members = archive.getmembers()
        names = [member.name for member in members]
        if (colliding((m.name, m.isdir()) for m in members) or any(forbidden(name) for name in names)
                or any(not (m.isfile() or m.isdir()) for m in members)):
            raise ValueError("unexpected source archive content")
        roots = {PurePosixPath(name).parts[0] for name in names if PurePosixPath(name).parts}
        if len(roots) != 1:
            raise ValueError("expected one source distribution root")
        files = {m.name.split("/", 1)[1] for m in members if m.isfile() and "/" in m.name}
    if not expected or not (expected | {"LICENSE", "requirements.txt"}) <= files:
        raise ValueError("source distribution missing required documentation")
    return len(expected)


def main():
    try:
        if (os.environ.get("GITHUB_ACTIONS") != "true" or
                os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted"):
            raise ValueError("requires disposable GitHub-hosted runner")
        runner_temp = Path(os.environ["RUNNER_TEMP"]).resolve(strict=True)
        if runner_temp.is_relative_to(ROOT):
            raise ValueError("runner temp must be outside checkout")
        with tempfile.TemporaryDirectory(prefix="tdk-distribution-", dir=runner_temp) as directory:
            work = Path(directory)
            source, output = work / "source", work / "output"
            commit = copy_checkout(source)
            output.mkdir()
            subprocess.run([sys.executable, "-m", "pip", "wheel", "--no-deps",
                            "--no-build-isolation", "--wheel-dir", str(output), "."],
                           cwd=source, check=True, timeout=180)
            subprocess.run([sys.executable, "-c",
                            "import sys; from setuptools.build_meta import build_sdist; print(build_sdist(sys.argv[1]))",
                            str(output)], cwd=source, check=True, timeout=180)
            wheel = only_file(output, "*.whl")
            sdist = only_file(output, "*.tar.gz")
            if {p.name for p in output.iterdir()} != {wheel.name, sdist.name}:
                raise ValueError("unexpected distribution output")
            wheel_entries = inspect_wheel(wheel)
            documentation_files = inspect_sdist(sdist, source)
            target = work / "installed"
            subprocess.run([sys.executable, "-m", "pip", "install", "--no-index",
                            "--no-deps", "--target", str(target), str(wheel)],
                           cwd=work, check=True, timeout=180)
            script = "import sys, pathlib, os\nfor key in tuple(os.environ):\n    if key.startswith('TINVEST_'):\n        del os.environ[key]\nsys.path.insert(0, sys.argv[1])\nimport tinvest_devkit\nassert pathlib.Path(tinvest_devkit.__file__).resolve().is_relative_to(pathlib.Path(sys.argv[1]).resolve())\nfrom tinvest_devkit.client import TInvestReadClient, AccountReadScope\nfrom tinvest_devkit.config import Settings, load_settings\nfrom tinvest_devkit.history_store import open_history_store, ArchiveKind\nfrom tinvest_devkit.market_stream import open_last_price_stream, open_order_book_stream, open_trade_stream, open_candle_stream, open_trading_status_stream\nfrom tinvest_devkit.account_stream import open_account_order_stream, open_account_trade_stream\nfrom tinvest_devkit.offline_execution import OrderIntent, CashInstrument, RiskLimits, preview_order, OfflineSimulator\nfrom tinvest_devkit.sandbox_adapter import open_sandbox_client\nfrom tinvest_devkit.scaffold import scaffold_project\nfrom tinvest_devkit.bootstrap import bootstrap_project\nfrom tinvest_devkit.stream_batch import compare_account_batch\nfrom tinvest_devkit.stop_observation_store import open_stop_observation_store\nfrom tinvest_devkit.order_observation_store import open_order_observation_store\nfrom tinvest_devkit.account_stream_journal import open_account_stream_journal\nfrom tinvest_devkit import __main__ as cli\nmain = cli.main\nimport tempfile\nwith tempfile.TemporaryDirectory() as d:\n    assert main(['new', 'SmokeProject', '--destination', d, '--devkit-root', str(pathlib.Path(d)/'missing')]) == 1\n    assert not list(pathlib.Path(d).iterdir())\n    assert main(['new', 'SmokeProject', '--destination', d, '--no-bootstrap']) == 0\n    assert (pathlib.Path(d)/'SmokeProject'/'pyproject.toml').is_file()"
            subprocess.run([sys.executable, "-I", "-c", script, str(target)],
                           cwd=work, check=True, timeout=60)
            rebuilt = work / "rebuilt"
            rebuilt.mkdir()
            subprocess.run([sys.executable, "-I", "-m", "pip", "--isolated", "wheel",
                            "--no-index", "--no-deps", "--no-build-isolation",
                            "--no-cache-dir", "--wheel-dir", str(rebuilt), str(sdist)],
                           cwd=work, check=True, timeout=180)
            rebuilt_wheel = only_file(rebuilt, "*.whl")
            inspect_wheel(rebuilt_wheel)
            if rebuilt_wheel.name != wheel.name:
                raise ValueError("sdist wheel identity mismatch")
            sdist_target = work / "sdist-installed"
            subprocess.run([sys.executable, "-I", "-m", "pip", "--isolated", "install",
                            "--no-index", "--no-deps", "--target", str(sdist_target),
                            str(rebuilt_wheel)], cwd=work, check=True, timeout=180)
            subprocess.run([sys.executable, "-I", "-c", script, str(sdist_target)],
                           cwd=work, check=True, timeout=60)
            result = {
                "status": "PASS", "commit": commit,
                "wheel_entries": wheel_entries,
                "documentation_files": documentation_files,
                "consumer_imports": "PASS", "sdist_consumer_imports": "PASS",
                "wheel_bytes": wheel.stat().st_size, "wheel_sha256": sha256(wheel),
                "sdist_bytes": sdist.stat().st_size, "sdist_sha256": sha256(sdist),
            }
        if work.exists():
            raise RuntimeError("temporary distribution retained")
        print("CI_DISTRIBUTION " + json.dumps(result | {"temporary_source_removed": True},
                                              sort_keys=True), flush=True)
        return 0
    except (OSError, ValueError, RuntimeError, KeyError, subprocess.SubprocessError,
            zipfile.BadZipFile, tarfile.TarError) as error:
        print("CI_DISTRIBUTION " + json.dumps({"status": "BLOCKED",
              "error_type": type(error).__name__}), flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
