# Roadmap

[Русский — оригинал](ROADMAP.md) | [English](ROADMAP.en.md)

The primary goal is a reusable developer toolkit for custom applications, platforms, integrations, analytics and automation using T-Invest. A trading terminal is one consumer, not the product itself. Prefer composable modules, stable public contracts and consumer examples. Offline execution and opt-in sandbox components exist; production execution is excluded.

Snapshot on 2026-12-19. Reusable developer toolkit; existing client read-only. [Platform plan](TERMINAL_PLATFORM.en.md). Published release 0.2.0; development 0.2.16. [Release evidence](RELEASE_0_2_0.en.md).

| ID | Priority | Task | Criterion |
|---|---|---|---|
| TDK-CI-01 | P1 | DONE: synchronized CodeQL | PR #13 and main CI/CodeQL PASS; next grouped updates not yet observed |
| TDK-DOC-01 | P1 | DONE: bilingual documentation | PR #15, 83 tests per platform, 28 documents in sdist, main CI/CodeQL PASS |
| TDK-SEC-01 | P1 | DONE: diagnostic data protection | PR #16, 93 tests per platform, main CI/CodeQL PASS |
| TDK-SDK-PRIV-01 | P1 | PARTIAL: SDK log and telemetry policy | PR #28 and main PASS; Linux namespace/strace: 30 tests, 21 loopback, 0 external destinations; Windows WFP #37 candidate PASS: 30 tests, 42 loopback, 0 non-loopback, 1 blocked control; main PASS; PR #55 merged, main 0.1.34 5/5 PASS; independent TLS-inclusive audit 34/34 on both OSes; PR #56 merged after full Build reproducibility rerun; native IPv6 loopback PASS, Winsock 10051, IPv6 WFP UNREACHABLE_NOT_VERIFIED; owner's Windows/live separate |
| TDK-SDK-01 | P1 | BLOCKED: SDK update verification | Issue #20 closed as NOT_PLANNED, not resolved; TLS PEM/version divergence and Pillow SCA FAIL; owner's support request registered on 2026-12-14; response on 2026-12-17 promises certificate/Poetry fixes and dependency review; corrected artifact not acquired (#76); 1.49.3 pin unchanged; #74 merged, 6/6 PASS; 1.51.0 source candidate REVIEW: both OS 340 blobs MATCH, 128/129 RECORD, 124/125 source/wheel MATCH (PEM differs), Python constraints MISMATCH; source-build/runtime/SCA separate |
| TDK-SDK-PROBE | P1 | PARTIAL: wheel evidence | PR #32 accepted; owner Schannel probe verified 326841 bytes and SHA-256 5264432718d17b87cb414f164d5c5e33c26cfd024d260e32042aebb465789179; CI TLS remains BLOCKED; full RECORD and independent uploaded byte checks PASS; 130 files, 129 hashes; source-build separate |
| TDK-SDK-PROVENANCE | P1 | BLOCKED: SDK provenance | #36 detector merged, local exit 2 SOURCE_CONTENT_MISMATCH; upstream explanation and attestation required |
| TDK-SDK-PLAN | P1 | BLOCKED: dependency security | #35 closed without merge, evidence in #20, Pillow 12.3.0, fix 13.0.0 outside SDK constraints |
| TDK-SCA-LOCK | P2 | DONE: SCA toolchain pinning | #38 merged, main 0.1.22 5/5 PASS; SDK/devkit SCA PARTIAL |
| TDK-SDK-METADATA | P1 | DONE: dependency contract comparison | #39 merged, main 0.1.23 5/5 PASS, exact archive run exit 2, 20 contexts |
| TDK-POETRY-REPRO | P1 | DONE: optional drift mechanism | #40 merged; main 0.1.24 PASS, Windows/Linux 2/2 reproduced; not publisher attestation |
| TDK-RPC-01 | P1 | REVIEW: deadlines and failures | Unary RPC deadline, gRPC retries disabled; loopback tests; PR #49 merged: 0.1.28, 389 tests on each of two CI platforms, main 5/5 PASS; retry validation and exhaustion tests; real RPC metrics separately |
| TDK-ACCT-01 | P1 | BLOCKED: live multi-account acceptance | Authorized read-only token and response verification |
| TDK-BOOT-01 | P2 | DONE: bootstrap reliability | PR #23; 140 tests per OS, fresh bootstrap and main CI/CodeQL PASS |
| TDK-BOOT-03 | P1 | DONE: protect existing bootstrap targets | #158 merged; candidate 7f9d3d3, 5/5 workflows PASS; CI 50489693937 fresh bootstrap Windows/Linux PASS; owner-local acceptance separate |
| TDK-PERF-01 | P2 | DONE: instrument lookup | PR #18, main CI/CodeQL PASS; 99 tests per platform; isolated microbenchmark in report |
| TDK-INSTR-01 | P1 | DONE: actual InstrumentShort contract | PR #21; 115 tests per platform, CodeQL PASS, full card only for unique UID |
| TDK-PERF-02 | P2 | PARTIAL: RPC metrics | PR #25, 159 tests; loopback P50/P95/P99, CPU and throughput verified; #43 concurrent-client loopback benchmark PASS; timed handler peak 1; PR #50 merged, 0.1.29 main 5/5 PASS; Windows/Linux process-residency measurements verified; PR #53 merged, main 0.1.32 5/5 PASS; bounded endurance (16008 RPCs including warmups on two OSes), private memory/open resources; PR #54 merged, main 0.1.33 5/5 PASS; four synthetic TLS controls on Windows/Linux; main 0.1.36 (63bb93c), 5/5 workflows PASS: TLS RPC performance with two subchannel pools; long-duration soak, handshake/live, continuous peak and absence of leaks separate |
| TDK-SESSION-01 | P2 | DONE: explicit read-only session | PR #26; 165 tests in each of four combinations; benchmark and lifecycle PASS |
| TDK-STACK-01 | P2 | PARTIAL: stack and SCA | PR #29/main PASS, 188 tests × 8, 24/26 Linux and 25/27 Windows without known findings; PR #52 merged, main 0.1.31 5/5 PASS; OSV commit queries for two source packages: positive control PASS, no findings, database coverage unverified |
| TDK-LOCK-01 | P2 | DONE: fixed CI versions | PR #30/main PASS, 202 tests × 8, complete target inventory and ledger; build separate |
| TDK-HASH-01 | P2 | DONE: pre-pinned target wheel SHA-256 | PR #31 PASS, 211 tests × 8, 196 entries; build-only/SCA and byte-reproducible build separate |
| TDK-BUILD-01 | P2 | PARTIAL: repeatable build | PR #33/main PASS; two identical wheels per package on each OS, cross-platform hashes differ; PR #51 merged, main 0.1.30 5/5 PASS; two runner reports per OS verified; PR #56/57 observed Windows image drift despite matching wheels; main 0.1.36: third Windows replica, mandatory same-environment pair and wheel equality, workflow 49613981385: 6/6 jobs PASS; 0.1.59 main run 49991882885: Linux image drift despite matching wheels; main 0.1.60 (ba433bc), 5/5 workflows PASS: third Linux replica with the same strict gate; independent organization and attestation separate; #41 merged, main 0.1.25 PASS; #42 merged, main 0.1.26 PASS |
| TDK-BRANCH-01 | P1 | DONE: remote branch hygiene | #43 merged; deletion of 36 heads owner-attested, REST: protected main only, 0 PRs/issues, auto-delete=true; main 0.1.27 5/5 PASS; local worktrees separate |
| TDK-CLOSE-01 | P2 | DONE: local Git/worktree cleanup | 2026-12-15: owner log confirms clean main 0.1.31, 0/0, both bundles verified, all three audit worktrees backed up and 3/3 removed without force; only primary worktree remains; disk savings not measured |
| TDK-ROOT-01 | P2 | DONE: root hygiene | PR #58 merged: 525 tests per OS, 8/8 phases PASS, 5/5 candidate workflows; local inventory separate |
| TDK-ROOT-02 | P2 | DONE: producer isolation | PR #59 merged, main 59f914e 5/5 workflow PASS; 534 tests per OS and 8/8 candidate phases |
| TDK-TERM-01 | P1 | DONE: order book and trading status | PR #60 merged, 548 tests per OS, 5/5 candidate workflows, Linux egress 48/48; live separate |
| TDK-TERM-02 | P1 | PARTIAL: reference data | PR #61/#65/#67–71 merged; main 7208101 5/5 PASS, 643 tests/OS: catalog, schedules and margin, offline valuation, coupons/dividends/events, share/ETF/future/option/note/DFA cards, indicatives. main 0.1.57 (05f455a), 5/5 workflows PASS: GetAssetBy for clearing certificates with nominal presence validation; remaining fields and live separate |
| TDK-TERM-03 | P1 | PARTIAL: market history | PR #63, main b22b43c 5/5 PASS; PR #64 merged, 596 tests/OS, 5/5 candidate workflows; GetLastTrades, GetClosePrices, offline CSV; 0.1.59 offline ZIP; main 0.1.60 (ba433bc), 5/5 workflows PASS: annual candle GetHistory; daily trade download and SQLite storage implemented; coverage separate |
| TDK-TERM-04 | P1 | PARTIAL: account audit | PARTIAL: durable order/stop observations, typed restart and metadata validation (#108, #121, #124, #126); live account and completeness unverified. |

Candidate static audit: `python -m tools.audit_sdk_wheel <wheel> --version 1.55.1 --sha256 <digest>` checks the external pin and RECORD without extraction/import; it is not provenance attestation or security approval. The real wheel and source were checked using the exact tools in owner local acceptance. Comparison: `python -m tools.compare_sdk_source` (see --help); not build attestation.

Do not switch goals without recording the result of the current goal. Do not introduce trading operations, UI or strategy into the shared read-only layer. Keep metrics and evidence in reports, not duplicated in AGENTS.md.
