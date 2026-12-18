from dataclasses import replace
import pytest

from test_stream_reconciliation import order_event, order_snapshot
from tinvest_devkit.stream_batch import compare_account_batch, MatchStatus, MAX_BATCH_ROWS
from tinvest_devkit.stream_reconciliation import ComparisonStatus


def test_empty_and_unmatched():
    assert compare_account_batch((), ()).matches == ()
    assert compare_account_batch((), (order_snapshot(),)).unmatched_snapshot_indices == (0,)
    assert compare_account_batch((order_event(),), ()).matches[0].status is MatchStatus.UNMATCHED


def test_request_fallback_and_multiplicity():
    event = replace(order_event(), reported_order_id="internal")
    row = order_snapshot()
    result = compare_account_batch((event, event), (row,))
    assert [m.event_index for m in result.matches] == [0, 1]
    assert all(m.snapshot_index == 0 for m in result.matches)
    assert all(m.comparison.status is ComparisonStatus.INSUFFICIENT_FIELDS for m in result.matches)
    assert result.unmatched_snapshot_indices == ()


def test_account_scope_and_permutation():
    row = order_snapshot()
    other = replace(row, requested_account_id="other")
    for rows, expected in (((row, other), 0), ((other, row), 1)):
        result = compare_account_batch((order_event(),), rows)
        assert result.matches[0].snapshot_index == expected
        assert result.unmatched_snapshot_indices == (1 - expected,)


def test_duplicate_and_conflicting_keys():
    row = order_snapshot()
    for rows in ((row, row), (replace(row, request_id="other"), replace(row, exchange_order_id="other"))):
        result = compare_account_batch((order_event(),), rows)
        assert result.matches[0].status is MatchStatus.AMBIGUOUS
        assert result.unmatched_snapshot_indices == (0, 1)


def test_limits_and_types():
    with pytest.raises(ValueError):
        compare_account_batch((order_event(),) * (MAX_BATCH_ROWS + 1), ())
    with pytest.raises(ValueError):
        compare_account_batch([], ())
    with pytest.raises(ValueError):
        compare_account_batch((object(),), ())


def test_stop_and_trade_namespaces():
    from decimal import Decimal
    from t_tech.invest.grpc import stoporders_pb2
    from tinvest_devkit.account_stream import AccountStopUpdate, AccountTrades, AccountTrade
    from tinvest_devkit.order_reads import map_stop_orders
    from tinvest_devkit.offline_execution import CashAsset, CashInstrument
    from test_stream_reconciliation import UID
    row = order_snapshot()
    stop = map_stop_orders([stoporders_pb2.StopOrder(
        stop_order_id="exchange-1", instrument_uid=UID, direction=2,
        exchange_order_type=1, status=2)], "synthetic")[0]
    event = AccountStopUpdate("synthetic", "exchange-1", None, 2, None, None, 2, UID, "TEST", "TEST", 2)
    trade = AccountTrades("synthetic", "exchange-1", None, 1, "figi", UID,
                          (AccountTrade("trade-1", None, Decimal("100"), 10),))
    result = compare_account_batch((event, trade), (row, stop))
    assert result.matches[0].snapshot_index == 1
    assert result.matches[1].status is MatchStatus.MISSING_TERMS
    assert result.matches[1].snapshot_index == 0
    assert result.matches[1].comparison is None
    assert result.unmatched_snapshot_indices == (0,)
    mixed = compare_account_batch((trade, order_event()), (row, stop))
    assert mixed.matches[0].status is MatchStatus.MISSING_TERMS
    assert mixed.matches[1].status is MatchStatus.MATCHED
    assert mixed.unmatched_snapshot_indices == (1,)
    terms = CashInstrument(UID, CashAsset.SHARE, "rub", 10, Decimal("0.01"))
    result = compare_account_batch((trade,), (row, stop), (terms,))
    assert result.matches[0].snapshot_index == 0
    assert result.matches[0].comparison.status is ComparisonStatus.INSUFFICIENT_FIELDS
    assert result.unmatched_snapshot_indices == (1,)
