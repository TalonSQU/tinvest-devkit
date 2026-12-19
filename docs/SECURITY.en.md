# Security

[Русский — оригинал](SECURITY.md) | [English](SECURITY.en.md)

## Principles

Credentials stay local; production broker access is read-only; sandbox mutations require explicit opt-in; private financial data stays out of Git. Use a read-only T-Invest token.

## Secrets and generated projects

Never commit tokens, real .env files, broker exports, production databases, private information, raw responses or sensitive logs. The repository and scaffold provide only .env.example. A new project never copies credentials or creates a real .env; the user creates it locally.

TINVEST_TOKEN is secret, TINVEST_ACCOUNT_ID is a sensitive broker identifier. Do not disclose them in issues, screenshots, logs, documentation or fixtures. Do not pass tokens on command lines.

## Permissions and API boundary

TInvestReadClient does not place or cancel orders, create stop orders or modify accounts. for_account(account_id) explicitly retrieves accounts, requires exactly one broker ID match and exposes only position, portfolio, operation and order reads. It neither proves account ownership nor replaces authorization; the broker can deny access. Operation history defaults to 100 pages; repeated cursors or exhaustion raise an error instead of returning partial history.

## Diagnostics and tests

Doctor can issue real read-only requests. The report excludes raw exceptions, local .env paths and RPC metadata; failures retain the stage, known gRPC status and predefined missing-configuration messages. Settings excludes token and account ID from repr/str; direct fields and dataclasses.asdict still contain values and must not be shared. During CLI doctor, records from t_tech.invest.logging are sanitized by a temporary filter removed after the call; application levels and handlers are unchanged. Direct run_doctor callers remain responsible for external loggers. Remove position counts and other private information before sharing. Unit tests use fake SDK/services, fake runners and temporary directories without real tokens. Real connectivity is checked separately through doctor.

## Third-party SDK boundaries

Static inspection of SDK 1.49.3 (pinned commit 5b3bcca6) found raw RPC detail logging in t_tech/invest/_errors.py and Sentry initialization in t_tech/invest/_error_hub.py invoked by Client.__enter__. This is not evidence of disclosure or transmission of specific data. Network behavior and telemetry policy remain a separate verification task; the doctor filter is not third-party SDK isolation.

The alternative `t_tech.invest.grpc.Client` in 1.49.3 does not call `init_error_hub` in `__enter__`, but its unary methods accept request objects rather than the current keyword arguments. Stream decorators still call Sentry. A drop-in import replacement is incompatible; a separate adapter and transport verification without real tokens are needed. In 0.1.5 the default transport constructs four legacy unary services through the pinned SDK's create_channel and get_metadata, without Client.__enter__. In 0.1.7 the four adapters use generated unary services and request objects in SDK 1.49.3 without instantiating stream/order services or the alternate Client. This removes that specific Sentry setup path but does not guarantee absence of other process telemetry or change SDK logging behavior. Injected client_factory remains supported and is outside default transport control. Live broker TLS remains unverified; bounded synthetic egress checks are described below.

References: [Python dataclasses](https://docs.python.org/3.11/library/dataclasses.html), [OWASP Logging Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html), [SDK errors](https://github.com/Invest-SDK/invest-python/blob/5b3bcca6af9d3a4e0bc347261ee6f6493acfe814/t_tech/invest/_errors.py), [SDK error hub](https://github.com/Invest-SDK/invest-python/blob/5b3bcca6af9d3a4e0bc347261ee6f6493acfe814/t_tech/invest/_error_hub.py).

## Bootstrap and dependencies

Bootstrap creates .venv, installs dependencies, local devkit and generated package, optionally initializes Git, then runs pip check, tests and compileall. Never transfer credentials. The SDK is pinned to official commit 5b3bcca6af9d3a4e0bc347261ee6f6493acfe814 in [Invest-SDK](https://github.com/Invest-SDK/invest-python), with the archive SHA-256. The route was [announced by T-Bank](https://www.tbank.ru/invest/social/profile/T_InvestAPI/f1923306-7574-4360-9757-6b3a0013318c/) when its registry was unavailable. Do not substitute a third-party index or mirror without provenance verification. Never disable TLS.

## Git and accidental exposure

Git and source distribution exclude `.db`, `.sqlite3` and their SQLite journal/WAL/SHM sidecars. This does not protect already tracked files or arbitrary database names.

Inspect git status, diff and index before committing: exclude .env, databases, exports, diagnostic files and secrets. If a token is exposed, revoke it immediately, create a new token, remove the old one from working files and inspect Git history. Treat the old token as compromised even after removal from the latest commit. Do not republish it.

## Reporting issues

Remove tokens, IDs, financial data, raw responses and .env contents from logs and screenshots before sharing. Do not file public issues with secrets; use sanitized output and synthetic identifiers. CodeQL and tests do not establish the absence of all vulnerabilities.

[Contents](INDEX.en.md) | [Troubleshooting](TROUBLESHOOTING.en.md)

## Installed dependency audit

The additional Stack workflow uses [pip-audit 2.10.1](https://pypi.org/project/pip-audit/2.10.1/) in a separate venv. The scanner is not installed into the target environment, does not upgrade target packages, and receives no broker data. PyPI Advisory Database checks known advisories by name/version; matching a version does not attest artifact provenance. Skipped tinvest-devkit and t-tech-investments are not deemed safe: PARTIAL. Unexpected skips, composition/version mismatches, report errors and findings require investigation. pip check verifies dependency consistency, not CVEs. Do not audit private packages or user environments without authorization.

## New SDK verification boundaries

tools/probe_sdk.py rejects links/redirects outside the official origin and project 238, disallows PyPI fallback, requires a digest and exact wheel identity, and bounds index/wheel/METADATA sizes. The external HTTPS registry remains a trust source; matching digest does not attest a source tag or absence of malicious code. Not an installer; no secrets requested. Inspection of 1.49.3: _errors.py forwards raw details() and tracking ID to t_tech.invest.logging, while _error_hub.py contains separate Sentry machinery for legacy Client/streams. Default unary transport does not initialize the error hub, but this is not a global privacy guarantee; custom logging/telemetry remain outside the bounded synthetic egress checks.

## Scoped diagnostic log protection (0.1.13)

The eight default unary adapters hide details and tracking IDs at the exact t_tech.invest.logging logger before handlers. The filter is active only in the call context; a locked reference count preserves it across overlapping threads. Unrelated logger calls, levels, handlers and Sentry configuration are unchanged. RequestError and original details/metadata remain available to callers: do not print the entire exception. Custom factories, earlier filters, LogRecordFactory and other libraries are outside coverage. Doctor CLI retains its separate protection. Linux CI runs synthetic tests in a separate loopback-only network namespace as an unprivileged UID, observes connect/sendto/sendmsg/sendmmsg with strace and checks a negative control; limited network-attempt evidence, not a sandbox, TLS or complete SDK behavior assessment, nor Windows egress. No real secrets.

`--windows-native` applies only to registry diagnostics, not broker RPC. It uses existing Windows trust, not a new CA. Child environment removes CA overrides and TLS key logging variables, curlrc disabled, automatic client certificate disabled, no HTTP redirects. Application proxy bypass is limited to these requests; system VPN and CAs unchanged. GitHub Windows runner may differ from local trust. TLS_OK or registry digest match is not source attestation.

## SDK 1.55.1 blockers

`python -m tools.compare_sdk_source --help` describes bounded source ZIP/wheel comparison of pinned SHA-256, package contents, version and license. Even matching contents do not attest a build from the commit. Local acceptance: SOURCE_CONTENT_MISMATCH, exit 2; TLS PEM and PEP 621 version differ. Also Pillow 12.3.0 in resolved plan #35 has advisories; fix 13.0.0 violates SDK constraints. Do not add CA, bypass TLS, edit upstream requirements or suppress findings. Working SDK 1.49.3 preserved.

## Experimental Windows WFP audit

The separate `Windows WFP egress` workflow exercises synthetic transport/logging/benchmark tests of the existing pinned SDK on a disposable GitHub-hosted Windows runner. `tools/check_windows_egress.ps1` requires explicit disposable-runner mode and enabled firewall profiles, creates only a temporary outbound block rule for the selected Python (except loopback), backs up/restores audit policy and removes its own rule in finally. Never run on a user workstation or self-hosted runner. Before SDK tests, require a successful IPv4 loopback and WSAEACCES for TCP to RFC 5737 address 192.0.2.1:9, with corresponding WFP Security events 5156/5157. `tools/windows_egress.py` scopes by exact PID, application and record interval, rejects missing/ambiguous records and any non-loopback events in the test process; outputs counts only. Limited single-process observation (not DNS/child-process coverage or a complete sandbox; IPv6 control is reported separately below; broker TLS/live and owner's Windows unverified). Not approval to switch to 1.55.1. See https://learn.microsoft.com/en-us/windows/security/threat-protection/auditing/audit-filtering-platform-connection and https://learn.microsoft.com/en-us/windows/win32/fwp/auditing-and-logging .


## Extended synthetic egress audit (0.1.34)

Shared tools/egress_suite.py requires execution of all collected tests, four exact TLS node IDs and at least 30 prior tests; skips/xfail/errors or an incomplete set fail the gate. Temporary test CA/leaf material is generated separately (tools/synthetic_tls.py); Linux observes preparation with a separate strace in the same namespace, Windows generates before the observed WFP process and claims no preparation network coverage. The observed Python needs no generation: a closed six-file set is validated and temporary data removed by the harness. Not a general sandbox, DNS or all Windows child-process coverage, broker TLS/live, or a production trust change.


## Windows WFP IPv6 control (0.1.35)

A separate PID performs native IPv6 loopback and attempts TCP to documentation address 2001:db8::1:9 (RFC 3849) under the existing rule. VERIFIED requires WSAEACCES (10013) and matching outbound WFP 5157 with TCP/address/port; 10051/10065 without a block event is UNREACHABLE_NOT_VERIFIED, ipv6_control=false. This does not prove a missing route or firewall enforcement. Other results, inconsistent events, missing IPv6 loopback and any allowed external event fail. IPv4 and SDK controls remain mandatory; overall PASS is scoped to them and IPv6 status is separate. No additional route, interface or rule changes. Never run on an owner workstation.

Since 0.1.41 read-only AccountReadScope exposes GetOrders, GetOrderState and GetStopOrders through a narrow lazy adapter. Internal SDK services contain other methods, but the facade does not expose them. This is not a Python sandbox or evidence of live token permissions. The broker may reject a real call.

## Explicit historical archive download

`history_download` is not invoked by the default gRPC client or on import. The only HTTPS origin is fixed; token appears only in Authorization, no redirects or automatic retries, no error bodies exposed. Python/platform trust is not replaced with SDK roots, no TLS bypass. HTTP/ZIP size, directory and rows are bounded; temporary file closes after context exit. Synthetic HTTPS loopback tests trusted, untrusted and wrong-SAN certificates; live broker HTTPS is unverified. Do not publish tokens or downloaded archives.

## Report generation

Separate opt-in `report_tasks` is not a TInvestReadClient/AccountReadScope method and does not run on import. Requires confirm=True, explicit account_id and its unique match in GetAccounts; report creation changes server state but is not a trading mutation. No automatic retries, polling or real credentials in CI. Unknown acknowledgement is not rejection; never automatically resubmit. Do not publish task IDs or financial data.
