from tinvest_devkit.market_replay import ReplayEvent, ReplayKind, replay_as_of
import pytest


def test_replay_availability_and_stable_order():
    late = ReplayEvent(1, 9, ReplayKind.DATA, b"late")
    first = ReplayEvent(2, 5, ReplayKind.DATA, b"first")
    gap = ReplayEvent(3, 5, ReplayKind.GAP)
    future = ReplayEvent(8, 4, ReplayKind.DATA, b"future")
    unknown = ReplayEvent(1, None, ReplayKind.DATA, b"unknown")
    events = (late, first, gap, future, unknown, first)
    result = replay_as_of(events, as_of_ns=5)
    assert result.events == (first, gap, first)
    assert result == replay_as_of(events, as_of_ns=5)
    assert result.digest == replay_as_of((first, gap, first), as_of_ns=5).digest
    assert replay_as_of(events, as_of_ns=9).events[:3] == result.events
    assert replay_as_of(events, as_of_ns=9).events == (first, gap, first, future, late)


def test_replay_nanoseconds_and_digest():
    n = 1_800_000_000_000_000_001
    a = ReplayEvent(n, n, ReplayKind.DATA, b"a")
    b = ReplayEvent(n+1, n+1, ReplayKind.DATA, b"b")
    assert replay_as_of((a,b), as_of_ns=n).events == (a,)
    assert replay_as_of((a,b), as_of_ns=n).digest != replay_as_of((a,b), as_of_ns=n+1).digest


@pytest.mark.parametrize("value", [-1, True, 2**63, 1.0])
def test_invalid_timestamp(value):
    with pytest.raises(ValueError):
        ReplayEvent(value, 1, ReplayKind.DATA)


def test_invalid_payload_and_budget():
    from tinvest_devkit.market_replay import MAX_EVENTS, MAX_PAYLOAD_BYTES
    with pytest.raises(ValueError):
        ReplayEvent(1, 1, ReplayKind.GAP, b"bad")
    with pytest.raises(ValueError):
        ReplayEvent(1, 1, ReplayKind.DATA, bytearray())
    a = ReplayEvent(1, 1, ReplayKind.DATA, b"x" * (MAX_PAYLOAD_BYTES // 2 + 1))
    with pytest.raises(ValueError):
        replay_as_of((a,a), as_of_ns=1)
    with pytest.raises(ValueError):
        replay_as_of((a,) * (MAX_EVENTS+1), as_of_ns=1)
