from contextlib import contextmanager

import pytest

from tinvest_devkit import market_recovery as recovery
from tinvest_devkit.config import Settings
from tinvest_devkit.market_stream import MarketStreamError, MarketStreamInterrupted

SETTINGS = Settings(token="synthetic-recovery-token")


def fixture(monkeypatch, failures):
    history, delays = [], []
    @contextmanager
    def open_session(settings, uids, **kwargs):
        index = sum(item == "open" for item in history)
        history.append("open")
        def receive():
            yield "ack"
            yield "snapshot"
            raise failures[index]
        try:
            yield receive()
        finally:
            history.append("close")
    monkeypatch.setattr(recovery, "open_last_price_stream", open_session)
    monkeypatch.setattr(recovery, "sleep", delays.append)
    return history, delays


def test_recovery_gap_before_new_session_and_bounded_attempts(monkeypatch):
    history, delays = fixture(monkeypatch, [
        MarketStreamInterrupted("EOF", "ended"),
        MarketStreamInterrupted("UNAVAILABLE", "unavailable"),
        MarketStreamInterrupted("DEADLINE_EXCEEDED", "deadline"),
    ])
    with recovery.open_recovering_last_price_stream(SETTINGS, ("uid",)) as events:
        for generation, reason in enumerate(("EOF", "UNAVAILABLE", "DEADLINE_EXCEEDED"), 1):
            assert next(events) == recovery.SnapshotSessionEvent(generation, "ack")
            assert next(events) == recovery.SnapshotSessionEvent(generation, "snapshot")
            assert next(events) == recovery.SnapshotSessionGap(generation, reason, generation < 3)
            assert history == ["open", "close"] * generation
            assert delays == [1, 2][:generation - 1]
        with pytest.raises(MarketStreamInterrupted, match="deadline"):
            next(events)
    assert history == ["open", "close"] * 3 and delays == [1, 2]


@pytest.mark.parametrize("reason", ["BUDGET", "PERMISSION_DENIED", "UNAUTHENTICATED",
                                    "RESOURCE_EXHAUSTED", "CANCELLED", "UNKNOWN"])
def test_nonretryable_transport_gap(monkeypatch, reason):
    history, delays = fixture(monkeypatch, [MarketStreamInterrupted(reason, "failed")])
    with recovery.open_recovering_last_price_stream(SETTINGS, ("uid",)) as events:
        next(events)
        next(events)
        assert next(events) == recovery.SnapshotSessionGap(1, reason, False)
        with pytest.raises(MarketStreamInterrupted):
            next(events)
    assert history == ["open", "close"] and not delays


def test_protocol_failure_not_retried(monkeypatch):
    history, delays = fixture(monkeypatch, [MarketStreamError("bad wire")])
    with recovery.open_recovering_last_price_stream(SETTINGS, ("uid",)) as events:
        next(events)
        next(events)
        assert next(events) == recovery.SnapshotSessionGap(1, "PROTOCOL_ERROR", False)
        with pytest.raises(MarketStreamError, match="bad wire"):
            next(events)
    assert history == ["open", "close"] and not delays


@pytest.mark.parametrize("at_gap", [False, True])
def test_exit_does_not_open_another_rpc(monkeypatch, at_gap):
    history, delays = fixture(monkeypatch, [MarketStreamInterrupted("EOF", "ended")])
    with recovery.open_recovering_last_price_stream(SETTINGS, ("uid",)) as events:
        next(events)
        if at_gap:
            next(events)
            assert next(events).retrying
    assert history == ["open", "close"] and not delays
    assert next(events, None) is None


@pytest.mark.parametrize("kwargs", [{"max_sessions": 0}, {"max_sessions": 6}, {"max_sessions": True},
                                    {"duration_seconds": float("inf")}, {"max_messages": 0}])
def test_bad_recovery_parameters(monkeypatch, kwargs):
    def forbidden(*args, **kwargs):
        pytest.fail("invalid inputs reached network")
    monkeypatch.setattr(recovery, "open_last_price_stream", forbidden)
    with pytest.raises(ValueError):
        with recovery.open_recovering_last_price_stream(SETTINGS, ("uid",), **kwargs):
            pytest.fail("invalid recovery opened")
