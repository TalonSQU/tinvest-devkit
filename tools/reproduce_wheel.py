"""Repeat two wheel builds from clean source copies and hash-pinned tools.

Same runner and interpreter, not an independent-machine or cross-OS claim.
No live broker, no installation of either resulting wheel.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import os
import platform
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile

ROOT = Path(__file__).resolve().parents[1]
TOOLS = {"pip": "26.3.1", "setuptools": "84.2.1", "poetry-core": "2.5.0"}
SDK_HASH = "f2c167158ec3dbf3eff134817d46246c2c6b5df5258383ee2dfb7fb51dba9271"


def sha256(path: Path) -> str:
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def inventory():
    result = {}
    for dist in importlib.metadata.distributions():
        name = re.sub(r"[-_.]+", "-", dist.metadata["Name"]).lower()
        if name in result:
            raise RuntimeError("duplicate builder distribution")
        result[name] = dist.version
    return result


def require_tools():
    if sys.prefix == sys.base_prefix or inventory() != TOOLS:
        raise RuntimeError("expected disposable venv with exact pinned builder tools")


def clean_env(epoch: str, seed: str):
    blocked = {"PYTHONPATH", "PYTHONHOME", "SSLKEYLOGFILE"}
    env = {k: v for k, v in os.environ.items()
           if not k.upper().startswith("PIP_") and k.upper() not in blocked}
    env.update(PIP_CONFIG_FILE=os.devnull, PIP_DISABLE_PIP_VERSION_CHECK="1",
               PYTHONNOUSERSITE="1", SOURCE_DATE_EPOCH=epoch, PYTHONHASHSEED=seed)
    return env


def run(*command: str, cwd=ROOT, env=None, capture=False, timeout=180):
    return subprocess.run(command, cwd=cwd, env=env, check=True,
                          capture_output=capture, timeout=timeout).stdout


def git(*args: str):
    return run("git", *args, capture=True)


def tracked_copy(paths: list[str], destination: Path):
    destination.mkdir()
    # Windows temporary paths may use short names or directory aliases.
    # Compare canonical absolute paths on both sides, not resolved vs lexical.
    destination = destination.resolve(strict=True)
    for name in paths:
        source = ROOT / name
        target = destination / name
        if not source.resolve().is_relative_to(ROOT) or not target.resolve().is_relative_to(destination):
            raise RuntimeError("source path outside checkout")
        if source.is_symlink() or not source.is_file():
            raise RuntimeError("expected regular tracked source file")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)


def copy_checkout(destination: Path):
    """Copy only tracked files from a stable, clean tracked Git checkout.

    This is for trusted disposable build sources, not an adversarial sandbox.
    Ignored and untracked files are deliberately excluded.
    """
    if destination.resolve().is_relative_to(ROOT):
        raise RuntimeError("build source must be outside checkout")
    git("diff", "--quiet", "HEAD", "--")
    commit = git("rev-parse", "HEAD").decode("ascii").strip()
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise RuntimeError("invalid checkout commit")
    names = [name for name in git("ls-files", "-z").decode("utf-8").split("\0") if name]
    if (not names or len(names) != len(set(names)) or
            any(Path(name).is_absolute() or ".." in Path(name).parts for name in names)):
        raise RuntimeError("invalid tracked source manifest")
    tracked_copy(names, destination)
    git("diff", "--quiet", "HEAD", "--")
    if git("rev-parse", "HEAD").decode("ascii").strip() != commit:
        raise RuntimeError("checkout changed during copy")
    return commit


def only_file(directory: Path, pattern: str) -> Path:
    paths = sorted(directory.glob(pattern))
    if len(paths) != 1 or not paths[0].is_file():
        raise RuntimeError("expected exactly one artifact")
    return paths[0]


def describe_wheel(path: Path) -> dict:
    with zipfile.ZipFile(path) as archive:
        entries = archive.infolist()
        if len(entries) != len({entry.filename for entry in entries}):
            raise RuntimeError("duplicate wheel member")
        if archive.testzip() is not None:
            raise RuntimeError("invalid wheel CRC")
    return {"filename": path.name, "sha256": sha256(path), "size_bytes": path.stat().st_size,
            "entries": len(entries)}


def compare_wheels(first: Path, second: Path) -> dict:
    a, b = describe_wheel(first), describe_wheel(second)
    return {"first": a, "second": b, "identical": a == b}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--replica", type=int, choices=(1, 2, 3))
    args = parser.parse_args()
    if (args.report is None) != (args.replica is None):
        parser.error("--report and --replica must be supplied together")
    require_tools()
    # Ignore untracked files, but do not build modified tracked sources.
    git("diff", "--quiet", "HEAD", "--")
    commit = git("rev-parse", "HEAD").decode("ascii").strip()
    epoch = git("show", "-s", "--format=%ct", "HEAD").decode("ascii").strip()
    if not epoch.isdecimal() or int(epoch) < 315532800:
        raise RuntimeError("invalid source timestamp")
    names = [name for name in git("ls-files", "-z").decode("utf-8").split("\0") if name]
    if not names or len(names) != len(set(names)):
        raise RuntimeError("invalid tracked source manifest")
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="tdk-repro-") as directory:
        base = Path(directory).resolve(strict=True)
        download = base / "download"
        download.mkdir()
        # Download the exact source once; pip verifies the pinned archive hash.
        run(sys.executable, "-m", "pip", "download", "--no-deps", "--no-build-isolation",
            "--no-cache-dir", "--require-hashes", "--dest", str(download),
            "-r", str(ROOT / "locks/sdk-source.txt"), env=clean_env(epoch, "1"))
        archive = only_file(download, "*.zip")
        if sha256(archive) != SDK_HASH:
            raise RuntimeError("SDK source archive digest mismatch")
        results = {"devkit": [], "sdk": []}
        for seed in ("1", "2"):
            work = base / ("build-" + seed)
            work.mkdir()
            source = work / "source"
            tracked_copy(names, source)
            sdk_source = work / archive.name
            shutil.copyfile(archive, sdk_source)
            env = clean_env(epoch, seed)
            for name, path in (("devkit", source), ("sdk", sdk_source)):
                output = work / name
                output.mkdir()
                # No package resolution or implicit build environment.
                run(sys.executable, "-m", "pip", "wheel", "--no-deps", "--no-index",
                    "--no-build-isolation", "--check-build-dependencies", "--no-cache-dir",
                    "--wheel-dir", str(output), str(path), cwd=work, env=env)
                results[name].append(only_file(output, "*.whl"))
            require_tools()
        comparisons = {name: compare_wheels(*paths) for name, paths in results.items()}
        git("diff", "--quiet", "HEAD", "--")
        if git("rev-parse", "HEAD").decode("ascii").strip() != commit:
            raise RuntimeError("checkout changed during build")
        passed = all(row["identical"] for row in comparisons.values())
        report = {
            "status": "PASS" if passed else "FAIL", "scope": "SAME_RUNNER_TWO_SOURCE_COPIES",
            "commit": commit, "source_date_epoch": int(epoch), "python": sys.version.split()[0],
            "builder": TOOLS, "sdk_source_sha256": SDK_HASH, "wheels": comparisons,
            "elapsed_seconds": round(time.monotonic() - started, 3)
        }
        if args.report is not None:
            report.update(
                replica=args.replica, os=platform.system(), machine=platform.machine(),
                image_os=os.environ["ImageOS"], image_version=os.environ["ImageVersion"],
                run_id=os.environ["GITHUB_RUN_ID"], run_attempt=os.environ["GITHUB_RUN_ATTEMPT"],
            )
            # Never overwrite an existing report or retain built binaries.
            with args.report.open("x", encoding="utf-8") as output:
                json.dump(report, output, sort_keys=True, allow_nan=False)
        print("WHEEL_REPRO " + json.dumps(report, sort_keys=True), flush=True)
        return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
