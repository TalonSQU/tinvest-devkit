# Daily report — 14 December 2026

[Русский — оригинал](DAILY_REPORT_2026-12-14.md) | [English](DAILY_REPORT_2026-12-14.en.md)

Project: tinvest-devkit, version 0.1.1. Day boundary: UTC+03:00. Scope: accessible GitHub session; local Windows sessions unavailable. Initial main: 61ceddfcadca58aa9cd246694efac42b4b000ee7. Infrastructure merge snapshot: dba3db27abb5983edfce63bb0a081de417a48d15. The subsequent documentation commit does not change the version.

## D01. Summary
P1 PARTIAL: remote audit in the accessible scope. P2/P3 COMPLETE for TDK-CI-01: CodeQL synchronized, PR/main checks passed, conflicting updates closed. P4 PARTIAL: branch deletion and local cleanup unavailable. Live broker readiness not claimed.

## D02. Timeline
Inspected main, manifests, client, mapper, config, doctor, docs and CI. Logs dated 2026-11-30 established the cause of #11/#12 failures. Created edc21c3 (Update CodeQL actions together) and feac67b (Group CodeQL dependency updates). PR #13 opened 2026-12-14 05:46:30 UTC, passed checks and merged. After main checks, closed #11 and #12 as superseded, with comments.

## D03. Plan and criteria
| Step | Result | Status |
|---|---|---|
| CI-01 | Diagnosed two failures | DONE |
| CI-02 | Identical CodeQL action SHAs | DONE |
| CI-03 | Dependabot grouping | DONE |
| CI-04 | Diff, authorship, CI and CodeQL | DONE |
| CI-05 | #13 merged, main PASS, #11/12 closed | DONE |
| CLOSE-01 | Remote inventory | DONE |
| CLOSE-02 | Branches and local artifacts | BLOCKED |
| CLOSE-03 | Report and snapshot | REVIEW until documentation integration |

## D04. Functionality
Official SDK read-only facade, own models, Decimal, configuration, doctor, scaffold and bootstrap. Source confirms account scope, UID lookup, ambiguous ticker rejection, finite cursor pagination and UNAVAILABLE retry. Only CI was changed; no new functions or writes.

## D05. Architecture
Preserved config/client/mapper/models/doctor/scaffold/bootstrap separation. 100 pages × 1000 operations = theoretical maximum 100,000 elements if the server respects the limit. Repeated cursor raises an error. Three attempts with 0.5 + 1.0 = 1.5 s delay, excluding RPC time. No grounds for rewriting architecture.

## D06. Research
CodeQL logs #11 (46511441468) and #12 (46511456003) showed mixed 4.39.1/4.39.5 versions. Rerunning would not solve the cause. Used [Dependabot docs](https://docs.github.com/en/code-security/reference/supply-chain-security/dependabot-options-reference): groups/patterns. [CodeQL changelog](https://github.com/github/codeql-action/blob/main/CHANGELOG.md) and exact v4.39.6 tag confirmed release 2026-12-09, SHA 819595899d1cfe1cc8699600736abce75d59edb3. Newer than proposed 4.39.5. [Upstream SDK](https://github.com/Invest-SDK/invest-python) contains 1.51.0 artifact; compatibility not confirmed, SDK retained. Future references: [SDK](https://developer.tbank.ru/invest/release/new_sdk_repo), [deadlines](https://developer.tbank.ru/invest/intro/developer/deadlines), [limits](https://developer.tbank.ru/invest/intro/intro/limits).

## D07. Tests
| Snapshot | CI | CodeQL |
|---|---|---|
| main 61ceddf | 41541475722 success | 41541475789 success |
| PR #11 | 46511441359 success | 46511441468 failure |
| PR #12 | 46511455697 success | 46511456003 failure |
| PR #13 feac67b | 49221956389 success | 49221956325 success |
| main dba3db2 | 49222132456 success | 49222132574 success |

#13 Windows/Linux: 79 passed, 16 warnings each; compileall, pip check, build wheel and inspection PASS. Jobs 151425388486 and 151425389031. Main after merge — both workflows successful. Live broker, sandbox, load/soak and current bootstrap NOT_RUN. Historical RELEASE_0_1_1 is not fresh live acceptance. TLS and required checks retained.

## D08. Metrics
| Metric | Before | After | Δ |
|---|---:|---:|---:|
| Windows pytest, s | 1.59 | 1.00 | -37.1% |
| Linux pytest, s | 0.78 | 0.46 | -41.0% |
| Windows job log interval, s | 55.30 | 53.74 | -2.8% |
| Linux job log interval, s | 21.46 | 15.65 | -27.1% |
| Tests per platform | 79 | 79 | 0 |
| Warnings | 16 | 16 | 0 |
| Wheel files | 15 | 15 | 0 |

Formula (after − before) / before × 100%. Intervals use first/last job log timestamps. Initial jobs 125606445421 and 125606445722; later jobs in D07. One run each with different runner conditions and transitive dependencies: not proof of product speedup. CPU/GPU/RAM/VRAM, P95/P99, throughput, live RPC and wheel bytes NOT_RUN. Static finding: resolve_instrument nested scan per UID is O(u×n), worst-case O(n²); one-pass variant potentially O(n), requiring benchmark and tests.

## D09. Diagnostics
Doctor name/status/detail checks but no full correlation IDs or latency metrics. str(error) and Settings token repr are potential disclosure risks, not confirmed incidents. Synthetic secret negative tests needed. CI logs established the root cause.

## D10. Stack
| Component | Before → after | Note |
|---|---|---|
| Python | 3.11 → 3.11 | Windows/Linux CI |
| t-tech-investments | 1.49.3 → 1.49.3 | pinned commit + SHA-256 |
| pytest | 9.2.0 → 9.2.0 | dev |
| grpcio | 1.85.1 → 1.86.0 | CI dependency resolution |
| grpcio-tools | 1.81.1 → 1.81.2 | transitive |
| protobuf | 6.33.6 → 6.33.6 | CI |
| sentry-sdk | 2.73.0 → 2.78.0 | transitive |
| certifi | 2026.10.23 → 2026.11.20 | transitive |
| setuptools | >=77 | Windows CI 84.2.1 |
| checkout / setup-python | 7.0.1 / 7.1.0 | pinned SHA |
| CodeQL | 4.39.1 → 4.39.6 | both steps, PASS |
| Dependabot | weekly → weekly + group | configuration |

Transitive versions from logs, not manual upgrades. Full EOL/CVE inventory not completed. SDK registry is described upstream; previous TLS issue needs safe verification before channel change.

## D11. Environment
Local Windows, PATH, disks, services, other projects and shared caches unavailable. Cloud git ls-remote DNS resolution failed; GitHub connector used. No PC installations.

## D12. Security
Read-only contract retained; secrets not requested. SDK and Actions pinned; permissions restricted. CodeQL success does not prove absence of all vulnerabilities. SCA/secret scan and real token permissions NOT_RUN.

## D13. Design
Library and CLI, not GUI. Philips/GUI, presentation, dark/light not applicable to CI goal. Real CLI UX not checked separately.

## D14. Git and versions
Version 0.1.1 unchanged. edc21c3 and feac67b author/committer TalonSQU; dba3db2 author TalonSQU, committer web-flow. Messages checked against diffs. Historical Merge pull request #4 / chore(deps-dev) less natural; history not rewritten. No new releases/tags. Historical Protect main rules in RELEASE_0_1_1; separate fresh ruleset export unavailable at that time, merge without bypass.

## D15. Cleanliness
Before: 0 open issues, 2 PRs, 8 remote branches including main. After infrastructure merge: 0 issues, 0 PRs, 9 remote branches including working branch. Next branch page empty. GitHub size 165 KiB before/after — metadata, not physical disk.
Five branches had zero unique commits relative to initial main: codex/release-0-1-1-docs (0 ahead/9 behind), codex/release-0.1.1-docs (0/11), codex/tinvest-devkit-0.1.1 (0/13), dependabot/github_actions/actions/checkout-7.0.1 (0/7), dependabot/github_actions/actions/setup-python-7.1.0 (0/4). #11/#12 branches each changed one version, functionally superseded by #13. codex/codeql-version-sync retained until documentation acceptance. main KEEP; others REVIEW pending fresh refs, protection, local worktrees, processes and user changes. Connector lacks delete-ref.

## D16. Skills
Read Project Audit, Repository Workflow and Project Cleanup from TESSERA v0.1.1; applied source comparison, exact SHA, CI and branch classification manually. No local skill scripts, installation or autoactivation.

## D17. Cleanup
Closed two superseded PRs, merged and closed one new PR. Branches classified, not deleted. Local sizes and physical savings unknown. No destructive reset/clean/prune/force push. History, source and evidence preserved.

## D18. Resources
No GUI, local processes, containers, test servers or broker requests started. GitHub CI completed; no unrelated jobs canceled. User processes and monitor untouched.

## D19. Backlog
| Priority | Finding | Next action |
|---|---|---|
| P1 | SDK 1.49.3 vs 1.51.0 | Exact SDK diff, isolated regression, bootstrap, real read-only smoke |
| P1 | Settings token repr and doctor str(error) | Negative tests, sanitization |
| P1 | No explicitly enforced RPC deadline | SDK/interceptor, bounded timeout, failure tests |
| P1 | No live multi-account acceptance | Read-only token, exact ID and response validation |
| P2 | O(n²) worst-case resolve_instrument | One-pass variant and benchmark |
| P2 | New SDK client each call | Measure cold/warm latency, channel reuse, lifecycle, limits |
| P2 | No runtime latency/throughput/SCA baseline | Reproducible metrics |
| P2 | Old owner Sashido01, DEVELOPMENT 61 vs 79 tests | Align docs |
| P2 | AGENTS.md and CHECKPOINT.md not found at inspected paths | Inventory existing docs |
| P3 | CI only 3.11 while requires-python >=3.11 | Check current Python versions and SDK |

Not implemented to avoid expanding the CI goal.

## D20. Blockers
Local environment/data/other sessions unavailable; connector cannot delete refs. First merge call rejected by validation due to parameter name; corrected without changing state before valid request.

## D21. AI efficiency
One active line, one accepted infrastructure task, two commits, one product PR and two superseded PRs closed. No unjustified CI reruns. AI token count, Codex limit and compute time unknown. Existing Actions and Dependabot reused.

## D22. Readiness
TDK-CI-01 COMPLETE: same SHA, group, exact PR PASS, merge, main PASS, old PRs closed. Next actual grouped PR not yet observed. P1/P4 PARTIAL. No arbitrary product readiness percentage.

## D23. Next session / checkpoint
TalonSQU/tinvest-devkit, version 0.1.1, infrastructure HEAD dba3db2; verify documentation HEAD separately. TDK-CI-01 complete, no new goal activated. First remaining action: finish CLOSE — verify local/remote Git, worktrees, processes, measure before/after safe cleanup, remove only accepted and unused refs. After a separate start, proposed goal: official SDK compatibility and read-only safety, starting with baseline and exact SDK diff.

## D24. Limitations
Not all source code read at that point. No local access, complete dependency/CVE audit, E2E or physical size. This report records a snapshot before its documentation commit; verify integration separately without a self-updating HEAD loop.

## R01–R35 coverage
| R | Assessment | Reason |
|---|---|---|
| 01–02 | PARTIAL | Product/scope/goal known, local facts unavailable |
| 03–04 | PARTIAL | README/docs read; AGENTS/CHECKPOINT not found at root paths |
| 05–06 | PASS for CI goal | Goal and sequence recorded |
| 07–08 | PASS within scope | Deterministic comparison and three TESSERA procedures manually applied |
| 09 | NOT_APPLICABLE | Existing project |
| 10 | PARTIAL | Architecture and selected source files |
| 11–13 | PARTIAL | Manifests, CI versions, upstream; no complete local audit |
| 14–16 | PARTIAL | Read-only, CodeQL, doctor; not all checks |
| 17–20 | PARTIAL | CI metrics, no runtime baseline |
| 21–22 | PASS for failure | Official sources, two logs, root cause fixed |
| 23 | PARTIAL | One line, AI usage unavailable |
| 24–27 | PARTIAL | Remote SHA/author/CI/PR, local Git and branch deletion unavailable |
| 28 | PARTIAL | Docs and backlog within scope |
| 29–31 | NOT_APPLICABLE to CI | Not GUI work |
| 32–33 | PARTIAL | CI completed, remote inventory, no local cleanup |
| 34 | PASS for report | Facts, constraints and metrics |
| 35 | PARTIAL | Four procedures read, global instructions unchanged |

Statuses refer to the inspected scope, not product certification.

## Addendum: bilingual documentation and safe diagnostics

- Initial tree `38f21e128d8602494d9729104b2720d0fe8e6d17`: retrieved 41/41 files, 11 Markdown, 221259 logical bytes. The historical snapshot above is preserved.
- TDK-DOC-01 DONE: PR #15, merge `0f26d57429aba03f7a848499c587b3452d8bd944`; 14 Markdown pairs, Russian primary, English `.en.md`, bilingual templates, pair/link/command checks, documentation included in sdist. PR CI [49226469199](https://github.com/TalonSQU/tinvest-devkit/actions/runs/49226469199): Windows 83 passed (0.85 s), Linux 83 passed (0.71 s), 16 SDK warnings per platform, wheel 15 files, sdist 28 documents; CodeQL [49226469215](https://github.com/TalonSQU/tinvest-devkit/actions/runs/49226469215) PASS. Main CI 49226639909 and CodeQL 49226639872 PASS.
- TDK-SEC-01 DONE: PR #16, merge `0f504fb89d65b515349e31aa7dc33a29fa88b624`; token and account ID omitted from Settings repr/str, safe doctor errors, temporary SDK logger filter in CLI, ten new synthetic-data tests. PR CI [49227253311](https://github.com/TalonSQU/tinvest-devkit/actions/runs/49227253311): Windows 93 passed (0.65 s), Linux 93 passed (0.78 s), 16 warnings per platform, wheel 15 files, sdist 28 documents; CodeQL [49227253387](https://github.com/TalonSQU/tinvest-devkit/actions/runs/49227253387) PASS. Main CI [49227515478](https://github.com/TalonSQU/tinvest-devkit/actions/runs/49227515478) and CodeQL [49227515515](https://github.com/TalonSQU/tinvest-devkit/actions/runs/49227515515) PASS.
- TDK-SDK-PRIV-01 IN_PROGRESS: static comparison of upstream `5b3bcca6af9d3a4e0bc347261ee6f6493acfe814` (1.49.3) and `79c1eec76a691c15b55e825a8e4d1a94abe75f67` (1.51.0). Blob SHAs of `t_tech/invest/_error_hub.py`, `_errors.py`, and `clients.py` match. Sentry initialization and RPC/stream exception handling remain unchanged in these files. Upgrading alone does not demonstrate risk mitigation. Next: test with synthetic data and controlled transport, without a real token or external transmission; define acceptable logging and telemetry policy. No actual disclosure established.
- Version 0.1.3 is a candidate; published release remains 0.1.1. Tree after PR #16: 60 files, 305995 logical bytes, 28 Markdown. These are summed blob sizes, not disk usage. Pytest times are individual CI observations, not a controlled benchmark. Local cleanup, live broker E2E and full CVE audit were not performed. This documentation addendum does not change the product version.

## Addendum: 0.1.4 and transport revision

TDK-PERF-01 DONE: PR #18, merge f79ad9bced8f6bae1af3215017eb02b6c469eaeb. PR CI [49235361816](https://github.com/TalonSQU/tinvest-devkit/actions/runs/49235361816) Windows 99 passed/16 warnings (0.93 s), Linux 99 passed/16 warnings (0.51 s); CodeQL 49235361786 PASS. Main CI 49235558663 and CodeQL 49235558692 PASS. Six new tests; 121 synthetic match sequences compared against baseline. One-pass indexing O(n) on average; ambiguity sorting O(u log u). Microbenchmark of reproduced core (Python 3.13.5 Linux x86_64, simplified dataclass, prebuilt unique UIDs, median of seven series of three runs, including sorting, excluding SDK and network): 100 — 0.1970/0.0124 ms, 1000 — 20.2999/0.1286 ms, 5000 — 455.5175/0.7338 ms (old/new). Not an end-to-end application metric.

TDK-SDK-PRIV-01 and TDK-RPC-01: inspected legacy and alternative 1.49.3 unary services. Alternative client uses request objects; direct replacement is incompatible. Candidate 0.1.5 takes a smaller step: reuse legacy SDK unary services and TLS channel without global error-hub setup, add deadline interceptor. Chosen design default 10 s per attempt, not an SLA or total pagination deadline; gRPC retries disabled, application UNAVAILABLE retries retained. Synthetic loopback request/failure tests prepared; CI pending. No live token or external acceptance. References: [T-Bank deadlines](https://developer.tbank.ru/invest/intro/developer/deadlines), [gRPC deadlines](https://grpc.io/docs/guides/deadlines/), [gRPC retry](https://grpc.io/docs/guides/retry/).

## Addendum: 0.1.6–0.1.7

PR #19 main CI 49236214412 and CodeQL 49236214505 PASS. 0.1.6 TDK-INSTR-01: PR #21, merge a443260c73970121f8ede4a3de6129d922fb131f. InstrumentShort protobuf in 1.49.3 and 1.51.0 has neither currency nor min_price_increment. A unique UID requires one GetInstrumentBy on the same channel; ambiguity returns InstrumentCandidate. 115 passed/51 warnings per platform (Linux 2.03 s; Windows 2.55 s), PR CI 49238420289, CodeQL 49238420306 PASS, wheel 16 files, sdist 28 documents. No live RPC speedup claimed: unique lookup now needs two reads instead of one broken read. Candidate 0.1.7 adds request-object adapters on unchanged SDK 1.49.3 and populated protobuf fixtures; CI pending. No direct upgrade to 1.51.0: provenance, archive digest, tests and authorized live read-only smoke remain required. Upstream GitHub README explicitly disclaims affiliation, so it alone does not establish official status.

SDK source clarification: [T_InvestAPI channel](https://www.tbank.ru/invest/social/profile/T_InvestAPI/) announced temporary GitHub migration on October 12 and linked the 1.51.0 wheel. This establishes the announced channel, not the digest of particular bytes. [T-Bank GitLab tags](https://opensource.tbank.ru/invest/invest-python/-/tags), inspected 2026-12-14, show 1.55.1 (1943d588) newer than 1.55.0 (bd428ef8, marked Release), plus 1.51.1 (180bdc67) and 1.51.0 (5b12913b). A 1.55.1 tag alone does not establish a published wheel. Next: choose the newest verifiable official distribution and exact SHA-256; do not install an unverified archive or disable TLS.

PR #22 initial CI 49238930236: Linux 117 passed/24 warnings, Windows 116 passed/1 failed/24 warnings; CodeQL 49238930270 PASS. Sole failure was server time_remaining tolerance in retry test; values not printed. gRPC Core v1.86.0 [timeout encoding](https://github.com/grpc/grpc/blob/v1.86.0/src/core/lib/transport/timeout_encoding.cc) rounds durations upward. Rounding/timing hypothesis not established for that specific failure. Tests now measure exact client-side deadline on each RPC and retain a bounded server check with observed values on failure; actual DEADLINE_EXCEEDED test unchanged. Product deadline not increased. Recheck required.

## Addendum: TESSERA application and 0.1.8

0.1.7: PR #22 recheck CI 49239309138 / CodeQL 49239309031 PASS; Windows 117 passed, 24 warnings, 4.20 s; Linux 117 passed, 24 warnings, 3.42 s; merge fbcdfb8abc0f33fe0a5eec105675a5931c4611c1. Main CI 49240433929 and CodeQL 49240434049 PASS. Published release remains 0.1.1.

Applied TESSERA v0.1.1: immutable Release, annotated tag f06869af2e80f40a7ed1688096b362e3cb0af3b1 → commit 99128263d2b3d1202be6be5b4a93c49d02ea23ca. ZIP and attestation not reverified; exact source of two read-only helpers verified via Git blob SHA and executed in isolated Linux/Python 3.13.5 directory. plan_tasks.py blob 31c1d5e8b6f3e9aaaf51abedaa819e49bd1cfc39: exit 0, READY_WORK, TDK-BOOT-01 START; waiting TDK-ACCT-01, TDK-CLOSE-01, TDK-MAIN-017, TDK-SDK-01 at snapshot time. Temporary JSON snapshot SHA256 dbd26a056d02711ebde85722907ea658583ad40d76b8d7ca1d37ff952f63bc57. next_version.py blob 193dad05b6d78170bbd98eea65497e01d213eedc: 0.1.7 --mode work → 0.1.8, exit 0. Repository Workflow/GitHub Agent, Project Audit and Project Cleanup applied manually through the connector; local git_inspector/github_preflight/cleanup not executed because user checkout unavailable. Planner is advisory, not an atomic lock or write authorization.

TDK-SDK-01: [T-Bank documentation](https://developer.tbank.ru/invest/release/new_sdk_repo) confirms official index and [tags](https://opensource.tbank.ru/invest/invest-python/-/tags) show 1.55.1 and 1.55.0; package index and pages inaccessible for byte verification here. SDK unchanged. TDK-BOOT-01: reconciled pytest and validated names against Python identifiers/keywords, Windows device names and distribution rules. Added actual bootstrap smoke on both CI platforms, no broker or secrets; acceptance pending. Fresh bootstrap time measured in CI, not claimed as a speedup. No production, published tags or user data changes.

## Addendum: 0.1.9 / TDK-STACK-01

0.1.8 main 691111b3020e692a3926b1cf8f14b73ae965d3a0: CI 49241613705 and CodeQL 49241613639 PASS. Linux 140 passed/24 warnings (3.49 s), bootstrap 14.205 s; Windows 140 passed/24 warnings (4.17 s), bootstrap 32.516 s. Observed SDK 1.49.3, grpcio 1.86.0, grpcio-tools 1.81.2, protobuf 6.33.6, sentry-sdk 2.78.0, urllib3 2.8.0, certifi 2026.11.20, pytest 9.2.0. CI log, not a lockfile or SCA result. TESSERA v0.1.1: reverified blob SHA 31c1d5e8b6f3e9aaaf51abedaa819e49bd1cfc39 and 193dad05b6d78170bbd98eea65497e01d213eedc. plan_tasks.py exit 0 READY_WORK → TDK-STACK-01 START, snapshot SHA256 670eedd17d6e76ed05772359b3b6480e9557be66c210520959a59aa31e90a395; SDK blocked, PERF-02 deferred by priority, not an invented technical dependency. next_version.py 0.1.8 --mode work → 0.1.9. Exact snapshot and Project Audit method applied via GitHub connector. Separate Stack CI/SCA: Python 3.11 Linux and 3.14 Linux/Windows; scanner 2.10.1 published 2026-06-10, PyPI lists provenance and wheel SHA256 99ef3f600a317c1945f1e89e227ef26e1c2d618429b8bd3fa6f4f7c440c4611a (registry evidence, not local wheel verification). Checks pending. Sources: [CPython](https://devguide.python.org/versions/), [pip-audit](https://pypi.org/project/pip-audit/2.10.1/), [pip-audit source](https://github.com/pypa/pip-audit/tree/8894eb8cee033531a1fbd9f2fb160892531c14e3). No change to minimum Python, SDK, protection or release.

## Addendum: 0.1.9 acceptance and 0.1.10 RPC benchmark

First Stack run 49243795519: 3.14 Windows/Linux 150 passed/24 warnings, SCA PARTIAL 25/27 and 24/26 with no known findings; Linux 3.11 setuptools 79.0.1 had two distinct advisories, three rows (one duplicate). PYSEC-2026-3447/CVE-2026-59890: [PyPA DB](https://github.com/pypa/advisory-database/blob/main/vulns/setuptools/PYSEC-2026-3447.yaml) and [NEWS v84.2.1](https://github.com/pypa/setuptools/blob/v84.2.1/NEWS.rst) confirm fix 83.0.0; original GHSA still lists Patched versions None. [GHSA-xmj3-9gf7-h52w](https://github.com/pypa/setuptools/security/advisories/GHSA-xmj3-9gf7-h52w) fixed in 84.1.0; applicability to normal PEP517/Linux not established. Raised setuptools>=84.1.0 across normal install routes; deduplicated display only. Exact PR #24 head 3d2489e25f9fac51b2619cce3281b95836e4a6c0: CI 49244190810, CodeQL 49244190816, Stack 49244190904 PASS. 152 tests/24 warnings on each of four combinations (Linux 3.11 3.69 s, Windows 3.11 4.92 s, Linux 3.14 3.33 s, Windows 3.14 3.54 s). Bootstrap 3.11 Linux 16.356 s, Windows 33.484 s; 10 commands, separate smoke PASS. SCA: 3.11 Linux 24/26; 3.14 Linux 24/26; 3.14 Windows 25/27; setuptools 84.2.1 throughout, zero known findings among audited packages, two unverified SDK/devkit per environment, PARTIAL. No claim of SDK security. Merge 138de9a9eba9b0926fe87e1dd1a515dc42bf29e0; main CI 49244557672, CodeQL 49244557609, Stack 49244557668 PASS.

TESSERA: plan_tasks.py exit 0 READY_WORK → TDK-PERF-02 START; snapshot SHA256 373308fb4ddbc25a0513e9971ea8cd5e4fd76e0c9edbdce71dbd0e61ae3de2e6. next_version.py 0.1.9 → 0.1.10. Independent preliminary control Python 3.13.5/grpcio 1.80.0 generic bytes echo (not SDK/TLS), 200 samples per mode, median 0.785/0.514 ms, P95 2.219/1.227 ms, P99 6.639/3.010 ms; median ratio 1.53. Not a product measurement or a performance promise. Actual SDK loopback benchmark prepared on pinned 1.49.3; CI results required. Default channel policy unchanged. Memory/disk and real TLS remain separate. Issue #20 remains open.

## Addendum: 0.1.10 acceptance and 0.1.11 session

PR #25 head 693ffebdb230480ac76f4918eb8e91be9a2eed7c: CI 49245073987, Stack 49245073796, CodeQL 49245073877 PASS. 159 tests/24 warnings on each of four combinations (Linux 3.11 3.41 s; Windows 3.11 4.21 s; Linux 3.14 3.32 s; Windows 3.14 4.22 s). Bootstrap 12.166/37.422 s Linux/Windows. SCA 24/26, 24/26, 25/27; zero known findings among audited packages, two source-only packages unverified. SDK loopback 1.49.3/grpc 1.86.0, 200 samples per mode, 402 RPCs and 202 channels including warmups, all closed. Linux per-call/reused: median 0.939975/0.613173 ms, P95 1.162237/0.745385, P99 1.28749/0.811362; sequential RPC/s 1046.655/1612.642; CPU 219.043345/144.100445 ms. Windows: median 0.9155/0.66565, P95 1.0529/0.7716, P99 1.1177/0.8433; RPC/s 1072.701/1471.528; CPU 171.875/171.875 ms. Median ratios 1.533 and 1.375; no TLS/live measurement. Merge a5911514b986428d0d314e8f5f09cf647934e6d0; main CI 49246453417, Stack 49246453451, CodeQL 49246453455 PASS.

TESSERA v0.1.1: reverified Git blob SHA plan_tasks.py 31c1d5e8b6f3e9aaaf51abedaa819e49bd1cfc39 and next_version.py 193dad05b6d78170bbd98eea65497e01d213eedc. plan_tasks.py exit 0 READY_WORK → TDK-SESSION-01 START and TDK-PRIV-RESEARCH START, snapshot SHA256 71921bc09ff124a6c8eac3859bed220d9efe743fcd6e3e74bc2679e954d12c35. next_version.py 0.1.10 → 0.1.11. Advisory plan, not a lock. Explicit sequential session chosen instead of global policy change; added lifecycle/thread/token/reentrance/retry/deadline/custom-factory tests. Benchmark exercises public session(). Acceptance pending. [gRPC performance](https://grpc.io/docs/guides/performance/) recommends reuse; [gRPC Python](https://grpc.github.io/grpc/python/grpc.html?highlight=call) documents close and channel thread safety, not SDK service thread safety; session limited to one thread. Official [SDK index](https://developer.tbank.ru/invest/release/new_sdk_repo) confirmed by documentation; direct index/package metadata unavailable in current web tool. Need wheel and independent SHA-256 verification against official registry, without installing unverified package. Issue #20 remains open. Local checkout/live broker unavailable; no token, production, tag or Rulesets changes.

## Addendum: 0.1.11 acceptance and 0.1.12 registry probe

PR #26 head 00ee3a335c1249f96bfb82c83eda1966dc2ea07c: CI 49246993304, Stack 49246993357, CodeQL 49246993309 PASS. 165 tests/24 warnings on four combinations (Linux 3.11 4.57 s, Windows 3.11 5.40 s, Linux 3.14 4.80 s, Windows 3.14 5.56 s). Bootstrap 10.803/24.484 s Linux/Windows. SCA 24/26, 24/26, 25/27 without known findings, two unverified packages. Public session() loopback: Linux median 0.604617/0.377474 ms, P95 0.710631/0.448426, P99 0.899296/0.829131, RPC/s 1585.393/2547.766, CPU 145.150738/94.636338 ms; Windows median 0.7089/0.49785, P95 0.8656/0.585, P99 0.9827/0.6839, RPC/s 1373.206/1988.726, CPU 171.875/140.625 ms. 200 samples per mode, 402 RPCs/202 channels including warmups, all closed. Median ratios 1.602/1.424; different runners are not a cross-version speedup comparison. Merge 6452d5aad504f6fd79e06bfb9ab572aab9904cff, main CI 49247288870, Stack 49247288729, CodeQL 49247288787 PASS.

TESSERA: reverified blob SHA 31c1d5e8b6f3e9aaaf51abedaa819e49bd1cfc39 and 193dad05b6d78170bbd98eea65497e01d213eedc; plan_tasks.py exit 0 READY_WORK → TDK-SDK-PROBE START, snapshot SHA256 3dde5e1518aaa6c33ea460821955ff59fca4f1de25b971987e84bbd3862e8d8c; next_version.py 0.1.11 → 0.1.12. Official index confirmed by T-Bank docs, direct index/package API unreadable via web tool. GitLab can forward missing packages to PyPI even with --index-url by default. Chose strict diagnostic probe, no installation/external fallback; separate CI for 1.55.1 and 1.55.0. Byte and METADATA verification pending; source-build attestation separate. Sources [GitLab PyPI registry](https://docs.gitlab.com/user/packages/pypi_repository/), [GitLab PyPI API](https://docs.gitlab.com/api/packages/pypi/), [Python Packaging](https://packaging.python.org/en/latest/specifications/simple-repository-api/). Re-read _errors.py, logging.py, _error_hub.py on 5b3bcca6af9d3a4e0bc347261ee6f6493acfe814 confirming raw details()/tracking ID passed to SDK logger; real data leakage not established. Researched independent Linux network namespace/strace isolation, not executed; egress acceptance remains open. Issue #20 remains open. No SDK pin, production, tags or Rulesets changes; local checkout unavailable.

## Addendum: 0.1.13, SDK privacy and local blocker

0.1.12 merge 989326739cb75eeb9ed990388058c5cea06e99cc: PR #27 179 tests in four combinations, CI/Stack/CodeQL PASS; main CI 49248284971, Stack 49248284926, CodeQL 49248284946 PASS. User supplied local PowerShell output on 2026-12-14: 1.55.1 and 1.55.0 BLOCKED (URLError), same as GitHub Actions 49247918521. User-attested evidence, not independent access to PC; cause unknown. SDK pin 1.49.3 retained. TESSERA v0.1.1: reverified Git blob SHA plan_tasks.py 31c1d5e8b6f3e9aaaf51abedaa819e49bd1cfc39 and next_version.py 193dad05b6d78170bbd98eea65497e01d213eedc; actual Linux/Python 3.13.5 execution, READY_WORK → TDK-PRIV-01 and TDK-SDK-DIAG, snapshot SHA256 f9abdda89bce40a1feeac12c9fa39153e4cf22d849968c771ad45fc2041dfb6e; next_version 0.1.13. Scoped logging for eight methods and independent Linux network namespace/strace with negative control prepared; CI required. URLError.reason diagnostic now typed, no raw reason. Local checkout and real API not verified. Complete privacy not established. Sources: [Python logging](https://docs.python.org/3.11/library/logging.html), [urllib.error](https://docs.python.org/3.11/library/urllib.error.html), [Linux network namespaces](https://man7.org/linux/man-pages/man7/network_namespaces.7.html), [strace](https://man7.org/linux/man-pages/man1/strace.1.html).

## Addendum: 0.1.14 — Python matrix

0.1.13 main f100dcbf5aa081ac763584fce88187c16a375b8c: CI 49250845369, Stack 49250845289, CodeQL 49250845363 PASS. PR #28: 186 tests/24 warnings across four combinations, Linux isolated egress 30 tests PASS, 21 loopback, 0 non-loopback, control attempt detected and blocked. User supplied repeat local SDK_PROBE 1.55.1: TLS_CERTIFICATE code=20, matches GitHub Actions; VPN causality not established. Separate manual temporary IPv4 /32 host route test planned without disabling VPN or TLS; no Windows route changed in this session. TESSERA v0.1.1: verified blob SHA 31c1d5e8b6f3e9aaaf51abedaa819e49bd1cfc39 and 193dad05b6d78170bbd98eea65497e01d213eedc; plan_tasks.py exit 0 READY_WORK → TDK-STACK-02 START and TDK-SDK-DIAG START, snapshot SHA256 e089a6a00ea1c9919082426766dbe3aaa8d50d4f0a246963d5c649f2c5ce8273; next_version 0.1.14. Stack expanded to eight combinations; canonical name/version inventory digest, not a lockfile; two fingerprint tests. Acceptance pending. SDK pin, minimum Python and rulesets unchanged. Sources: [CPython](https://devguide.python.org/versions/), [pip repeatable installs](https://pip.pypa.io/en/stable/topics/repeatable-installs/), [Microsoft New-NetRoute](https://learn.microsoft.com/en-us/powershell/module/nettcpip/new-netroute), [OpenSSL verify](https://docs.openssl.org/1.0.2/man1/verify/).

## Addendum: 0.1.15 — CI pins and TLS

0.1.14 merge cdda085396441e91b5798875ac22ed71d8fbc157: PR #29 CI 49252900438, Stack 49252900513, CodeQL 49252900378 PASS; main CI 49253290693, CodeQL 49253290706, Stack 49253290731 PASS. 188 tests/24 warnings on eight combinations; SCA PARTIAL 24/26 Linux, 25/27 Windows, no known findings among audited packages. Main Stack Linux 3.11 and Windows 3.11 confirmed inventory digests 3f448afda2142235e9a7913dc33888dbef6fc01f07153e9b92d53a66fe255352 and a5134110687e8205731b673a3a3a5fa759237daaf46dd78de5e2d4670297d8d7. User-supplied log shows local /32 host route selected via physical Wi-Fi instead of v2RayTun, TLS_EXIT=1 with the same unable to get local issuer certificate before/after, ROLLBACK=OK. User-attested evidence, not independent packet capture: direct system route did not resolve error; VPN as sole cause unconfirmed. No publication of local IPs, gateway or user paths. CA unchanged; certificate chain diagnosis required, not disabling TLS. Bank CA documentation applies to specified API domains, not proof of the particular GitLab registry CA. Issue #20 open. TESSERA v0.1.1: reverified blob SHA 31c1d5e8b6f3e9aaaf51abedaa819e49bd1cfc39 and 193dad05b6d78170bbd98eea65497e01d213eedc; plan_tasks.py exit 0 READY_WORK → TDK-LOCK-01 START and TDK-SDK-DIAG START, snapshot SHA256 4da44ab1c070f67972c9f65e517cbfd80e84ad470a26f9fb0509261c22fd9b5c; next_version 0.1.15. Constraints from actual versions, separate PEP517 pins (poetry-core 2.5.0 selected from PyPI, not prior build evidence), strict inventory and pip report artifact ledger prepared. CI required. Independent hash lock, byte-reproducible wheels and build-only dependency security not proven. [pip report](https://pip.pypa.io/en/stable/reference/installation-report/), [pip secure installs](https://pip.pypa.io/en/stable/topics/secure-installs/), [GitLab SSL troubleshooting](https://docs.gitlab.com/omnibus/settings/ssl/ssl_troubleshooting/), [T-Bank TLS](https://developer.tbank.ru/docs/tls-settings).

## Addendum: 0.1.16 — pre-install hash verification

Main 0.1.15 5c67ba2ce20e510ae7964972aa6ebe56ea538dd7: CI 49257242855, Stack 49257242821, CodeQL 49257242898 PASS. TESSERA v0.1.1: verified blob SHA 31c1d5e8b6f3e9aaaf51abedaa819e49bd1cfc39 and 193dad05b6d78170bbd98eea65497e01d213eedc; actually ran plan_tasks.py, READY_WORK: TDK-HASH-01 START and TDK-SDK-DIAG START, snapshot SHA256 47ae9830f457bd4f2cfd43a2d83bf6b7c1168f0674a5ef3228736fe8617b3c58; next_version 0.1.16. Eight successful job ledgers retrieved from main Stack, 24 public wheels per Linux and 25 per Windows job, SDK source separate. 196 wheel entries (4×24+4×25), not 196 unique packages. Added nine manifest coverage tests, pip --require-hashes before install, lock files in sdist. Build-only/SCA and local wheel not covered; no independent attestation or byte reproducibility claim. Candidate acceptance pending. User supplied SslStream TLS_OK, POLICY=None, issuer Russian Trusted Sub CA, root Russian Trusted Root CA for opensource.tbank.ru. Windows trusts the chain, Python previously failed; exact reason for divergence not established. VPN/CA unchanged. Native Windows TLS diagnosis chosen without disabling verification or installing SDK. Issue #20 remains open. Sources: https://docs.python.org/3.14/library/ssl.html ; https://curl.se/docs/sslcerts.html ; https://pip.pypa.io/en/stable/topics/secure-installs/ .

## Addendum: 0.1.17 — native Windows TLS

PR #31 accepted: 211 tests × 8, CI 49260530311, Stack 49260530168, CodeQL 49260530067 PASS; merge 4ad679dfad7e84d5fc0d8b9e26663300c09634e6, main checks separate. Actually ran TESSERA plan_tasks.py/next_version.py after Git blob SHA verification; snapshot SHA256 06fcf03a2f13823911208415948094973b215fd986e59d2aa4d8e30ea486f149, TDK-HASH-01 WAIT_CI, TDK-SDK-NATIVE START, 0.1.17. Selected system curl Schannel instead of weakening OpenSSL or adding CA. Added 13 synthetic contract tests, registry workflow expanded to Windows/Linux. User TLS_OK does not prove wheel availability. Acceptance and local registry result pending. SDK 1.49.3 and broker RPC TLS policy retained. Sources: https://curl.se/docs/sslcerts.html ; https://curl.se/docs/manpage.html ; https://docs.gitlab.com/api/packages/pypi/ .

## Addendum: 0.1.18 — build control

PR #32: CI 49261383014, Stack 49261383128, CodeQL 49261382985 PASS, diagnostic 49261383052 completed (both SDK versions BLOCKED on GitHub Linux/Windows). Merge b33eb8d1ac1240f15c865390acbb4162e9c4b54d, main checked separately. User reported Invoke-WebRequest timeout downloading raw.githubusercontent.com; local native probe did not execute. Prepared exact Git blob copy 22439f8607b595459db5038b31233c9154cab7a0, SHA256 84b45fa57909e7b98858709c6659ef59b1c5986c014f15027da61de966bff39b; local hash-object matched, --help executed. CA/VPN/SDK unchanged. TESSERA v0.1.1: reverified blob SHA 31c1d5e8b6f3e9aaaf51abedaa819e49bd1cfc39 and 193dad05b6d78170bbd98eea65497e01d213eedc; plan_tasks.py exit 0 READY_WORK: TDK-BUILD-01 START and TDK-SDK-TRANSFER START, snapshot SHA256 db02be6086bf695aabb92c76b0e047454133f6dfb3a3b50e56745065eecdde4c; next_version 0.1.18. Prepared 3-wheel builder lock, separate repeat-build workflow for devkit and current SDK, five tests. poetry-core 2.5.0 wheel hash from PyPI, pip/setuptools from verified main target locks. Two fresh tracked source copies, SDK source digest, fixed timestamp, distinct hashseed, exact tools, SHA256 and ZIP integrity comparison. Acceptance pending. Stack/ordinary CI and SDK pin unchanged. Independent machine reproducibility, SCA scanner hash lock and lack of arbitrary backend network behavior not established. Sources: https://pypi.org/project/poetry-core/2.5.0/#files ; https://pip.pypa.io/en/stable/topics/secure-installs/ ; https://pip.pypa.io/en/stable/reference/build-system/ ; https://reproducible-builds.org/specs/source-date-epoch/ .

## SDK 1.55.1: independent static inspection / PR #34

- Main base 7e4b54e63ee002cd9c94a2eea40b82c7fc26bda0: CI 49264731209, Stack 49264731320, CodeQL 49264731370, Build 49264731283 PASS. PR #33 established same-OS repeatability but not cross-OS identical hashes.
- USER_ATTESTED Schannel registry probe and independent uploaded-wheel inspection: SHA256 5264432718d17b87cb414f164d5c5e33c26cfd024d260e32042aebb465789179, 326841 bytes, 130 files / 130 RECORD rows / 129 hashes plus unhashed RECORD self-entry, 2284407 expanded bytes, zero CRC, coverage, hash, size, path or special-type anomalies in this inspection. AST of all 114 Python files parsed; SDK not installed/imported, wheel not published. Exact PR #34 tool passed CI on the old SDK; independent real-wheel inspection used a separately written stdlib analyzer.
- SDK 1.55.1 legacy Client/AsyncClient enables ErrorHub by default; UNAVAILABLE stream failure can include last_message and tracking_id, bearer redaction does not guarantee complete redaction. Alternative grpc/utils/clients.py checks releases via HTTP by default (5 s). Devkit uses direct create_channel and four unary adapters, bypassing both Client constructors; static observation, not proof of no egress. All eight required method names and explicitly passed request fields present. No leak established.
- Compared with SDK 1.49.3 pyproject, requests became mandatory; contourpy, kiwisolver and pillow no longer optional. METADATA: 11 direct dependencies without extras on Python 3.11–3.14. Wheel generator poetry-core 1.9.0; exact tag/commit not matched, source-build NOT_VERIFIED. GitLab source tag unavailable to analyzer; iprotopy absent, no runtime tests. Need exact source archive, new matrix locks/SCA, synthetic RPC/egress and separately authorized live smoke. 1.49.3 pin unchanged.
- PR #34 previous head 4d7735798bd3ae1d6b7b1b127cef3bea3cd11273: CI 49265910956, Stack 49265910954 (8 jobs), CodeQL 49265910947, Build 49265910968 PASS; new checks required after version change. TESSERA v0.1.1 next_version.py blob 193dad05b6d78170bbd98eea65497e01d213eedc verified and executed on Linux: 0.1.18 → 0.1.19. Sources: https://developer.tbank.ru/invest/release/new_sdk_repo ; https://packaging.python.org/en/latest/specifications/binary-distribution-format/ .

## Independent Windows acceptance and SDK 1.55.1 blockers

2026-12-14. Owner/Codex supplied report SHA-256 `5db8f94170f6a5d7bf8aa9811ee1604cc021adbbd5ae1e1d210b74f5978f67b6` independently verified. Contents are USER_ATTESTED, not a repeat Windows execution by the GitHub agent; raw local logs unavailable. Local main clean after fast-forward, SDK 1.49.3 preserved. Python 3.11.15 and 3.14.11: main 947e10b623ef49d12e894735e8e1219d7bb738a9 — 251 tests per environment; #35 7ed883626995c881ea6b6dfbb7252a8c870b4504 — 270; #36 83612637dd259b3abe13b7f75b9fd117358d694a — 268. 1578 passing test executions, not unique tests. Bootstrap, inventory, pip check, builds and archive inspection passed in reported scope; 24 deprecation warnings. Baseline SCA 25/27, PARTIAL. Windows egress/live, local 3.12/3.13 and consumer compatibility not established. Report labels Git blob SHAs as SHA-256 and reports exit 0 for SCA FAIL; main audit_environment.py returns 1 on FAIL, so the exact wrapper/log inconsistency remains NOT_VERIFIED; the finding is not waived.

PR #36: exact compare_sdk_source tool locally confirmed, 17 targeted tests and additional ZIP/CRC/duplicate/missing/traversal negatives. RECORD_VERIFIED (130 rows, 129 hashes); SOURCE_CONTENT_MISMATCH exit 2: 125/126 files, all 114 Python files identical; TLS PEM differs (source one/wheel three certificates) and [project].version 1.51.0 vs [tool.poetry].version 1.55.1. Certificate contents/internal names withheld. Upstream explanation/source-build BLOCKED.

PR #35: 32/32 resolved packages scanned in two separate environments, 42 advisory records each, all for Pillow 12.3.0; records do not necessarily represent independent root causes. CVE-2026-112394, CVE-2026-112396, CVE-2026-128066 verified publicly; fix 13.0.0 outside SDK >=12,<13. Do not edit upstream constraints or ignore findings. #35 remains draft/BLOCKED; separate fail-closed SCA of exact resolved versions without candidate installation added (HEAD bff19db18b7563af20de32fcdee872f878bc701c, fresh acceptance pending). Independent #36 selected for next microversion 0.1.20 under TESSERA; #35 must reassess its version on base update. No tokens, live RPC, SDK switch or release.

Sources: https://github.com/advisories/GHSA-4558-3h8r-v8xp ; https://osv.dev/vulnerability/GHSA-4rr5-89j8-mwwm ; https://github.com/advisories/GHSA-wqgw-9xfh-qf2g ; https://pillow.readthedocs.io/en/stable/releasenotes/13.0.0.html .

## Automated Windows WFP audit and SCA toolchain plan

- Main d7381fa3f27dd24729afdb93e44c31ebd5b774e7 (0.1.20): post-merge CI 49287130280, Stack 49287130279, CodeQL 49287130516, Build 49287130294 PASS. SDK pin 1.49.3 preserved.
- PR #37 5fe5baf768ee44ed14dc76ee24fdd0e381bf8579: CI 49311438481, Stack 49311438542, CodeQL 49311438343, Build 49311438269, Windows WFP 49311438675 PASS. Job 151729769195: control two loopback allowed and one non-loopback blocked (RFC 5737, WSAEACCES); SDK 30 passed, 24 warnings, 42 loopback allowed, zero loopback blocked and zero non-loopback allowed/blocked. Scoped firewall rule and audit policy restored in finally; disposable GitHub-hosted runner, not owner's computer. IPv6 negative control, DNS/service/child-process coverage, broker TLS/live and general sandbox not established. Existing SDK unchanged. Seventeen synthetic classifier tests. Candidate 0.1.21 assigned using TESSERA v0.1.1 algorithm; fresh CI required.
- PR #38 a23db533cb0ab56e7fd8c740d91b50c5d38fb5f2: separate automated SCA toolchain hash-lock dry-run plan (pip-audit 2.10.1, pip 26.3.1, setuptools 84.2.1, Windows/Linux CPython 3.11–3.14), no installation/approved lock. CI started; version not reserved. #35 remains BLOCKED (Pillow); reassess base/version after independent integrations. Sources: https://learn.microsoft.com/en-us/windows/win32/fwp/auditing-and-logging ; https://pip.pypa.io/en/stable/reference/installation-report/ .

## 0.1.22 — SCA toolchain integration

- Main 0.1.21 be5f8ad23ee4be7d3f3a371f43336d68f6ff45b7: post-merge CI 49314294061, Stack 49314293989, CodeQL 49314293963, Build 49314294098, WFP 49314293866 PASS.
- PR #38 verification head 35ca0a282507820110f48537be24141c688c8c42, run 49315015675: 8/8 OSV controls, hash installs, exact inventory, PyPI advisory checks; 236 target rows, 0 known findings/skips. Ledger committed. Integration head 23502d710d2d19914df9ad2845a63b67d2665d02 all six workflows PASS: CI 49315908915, Stack 49315908874, CodeQL 49315908912, Build 49315909014, WFP 49315908910, SCA 49315908898. Stack scanner OSV 8/8 clean, target SCA Linux 24/26, Windows 25/27, PARTIAL due to two known unindexed distributions; no unexpected skips. No SDK pin change. Version 0.1.22 assigned by reviewed TESSERA v0.1.1 work algorithm; new HEAD requires CI.

## 0.1.23 — SDK dependency contract audit

- Main 0.1.22: `27c4665046018d08d32fff808621e35f63fec85b`, PR #38 merged, exact candidate `ab73b6066fda9273ba0efa2ae47d454c4d37e80b` — 6/6 workflows PASS. Post-merge CI 49320123189, Stack 49320121944, CodeQL 49320121796, Build 49320122819, WFP 49320121902 PASS. Ordinary Stack uses hash-locked SCA; SDK 1.49.3 unchanged. Historical SDK/devkit SCA PARTIAL.
- PR #39 synchronized without force-push, `7e1c6e0de2cfe18412bf69e332898293f709e487`: CI 49320479210, Stack 49320479364, CodeQL 49320479176, Build 49320479165, WFP 49320479581 PASS. Exact local source blobs `d2d8f4c5558ec48d8936f676871058c2f2d68f55` and `329158446ef33c161a74569744cfab395d0d2efa` checked by Git hash-object; tool run on supplied pinned ZIP/wheel in Linux sandbox with packaging 25.0 (CI 26.4), exit 2 DEPENDENCY_CONTRACT_MISMATCH. 20 marker contexts, each with three added dependencies contourpy/kiwisolver/pillow, zero missing or changed normalized common specifier/feature sets, extra all matches. Python 3.11–3.14: base 8→11, all 12→15. PEP 621 >=3.8 differs from Poetry ^3.8.1 and wheel >=3.8.1,<4.0.0. Sampled comparison, not all versions/OS/extras, installation or attestation. Upstream poetry-core fix #830 (https://github.com/python-poetry/poetry-core/pull/830) is a plausible cause of optional drift; controlled builder experiment not performed. TLS mismatch and Pillow SCA BLOCKED, #35 not accepted. TESSERA work algorithm gives 0.1.23, fresh checks required.

## 0.1.24 — Poetry optional drift experiment

- Main 0.1.23 `134cdc9af7b47a1c33ea8207f1efb2aae94f719c`: #39 accepted, 5/5 pre-merge and post-merge workflows PASS (CI 49323351018, Stack 49323351043, CodeQL 49323350950, Build 49323351105, WFP 49323350990). SDK pin 1.49.3 unchanged.
- PR #40 `5b42c16c8d22a07855927d4d115fe9ea3fbbdb86`, all six workflows PASS. Experiment 49323675780: Linux job 151773543753, Windows job 151773543265 — OPTIONAL_DRIFT_REPRODUCED. Fixture SHA-256 b27f10aa03288b23fc6485057cad1a5d40245c63163d6402c86811911777f68f, payload c069760dfc9c96619a36d916ce0f90f22c6beed21d14c65f99b2f191b8726e25 identical in both environments/backends. 1.9.0: Pillow (>=12.0.0,<13.0.0) without marker; 2.1.0: absent; requests mandatory, colorama extra feature in both. Wheels differ (Linux 78b6da4d82ba487e3a90688eb1cd93f8a718ef458b23d544b25a5ac7e61c2fcd / 89cfe940e154a0b870448bc06d680c04cc8d49f073f8bfeebb539358215bd228; Windows 3e53501aaac88afe4e640eebb124a275e64ddf12e3eca8bb005b6362be5a504c / 8226bdc1a0f08bd59ce8341e734c97704332ad51474ebedd29ace80c66fa7301). Only two historical backends installed in disposable venvs, no SDK/runtime dependencies installed. Mechanism reproduced; actual publisher build and PEM remain NOT_VERIFIED; #35 BLOCKED. Candidate 0.1.24 by TESSERA work algorithm, fresh CI required.
- PR #41 `d0e95f880f0b165b69d023d3e78cf96543474c33`: independent TDK-BUILD-01 step — hash-pinned local wheelhouse, positive/negative build control, --no-index --find-links for Stack/WFP PEP517. CI pending, no version reserved. Not full network sandbox; floating CI and user bootstrap unchanged.

## PR #41 — closed build-tool wheelhouse

- #40 0.1.24 merged into main `003843161c9d4908041934d291627bf1812df9bf`, candidate `8dfa5cc8a09631ca1bad30f6888e6b5e3b811641` all 6 workflows PASS: CI 49324595721, Stack 49324595609, CodeQL 49324595550, Build 49324595560, WFP 49324595654, experiment 49324595569. Post-merge separate.
- #41 previous HEAD `d0e95f880f0b165b69d023d3e78cf96543474c33` 5/5 workflows PASS: CI 49324383333, Stack 49324383115, CodeQL 49324383106, Build 49324383206, WFP 49324383150. All eight Stack jobs plus WFP job 151776105305 yielded BUILD_WHEELHOUSE PASS, three matching SHA-256, missing_backend_rejected=true, pinned_backend_build=true. Synchronized without force-push with 0.1.24, fresh checks required; version not assigned yet. SDK pin unchanged, local machine not modified, no release.

## 0.1.25 — build wheelhouse

- Main 0.1.24 `003843161c9d4908041934d291627bf1812df9bf`: CI 49325078436, Stack 49325078458, CodeQL 49325078293, Build 49325078578, WFP 49325078316 PASS.
- PR #41 `b56449d54e78b39d427bf7f7ce6026aa8be44581`: CI 49325259498, Stack 49325259597, CodeQL 49325259573, Build 49325259469, WFP 49325259520 PASS. Previous 9/9 wheelhouse controls recorded above. Candidate 0.1.25, fresh CI required. SDK 1.49.3 unchanged. Ordinary CI and user bootstrap remain separate. No release.

## Unified CI/Stack installation

- Main 0.1.25 `02f93a0973cc333ed1c4dc380c3b21d967aee43f`: #41 merged after 5/5 PASS on exact candidate `ffc750f7fabad489240fdb4be19ccff3b8f055fe`: CI 49329698095, Stack 49329698133, CodeQL 49329698130, Build 49329698123, WFP 49329698218. Main post-merge separate.
- Next task: common `install_ci_target.py` for CI/Stack, shared hash-lock/PEP517/inventory procedure, wheelhouse SHA checks after SDK/devkit; fresh venvs and required job names preserved. Ordinary bootstrap smoke and WFP separate. No new version reserved; current-head acceptance required. SDK pin unchanged.

## 0.1.26 — common CI/Stack installation

- Main 0.1.25 `02f93a0973cc333ed1c4dc380c3b21d967aee43f`: post-merge CI 49330282794, Stack 49330282988, CodeQL 49330282581, Build 49330282720, WFP 49330283005 PASS.
- PR #42 `86f40d4c0a3199e7e2997bd80b585b7ce085e156`: CI 49330461597, Stack 49330461672, CodeQL 49330461595, Build 49330461677, WFP 49330461736 PASS. Logs: CI_TARGET_SETUP PASS 10/10 (2 CI + 8 Stack), 350 passed/24 warnings in each of 8 full suites (2800 executions, not unique tests), bootstrap smoke 2/2, Linux egress 30 tests/21 loopback/0 non-loopback, negative control worked. Hash-locked CI/Stack venv, WFP separate, bootstrap smoke retains floating user path. TESSERA work increment 0.1.25 -> 0.1.26; fresh HEAD requires CI.
- PR #43 `2f64e0b73a6b673d50ef872558390021b3d97ec7`: independent TDK-PERF-02, concurrent GetAccounts loopback with thread-owned session per worker, warmup barrier, latency and aggregate wall throughput, channel cleanup; CI pending. Native memory, TLS/live not measured. SDK pin unchanged, no release.

## Branch hygiene / PR #43

- Main 0.1.26 `1b9f88e500a46b775773f6710191485528c004eb`: #42 merged after 5/5 PASS; post-merge CI 49338209383, Stack 49338209454, CodeQL 49338209384, Build 49338209647, WFP 49338209456 PASS. #43 prior head `2f64e0b73a6b673d50ef872558390021b3d97ec7` 5/5 PASS, rebased without force-push; full benchmark added to CI.
- Remote inventory: 37 heads, 42 historical PRs, no further pages. 31 exact merged heads at observation, two closed superseded Dependabot #11/#12 (4.39.5 vs main 4.39.6), three open PRs, protected main. Native delete_branch_on_merge=false. #42 merged; #35 closed unmerged/deferred, exact head bff19db18b7563af20de32fcdee872f878bc701c, Issue #20 remains BLOCKED; archive before deletion. #43 last active PR. Connector lacks branch deletion/admin settings write. Owner-run cleanup algorithm and policy added; no remote refs deleted yet, no extra privileged workflow. Atomic lease negative/positive control passed in disposable local Git repository; real apply not run. Local worktrees untouched. SDK 1.49.3 and published release unchanged.

## 0.1.27 — independent read sessions and branch hygiene

- #43 exact head `4a59d9a5bc9cee9d74b9c44239d5947f5699e2ce` 5/5 PASS: CI 49339809439, Stack 49339809297, CodeQL 49339809502, Build 49339809389, WFP 49339809226. CI 366 passed/24 warnings on each OS. Synthetic bundle with unique commit recovered, git fsck and exact refs tested; atomic deletion leases with negative control separately tested in synthetic Git repo. Actual GitHub deletion/settings not yet applied.
- Concurrent GetAccounts CI Linux job 151831613576 / Windows job 151831613258, 4 workers × 40 samples per mode, 164 RPC incl warmups and 164 per-call vs 4 per-worker channels, all closed. Linux per-call/reused median 3.668158/2.637786 ms, aggregate 1057.866/1466.790 RPC/s; Windows 3.28305/2.3919 ms, 1203.771/1637.244 RPC/s. Warmup simultaneous handlers peak 4, timed peak 1 on both OS/modes; concurrent-client workload, not demonstrated concurrent timed server handlers or stable production performance. Native memory/TLS/live unverified. SDK pin unchanged.
- 0.1.27 assigned using reviewed TESSERA work increment; fresh CI required. Last active PR #43. #35 closed/deferred, archive exact SHA before deletion; #20 remains open. Branch hygiene WAITING_OWNER until native setting and remote deletion verified; no further feature branches until cleanup gate resolved.
