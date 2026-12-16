"""Exercise the actual bootstrap in a disposable project; never call the broker."""
from __future__ import annotations

import subprocess
import tempfile
import time
import tomllib
from pathlib import Path

from tinvest_devkit.bootstrap import bootstrap_project
from tinvest_devkit.scaffold import scaffold_project

if __package__:
    from .reproduce_wheel import copy_checkout
else:
    from reproduce_wheel import copy_checkout


def main():
    root = Path(__file__).resolve().parents[1]
    pytest_pins = [line.split("==", 1)[1] for line in
                   (root / "requirements-dev.txt").read_text(encoding="utf-8").splitlines()
                   if line.startswith("pytest==")]
    assert len(pytest_pins) == 1, "expected one exact pytest pin"
    expected_version = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    start = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="tinvest-bootstrap-") as directory:
        source = Path(directory) / "devkit-source"
        copy_checkout(source)
        project = scaffold_project("Smoke-Invest", destination=directory).project_path
        result = bootstrap_project(project, source)
        python = str(result.venv_python)
        subprocess.run([python, "-m", "pip", "check"], cwd=project, check=True)
        for package, version in (("pytest", pytest_pins[0]),
                                 ("tinvest-devkit", expected_version), ("smoke-invest", "0.1.0")):
            actual = subprocess.check_output(
                [python, "-c", "from importlib.metadata import version; import sys; print(version(sys.argv[1]))", package],
                cwd=project, text=True,
            ).strip()
            assert actual == version, (package, actual, version)
            print(f"{package}=={actual}", flush=True)
        assert not (project / ".env").exists()
        assert (project / ".env.example").is_file()
        branch = subprocess.check_output(
            ["git", "-C", str(project), "symbolic-ref", "--short", "HEAD"], text=True
        ).strip()
        assert branch == "main", branch
        assert result.venv_python.is_file()
        commands = len(result.commands)
    if source.exists() or project.exists():
        raise RuntimeError("temporary bootstrap sources retained")
    print(f"BOOTSTRAP_SMOKE_PASS commands={commands} elapsed_seconds={time.monotonic()-start:.3f}", flush=True)


if __name__ == "__main__":
    main()
