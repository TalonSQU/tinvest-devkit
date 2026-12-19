from pathlib import Path

import pytest

from tinvest_devkit.bootstrap import (
    bootstrap_project,
    build_bootstrap_commands,
    resolve_venv_python,
    validate_bootstrap_paths,
)


def make_project(
    root: Path,
) -> Path:
    project = root / "DemoProject"
    project.mkdir()

    (
        project
        / "pyproject.toml"
    ).write_text(
        "[project]\n"
        'name = "demo-project"\n'
        'version = "0.1.0"\n',
        encoding="utf-8",
    )

    return project


def make_devkit(
    root: Path,
) -> Path:
    devkit = root / "tinvest-devkit"
    devkit.mkdir()

    (
        devkit
        / "pyproject.toml"
    ).write_text(
        "[project]\n"
        'name = "tinvest-devkit"\n'
        'version = "0.1.0"\n',
        encoding="utf-8",
    )

    (
        devkit
        / "requirements.txt"
    ).write_text(
        "t-tech-investments @ https://github.com/Invest-SDK/invest-python/"
        "archive/5b3bcca6af9d3a4e0bc347261ee6f6493acfe814.zip"
        "#sha256=f2c167158ec3dbf3eff134817d46246c2c6b5df5258383ee2dfb7fb51dba9271\n",
        encoding="utf-8",
    )

    (devkit / "requirements-dev.txt").write_text("pytest==9.2.0\n", encoding="utf-8")
    return devkit


def test_validate_bootstrap_paths(
    tmp_path,
) -> None:
    project = make_project(
        tmp_path
    )
    devkit = make_devkit(
        tmp_path
    )

    resolved_project, resolved_devkit = (
        validate_bootstrap_paths(
            project,
            devkit,
        )
    )

    assert (
        resolved_project
        == project.resolve()
    )

    assert (
        resolved_devkit
        == devkit.resolve()
    )


def test_missing_project_is_rejected(
    tmp_path,
) -> None:
    devkit = make_devkit(
        tmp_path
    )

    with pytest.raises(
        FileNotFoundError,
        match="project directory not found",
    ):
        validate_bootstrap_paths(
            tmp_path / "missing",
            devkit,
        )


def test_missing_project_pyproject_is_rejected(
    tmp_path,
) -> None:
    project = (
        tmp_path
        / "project"
    )
    project.mkdir()

    devkit = make_devkit(
        tmp_path
    )

    with pytest.raises(
        FileNotFoundError,
        match=(
            "generated project "
            "pyproject.toml not found"
        ),
    ):
        validate_bootstrap_paths(
            project,
            devkit,
        )


def test_missing_devkit_is_rejected(
    tmp_path,
) -> None:
    project = make_project(
        tmp_path
    )

    with pytest.raises(
        FileNotFoundError,
        match="devkit directory not found",
    ):
        validate_bootstrap_paths(
            project,
            tmp_path / "missing",
        )


def test_missing_devkit_requirements_is_rejected(
    tmp_path,
) -> None:
    project = make_project(
        tmp_path
    )

    devkit = (
        tmp_path
        / "devkit"
    )
    devkit.mkdir()

    (
        devkit
        / "pyproject.toml"
    ).write_text(
        "[project]\n"
        'name = "tinvest-devkit"\n',
        encoding="utf-8",
    )

    with pytest.raises(
        FileNotFoundError,
        match=(
            "tinvest-devkit "
            "requirements.txt not found"
        ),
    ):
        validate_bootstrap_paths(
            project,
            devkit,
        )


def test_resolve_venv_python(
    tmp_path,
    monkeypatch,
) -> None:
    project = (
        tmp_path
        / "project"
    )

    monkeypatch.setattr(
        "tinvest_devkit.bootstrap.sys.platform",
        "win32",
    )

    result = resolve_venv_python(
        project
    )

    assert result == (
        project.resolve()
        / ".venv"
        / "Scripts"
        / "python.exe"
    )


def test_build_bootstrap_commands(
    tmp_path,
    monkeypatch,
) -> None:
    project = make_project(
        tmp_path
    )
    devkit = make_devkit(
        tmp_path
    )

    monkeypatch.setattr(
        "tinvest_devkit.bootstrap.sys.platform",
        "win32",
    )

    commands = build_bootstrap_commands(
        project,
        devkit,
        host_python="C:/Python311/python.exe",
    )

    assert len(commands) == 10

    assert commands[0].args == (
        "C:/Python311/python.exe",
        "-m",
        "venv",
        ".venv",
    )

    venv_python = str(
        project.resolve()
        / ".venv"
        / "Scripts"
        / "python.exe"
    )

    assert commands[1].args == (
        venv_python,
        "-m",
        "pip",
        "install",
        "--upgrade",
        "pip",
        "setuptools>=84.1.0",
    )

    assert commands[2].args == (
        venv_python,
        "-m",
        "pip",
        "install",
        "-r",
        str(
            devkit.resolve()
            / "requirements.txt"
        ),
    )

    assert commands[3].args == (
        venv_python,
        "-m",
        "pip",
        "install",
        "-e",
        str(
            devkit.resolve()
        ),
        "--no-deps",
    )

    assert commands[4].args == (
        venv_python,
        "-m",
        "pip",
        "install",
        "-r",
        str(devkit.resolve() / "requirements-dev.txt"),
    )

    assert commands[5].args == (
        venv_python,
        "-m",
        "pip",
        "install",
        "-e",
        ".",
        "--no-deps",
    )

    assert commands[6].args == ("git", "init", "--initial-branch=main")

    assert commands[7].args == (venv_python, "-m", "pip", "check")
    assert commands[8].args == (
        venv_python,
        "-m",
        "pytest",
    )

    assert commands[9].args == (
        venv_python,
        "-m",
        "compileall",
        "-q",
        "src",
        "tests",
    )

    assert all(
        command.cwd
        == project.resolve()
        for command
        in commands
    )


def test_build_bootstrap_commands_without_git(
    tmp_path,
    monkeypatch,
) -> None:
    project = make_project(
        tmp_path
    )
    devkit = make_devkit(
        tmp_path
    )

    monkeypatch.setattr(
        "tinvest_devkit.bootstrap.sys.platform",
        "win32",
    )

    commands = build_bootstrap_commands(
        project,
        devkit,
        initialize_git=False,
    )

    args = [
        command.args
        for command in commands
    ]

    assert ("git", "init", "--initial-branch=main") not in args
    assert len(commands) == 9


def test_bootstrap_project_executes_commands(
    tmp_path,
    monkeypatch,
) -> None:
    project = make_project(
        tmp_path
    )
    devkit = make_devkit(
        tmp_path
    )

    monkeypatch.setattr(
        "tinvest_devkit.bootstrap.sys.platform",
        "win32",
    )

    calls = []

    def fake_runner(
        args,
        cwd,
    ) -> None:
        calls.append(
            (
                tuple(args),
                cwd,
            )
        )

    result = bootstrap_project(
        project,
        devkit,
        host_python="C:/Python311/python.exe",
        runner=fake_runner,
    )

    assert len(result.commands) == 10
    assert len(calls) == 10

    assert result.project_path == (
        project.resolve()
    )

    assert result.venv_python == (
        project.resolve()
        / ".venv"
        / "Scripts"
        / "python.exe"
    )

    assert calls == [
        (
            command.args,
            command.cwd,
        )
        for command
        in result.commands
    ]



def test_missing_dev_requirements_fails_before_runner(tmp_path):
    project = make_project(tmp_path)
    devkit = make_devkit(tmp_path)
    (devkit / "requirements-dev.txt").unlink()
    calls = []
    with pytest.raises(FileNotFoundError, match="requirements-dev.txt"):
        bootstrap_project(project, devkit, runner=lambda *args: calls.append(args))
    assert calls == []


def test_bootstrap_refuses_same_project_and_devkit(tmp_path):
    devkit = make_devkit(tmp_path)
    calls = []
    with pytest.raises(ValueError, match="must differ"):
        bootstrap_project(devkit, devkit, runner=lambda *args: calls.append(args))
    assert calls == []


def test_cli_explicit_source_preflight(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from tinvest_devkit import __main__ as cli
    devkit = make_devkit(tmp_path)
    destination = tmp_path / "generated"
    destination.mkdir()
    calls = []
    def fake_bootstrap(project, source, **kwargs):
        calls.append((project, source))
        return SimpleNamespace(venv_python=project / "python")
    monkeypatch.setattr(cli, "bootstrap_project", fake_bootstrap)
    assert cli.main(["new", "DemoProject", "--destination", str(destination), "--devkit-root", str(tmp_path / "missing")]) == 1
    assert not list(destination.iterdir())
    assert cli.main(["new", "DemoProject", "--destination", str(destination), "--devkit-root", str(devkit)]) == 0
    assert calls == [(destination / "DemoProject", devkit.resolve())]


@pytest.mark.parametrize("metadata", ['[project]\nname = "other"\n', "[project", "[project]\n"])
def test_wrong_source_rejected(tmp_path, metadata):
    project = make_project(tmp_path)
    devkit = make_devkit(tmp_path)
    (devkit / "pyproject.toml").write_text(metadata, encoding="utf-8")
    calls = []
    with pytest.raises(ValueError):
        bootstrap_project(project, devkit, runner=lambda *args: calls.append(args))
    assert not calls


@pytest.mark.parametrize("name", [".git", ".venv"])
@pytest.mark.parametrize("directory", [True, False])
def test_existing_bootstrap_target_rejected(tmp_path, name, directory):
    project = make_project(tmp_path)
    devkit = make_devkit(tmp_path)
    target = project / name
    if directory:
        target.mkdir()
    else:
        target.write_text("existing", encoding="utf-8")
    calls = []
    with pytest.raises(FileExistsError, match="fresh"):
        bootstrap_project(project, devkit, runner=lambda *args: calls.append(args))
    assert not calls
    assert target.exists()


def test_no_git_preserves_existing_repository(tmp_path):
    project = make_project(tmp_path)
    devkit = make_devkit(tmp_path)
    (project / ".git").mkdir()
    commands = build_bootstrap_commands(project, devkit, initialize_git=False)
    assert all(c.args[0] != "git" for c in commands)


@pytest.mark.parametrize("name", [".git", ".venv"])
@pytest.mark.parametrize("dangling", [True, False])
def test_bootstrap_rejects_symlink(tmp_path, name, dangling):
    project = make_project(tmp_path)
    devkit = make_devkit(tmp_path)
    destination = tmp_path / "external-target"
    if not dangling:
        destination.mkdir()
    target = project / name
    try:
        target.symlink_to(destination, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("directory symlinks unavailable")
    calls = []
    with pytest.raises(FileExistsError, match="fresh"):
        bootstrap_project(project, devkit, runner=lambda *args: calls.append(args))
    assert not calls
    assert target.is_symlink()
    assert destination.exists() is not dangling
