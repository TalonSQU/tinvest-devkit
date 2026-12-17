from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from decimal import Decimal
from hashlib import sha256
import json
import sqlite3
from threading import Barrier

import pytest

from tinvest_devkit.offline_execution import (
    BookLevel, CashAsset, CashInstrument, ExchangeBook, Kind, OrderIntent,
    RiskLimits, Side, TimeInForce, preview_order,
)
from tinvest_devkit.history_store import open_history_store
from tinvest_devkit.simulation_journal import SimulationJournalError, open_simulation_journal

D = Decimal
UID = "e6123145-9665-43e0-8413-cd61b8aa9b13"
INTENT_ID = "e6123145-9665-43e0-8413-cd61b8aa9b14"
REQUEST_ID = "e6123145-9665-43e0-8413-cd61b8aa9b15"
ACCOUNT = "synthetic-private-account"
NOW = 10_000_000_000
INSTRUMENT = CashInstrument(UID, CashAsset.SHARE, "rub", 10, D("0.000000001"))
BOOK = ExchangeBook(UID, "rub", NOW - 1, (BookLevel(D("99"), 4),),
                    (BookLevel(D("100.000000001"), 2), BookLevel(D("101"), 3)))
LIMITS = RiskLimits(ACCOUNT, UID, "rub", 10, D("10000"), D("10005"), 10, D(5), 100, True)
INTENT = OrderIntent(INTENT_ID, REQUEST_ID, ACCOUNT, UID, Side.BUY, Kind.LIMIT, 3, D(101), TimeInForce.DAY)


def confirm(journal, *, intent=INTENT, limits=LIMITS, digest=None):
    if digest is None:
        digest = preview_order(intent, INSTRUMENT, BOOK, limits, as_of_ns=NOW).digest
    return journal.confirm(intent, INSTRUMENT, BOOK, limits, as_of_ns=NOW, approved_digest=digest)


def test_persistent_replay_exact_result_and_no_raw_account(tmp_path):
    path = tmp_path / "simulation.sqlite"
    with open_simulation_journal(path) as journal:
        record = confirm(journal)
        assert record.preview.gross == D("3010.000000020")
        first = journal.list_records().records[0]
        assert first.request_id == REQUEST_ID and first.intent_id == INTENT_ID
        assert first.result_sha256 == sha256(first.result_json.encode()).hexdigest()
        payload = json.loads(first.result_json)
        assert payload["gross"] == 3010000000020
        assert payload["fills"][0]["price_per_piece"] == 100000000001
        assert ACCOUNT not in first.result_json and ACCOUNT not in repr(first)
    with open_simulation_journal(path) as journal:
        assert confirm(journal) == record
        assert journal.list_records().records == (first,)
    assert ACCOUNT.encode() not in path.read_bytes()


def test_conflict_confirmation_and_budget_are_atomic(tmp_path):
    path = tmp_path / "simulation.sqlite"
    with open_simulation_journal(path, max_records=1) as journal:
        with pytest.raises(ValueError, match="confirmation"):
            confirm(journal, digest="0" * 64)
        with pytest.raises(ValueError, match="rejected"):
            confirm(journal, limits=replace(LIMITS, enabled=False))
        assert not journal.list_records().records
        first = confirm(journal)
        with pytest.raises(SimulationJournalError, match="conflict"):
            confirm(journal, intent=replace(INTENT, quantity_lots=2))
        with pytest.raises(SimulationJournalError, match="conflict"):
            confirm(journal, intent=replace(INTENT, request_id=UID))
        other = replace(INTENT, intent_id=REQUEST_ID, request_id=INTENT_ID)
        with pytest.raises(SimulationJournalError, match="budget"):
            confirm(journal, intent=other)
        assert confirm(journal) == first
        assert len(journal.list_records().records) == 1


def test_keyset_catalog_and_two_distinct_inputs(tmp_path):
    with open_simulation_journal(tmp_path / "simulation.sqlite") as journal:
        confirm(journal)
        other = replace(INTENT, intent_id=REQUEST_ID, request_id=INTENT_ID)
        confirm(journal, intent=other)
        one = journal.list_records(limit=1)
        assert one.next_after_id == one.records[0].record_id
        two = journal.list_records(after_id=one.next_after_id)
        assert two.records[0].request_id == INTENT_ID and two.next_after_id is None
        with pytest.raises(ValueError):
            journal.list_records(limit=1001)


def test_concurrent_independent_connections_single_record(tmp_path):
    path = tmp_path / "simulation.sqlite"
    with open_simulation_journal(path):
        pass
    barrier = Barrier(2)
    def worker():
        with open_simulation_journal(path) as journal:
            barrier.wait(timeout=5)
            return confirm(journal)
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(worker) for _ in range(2)]
        one, two = [future.result(timeout=10) for future in futures]
    assert one == two
    with open_simulation_journal(path) as journal:
        assert len(journal.list_records().records) == 1


def test_foreign_history_database_not_modified(tmp_path):
    path = tmp_path / "history.sqlite"
    with open_history_store(path):
        pass
    original = path.read_bytes()
    with pytest.raises(SimulationJournalError, match="foreign"):
        with open_simulation_journal(path):
            pytest.fail("foreign database accepted")
    assert path.read_bytes() == original


def test_corrupt_result_cannot_be_replayed_or_listed(tmp_path):
    path = tmp_path / "simulation.sqlite"
    with open_simulation_journal(path) as journal:
        confirm(journal)
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute("UPDATE simulation_records SET result_json = '{}' ")
    with open_simulation_journal(path) as journal:
        with pytest.raises(SimulationJournalError, match="invalid stored"):
            confirm(journal)
        with pytest.raises(SimulationJournalError, match="invalid stored"):
            journal.list_records()
