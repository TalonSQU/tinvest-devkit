# Roadmap

[Русский — оригинал](ROADMAP.md) | [English](ROADMAP.en.md)

Snapshot on 2026-12-14. Product: independent read-only Python devkit. Published release 0.1.1; 0.1.18 is a candidate until acceptance and publication. Initial evidence: [audit report](DAILY_REPORT_2026-12-14.en.md).

| ID | Priority | Task | Criterion |
|---|---|---|---|
| TDK-CI-01 | P1 | DONE: synchronized CodeQL | PR #13 and main CI/CodeQL PASS; next grouped updates not yet observed |
| TDK-DOC-01 | P1 | DONE: bilingual documentation | PR #15, 83 tests per platform, 28 documents in sdist, main CI/CodeQL PASS |
| TDK-SEC-01 | P1 | DONE: diagnostic data protection | PR #16, 93 tests per platform, main CI/CodeQL PASS |
| TDK-SDK-PRIV-01 | P1 | PARTIAL: SDK log and telemetry policy | PR #28 and main PASS; Linux namespace/strace: 30 tests, 21 loopback, 0 external destinations; Windows egress/live separate |
| TDK-SDK-01 | P1 | BLOCKED: SDK update verification | Issue #20; request-object adapter for 1.49.3 accepted in PR #22; official 1.55.0/1.55.1 tags found; official package index inaccessible for byte verification; digest unconfirmed |
| TDK-SDK-PROBE | P1 | BLOCKED: wheel evidence | PR #32 accepted; both GitHub TLS modes BLOCKED; local script download from raw.githubusercontent.com failed, verified copy supplied |
| TDK-RPC-01 | P1 | REVIEW: deadlines and failures | Unary RPC deadline, gRPC retries disabled; loopback tests; real RPC metrics separately |
| TDK-ACCT-01 | P1 | BLOCKED: live multi-account acceptance | Authorized read-only token and response verification |
| TDK-BOOT-01 | P2 | DONE: bootstrap reliability | PR #23; 140 tests per OS, fresh bootstrap and main CI/CodeQL PASS |
| TDK-PERF-01 | P2 | DONE: instrument lookup | PR #18, main CI/CodeQL PASS; 99 tests per platform; isolated microbenchmark in report |
| TDK-INSTR-01 | P1 | DONE: actual InstrumentShort contract | PR #21; 115 tests per platform, CodeQL PASS, full card only for unique UID |
| TDK-PERF-02 | P2 | PARTIAL: RPC metrics | PR #25, 159 tests; loopback P50/P95/P99, CPU and throughput verified; TLS/live, memory and concurrency separate |
| TDK-SESSION-01 | P2 | DONE: explicit read-only session | PR #26; 165 tests in each of four combinations; benchmark and lifecycle PASS |
| TDK-STACK-01 | P2 | PARTIAL: stack and SCA | PR #29/main PASS, 188 tests × 8, 24/26 Linux and 25/27 Windows without known findings; source-only unverified |
| TDK-LOCK-01 | P2 | DONE: fixed CI versions | PR #30/main PASS, 202 tests × 8, complete target inventory and ledger; build separate |
| TDK-HASH-01 | P2 | DONE: pre-pinned target wheel SHA-256 | PR #31 PASS, 211 tests × 8, 196 entries; build-only/SCA and byte-reproducible build separate |
| TDK-BUILD-01 | P2 | REVIEW: repeatable build | Dedicated builder with 3 hash pins, devkit/SDK twice, Python 3.11 Windows/Linux; acceptance pending |
| TDK-CLOSE-01 | P2 | BLOCKED: local cleanup | Local Git, worktrees, processes, before/after metrics; remove only confirmed unnecessary files |

Do not switch goals without recording the result of the current goal. Do not introduce trading operations, UI or strategy into the shared read-only layer. Keep metrics and evidence in reports, not duplicated in AGENTS.md.
