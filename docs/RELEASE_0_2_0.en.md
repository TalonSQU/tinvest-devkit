# 0.2.0 acceptance — plan

[Русский — оригинал](RELEASE_0_2_0.md) | [English](RELEASE_0_2_0.en.md)

Status: NOT ACCEPTED. Not published. Scope: offline/read-only core and opt-in sandbox, not production.

- [ ] Record exact candidate SHA, version and clean diff.
- [ ] All five workflows pass on candidate and final main SHA: Windows/Linux CI, CodeQL, Stack, WFP, reproducibility.
- [ ] Verify wheel/sdist, clean installation, consumer smoke, bootstrap, pip check, compileall, pytest.
- [ ] Verify public read-only compatibility and offline recovery, no network requests in synthetic tests.
- [ ] Close accepted issues/PRs and confirm merged branch deletion.
- [ ] Record exact SDK pin and open #76; no SDK upgrade without separate acceptance.
- [ ] Explicitly disclose unverified live permissions, history/stream completeness, live sandbox and absence of production execution.
- [ ] Record evidence and publication authorization before tag and GitHub Release.

CI does not establish real trading or API completeness. Owner local synchronization is verified separately.

Reusable developer toolkit: read-only API, instrument catalog, market history and streams, durable account observations, offline cash simulation, explicit sandbox adapter, scaffolding and consumer import contract. SDK remains pinned to 1.49.3 (source commit `5b3bcca6af9d3a4e0bc347261ee6f6493acfe814`); #76 remains blocked. No production execution, live acceptance or completeness guarantee.
