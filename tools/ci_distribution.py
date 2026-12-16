"""Build and inspect distributions from a disposable tracked source copy."""
from __future__ import annotations

import json
import os
from pathlib import Path, PurePosixPath
import subprocess
import sys
import tarfile
import tempfile
import zipfile

from tools.reproduce_wheel import ROOT, copy_checkout, only_file, sha256


def forbidden(name):
    path = PurePosixPath(name)
    return (path.is_absolute() or ".." in path.parts or ".env" in path.parts
            or path.suffix in {".db", ".sqlite3"})


def inspect_wheel(path):
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        if (len(names) != len(set(names)) or archive.testzip() is not None
                or any(forbidden(name) for name in names)
                or "tinvest_devkit/client.py" not in names):
            raise ValueError("unexpected wheel content")
    return len(names)


def inspect_sdist(path, source):
    expected = {p.relative_to(source).as_posix()
                for p in [*source.glob("*.md"), *(source / "docs").rglob("*.md")]}
    with tarfile.open(path, "r:gz") as archive:
        members = archive.getmembers()
        names = [member.name for member in members]
        if (len(names) != len(set(names)) or any(forbidden(name) for name in names)
                or any(not (m.isfile() or m.isdir()) for m in members)):
            raise ValueError("unexpected source archive content")
        roots = {PurePosixPath(name).parts[0] for name in names if PurePosixPath(name).parts}
        if len(roots) != 1:
            raise ValueError("expected one source distribution root")
        files = {name.split("/", 1)[1] for name in names if "/" in name}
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
            result = {
                "status": "PASS", "commit": commit,
                "wheel_entries": inspect_wheel(wheel),
                "documentation_files": inspect_sdist(sdist, source),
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
