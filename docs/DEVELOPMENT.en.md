# Development

[Русский — оригинал](DEVELOPMENT.md) | [English](DEVELOPMENT.en.md)

## Purpose and environment

The devkit is shared integration infrastructure; application logic belongs to separate projects. Python 3.11+, Git, access to the pinned SDK archive on GitHub and PowerShell for the Windows examples are required. SDK 1.49.3, commit 5b3bcca6 and the archive digest are pinned.

~~~powershell
Set-Location "<repository-directory>"
python -m venv .venv
$PY = Join-Path $PWD ".venv/Scripts/python.exe"
& $PY -m pip install --upgrade pip
& $PY -m pip install -r requirements.txt
& $PY -m pip install -r requirements-dev.txt
& $PY -m pip install -e .
~~~

On Linux use .venv/bin/python. Do not downgrade shared system tools or upgrade the SDK without compatibility checks.

## Checks

~~~powershell
& $PY -m pytest
& $PY -m compileall -q src tests
& $PY -m pip check
git diff --check
git status --short
~~~

On 2026-12-14 the original 0.1.1 CI confirmed 79 tests and 16 warnings on Windows and Linux; 61 tests is the historical 0.1.0 baseline. These are not permanent contracts. Targeted checks:

~~~powershell
& $PY -m pytest tests/test_client.py -q
& $PY -m pytest tests/test_config.py -q
& $PY -m pytest tests/test_mapper.py -q
& $PY -m pytest tests/test_doctor.py -q
& $PY -m pytest tests/test_instruments.py -q
& $PY -m pytest tests/test_scaffold.py -q
& $PY -m pytest tests/test_bootstrap.py -q
~~~

Cycle: inventory → small change → targeted tests → risk-based full regression → compileall and pip check → inspect diff and index → commit → required CI. Run git diff --check and git diff --cached --check before and after staging. Exclude real .env, databases, temporary directories and nested repositories.

## Root and temporary-resource hygiene

From a Git checkout run `python -B tools/check_root.py` after operations and before committing. The read-only gate checks first-level names and types, including ignored/untracked entries. The development profile permits .env and .venv without reading their contents; CI uses checkout, installed, tested and built; root build and dist are forbidden. CI installation, bootstrap smoke and wheel/sdist verification use temporary tracked-file copies outside checkout, excluding ignored/untracked. .pytest_cache is allowed after tests. The local development profile still allows justified build/dist. Exit 0 = PASS, 1 = mismatch, 2 = BLOCKED. `--details` shows names for private diagnosis; do not copy them into public logs. Never automatically delete unknown entries. This check is not recursive, does not measure size and does not replace TESSERA Project Cleanup. Record material decisions and evidence in the relevant PRs and current roadmap; no separate problem log is maintained.

## Client and SDK

For new read-only methods inspect the official contract, actual SDK signatures, request and response fields; define an application-owned model, implement mapper and client, add fake-service tests, then run targeted and full regression. SDK models are dataclass-like; use inspect.signature and dataclasses.fields rather than assuming a protobuf DESCRIPTOR.

Mappers contain no accounting, taxes, strategies or persistence. Convert units and nano to Decimal without float. Read-only methods only. Retry UNAVAILABLE automatically; do not retry UNAUTHENTICATED, INVALID_ARGUMENT, PERMISSION_DENIED or rate limits by default. See the [contract snapshot](TINVEST_API_BASELINE.en.md).

## Doctor

Verify token concealment, distinct configuration and network errors, explicit account selection for multiple accounts and exit codes. Unit tests require no real account. Real smoke only with an authorized read-only token:

~~~powershell
tinvest-devkit doctor --env "<application-directory>/.env"
~~~

READY means no errors or warnings; READY WITH WARNINGS means no blocking failures; both return 0, NOT READY returns 1. Do not share real IDs, tokens or financial information.

## Scaffold and bootstrap

Scaffold deterministically creates files only, without network, .venv, secrets or API calls. Use tmp_path. Check a temporary destination, new --no-bootstrap, file tree and pyproject, starter source and absence of real .env; then safely remove the temporary project.

Bootstrap is separate; use BootstrapCommand and fake runners. Bootstrap changes require an independent temporary project: venv, dependencies, editable devkit and generated package, optional Git, pytest and compileall. Do not persist the machine-specific devkit path in generated source. Bootstrap installs test dependencies from requirements-dev.txt, the single pytest pin. CI runs tools/bootstrap_smoke.py in a disposable directory on Windows and Linux, checking installed versions, pip check, pytest, compileall, Git main and absence of a real .env. This is not a broker smoke.

~~~powershell
tinvest-devkit new MyProject --destination "<temporary-directory>"
tinvest-devkit new MyProject --no-bootstrap
tinvest-devkit new MyProject --no-git
~~~

CLI connects doctor, scaffold and bootstrap; it does not implement broker mapping or accounting.

## Documentation, warnings and Git

Update README, architecture, development, security, troubleshooting and CHANGELOG when relevant behavior changes. Keep Russian originals and English translations in sync; see [contents and policy](INDEX.en.md). Do not retroactively alter historical evidence. MANIFEST.in includes both language versions in the source distribution; CI checks wheel and sdist without adding documentation to the runtime package.

SDK 1.49.3 emits DeprecationWarning for structures containing FIGI; determine the origin before suppression. Line endings: LF for .py/.md/.toml/.ini, CRLF for .ps1/.cmd/.bat; do not normalize the entire repository unnecessarily.

Keep temporary projects, nested .git, real .env and build artifacts out of the index. Before committing verify tests, compileall, diff, index, absence of secrets and a short natural commit message reflecting the actual change. Optional feat/fix/test/docs/chore/refactor prefixes are not a substitute for meaning.

~~~powershell
git status
git log --oneline --decorate --graph -10
~~~

Preserve verified state before pushing. Main is protected by PR, successful Windows/Linux CI and CodeQL; do not bypass requirements. Preserve other people's changes rather than enforcing cleanliness through data loss.

[Contents](INDEX.en.md) | [Troubleshooting](TROUBLESHOOTING.en.md)

## Stack and SCA checks

The Stack workflow checks eight Windows/Linux and Python 3.11–3.14 combinations. Python 3.11, 3.12 and 3.13 are in security-only support, with planned EOL in October 2027, 2028 and 2029 respectively ([CPython status](https://devguide.python.org/versions/)). Minimum unchanged. Stack creates fresh target venvs, checks pip consistency and runs regression on 3.12–3.14; required CI separately checks both OSes on 3.11. All eight environments are audited by tools/audit_environment.py with pip-audit==2.10.1 in a separate disposable venv. Only installed metadata in target paths is scanned; snapshots are checked before/after. STACK_SNAPSHOT, STACK_INVENTORY_SHA256 (canonical names/versions), and STACK_AUDIT are retained in logs. Known findings and unexpected skips fail; skipped source SDK/devkit explicitly produce PARTIAL. No --fix or --ignore-vuln. Inventory digest does not attest wheel bytes or reproducible builds. [Repeatable installs](https://pip.pypa.io/en/stable/topics/repeatable-installs/) and [pip secure installs](https://pip.pypa.io/en/stable/topics/secure-installs/) require separate artifact/platform controls. Fully pinning transitive dependencies remains separate. Stack is an additional workflow, not a change to Rulesets. Use only a trusted disposable environment without secrets.

## RPC measurements

In a trusted checkout after dependency installation: `python tools/benchmark_rpc.py --samples 200`. The benchmark uses actual TInvestReadClient, SDK request adapters and a populated GetAccountsResponse, a gRPC server bound only to 127.0.0.1 and synthetic credentials. Modes alternate: per-call channel (creation/closure included) and reused channel (creation/closure excluded). One warm-up RPC per mode is excluded from latency. 200 samples per mode; median, nearest-rank P95/P99, sequential throughput = count/sum(duration), process CPU (client and local server). All responses, RPC/channel counts and closure are checked. Not a broker load test, TLS, memory/disk measurement or concurrent throughput; CI runners are noisy, no speed threshold. Since 0.1.11 the reused mode exercises the explicit public session() context; default per-call policy is unchanged. References: [gRPC performance](https://grpc.io/docs/guides/performance/), [T-Bank limits](https://developer.tbank.ru/invest/intro/intro/limits). Do not load-test the real API without separate authorization and rate-limit accounting.

## Official SDK wheel verification

From a trusted checkout run `python tools/probe_sdk.py --version 1.55.1`. If no suitable wheel is available, check 1.55.0 separately. The standard-library-only script reads the public project 238 index, selects the exact non-yanked universal wheel, compares SHA-256 in the registry link and GitLab path with downloaded bytes, and verifies METADATA Name/Version. No installation, disk extraction or execution of wheel code. Requires access to official HTTPS registry and trusted roots; do not disable TLS, add tokens or change network policy. SDK_PROBE reports REGISTRY_BYTES_VERIFIED (registry and bytes only, not source-build attestation), BLOCKED (unavailable or unsuitable artifact, exit 2), REJECTED (untrusted or inconsistent evidence, exit 1). --report-only lets the diagnostic workflow finish when BLOCKED, without claiming verified artifact. Source comparison, compatibility, egress and live read-only smoke remain separate. Do not change the pinned SDK from this result alone. [Official SDK documentation](https://developer.tbank.ru/invest/release/new_sdk_repo), [GitLab PyPI API](https://docs.gitlab.com/api/packages/pypi/), [Simple API](https://packaging.python.org/en/latest/specifications/simple-repository-api/).

## Independent egress observation

After dependency installation Linux CI creates a disposable network namespace without external interfaces, brings up only lo, drops privileges via setpriv and runs tools/check_egress.py with a clean environment. A negative control attempts the documentation address 192.0.2.1 only inside the isolated namespace and must fail; strace must observe the attempt. Then actual synthetic SDK RPCs, including an error without Sentry monkeypatching, scoped logging and benchmark are tested. Missing loopback, any external attempt or undecoded INET address fails. Raw traces are removed from the temporary directory; CI prints counts only. Limited Linux environment and selected syscall evidence; Unix sockets, inherited descriptors, external integrations and other scenarios are not proven isolated. [Linux network namespaces](https://man7.org/linux/man-pages/man7/network_namespaces.7.html), [strace](https://man7.org/linux/man-pages/man1/strace.1.html), [Python logging](https://docs.python.org/3.11/library/logging.html). Registry probe now emits a fixed transport error category and numeric code; raw reason is not printed.

## Fixed CI inventory (0.1.15)

constraints-ci.txt pins versions observed in eight main 0.1.14 environments; colorama is Windows-only. constraints-build.txt separately pins setuptools 84.2.1 and poetry-core 2.5.0 (selected published SDK build backend, not a claim about a previously installed build dependency). Stack installs pip/setuptools, constrained dependencies and PEP 517 build constraints in a fresh venv. Index dependencies must be wheels; the direct SDK archive retains its existing pinned URL and SHA-256. tools/check_inventory.py compares the entire installed name/version set with constraints and pyproject, checks coverage of two pip --report files, rejects unexpected origins, yanked packages and missing digests, and confirms the existing SDK hash. PINNED_INVENTORY contains hashes reported by pip; not independent byte verification of all wheels or an approved hash lock. Build-only packages, local devkit wheel and SCA tooling are excluded from this ledger. Minimum Python, public runtime requirements and bootstrap are unchanged. CI pin updates need review, matrix and SCA rechecks; required ordinary 3.11 CI remains separate with floating transitive versions to detect regressions. [pip constraints](https://pip.pypa.io/en/stable/user_guide/), [installation report](https://pip.pypa.io/en/stable/reference/installation-report/), [secure installs](https://pip.pypa.io/en/stable/topics/secure-installs/), [poetry-core 2.5.0](https://pypi.org/project/poetry-core/2.5.0/).

## Pre-pinned artifact hashes (0.1.16)

locks/ contains eight public wheel lists for GitHub-hosted Windows/Linux x86-64 and Python 3.11–3.14. Each list references PINNED_INVENTORY from successful main Stack 49257242821 and its job ID. pip --require-hashes --no-deps --only-binary=:all: verifies pre-pinned SHA-256 before installation. SDK source is installed separately using the existing SHA-256 without dependencies; then local devkit, pip check, exact inventory and SCA. Not independent publisher attestation, a hash lock for isolated PEP517 backend or SCA scanner, or byte-reproducible builds. Lock changes need separate review; not for arbitrary architectures. [pip secure installs](https://pip.pypa.io/en/stable/topics/secure-installs/).

## Native Windows TLS diagnosis (0.1.17)

On Windows, if SslStream verifies the certificate but Python/OpenSSL reports TLS_CERTIFICATE, run `python tools/probe_sdk.py --version 1.55.1 --windows-native`. Requires System32/curl.exe with Schannel 8.4 or newer. Unsupported tooling is BLOCKED; do not automatically replace executables or CAs. Native curl ignores configuration files and application proxies, does not alter VPN/system routes, disallows redirects, retains certificate/hostname verification and default Schannel revocation policy. Time and size are bounded; existing URL allowlist, registry digest and METADATA checks remain. Temporary files removed; nothing installed. If 1.55.1 is BLOCKED, separately check 1.55.0; REJECTED requires investigation, not fallback. Windows chain trust does not prove SDK safety. [curl TLS](https://curl.se/docs/sslcerts.html), [GitLab PyPI API](https://docs.gitlab.com/api/packages/pypi/).

## Repeat wheel builds (0.1.18)

A separate Build reproducibility workflow creates a disposable venv with locks/build-tools.txt (pip, setuptools, poetry-core). All three wheels are SHA-256 checked; poetry-core hash from [PyPI](https://pypi.org/project/poetry-core/2.5.0/#files). tools/reproduce_wheel.py verifies the exact builder inventory and clean tracked checkout, downloads the pinned SDK source archive and verifies its digest. Two fresh copies of tracked source and SDK archive are then built with SOURCE_DATE_EPOCH from Git commit, PYTHONHASHSEED 1/2, --no-deps --no-index --no-build-isolation. Filename, SHA-256, size and ZIP entry count are compared; mismatch fails. Temporary files removed, resulting wheels not installed. Same-runner/interpreter repeatability, not cross-OS identity, independent attestation or sandboxing arbitrary backends. Main Stack/CI, SCA scanner and ordinary installation unchanged. [pip build interface](https://pip.pypa.io/en/stable/reference/build-system/), [SOURCE_DATE_EPOCH](https://reproducible-builds.org/specs/source-date-epoch/).

## Pinned SCA toolchain (0.1.22)

`locks/sca/` holds eight verified wheel SHA-256 sets for CPython 3.11–3.14 Windows/Linux x86-64, 236 target rows. `observations.json` preserves the initial candidate; `verification.json` binds checks to exact HEAD and job IDs. `tools/audit_environment.py` selects the matching set via `tools/sca_lock.py`, requires consistent ledger and digest, runs fresh OSV querybatch with a known vulnerable Jinja2 control (not installed), then installs the scanner in a separate hash-locked venv, checks pip check and exact inventory before/after scanning. Incomplete responses and unexpected skips block the gate; no floating fallback. `tools/plan_sca_toolchain.py --observe` only observes, never updates locks. Changes require renewed external SCA and `tools.verify_sca_toolchain` matrix. OSV receives public scanner versions only; application audit uses PyPI under existing policy. Known SDK/devkit skips retain PARTIAL. OSV and PyPI may share advisory sources; zero known findings does not prove security or wheel provenance.

## SDK dependency contract comparison

`python -m tools.audit_sdk_dependency_contract SOURCE.zip SDK.whl --commit COMMIT --version VERSION --source-sha256 SHA --wheel-sha256 SHA` checks pinned archives without installing, reading legacy `[tool.poetry.dependencies]`, extras and `Requires-Dist` via packaging. Limited explicit Python profiles (including the 3.8.6 patch boundary), base and each common individual extra; not proof of equivalence for all markers/combinations or a pip resolver result. Unsupported variables/forms, direct URLs and overlapping active variants are rejected. Exit 2 DEPENDENCY_CONTRACT_MISMATCH, exit 1 REJECTED, exit 0 SAMPLED_CONTRACT_MATCH (not attestation). RECORD and package contents checked separately. Independent analysis of owner-supplied real 1.55.1 archives in Linux sandbox with packaging 25.0: SHA-256 and CRC confirmed; 20 sampled contexts (10 Python versions × base/all) all have three added mandatory dependencies contourpy, kiwisolver, pillow, no missing dependencies or changed normalized specifier sets for common dependencies. Python 3.11–3.14: base 8→11, all 12→15. PEP 621 requires-python >=3.8 differs from Poetry ^3.8.1 and wheel >=3.8.1,<4.0.0. Python 3.15.0 is a synthetic marker profile, not a runtime test. The result was separately reproduced by the exact tool (Git blobs checked, packaging 25.0, exit 2); CI uses synthetic fixtures. See https://packaging.python.org/en/latest/specifications/core-metadata/ , https://packaging.pypa.io/en/stable/markers.html , https://python-poetry.org/docs/dependency-specification/ . Poetry-core fix #830 is a plausible cause of optional drift, but actual publisher build is unverified. SDK pin unchanged.

## Controlled Poetry-core experiment

`python tools/reproduce_poetry_optional_drift.py --experiment` is for disposable GitHub-hosted runners only. Two separate venvs install only pinned backend wheels 1.9.0 and 2.1.0; an identical synthetic fixture is built without installing the SDK, fixture or declared runtime dependencies. Checks cover payload SHA-256, generator, identity/version, CRC, mandatory requests and colorama in extra feature. OPTIONAL_DRIFT_REPRODUCED requires mandatory Pillow in the old wheel and its absence in the new wheel. Exit 2 means hypothesis not reproduced, exit 1 BLOCKED. Pin sources: https://pypi.org/project/poetry-core/1.9.0/ and https://pypi.org/project/poetry-core/2.1.0/ ; fix #830 https://python-poetry.org/history/ . Not publisher attestation or a sandbox for arbitrary backends; does not replace PEM comparison or SCA.

## Verified build dependency wheelhouse

In Stack and Windows WFP, `tools/prepare_build_wheelhouse.py --destination` creates a fresh direct RUNNER_TEMP directory on GitHub-hosted runners only. Exactly three wheels (pip, setuptools, poetry-core) are downloaded from `locks/build-tools.txt` with `--require-hashes --only-binary=:all: --no-deps`; membership and each SHA-256 are verified again. A synthetic PEP517 build with an empty wheelhouse must fail for missing setuptools, and with the verified one must produce the expected wheel. Ordinary SDK/devkit installs retain PEP517 isolation and constraints but use `--no-index --find-links` with the verified wheelhouse. The pinned direct SDK URL and pip report remain unchanged. Closed index build-tool set, not an OS network sandbox: direct URLs and backend code may still access the network. Floating CI and user bootstrap unchanged. See https://pip.pypa.io/en/stable/topics/secure-installs/ and https://pip.pypa.io/en/stable/reference/build-system/ .

## Common CI target installation

`python tools/install_ci_target.py --profile ci|stack` is disposable GitHub-hosted runner only. Shared algorithm selects the exact Windows/Linux x86-64 CPython 3.11–3.14 lock, creates fresh venv and reports beneath RUNNER_TEMP, installs hash-pinned wheels, verifies build wheelhouse before and after both PEP517 installs, checks exact inventory and pip check. CI uses 3.11 and exports selected Python for subsequent steps; Stack retains its full matrix and separate host scanner. Required job names unchanged. Bootstrap smoke retains independent ordinary user-path dependency resolution; it is not hash-locked. WFP retains the separate setup-python interpreter (do not switch to a venv without proof of actual process/firewall-rule identity). No claim of complete network confinement or all user installations being locked.

## Branch hygiene

`python tools/branch_hygiene.py` is a read-only plan (gh/Git, separate bare clone); `--apply --backup-dir NEW_DIRECTORY` enables native auto-delete and deletes only exact merged PR heads whose merge commits are ancestors of main. Unmerged closed PRs require explicit `--archive-closed PR:SHA`; a self-contained bundle of all remote heads is saved, its refs and SHA-256 checked, actual recovery into a separate bare clone with git fsck and exact ref comparison, the API snapshot rechecked, and atomic push with exact deletion leases used. Open head/base, protected, unknown and changed refs are retained. Do not run concurrently with other merges/PR creation; GitHub PR state and Git ref deletion are not one transaction. Local worktrees, tags and releases untouched. Owner-run, not a privileged GitHub Actions workflow. Auto-delete setting still requires owner apply. Recovery: git clone --bare PATH_TO_BUNDLE NEW_DIRECTORY; if necessary push only the selected ref after inspection.


## RPC process-resident memory measurement

~~~bash
python -m tools.benchmark_rpc_memory --samples 100 --repetitions 3
~~~

The benchmark launches a separate Python child per mode, alternates order, verifies synthetic GetAccounts and closure of every channel, and does not retain a collection of closed channels. A control in a separate process touches every page of a 32 MiB anonymous mapping and requires at least 16 MiB growth. Linux reads Rss from /proc/self/smaps_rollup; Windows uses WorkingSetSize through GetProcessMemoryInfo. Snapshots are taken after server start before warmup, after warmup, every 10 RPCs, after session exit and server shutdown; sampled_max is the maximum of these snapshots, not a continuous peak. The metric includes the whole process (server, client, Python, shared pages), not just the SDK. Compare only comparable runs on the same OS; no speedup threshold, leak or leak-free proof, TLS or live evidence. CI checks 3 repetitions × 40 RPCs per mode and logs RPC_MEMORY_SMOKE. [Linux](https://man7.org/linux/man-pages/man5/proc_pid_smaps.5.html), [Windows](https://learn.microsoft.com/windows/win32/api/psapi/nf-psapi-getprocessmemoryinfo).


### Independent runner report comparison

Build reproducibility runs two separate GitHub-hosted Linux environments and three Windows environments (each performs two builds). Only JSON reports are retained for 7 days, not wheels. Compare independent runner reports requires exactly five reports from the current workflow attempt, exact Git HEAD and SOURCE_DATE_EPOCH, SDK hash, builder, matching Python 3.11 patch, architecture and image family within each OS. All wheels within each OS must match by name, size, entries and SHA-256. Linux requires the same image version on both runners; Windows requires at least two runners with the same full environment, and the mandatory third replica may differ only by image version. The report retains all environments, matching replica IDs and image_version_drift; no report is discarded. Three distinct images, wheel mismatch or incomplete set fails. A rerun requires all five reports from the same attempt, so rerun the entire workflow. This compares builder-calculated hashes, not rehashing downloaded wheels, independent publisher attestation or Windows/Linux equality. The extra replica adds one job per run but reduces retries during a two-image rollout.


### Supplementary source commit advisory check

Stack runs a separate job only in the canonical public repository. tools/audit_source_advisories.py checks HEAD against GITHUB_SHA and the SDK pin in locks/sdk-source.txt and pyproject.toml; submits only two SHAs and a public mruby control (OSV-2020-744, introduced commit) to [OSV querybatch](https://google.github.io/osv.dev/post-v1-querybatch/). Shared sca_lock transport limits responses to 1 MiB, rejects redirects and uses a 30-second timeout. Incomplete results, pagination, missing control and findings fail the job. Empty target results remain PARTIAL, query_status NO_KNOWN_FINDINGS, coverage_verified false: project indexing and correspondence to installed bytes are not established. Does not change pip-audit or transmit source files or tokens. Not run in private project copies.


### Bounded RPC resource endurance

`python -m tools.benchmark_rpc_soak --samples 2000 --repetitions 2` reuses synthetic loopback GetAccounts, starts a separate process per mode/repetition, measures RSS and private resident bytes (Linux) or working set and private commit (Windows), and counts fd (including the transient enumeration descriptor) or handles. Positive control: 32 MiB private allocation, 16 opened and subsequently closed files. Samples from warmup through completion and an additional 250 ms wait, not guaranteed quiescence. Stack on both OSes with Python 3.11 executes 2 repetitions × 2 modes × 2000 RPCs plus warmup. This is bounded by request count, not a multi-hour soak, continuous peak or proof of leak absence. Metrics include server and interpreter; compare within an OS only. No added dependency or broker contact.


### Synthetic TLS verification

`python -m pytest -q tests/test_transport_tls.py` uses installed OpenSSL to generate a temporary CA and two leaf certificates (IP SAN 127.0.0.1 and 127.0.0.2). Missing OpenSSL fails CI; locally the three network scenarios explicitly skip without it, while the default PEM forwarding test remains. Actual SDK create_channel uses a loopback target and a test-only CA resource substitution; no name override, insecure client channels forbidden, retry=1, synthetic token. Trusted CA and correct SAN permit one RPC; untrusted CA and wrong SAN are rejected before the handler. Offline default PEM verification establishes byte forwarding, not real broker trust. OpenSSL is a test-environment tool, not a new product dependency; temporary keys are not committed. Starting with 0.1.34 independent egress checks include these four scenarios through the shared strict runner; certificate preparation is separate. TLS latency/live separate.


### Synthetic TLS RPC performance

`python -m tools.benchmark_rpc_tls --samples 200 --repetitions 2` reuses the sequential GetAccounts benchmark and actual SDK factory with a temporary CA and loopback-only target. Per OS: two repetitions, two pool modes (default: option unset; local: grpc.use_local_subchannel_pool=1), 200 measured per-call and 200 session RPCs plus two warmups per run. Pool order alternates between repetitions; mode order alternates within runs. Reports P50/P95/P99, whole-process CPU, sequential throughput and exact RPC/channel counts. Server verifies TLS and synthetic token. Certificate generation is outside timing; previous non-TLS checks remain. Measures RPC latency, not handshake/connection time or counts, WAN or broker/live. Local pool is a test-only option, not a production transport change. This benchmark is outside the existing independent egress audit.

## SDK 1.51.0 candidate

The diagnostic workflow SDK source candidate audit fetches an exact GitHub source ZIP and complete REST tree by a previously observed SHA, validates Git blob membership and bytes including the tracked published wheel, then reuses RECORD, source/wheel and dependency contract checks. It does not extract, import, build or install the candidate SDK. Archive SHA-256 is observed, not preconfirmed by external attestation. STATIC_OBSERVED means diagnostic completion, not absence of discrepancies or vulnerabilities, or upgrade approval. Git tree content is compared with the list obtained over TLS, not publisher signature reproduction. SDK 1.51.0 adds requests and an HTTPS version check at new gRPC Client construction (check_sdk_version=True); verify narrow adapter never triggers this route. Pillow remains optional in source. Acceptance requires a separate complete dependency/hash graph and SCA, Python 3.11–3.14 Windows/Linux matrix, egress and TLS checks, no regression. The 1.55.1 public registry blockers remain separate.

Comparison accepts exactly one LICENSE: legacy .dist-info/LICENSE or .dist-info/licenses/LICENSE with Metadata-Version ≥2.4 and a single License-File: LICENSE ([PEP 639](https://peps.python.org/pep-0639/)). Exact source license byte equality is still mandatory for SOURCE_CONTENT_MATCH. Other layouts are not automatically verified.
