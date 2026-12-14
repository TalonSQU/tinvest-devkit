# Troubleshooting

[Русский — оригинал](TROUBLESHOOTING.md) | [English](TROUBLESHOOTING.en.md)

Start with diagnostics:

~~~powershell
tinvest-devkit doctor
python -m tinvest_devkit doctor
~~~

## Installation and configuration

| Symptom | Action |
|---|---|
| t-tech-investments cannot be installed | Check network, TLS, Python 3.11+, pip and the pinned Invest-SDK archive. SHA-256 is in requirements.txt and pyproject.toml; supported version is 1.49.3. |
| TINVEST_TOKEN is required | Create local .env from .env.example and enter a valid read-only token. Never put it in the example. |
| TINVEST_ACCOUNT_ID is required | Specify a broker ID in .env or explicitly in the method argument. |
| Multiple accounts | Choose a specific ID; the first account is not implicitly correct. |
| No module named tinvest_devkit | Install into the Python virtual environment actually in use. |
| Console script not found | Check .venv/Scripts/tinvest-devkit.exe on Windows; reinstall in the current venv. |

~~~powershell
python -m pip install -r requirements.txt
python -m pip install -e .
$PY = Join-Path $PWD ".venv/Scripts/python.exe"
& $PY -m pip install -e .
& $PY -m tinvest_devkit --help
~~~

~~~text
TINVEST_TOKEN=
TINVEST_ACCOUNT_ID=
~~~

Account discovery example (keep output local):

~~~python
from tinvest_devkit.client import TInvestReadClient
from tinvest_devkit.config import load_settings

client = TInvestReadClient(load_settings())
for account in client.get_accounts():
    print(account.account_id, account.name)
~~~

## Connectivity and doctor

Broker API connection failed: possible causes include network, DNS/TLS, service outage, invalid/revoked token or transient gRPC failure. Address the first confirmed FAIL; do not repeat identical commands without new evidence.

UNAVAILABLE: the client retries up to three attempts with 0.5 and 1.0-second delays. If all fail, check network and API availability. UNAUTHENTICATED is not retried: check token validity, revocation, whitespace, the correct .env and environment variable precedence. Do not disable TLS.

NOT READY means a blocking failure: token, SDK, connection, unavailable or unselected account, positions, portfolio or market data. READY WITH WARNINGS means no FAIL, but warnings need attention. READY is a successful current check, not a guarantee of future requests.

## FIGI warnings

SDK 1.49.3 may emit DeprecationWarning: GetCandlesRequest.figi is deprecated. A deprecated field in an SDK class does not mean the devkit passes that field. Use instrument_id and determine warning origin before suppressing it. Historical 61 passed, 16 warnings refers to 0.1.0; baseline CI on 2026-12-14 reported 79 passed, 16 warnings. Warnings are not failed tests.

## New projects and bootstrap

| Symptom | Action |
|---|---|
| Project already exists | new refuses to overwrite an existing directory; choose another destination/name. Remove only confirmed temporary projects. |
| Project name is rejected | ASCII letters, digits, hyphens and underscores; first character must be a letter or digit. For valid imports choose a name starting with a letter that is not a Python keyword. |
| Package name differs | Demo-Invest becomes demo_invest: lowercase and replace hyphens with underscores. |
| Files only | Use --no-bootstrap. |
| No Git | Use --no-git. |
| venv failure | Check python --version, permissions and free space. |
| pip failure | Check network, official pinned archive, pip and Python; bootstrap does not hide command failures. |
| Git not found | git --version or --no-git. |
| Generated tests fail | Run pytest and compileall inside its .venv. |
| Devkit not available from PyPI | Bootstrap installs the local editable devkit from its checkout; do not store the absolute path in generated source. |

Invalid examples: -project, _project, bad name, project/path, project!. The current validation does not guarantee that every accepted name is a valid Python identifier.

~~~powershell
tinvest-devkit new MyProject --no-bootstrap
tinvest-devkit new MyProject --no-git
python --version
git --version
$PY = Join-Path $PWD ".venv/Scripts/python.exe"
& $PY -m pytest
& $PY -m compileall -q src tests
~~~

## Git and secrets

If .env was published, immediately revoke the token, create a new one, remove .env from tracked files, verify .gitignore and history; never reuse the exposed token. See [security](SECURITY.en.md).

For an accidental nested repository, inspect changes and history first. Remove only if no needed work remains. git diff --stat does not show untracked files; use git status --short, then git diff --cached --stat after staging.

~~~powershell
git -C "./tinvest-devkit" status
git -C "./tinvest-devkit" log -3 --oneline
git status --short
git diff --cached --stat
git check-attr -a -- README.md
git ls-files --eol
~~~

LF/CRLF warnings: .gitattributes specifies LF for Python/Markdown/TOML/INI and CRLF for PowerShell/CMD/BAT.

## PowerShell

A >> prompt means an unfinished string, quote, bracket, block or here-string. Press Ctrl+C to cancel. An else is not recognized error can occur if else is sent separately after a completed if; submit the complete expression. For large Markdown files containing here-string examples, use safe UTF-8 writing (decode Base64 before writing if used for transport) and verify the result.

## Reporting problems

Remove tokens, account IDs and private financial details. Include the exact sanitized error, Python, SDK and devkit commit:

~~~powershell
python --version
python -m pip show t-tech-investments
git rev-parse --short HEAD
git status
~~~

[Contents](INDEX.en.md)
