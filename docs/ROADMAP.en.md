# Roadmap

[Русский — оригинал](ROADMAP.md) | [English](ROADMAP.en.md)

Snapshot on 2026-12-14. Product: independent read-only Python devkit. Published release 0.1.1; 0.1.2 is a candidate until acceptance and publication. Initial evidence: [audit report](DAILY_REPORT_2026-12-14.en.md).

| ID | Priority | Task | Criterion |
|---|---|---|---|
| TDK-CI-01 | P1 | DONE: synchronized CodeQL | PR #13 and main CI/CodeQL PASS; next grouped updates not yet observed |
| TDK-DOC-01 | P1 | REVIEW: bilingual documentation | All pairs, links, templates, regression, sdist and required CI; DONE once the corresponding PR is merged |
| TDK-SEC-01 | P1 | READY: diagnostic data protection | Synthetic tokens absent from repr and error output, useful diagnostics retained |
| TDK-SDK-01 | P1 | READY: SDK update verification | Exact upstream diff, compatibility, build, regression and read-only smoke |
| TDK-RPC-01 | P1 | READY: deadlines and failures | Verified timeout contract, failure/retry without bursts, metrics |
| TDK-ACCT-01 | P1 | BLOCKED: live multi-account acceptance | Authorized read-only token and response verification |
| TDK-BOOT-01 | P2 | READY: bootstrap reliability | Aligned pytest (9.1.1 in bootstrap, 9.2.0 in requirements-dev), valid Python package name, fresh real bootstrap |
| TDK-PERF-01 | P2 | READY: instrument lookup | Preserve UID conflict semantics, compare one-pass algorithm against baseline |
| TDK-PERF-02 | P2 | READY: RPC metrics | Cold/warm latency, P95/P99, throughput, resources, safe connection reuse |
| TDK-STACK-01 | P2 | READY: stack and SCA | Actual versions, CVE/EOL, compatibility with supported Python |
| TDK-CLOSE-01 | P2 | BLOCKED: local cleanup | Local Git, worktrees, processes, before/after metrics; remove only confirmed unnecessary files |

Do not switch goals without recording the result of the current goal. Do not introduce trading operations, UI or strategy into the shared read-only layer. Keep metrics and evidence in reports, not duplicated in AGENTS.md.
