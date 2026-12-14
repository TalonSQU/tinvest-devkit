# Security

[Русский — оригинал](SECURITY.md) | [English](SECURITY.en.md)

## Principles

Credentials stay local; broker access is read-only; private financial data stays out of Git. Use a read-only T-Invest token.

## Secrets and generated projects

Never commit tokens, real .env files, broker exports, production databases, private information, raw responses or sensitive logs. The repository and scaffold provide only .env.example. A new project never copies credentials or creates a real .env; the user creates it locally.

TINVEST_TOKEN is secret, TINVEST_ACCOUNT_ID is a sensitive broker identifier. Do not disclose them in issues, screenshots, logs, documentation or fixtures. Do not pass tokens on command lines.

## Permissions and API boundary

TInvestReadClient does not place or cancel orders, create stop orders or modify accounts. for_account(account_id) explicitly retrieves accounts, requires exactly one broker ID match and exposes only position, portfolio and operation reads. It neither proves account ownership nor replaces authorization; the broker can deny access. Operation history defaults to 100 pages; repeated cursors or exhaustion raise an error instead of returning partial history.

## Diagnostics and tests

Doctor can issue real read-only requests. The ordinary configuration message reports that the token was loaded without printing it. This does not guarantee safe exception text: sanitize output before sharing, removing real IDs, position counts and other private details. Settings contains a token; do not log its repr. Unit tests use fake SDK/services, fake runners and temporary directories without real tokens. Real connectivity is checked separately through doctor.

## Bootstrap and dependencies

Bootstrap creates .venv, installs dependencies, local devkit and generated package, optionally initializes Git, then runs tests and compileall. Never transfer credentials. The SDK is pinned to official commit 5b3bcca6af9d3a4e0bc347261ee6f6493acfe814 in [Invest-SDK](https://github.com/Invest-SDK/invest-python), with the archive SHA-256. The route was [announced by T-Bank](https://www.tbank.ru/invest/social/profile/T_InvestAPI/f1923306-7574-4360-9757-6b3a0013318c/) when its registry was unavailable. Do not substitute a third-party index or mirror without provenance verification. Never disable TLS.

## Git and accidental exposure

Inspect git status, diff and index before committing: exclude .env, databases, exports, diagnostic files and secrets. If a token is exposed, revoke it immediately, create a new token, remove the old one from working files and inspect Git history. Treat the old token as compromised even after removal from the latest commit. Do not republish it.

## Reporting issues

Remove tokens, IDs, financial data, raw responses and .env contents from logs and screenshots before sharing. Do not file public issues with secrets; use sanitized output and synthetic identifiers. CodeQL and tests do not establish the absence of all vulnerabilities.

[Contents](INDEX.en.md) | [Troubleshooting](TROUBLESHOOTING.en.md)
