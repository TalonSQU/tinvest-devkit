import json

import pytest

from tools.benchmark_concurrent_rpc import run_benchmark, summarize_concurrent, validate_bounds


@pytest.mark.parametrize("workers,samples", [(0, 1), (9, 1), (1, 0), (1, 101), (True, 1), (1, 1.5)])
def test_bounds(workers, samples):
    with pytest.raises(ValueError):
        validate_bounds(workers, samples)


def test_aggregate_throughput_uses_wall_time():
    result = summarize_concurrent([1_000_000, 2_000_000, 3_000_000, 4_000_000], 5_000_000)
    assert result["samples"] == 4
    assert result["median_ms"] == 2.5
    assert result["p95_ms"] == result["p99_ms"] == 4
    assert result["aggregate_rpc_per_second"] == 800


@pytest.mark.parametrize("samples,wall", [([], 1), ([0], 1), ([2], 1), ([1], 0)])
def test_invalid_timings(samples, wall):
    with pytest.raises(ValueError):
        summarize_concurrent(samples, wall)


def test_concurrent_independent_sessions():
    result = run_benchmark(workers=2, samples_per_worker=3)
    for mode, channels in (("per_call", 8), ("per_worker_session", 2)):
        row = result[mode]
        assert row["samples"] == 6
        assert row["rpc_count_including_warmups"] == 8
        assert row["channel_count"] == channels
        assert row["warmup_peak_inflight"] == 2
        assert 1 <= row["measured_peak_inflight"] <= 2
        assert row["all_channels_closed"]
        assert row["aggregate_rpc_per_second"] > 0
    assert result["shared_session"] is False
    assert result["tls"] is result["broker"] is result["native_memory_measured"] is False
    print("RPC_CONCURRENT_SMOKE " + json.dumps(result, sort_keys=True))
