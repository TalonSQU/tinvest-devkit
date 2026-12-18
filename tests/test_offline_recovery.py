from dataclasses import replace

from test_stream_reconciliation import order_event, order_snapshot
from tinvest_devkit.account_stream import AccountStreamReady
from tinvest_devkit.account_stream_journal import (
    open_account_stream_journal, StreamKind, GapReason,
)
from tinvest_devkit.order_observation_store import open_order_observation_store, ObservationSource
from tinvest_devkit.stream_batch import compare_account_batch, MatchStatus
from tinvest_devkit.stream_reconciliation import ComparisonStatus


def test_recovery_after_restart(tmp_path):
    account = "synthetic"
    session = "00000000-0000-0000-0000-000000000001"
    stream_path = tmp_path / "stream.sqlite"
    rest_path = tmp_path / "rest.sqlite"
    event = order_event()
    snapshot = order_snapshot()
    with open_account_stream_journal(stream_path) as journal:
        journal.begin(session, AccountStreamReady(account, "stream", "tracking"),
                      kind=StreamKind.ORDERS, started_ns=10)
        saved = journal.append(session, event, observed_ns=11)
    with open_order_observation_store(rest_path) as store:
        first = store.append(snapshot, observed_at_ns=12, source=ObservationSource.ORDER_STATE)
        second = store.append(replace(snapshot, status=5, lots_executed=1),
                              observed_at_ns=20, source=ObservationSource.ORDER_STATE)
    with open_account_stream_journal(stream_path) as journal:
        assert journal.open_sessions(account)[0].session_id == session
        journal.mark_gap(account, session, ended_ns=21, reason=GapReason.PROCESS_RESTART)
        restored = journal.typed_page(account, session).records[0]
        assert restored.evidence == saved
        assert journal.session_status(account, session) == (10, 21, GapReason.PROCESS_RESTART)
    with open_order_observation_store(rest_path) as store:
        page = store.typed_page(account, "exchange-1", limit=1)
        later = store.typed_page(account, "exchange-1", after_id=page.next_after_id)
        assert page.records[0].evidence == first
        assert later.records[0].evidence == second
    equal = compare_account_batch((restored.event,), (page.records[0].snapshot,))
    changed = compare_account_batch((restored.event,), (later.records[0].snapshot,))
    ambiguous = compare_account_batch((restored.event,),
                                      (page.records[0].snapshot, later.records[0].snapshot))
    assert equal.matches[0].comparison.status is ComparisonStatus.EQUAL_OBSERVED_FIELDS
    assert changed.matches[0].comparison.status is ComparisonStatus.DIFFERENT_OBSERVED_FIELDS
    assert ambiguous.matches[0].status is MatchStatus.AMBIGUOUS
