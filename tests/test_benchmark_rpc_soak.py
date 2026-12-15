import pytest

from tools.benchmark_rpc_soak import (
    CONTROL_BYTES, CONTROL_HANDLES, parse_linux_private, run_benchmark,
    validate_bounds, validate_snapshot, validate_run,
)


@pytest.mark.parametrize("text", [
    "", "Private_Clean: 1 kB", "Private_Clean: 1 kB\nPrivate_Dirty: -1 kB",
    "Private_Clean: 1 MB\nPrivate_Dirty: 2 kB",
    "Private_Clean: 1 kB\nPrivate_Clean: 2 kB\nPrivate_Dirty: 3 kB",
])
def test_bad_private_fields(text):
    with pytest.raises(ValueError):
        parse_linux_private(text)


def test_private_resident_uses_kib():
    assert parse_linux_private("Private_Clean: 0 kB\nPrivate_Dirty: 7 kB\n") == 7168


@pytest.mark.parametrize("samples,repetitions", [(0, 1), (10001, 1), (1, 0), (1, 4), (True, 1)])
def test_bounds(samples, repetitions):
    with pytest.raises(ValueError):
        validate_bounds(samples, repetitions)


@pytest.mark.parametrize("row", [
    {}, {"resident_bytes": True, "private_bytes": 1, "open_resources": 1},
    {"resident_bytes": 1, "private_bytes": -1, "open_resources": 1},
])
def test_invalid_snapshot(row):
    with pytest.raises(ValueError):
        validate_snapshot(row)


def test_resource_smoke_in_fresh_processes():
    result = run_benchmark(samples=20, repetitions=1)
    assert result["leak_free_proven"] is result["tls"] is result["broker"] is False
    control = result["control"]
    assert control["growth"]["resident_bytes"] >= CONTROL_BYTES // 2
    assert control["growth"]["private_bytes"] >= CONTROL_BYTES // 2
    assert control["growth"]["open_resources"] >= CONTROL_HANDLES
    for mode, expected in (("per_call", 21), ("session", 1)):
        row = result["runs"][mode][0]
        assert row["rpc_count_including_warmup"] == 21
        assert row["channels_created"] == row["channels_closed"] == expected
        assert row["snapshots"][-1]["phase"] == "after_settle"
        row["channels_closed"] -= 1
        with pytest.raises(ValueError, match="scope mismatch"):
            validate_run(row, mode, 20, result["method"])
