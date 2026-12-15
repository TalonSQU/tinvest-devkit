import json

import pytest

from tools.benchmark_rpc_memory import (
    CONTROL_BYTES, parse_linux_rss, run_benchmark, validate_bounds,
)


@pytest.mark.parametrize("text", [
    "", "Rss: 0 kB", "Rss: -1 kB", "Rss: 12 MB",
    "Rss: 10 kB\nRss: 11 kB", "Pss: 10 kB",
])
def test_linux_rss_rejects_bad_fields(text):
    with pytest.raises(ValueError):
        parse_linux_rss(text)


def test_linux_rss_uses_kib():
    assert parse_linux_rss("Size: 99 kB\nRss: 24 kB\nPss: 7 kB\n") == 24576


@pytest.mark.parametrize("samples,repetitions", [
    (0, 1), (401, 1), (1, 0), (1, 6), (True, 1), (1, 1.5),
])
def test_bounds(samples, repetitions):
    with pytest.raises(ValueError):
        validate_bounds(samples, repetitions)


def test_memory_benchmark_in_fresh_processes(capsys):
    result = run_benchmark(samples=40, repetitions=3)
    assert result["separate_process_per_run"] is True
    assert result["tls"] is result["broker"] is result["leak_test"] is False
    assert result["continuous_peak_measured"] is False
    control = result["control"]
    assert control["allocated_bytes"] == CONTROL_BYTES
    assert control["delta_bytes"] >= CONTROL_BYTES // 2
    for mode, channels in (("per_call", 41), ("session", 1)):
        rows = result["runs"][mode]
        assert len(rows) == 3
        for row in rows:
            assert row["rpc_count_including_warmup"] == 41
            assert row["channels_created"] == row["channels_closed"] == channels
            assert [item["completed"] for item in row["checkpoints"]] == [10, 20, 30, 40]
            assert row["baseline_bytes"] > 0
            assert row["sampled_growth_bytes"] == row["sampled_max_bytes"] - row["baseline_bytes"]
            assert row["sampled_growth_bytes"] >= 0
            assert row["method"] == control["method"]
    # Preserve bounded evidence in ordinary CI logs without changing workflow permissions.
    with capsys.disabled():
        print("RPC_MEMORY_SMOKE " + json.dumps(result, sort_keys=True), flush=True)
