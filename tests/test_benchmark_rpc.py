import pytest

from tools.benchmark_rpc import run_benchmark, summarize


def test_nearest_rank_summary():
    result = summarize([1_000_000 * i for i in range(1, 101)], 50_000_000)
    assert result["samples"] == 100
    assert result["median_ms"] == 50.5
    assert result["p95_ms"] == 95.0
    assert result["p99_ms"] == 99.0
    assert result["sequential_rpc_per_second"] == pytest.approx(19.802, abs=0.001)
    assert result["process_cpu_ms"] == 50.0


@pytest.mark.parametrize("samples", [0, -1, True, 1001, 1.5])
def test_sample_bounds(samples):
    with pytest.raises(ValueError):
        run_benchmark(samples)


def test_real_sdk_benchmark_smoke():
    result = run_benchmark(3)
    assert result["per_call"]["samples"] == result["reused"]["samples"] == 3
    assert result["rpc_count_including_warmups"] == 8
    assert result["channel_count_including_warmups"] == 5
    assert result["all_channels_closed"]
    assert result["scope"] == "SYNTHETIC_LOOPBACK_GET_ACCOUNTS_NO_TLS_NO_BROKER"
    assert result["per_call"]["p99_ms"] > 0
    assert result["reused"]["p99_ms"] > 0
