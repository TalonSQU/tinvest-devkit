"""Reproduce Poetry optional dependency metadata drift on a synthetic fixture.

Explicit hosted-runner-only experiment. Two pinned backends, identical fixture,
no SDK, no real dependency installation, no publication. Not publisher attestation.
"""
from __future__ import annotations

import argparse
from email.parser import BytesParser
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import venv
import zipfile

PINS = {
    "1.9.0": "4e0c9c6ad8cf89956f03b308736d84ea6ddb44089d16f2adc94050108ec1f5a1",
    "2.1.0": "021965ce3e951a705976821e8419fc950d04459c5b7a3f8e315bc74b715efe6f",
}
MANIFEST = """[tool.poetry]
name = "tdk-poetry-fixture"
version = "0.0.1"
description = "Synthetic metadata experiment"
authors = ["Fixture <fixture@example.invalid>"]

[tool.poetry.dependencies]
python = ">=3.8,<4"
requests = "^2.32.3"
pillow = {version = "^12.0.0", optional = true}
colorama = {version = "^0.4.6", optional = true}

[tool.poetry.extras]
feature = ["colorama"]

[build-system]
requires = ["poetry-core"]
build-backend = "poetry.core.masonry.api"
"""
PAYLOAD = b'"""Synthetic fixture; never imported."""\n'
MODULE = "tdk_poetry_fixture/__init__.py"
PREFIX = "tdk_poetry_fixture-0.0.1.dist-info/"
MAX_BYTES = 2 * 1024 * 1024


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def inspect_wheel(path):
    if path.stat().st_size > MAX_BYTES:
        raise ValueError("oversized wheel")
    with zipfile.ZipFile(path) as archive:
        files = archive.infolist()
        names = [entry.filename for entry in files]
        if (len(names) != len(set(names)) or sum(entry.file_size for entry in files) > MAX_BYTES
                or archive.testzip() is not None or archive.read(MODULE) != PAYLOAD):
            raise ValueError("invalid fixture wheel")
        metadata = BytesParser().parsebytes(archive.read(PREFIX + "METADATA"))
        wheel = BytesParser().parsebytes(archive.read(PREFIX + "WHEEL"))
    if (metadata.get_all("Name") != ["tdk-poetry-fixture"]
            or metadata.get_all("Version") != ["0.0.1"]
            or metadata.get_all("Provides-Extra") != ["feature"]
            or metadata.defects):
        raise ValueError("fixture identity or extras mismatch")
    rows = {}
    for value in metadata.get_all("Requires-Dist", []):
        match = re.fullmatch(r'([A-Za-z0-9-]+)\s*(\([^;]+\)|[^;]+)?(?:;\s*(.+))?', value)
        if not match:
            raise ValueError("unsupported fixture metadata")
        name, spec, marker = match.groups()
        if name in rows or name not in {"requests", "pillow", "colorama"} or spec is None:
            raise ValueError("unexpected fixture dependency")
        rows[name] = {"specifier": spec.strip(), "marker": marker}
    return {"requirements": rows, "generator": wheel.get("Generator"),
            "wheel_sha256": digest(path.read_bytes()), "payload_sha256": digest(PAYLOAD)}


def evaluate(old, fixed):
    for result in (old, fixed):
        rows = result["requirements"]
        if ("requests" not in rows or rows["requests"]["marker"] is not None
                or "colorama" not in rows
                or rows["colorama"]["marker"] not in ('extra == "feature"', "extra == 'feature'")):
            raise ValueError("mandatory or named-extra control failed")
    if old["payload_sha256"] != fixed["payload_sha256"]:
        raise ValueError("fixture payload drift")
    before = old["requirements"].get("pillow")
    after = fixed["requirements"].get("pillow")
    if before is not None and before["marker"] is None and after is None:
        return "OPTIONAL_DRIFT_REPRODUCED"
    return "HYPOTHESIS_NOT_REPRODUCED"


def run(python, args, *, cwd, env):
    result = subprocess.run([str(python), "-I", *args], cwd=cwd, env=env,
                            capture_output=True, text=True, timeout=120, check=False)
    if result.returncode:
        # Fixed stage and code, no raw environment or subprocess logs.
        raise RuntimeError(f"experiment subprocess failed: {args[0]}, exit {result.returncode}")
    return result.stdout.strip()


def experiment():
    if (os.environ.get("GITHUB_ACTIONS") != "true"
            or os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted"):
        raise ValueError("requires disposable GitHub-hosted runner")
    env = {k: v for k, v in os.environ.items()
           if k.upper() in {"PATH", "SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT", "LANG", "LC_ALL"}}
    env["PIP_CONFIG_FILE"] = os.devnull
    env["SOURCE_DATE_EPOCH"] = "1700000000"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    results = {}
    with tempfile.TemporaryDirectory(prefix="tdk-poetry-fixture-") as directory:
        root = Path(directory)
        for key in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "TMP", "TEMP", "TMPDIR"):
            env[key] = str(root)
        for version, sha in PINS.items():
            builder = root / ("builder-" + version)
            venv.EnvBuilder(with_pip=True).create(builder)
            python = builder / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
            lock = root / ("backend-" + version + ".txt")
            lock.write_text(f"poetry-core=={version} --hash=sha256:{sha}\n", encoding="ascii")
            run(python, ["-m", "pip", "--isolated", "install", "--index-url", "https://pypi.org/simple",
                         "--disable-pip-version-check", "--no-input", "--no-cache-dir",
                         "--only-binary=:all:", "--require-hashes", "--no-deps", "-r", str(lock)],
                cwd=root, env=env)
            run(python, ["-m", "pip", "--isolated", "check"], cwd=root, env=env)
            reported = run(python, ["-c", "from importlib.metadata import version; print(version('poetry-core'))"],
                           cwd=root, env=env)
            if reported != version:
                raise ValueError("backend version drift")
            fixture = root / ("fixture-" + version)
            fixture.mkdir()
            (fixture / "pyproject.toml").write_bytes(MANIFEST.encode("utf-8"))
            (fixture / "tdk_poetry_fixture").mkdir()
            (fixture / MODULE).write_bytes(PAYLOAD)
            output = root / ("wheel-" + version)
            output.mkdir()
            run(python, ["-c", "from poetry.core.masonry.api import build_wheel; import sys; print(build_wheel(sys.argv[1]))",
                         str(output)], cwd=fixture, env=env)
            wheels = list(output.glob("*.whl"))
            if len(wheels) != 1:
                raise ValueError("expected exactly one wheel")
            results[version] = inspect_wheel(wheels[0])
            if results[version]["generator"] != f"poetry-core {version}":
                raise ValueError("unexpected wheel generator")
            if (fixture / "pyproject.toml").read_bytes() != MANIFEST.encode("utf-8"):
                raise ValueError("fixture changed")
    status = evaluate(results["1.9.0"], results["2.1.0"])
    return {"status": status, "backend_pins": PINS, "fixture_sha256": digest(MANIFEST.encode("utf-8")),
            "results": results, "sdk_installed": False, "fixture_installed": False,
            "publisher_attestation": False, "scope": "SYNTHETIC_LEGACY_POETRY_FIXTURE"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--experiment", required=True, action="store_true")
    parser.parse_args()
    try:
        result = experiment()
    except (ValueError, KeyError, TypeError, OSError, RuntimeError, subprocess.SubprocessError,
            zipfile.BadZipFile) as error:
        print("POETRY_OPTIONAL_DRIFT " + json.dumps({"status": "BLOCKED", "error_type": type(error).__name__}))
        return 1
    print("POETRY_OPTIONAL_DRIFT " + json.dumps(result, sort_keys=True))
    return 0 if result["status"] == "OPTIONAL_DRIFT_REPRODUCED" else 2


if __name__ == "__main__":
    raise SystemExit(main())
