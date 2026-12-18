from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
import sqlite3
import tempfile
import unittest

from tinvest_devkit.offline_execution import Kind, OrderIntent, Side, TimeInForce
from tinvest_devkit.sandbox_command_journal import (
    CommandJournalError, CommandKind as K, CommandState as S, SandboxCommand,
    open_sandbox_command_journal,
)

UID = "00000000-0000-0000-0000-000000000003"
REQ = "00000000-0000-0000-0000-000000000002"
INTENT = OrderIntent("00000000-0000-0000-0000-000000000001", REQ, "synthetic",
                     UID, Side.BUY, Kind.LIMIT, 3, Decimal("100"), TimeInForce.DAY)
SUBMIT = SandboxCommand(K.SUBMIT, REQ, "synthetic", intent=INTENT)
EVIDENCE = "a" * 64


class CommandJournalTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "commands.sqlite"

    def test_restart_unknown_and_resolution(self):
        with open_sandbox_command_journal(self.path) as journal:
            self.assertEqual(journal.prepare(SUBMIT).state, S.PREPARED)
            self.assertTrue(journal.claim(SUBMIT))
        with open_sandbox_command_journal(self.path) as journal:
            self.assertEqual(journal.get(SUBMIT).state, S.DISPATCHED)
            self.assertFalse(journal.claim(SUBMIT))
            journal.record_result(SUBMIT, S.UNKNOWN)
            self.assertFalse(journal.claim(SUBMIT))
            result = journal.record_result(SUBMIT, S.ACKNOWLEDGED, evidence_digest=EVIDENCE)
            self.assertEqual(result.state, S.ACKNOWLEDGED)
            self.assertEqual(journal.record_result(SUBMIT, S.ACKNOWLEDGED,
                                                   evidence_digest=EVIDENCE), result)
            with self.assertRaises(CommandJournalError):
                journal.record_result(SUBMIT, S.REJECTED, evidence_digest=EVIDENCE)
        self.assertNotIn(b"synthetic", self.path.read_bytes())

    def test_scope_and_conflict(self):
        cancel = SandboxCommand(K.CANCEL, REQ, "synthetic", "exchange-1")
        replacement = SandboxCommand(K.REPLACE, REQ, "synthetic", "exchange-1", INTENT)
        with open_sandbox_command_journal(self.path) as journal:
            journal.prepare(SUBMIT)
            self.assertEqual(journal.prepare(SUBMIT).state, S.PREPARED)
            for command in (cancel, replacement, replace(SUBMIT, intent=replace(INTENT, quantity_lots=4))):
                with self.subTest(command=command), self.assertRaises(CommandJournalError):
                    journal.prepare(command)
            with self.assertRaises(CommandJournalError):
                journal.record_result(SUBMIT, S.UNKNOWN)
        for kwargs in ({"target_exchange_id": "unexpected"}, {"account_id": "other"},
                       {"request_id": "bad"}, {"intent": None}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                replace(SUBMIT, **kwargs)
        with self.assertRaises(ValueError):
            SandboxCommand(K.CANCEL, REQ, "synthetic", "exchange-1", INTENT)
        with self.assertRaises(ValueError):
            SandboxCommand(K.REPLACE, REQ, "synthetic", intent=INTENT)

    def test_evidence_and_budget(self):
        other = SandboxCommand(K.CANCEL, "00000000-0000-0000-0000-000000000004",
                               "synthetic", "exchange-1")
        with open_sandbox_command_journal(self.path, max_records=1) as journal:
            self.assertIsNone(journal.get(SUBMIT))
            with self.assertRaises(CommandJournalError):
                journal.claim(SUBMIT)
            journal.prepare(SUBMIT)
            with self.assertRaises(CommandJournalError):
                journal.prepare(other)
            journal.claim(SUBMIT)
            for state, evidence in ((S.ACKNOWLEDGED, None), (S.REJECTED, "bad"),
                                    (S.UNKNOWN, EVIDENCE), (S.PREPARED, None)):
                with self.subTest(state=state), self.assertRaises(ValueError):
                    journal.record_result(SUBMIT, state, evidence_digest=evidence)
            self.assertEqual(journal.get(SUBMIT).state, S.DISPATCHED)

    def test_concurrent_single_claim(self):
        with open_sandbox_command_journal(self.path) as journal:
            journal.prepare(SUBMIT)

        def claim(_):
            with open_sandbox_command_journal(self.path) as journal:
                return journal.claim(SUBMIT)

        with ThreadPoolExecutor(max_workers=4) as executor:
            self.assertEqual(sum(executor.map(claim, range(8))), 1)

    def test_foreign_database_and_corruption(self):
        with closing(sqlite3.connect(self.path)) as connection:
            connection.execute("CREATE TABLE foreign_data (value TEXT)")
            connection.commit()
        with self.assertRaises(CommandJournalError):
            with open_sandbox_command_journal(self.path):
                pass
        self.path.unlink()
        with open_sandbox_command_journal(self.path) as journal:
            journal.prepare(SUBMIT)
        with closing(sqlite3.connect(self.path)) as connection:
            connection.execute("UPDATE sandbox_commands SET state = 'BAD'")
            connection.commit()
        with open_sandbox_command_journal(self.path) as journal:
            with self.assertRaises(CommandJournalError):
                journal.get(SUBMIT)


if __name__ == "__main__":
    unittest.main()
