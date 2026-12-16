# Development problem log

[Русский — оригинал](DEVELOPMENT_PROBLEMS.md) | [English](DEVELOPMENT_PROBLEMS.en.md)

One cumulative technical problem registry; this file is the translation, not a second source. Update an existing ID on recurrence. Exclude secrets, private paths and raw logs. Distinguish implementation from acceptance.

## DEV-001 — Uncontrolled root entries

- Observed: 2026-12-16, audit of main `63bb93c`. .gitignore excluded known caches but there was no root inventory gate after CI operations. This is a control gap, not evidence of accumulated clutter on the owner's computer.
- Candidate solution: read-only `tools/check_root.py`, checkout → installed → tested → built phase contract, separate development profile for protected local objects; metadata without traversing contents, names only with explicit --details. Exit 0/1/2: PASS/FAIL/BLOCKED. Never deletes entries.
- Verification: `tests/test_check_root.py`, Windows/Linux CI on the exact candidate SHA. PR #58 merged: 525 tests per OS, 8/8 phases PASS, 5/5 candidate workflows. DONE for CI. Owner-machine scanning time, local size and freed space not measured.
- Prevention: check after operations and before committing; classify and justify new entries. Change the contract only with a documented purpose. Source: [pip local project installs](https://pip.pypa.io/en/stable/topics/local-project-installs/).

## DEV-002 — Different Windows runner images during repeatable builds

- Historical problem: PR #56/#57, runner-image rollout despite matching wheels; comparison of one pair could be blocked by different environments.
- Solution: third Windows replica, mandatory same-environment pair and equality of all three wheels. [Roadmap](ROADMAP.en.md), [main 0.1.36 run](https://github.com/TalonSQU/tinvest-devkit/actions/runs/49613981385): five builder jobs and one comparison job, all six successful.
- Status: fix observed on that SHA; independent organization and attestation remain unverified. Do not relax comparison requirements for PASS.

## DEV-003 — SDK source and wheel content mismatch

- Historical problem: [Issue #20](https://github.com/TalonSQU/tinvest-devkit/issues/20), SDK 1.55.1: TLS PEM/version divergence between source archive and wheel; Pillow dependency also blocked the upgrade.
- Diagnosis: PR #36, `tools/compare_sdk_source.py`, local exit 2 SOURCE_CONTENT_MISMATCH. RECORD verification alone does not establish provenance.
- Resolution: keep SDK 1.49.3 pinned. Await upstream response; upgrade BLOCKED. See [roadmap](ROADMAP.en.md) and [audit report](DAILY_REPORT_2026-12-14.en.md).


## DEV-004 — Build producers write into the source checkout

- Observed: 2026-12-16, CI 0.1.37. The workflow explicitly wrote dist at root; local pip builds run in-place. See [pip documentation](https://pip.pypa.io/en/stable/topics/local-project-installs/). This establishes producer behavior, not measured owner-machine clutter.
- Candidate solution 0.1.38: reuse reproducibility tracked_copy, check HEAD/dirty tracked state before and after copying, use temporary sources outside checkout for installation, bootstrap and packaging. Inspect wheel/sdist and remove the temporary directory with TemporaryDirectory. Root gate forbids build/dist in CI. Local bootstrap behavior and SDK unchanged.
- Verification: targeted tests, Windows/Linux CI, Stack and required checks; PR #59 merged, main 59f914e 5/5 workflow PASS; 534 tests per OS and 8/8 candidate phases. DONE for CI. Measure copy/build time and logical/physical sizes separately; hosted CI does not establish owner-disk savings.

## DEV-005 — Ambiguous trade tape contract data

- Observed 2026-12-16 while comparing GetLastTrades/GetClosePrices: current portal lists price_currency absent in exact pin; Trade has no ID; empty close-price list means entire market. Risks: false currency, lost identical events, accidental broad request.
- Solution 0.1.42 (PR #63 merged, main b22b43c 5/5 PASS): do not infer currency, retain all events, validate window/UID, bound batch to 100 UIDs and report missing identities; empty batch never calls RPC. Contract tests on pinned SDK; live and complete history unverified. See [platform plan](TERMINAL_PLATFORM.en.md).

## DEV-006 — Timestamp semantics lost during SDK conversion

- Observed 2026-12-16, pinned _grpc_helpers.py. protobuf_to_dataclass reads nonoptional Timestamp without HasField; ts_to_datetime uses seconds + nanos/1e9 as float, returns epoch for absent fields and does not retain nanoseconds. Calendar can display fictional times; history can lose precision.
- Candidate 0.1.44 maps calendar epoch to unknown (None), not proof of absence; missing day date fails, interval needs both bounds. Offline CSV 0.1.43 retains exact UTC strings. Local mitigation, not SDK fix or recovery of lost unary RPC precision. Full presence/precision coverage remains open.
