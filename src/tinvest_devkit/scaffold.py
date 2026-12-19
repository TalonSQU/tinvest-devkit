from __future__ import annotations

import keyword
import re
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path


PROJECT_NAME_PATTERN = re.compile(r"[A-Za-z][A-Za-z0-9_-]*")
WINDOWS_DEVICE_NAME = re.compile(r"(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])", re.I)
RESERVED_DISTRIBUTIONS = {"tinvest-devkit", "t-tech-investments", "pytest"}
RESERVED_IMPORTS = {"tinvest_devkit", "t_tech", "pytest"}


@dataclass(frozen=True)
class ScaffoldResult:
    project_name: str
    package_name: str
    project_path: Path
    created_files: tuple[Path, ...]


def normalize_package_name(
    project_name: str,
) -> str:
    return project_name.lower().replace(
        "-",
        "_",
    )


def validate_project_name(
    project_name: str,
) -> None:
    if not project_name:
        raise ValueError(
            "project_name is required"
        )

    if not PROJECT_NAME_PATTERN.fullmatch(
        project_name
    ):
        raise ValueError(
            "project_name may contain only "
            "letters, digits, hyphens and underscores "
            "and must start with a letter"
        )
    package_name = normalize_package_name(project_name)
    if not project_name[-1].isalnum():
        raise ValueError("project_name must end with a letter or digit")
    if not package_name.isidentifier() or keyword.iskeyword(package_name):
        raise ValueError("project_name must normalize to a valid Python identifier")
    if WINDOWS_DEVICE_NAME.fullmatch(project_name) or WINDOWS_DEVICE_NAME.fullmatch(package_name):
        raise ValueError("project_name is a reserved Windows device name")
    distribution_name = re.sub(r"[-_]+", "-", project_name.lower())
    if (distribution_name in RESERVED_DISTRIBUTIONS or package_name in RESERVED_IMPORTS
            or package_name in sys.stdlib_module_names):
        raise ValueError("project_name conflicts with a required Python package")


def _write_text(
    path: Path,
    content: str,
) -> None:
    path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    path.write_text(
        content.strip() + "\n",
        encoding="utf-8",
        newline="\n",
    )


def _project_files(
    *,
    project_name: str,
    package_name: str,
) -> dict[str, str]:
    return {
        ".env.example": (
            "TINVEST_TOKEN=\n"
            "TINVEST_ACCOUNT_ID=\n"
        ),
        ".gitignore": """
.env
.venv/
__pycache__/
.pytest_cache/
*.pyc
*.pyo
*.sqlite3
*.db
*.db-journal
*.db-wal
*.db-shm
*.sqlite3-journal
*.sqlite3-wal
*.sqlite3-shm
dist/
build/
*.egg-info/
""",
        ".gitattributes": """
* text=auto

*.py   text eol=lf
*.md   text eol=lf
*.html text eol=lf
*.css  text eol=lf
*.ini  text eol=lf
*.txt  text eol=lf
*.json text eol=lf
*.yml  text eol=lf
*.yaml text eol=lf
*.toml text eol=lf

*.cmd  text eol=crlf
*.bat  text eol=crlf
*.ps1  text eol=crlf

*.sqlite3 binary
*.db      binary
*.png     binary
*.jpg     binary
*.jpeg    binary
*.gif     binary
*.ico     binary
""",
        "pyproject.toml": f"""
[build-system]
requires = ["setuptools>=84.1.0"]
build-backend = "setuptools.build_meta"

[project]
name = "{project_name.lower()}"
version = "0.1.0"
description = "T-Invest project generated with tinvest-devkit"
requires-python = ">=3.11"

dependencies = [
    "tinvest-devkit>=0.1.0",
]

[tool.setuptools.packages.find]
where = ["src"]
""",
        "pytest.ini": """
[pytest]
testpaths = tests
python_files = test_*.py
python_classes = Test*
python_functions = test_*
addopts = -ra
""",
        "README.md": f"""
# {project_name}

[Русский — оригинал](README.md) | [English](README.en.md)

Проект Т-Инвестиций, созданный с tinvest-devkit.

## Настройка

Создайте локальный .env из .env.example.

~~~text
TINVEST_TOKEN=
TINVEST_ACCOUNT_ID=
~~~

Токен обязателен. ID счёта необязателен для получения списка счетов.

Используйте токен только для чтения. Не добавляйте настоящий .env в Git.

## Старт

Приложение использует TInvestReadClient, load_settings, pytest и src-layout.
Подготовка окружения и установка зависимостей выполняются этапом bootstrap.

[Архитектура](docs/ARCHITECTURE.md)
""",
        "README.en.md": f"""
# {project_name}

[Русский — оригинал](README.md) | [English](README.en.md)

T-Invest project generated with tinvest-devkit.

## Configuration

Create local .env from .env.example.

~~~text
TINVEST_TOKEN=
TINVEST_ACCOUNT_ID=
~~~

A token is required. Account ID is optional for account discovery.

Use a read-only token. Never commit the real .env.

## Starter

The application uses TInvestReadClient, load_settings, pytest and src-layout.
Environment setup and dependency installation are handled by bootstrap.

[Architecture](docs/ARCHITECTURE.en.md)
""",
        "docs/ARCHITECTURE.md": f"""
# {project_name} — архитектура

[Русский — оригинал](ARCHITECTURE.md) | [English](ARCHITECTURE.en.md)

Специфичная интеграция SDK Т-Инвестиций находится за слоем tinvest-devkit.

Поток данных: T-Invest API → tinvest-devkit → код приложения.

Прикладной учёт, хранение, аналитика, стратегии и интерфейсы принадлежат этому проекту.
Доступ к брокерскому API только на чтение.

[Начало работы](../README.md)
""",
        "docs/ARCHITECTURE.en.md": f"""
# {project_name} — architecture

[Русский — оригинал](ARCHITECTURE.md) | [English](ARCHITECTURE.en.md)

T-Invest SDK-specific integration is kept behind tinvest-devkit.

Data flow: T-Invest API → tinvest-devkit → application code.

Application accounting, persistence, analytics, strategies and interfaces belong to this project.
Broker API access is read-only.

[Getting started](../README.en.md)
""",
        f"src/{package_name}/__init__.py": (
            f'"""{project_name} application package."""\n'
        ),
        f"src/{package_name}/main.py": """
from __future__ import annotations

from tinvest_devkit.client import TInvestReadClient
from tinvest_devkit.config import load_settings


def main() -> None:
    settings = load_settings()
    client = TInvestReadClient(
        settings
    )

    accounts = client.get_accounts()

    print(
        "T-Invest connection OK. "
        f"Accounts available: {len(accounts)}"
    )


if __name__ == "__main__":
    main()
""",
        "tests/__init__.py": "",
        "tests/test_smoke.py": f"""
import {package_name}.main


def test_application_module_imports() -> None:
    assert {package_name}.main is not None
""",
    }


def scaffold_project(
    project_name: str,
    *,
    destination: str | Path = ".",
) -> ScaffoldResult:
    validate_project_name(
        project_name
    )

    package_name = normalize_package_name(
        project_name
    )

    destination_path = Path(
        destination
    ).expanduser().resolve()

    project_path = (
        destination_path
        / project_name
    )

    if project_path.exists():
        raise FileExistsError(
            f"target already exists: {project_path}"
        )

    project_path.mkdir(
        parents=True,
        exist_ok=False,
    )

    files = _project_files(
        project_name=project_name,
        package_name=package_name,
    )

    created_files: list[Path] = []

    try:
        for relative_path, content in files.items():
            file_path = (
                project_path
                / relative_path
            )

            _write_text(
                file_path,
                content,
            )

            created_files.append(
                file_path
            )
    except Exception:
        shutil.rmtree(
            project_path,
            ignore_errors=True,
        )
        raise

    return ScaffoldResult(
        project_name=project_name,
        package_name=package_name,
        project_path=project_path,
        created_files=tuple(
            created_files
        ),
    )
