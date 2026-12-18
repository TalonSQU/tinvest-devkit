from pathlib import Path
import tempfile
import unittest

from tinvest_devkit.account_stream import AccountStopUpdate, AccountStreamReady, AccountTrades
from tinvest_devkit.account_stream_journal import (
    GapReason, StreamJournalError, StreamKind as K, open_account_stream_journal,
)

SID = "00000000-0000-0000-0000-000000000001"
SID2 = "00000000-0000-0000-0000-000000000002"
SID3 = "00000000-0000-0000-0000-000000000003"
READY = AccountStreamReady("synthetic", "stream-1", "tracking-1")
STOP = AccountStopUpdate("synthetic", "stop-1", None, 2, None, None, 2,
                         "00000000-0000-0000-0000-000000000004", "TEST", "TEST", 2)
TRADES = AccountTrades("synthetic", "exchange-1", None, 1, "figi",
                       "00000000-0000-0000-0000-000000000004", ())


class AccountStreamJournalTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "stream.sqlite"

    def test_sessions_scope_and_dedup(self):
        with open_account_stream_journal(self.path) as journal:
            journal.begin(SID, READY, kind=K.ORDERS, started_ns=10)
            journal.begin(SID2, READY, kind=K.TRADES, started_ns=10)
            first = journal.append(SID, STOP, observed_ns=11)
            self.assertEqual(journal.append(SID, STOP, observed_ns=12), first)
            journal.append(SID2, TRADES, observed_ns=11)
            with self.assertRaises(StreamJournalError):
                journal.append(SID, TRADES, observed_ns=12)
            with self.assertRaises(StreamJournalError):
                journal.append(SID2, STOP, observed_ns=12)
            self.assertEqual(journal.page("synthetic", SID).records, (first,))
            with self.assertRaises(StreamJournalError):
                journal.page("other", SID)
        self.assertNotIn(b"synthetic", self.path.read_bytes())

    def test_restart_requires_explicit_gap(self):
        with open_account_stream_journal(self.path) as journal:
            journal.begin(SID, READY, kind=K.ORDERS, started_ns=10)
            journal.append(SID, STOP, observed_ns=15)
        with open_account_stream_journal(self.path) as journal:
            self.assertEqual(journal.open_sessions("synthetic")[0].session_id, SID)
            with self.assertRaises(StreamJournalError):
                journal.begin(SID2, READY, kind=K.ORDERS, started_ns=20)
            with self.assertRaises(StreamJournalError):
                journal.mark_gap("synthetic", SID, ended_ns=14, reason=GapReason.PROCESS_RESTART)
            journal.mark_gap("synthetic", SID, ended_ns=20, reason=GapReason.PROCESS_RESTART)
            self.assertEqual(journal.session_status("synthetic", SID), (10, 20, GapReason.PROCESS_RESTART))
            with self.assertRaises(StreamJournalError):
                journal.append(SID, STOP, observed_ns=21)
            with self.assertRaises(StreamJournalError):
                journal.begin(SID3, READY, kind=K.ORDERS, started_ns=19)
            journal.begin(SID2, READY, kind=K.ORDERS, started_ns=21)
            self.assertEqual(len(journal.open_sessions("synthetic")), 1)

    def test_typed_restart_and_batch(self):
        from dataclasses import replace
        from decimal import Decimal
        from tinvest_devkit.account_stream import AccountTrade
        from tinvest_devkit.broker_reports import ReportTime
        from tinvest_devkit.stream_batch import compare_account_batch, MatchStatus
        from test_stream_reconciliation import order_event, order_snapshot
        order = order_event()
        trade = replace(TRADES, trades=(AccountTrade("trade", ReportTime(10, 123456789),
                                                    Decimal("1.234567890"), 10),))
        with open_account_stream_journal(self.path) as journal:
            journal.begin(SID, READY, kind=K.ORDERS, started_ns=10)
            journal.begin(SID2, READY, kind=K.TRADES, started_ns=10)
            journal.append(SID, order, observed_ns=11)
            journal.append(SID, STOP, observed_ns=12)
            journal.append(SID2, trade, observed_ns=13)
        with open_account_stream_journal(self.path) as journal:
            page = journal.typed_page("synthetic", SID, limit=1)
            self.assertEqual(page.records[0].event, order)
            self.assertEqual(compare_account_batch((page.records[0].event,), (order_snapshot(),))
                             .matches[0].status, MatchStatus.MATCHED)
            self.assertEqual(journal.typed_page("synthetic", SID, after_id=page.next_after_id)
                             .records[0].event, STOP)
            restored = journal.typed_page("synthetic", SID2).records[0].event
            self.assertEqual(restored, trade)
            self.assertEqual(str(restored.trades[0].price), "1.234567890")
            with self.assertRaises(StreamJournalError):
                journal.typed_page("other", SID)

    def test_typed_invalid_payload(self):
        from hashlib import sha256
        import sqlite3
        from contextlib import closing
        with open_account_stream_journal(self.path) as journal:
            journal.begin(SID, READY, kind=K.ORDERS, started_ns=10)
            journal.append(SID, STOP, observed_ns=11)
        payload = "{}"
        with closing(sqlite3.connect(self.path)) as conn:
            conn.execute("UPDATE stream_events SET payload=?, payload_hash=?",
                         (payload, sha256(payload.encode()).hexdigest()))
            conn.commit()
        with open_account_stream_journal(self.path) as journal:
            with self.assertRaises(StreamJournalError):
                journal.typed_page("synthetic", SID)

    def test_budget_and_invalid_events(self):
        with open_account_stream_journal(self.path, max_events=1) as journal:
            journal.begin(SID, READY, kind=K.ORDERS, started_ns=10)
            journal.append(SID, STOP, observed_ns=11)
            with self.assertRaises(ValueError):
                journal.append(SID, {}, observed_ns=12)
            with self.assertRaises(StreamJournalError):
                journal.append(SID, STOP, observed_ns=9)
            with self.assertRaises(ValueError):
                journal.mark_gap("synthetic", SID, ended_ns=12, reason="ERROR")
            journal.mark_gap("synthetic", SID, ended_ns=12, reason=GapReason.ERROR)
            with self.assertRaises(StreamJournalError):
                journal.begin(SID2, READY, kind=K.ORDERS, started_ns=13)


if __name__ == "__main__":
    unittest.main()
