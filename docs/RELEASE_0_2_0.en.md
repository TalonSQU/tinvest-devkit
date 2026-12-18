# 0.2.0 release evidence

[Русский — оригинал](RELEASE_0_2_0.md) | [English](RELEASE_0_2_0.en.md)

Published 2026-12-18 10:41:45 UTC. Source release; no attached wheel/sdist.

- [v0.2.0](https://github.com/TalonSQU/tinvest-devkit/releases/tag/v0.2.0): `9ba78658db7086d911132792477d3744b484a960`
- Candidate: `a1911247a31a75bf677a7c357b6428114130f900`, 5/5 PASS.
- Main: 5/5 PASS: [50275774308](https://github.com/TalonSQU/tinvest-devkit/actions/runs/50275774308), [50275774521](https://github.com/TalonSQU/tinvest-devkit/actions/runs/50275774521), [50275774256](https://github.com/TalonSQU/tinvest-devkit/actions/runs/50275774256), [50275774258](https://github.com/TalonSQU/tinvest-devkit/actions/runs/50275774258), [50275774332](https://github.com/TalonSQU/tinvest-devkit/actions/runs/50275774332).
- Owner confirmed clean main, 0/0 divergence and RELEASE_0.2.0_PASS.
- Wheel/sdist inspection and wheel target import smoke passed in CI; independent clean-venv sdist installation not established. Synthetic loopback allowed; no live acceptance.

Reusable developer toolkit: read-only API, instrument catalog, market history and streams, durable account observations, offline cash simulation, explicit sandbox adapter, scaffolding and consumer import contract. SDK remains pinned to 1.49.3 (source commit `5b3bcca6af9d3a4e0bc347261ee6f6493acfe814`); #76 remains blocked. No production execution, live acceptance or completeness guarantee.
