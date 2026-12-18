# Working with tinvest-devkit

[Русский — оригинал](AGENTS.md) | [English](AGENTS.en.md)

- Work only in the selected repository; verify HEAD, changes, active goal, [roadmap](docs/ROADMAP.en.md) and latest evidence first. Preserve other people's changes.
- TInvestReadClient and its transport remain read-only. The primary goal is a reusable toolkit for custom applications, platforms and integrations; a trading terminal is one consumer; execution must be a separate opt-in boundary, never add mutations to the read-only client. Real trading actions are outside development and CI. Application accounting and UI remain outside the core. Use Decimal, canonical IDs, explicit account selection, bounded retries and pagination.
- Never request or publish real tokens, .env or private data. Ordinary tests must be deterministic and broker-free; live checks require separate authorization.
- Reuse verified tools and applicable TESSERA skills; do not change shared environment or stack without a goal-related need and compatibility checks.
- Russian is primary; update source Markdown and .en.md in the same PR. Do not translate program identifiers, commands, API fields, test expectations or the original LICENSE.
- Make small verifiable changes. Commands: python -m pytest; python -m compileall -q src tests; python -m pip check; git diff --check. Use tmp_path for scaffold; verify a separate real temporary project when changing bootstrap behavior.
- Main requires a PR and three checks (Windows, Linux, CodeQL). Do not bypass them. Commit messages are short, natural and describe completed changes. Microversions through .99; do not publish without acceptance.
- Update the [roadmap](docs/ROADMAP.en.md) and report after substantial progress; distinguish a candidate from a published release. Never delete branches/artifacts without verifying preservation, active worktrees and recovery.

- Before new work and after merge, inspect branches/PRs. Keep at most two active work branches; do not create a third instead of finishing prior work. Enable GitHub Automatically delete head branches; verify ref removal after merge. Move blocked work to an Issue with exact SHA/evidence; archive and close without merge only on explicit owner decision. Clean existing remote branches through `tools/branch_hygiene.py` with verified bundle, exact SHA leases and explicit --apply; local worktrees/tags separately.

Details: [development](docs/DEVELOPMENT.en.md), [architecture](docs/ARCHITECTURE.en.md), [security](docs/SECURITY.en.md), [documentation](docs/INDEX.en.md).
