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
