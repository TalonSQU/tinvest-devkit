"""Durable local sandbox command coordination. No broker transport or authority."""
from __future__ import annotations

from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass
from enum import Enum
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3

from .history_store import _schema, _transaction
from .offline_execution import MAX_INT64, OrderIntent, _account, _encode, _integer, _uuid
from .sandbox_stops import SandboxStopCommand

_APPLICATION_ID = 1413761843
_SQL = """CREATE TABLE sandbox_commands (
    request_id TEXT PRIMARY KEY NOT NULL,
    command_digest TEXT NOT NULL,
    state TEXT NOT NULL,
    evidence_digest TEXT
)"""


class CommandKind(str, Enum):
    SUBMIT = "SUBMIT"
    CANCEL = "CANCEL"
    REPLACE = "REPLACE"


class CommandState(str, Enum):
    PREPARED = "PREPARED"
    DISPATCHED = "DISPATCHED"
    UNKNOWN = "UNKNOWN"
    ACKNOWLEDGED = "ACKNOWLEDGED"
    REJECTED = "REJECTED"


class CommandJournalError(RuntimeError):
    """Foreign database, conflicting command or invalid transition."""


@dataclass(frozen=True, repr=False)
class SandboxCommand:
    kind: CommandKind
    request_id: str
    account_id: str
    target_exchange_id: str | None = None
    intent: OrderIntent | None = None

    def __post_init__(self):
        if not isinstance(self.kind, CommandKind):
            raise ValueError("explicit command kind required")
        _uuid(self.request_id)
        _account(self.account_id)
        if self.kind is CommandKind.SUBMIT:
            if self.target_exchange_id is not None:
                raise ValueError("submit has no target exchange ID")
        else:
            _account(self.target_exchange_id)
        if self.kind is CommandKind.CANCEL:
            if self.intent is not None:
                raise ValueError("cancel must not contain a new intent")
        elif (type(self.intent) is not OrderIntent or self.intent.account_id != self.account_id
              or self.intent.request_id != self.request_id):
            raise ValueError("intent must match command account and request")

    @property
    def digest(self) -> str:
        data = ["sandbox-command-v1", asdict(self)]
        return sha256(json.dumps(data, sort_keys=True, separators=(",", ":"),
                                 default=_encode).encode()).hexdigest()


@dataclass(frozen=True)
class CommandRecord:
    request_id: str
    command_digest: str
    state: CommandState
    evidence_digest: str | None


def _digest(value):
    if type(value) is not str or re.fullmatch(r"[0-9a-f]{64}", value) is None:
        raise ValueError("lowercase SHA-256 digest required")
    return value


def _prepare_db(connection):
    connection.execute("PRAGMA trusted_schema = OFF")
    if connection.execute("PRAGMA trusted_schema").fetchone() != (0,):
        raise CommandJournalError("trusted schema not disabled")
    if connection.execute("PRAGMA journal_mode").fetchone() != ("delete",):
        raise CommandJournalError("dedicated rollback-journal database required")
    connection.execute("PRAGMA synchronous = FULL")
    if connection.execute("PRAGMA synchronous").fetchone() != (2,):
        raise CommandJournalError("FULL SQLite synchronization required")
    expected = {("table", "sandbox_commands"): _SQL}
    with _transaction(connection, write=True):
        app = connection.execute("PRAGMA application_id").fetchone()[0]
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        actual = _schema(connection)
        if app == version == 0 and not actual:
            connection.execute(_SQL)
            connection.execute("PRAGMA application_id = 1413761843")
            connection.execute("PRAGMA user_version = 1")
        elif app != _APPLICATION_ID or version != 1 or actual != expected:
            raise CommandJournalError("foreign or unsupported command database")
        if _schema(connection) != expected:
            raise CommandJournalError("command database schema mismatch")


class SandboxCommandJournal:
    """One connection per thread. Claim must commit before any external dispatch."""
    def __init__(self, connection, max_records):
        self._connection = connection
        self._max_records = max_records

    def _read(self, command):
        if type(command) not in (SandboxCommand, SandboxStopCommand):
            raise ValueError("explicit sandbox command required")
        row = self._connection.execute(
            "SELECT command_digest, state, evidence_digest FROM sandbox_commands WHERE request_id = ?",
            (command.request_id,)).fetchone()
        if row is None:
            return None
        try:
            digest, state, evidence = row
            _digest(digest)
            state = CommandState(state)
            if state in (CommandState.ACKNOWLEDGED, CommandState.REJECTED):
                _digest(evidence)
            elif evidence is not None:
                raise ValueError
        except (ValueError, TypeError):
            raise CommandJournalError("invalid stored command") from None
        if digest != command.digest:
            raise CommandJournalError("request ID reused for different command")
        return CommandRecord(command.request_id, digest, state, evidence)

    def prepare(self, command: SandboxCommand | SandboxStopCommand) -> CommandRecord:
        """Register exact inputs; an identical registration is idempotent."""
        with _transaction(self._connection, write=True):
            record = self._read(command)
            if record is not None:
                return record
            count = self._connection.execute("SELECT COUNT(*) FROM sandbox_commands").fetchone()[0]
            if count >= self._max_records:
                raise CommandJournalError("command journal budget exhausted")
            self._connection.execute("INSERT INTO sandbox_commands VALUES (?, ?, ?, NULL)",
                                     (command.request_id, command.digest, CommandState.PREPARED.value))
            return self._read(command)

    def get(self, command: SandboxCommand | SandboxStopCommand) -> CommandRecord | None:
        with _transaction(self._connection):
            return self._read(command)

    def claim(self, command: SandboxCommand | SandboxStopCommand) -> bool:
        """Return True once only. DISPATCHED means it may already have been sent."""
        with _transaction(self._connection, write=True):
            record = self._read(command)
            if record is None:
                raise CommandJournalError("command not prepared")
            if record.state is not CommandState.PREPARED:
                return False
            self._connection.execute("UPDATE sandbox_commands SET state = ? WHERE request_id = ?",
                                     (CommandState.DISPATCHED.value, command.request_id))
            return True

    def record_result(self, command: SandboxCommand | SandboxStopCommand, state: CommandState, *,
                      evidence_digest: str | None = None) -> CommandRecord:
        """Record explicit caller-classified evidence. Never retry a mutation here."""
        if state not in (CommandState.UNKNOWN, CommandState.ACKNOWLEDGED, CommandState.REJECTED):
            raise ValueError("unsupported command result")
        if not isinstance(state, CommandState):
            raise ValueError("explicit command state required")
        if state is CommandState.UNKNOWN:
            if evidence_digest is not None:
                raise ValueError("unknown result must not assert evidence")
        else:
            _digest(evidence_digest)
        with _transaction(self._connection, write=True):
            record = self._read(command)
            if record is None or record.state is CommandState.PREPARED:
                raise CommandJournalError("command was not claimed")
            if record.state in (CommandState.ACKNOWLEDGED, CommandState.REJECTED):
                if record.state is state and record.evidence_digest == evidence_digest:
                    return record
                raise CommandJournalError("terminal command result changed")
            self._connection.execute(
                "UPDATE sandbox_commands SET state = ?, evidence_digest = ? WHERE request_id = ?",
                (state.value, evidence_digest, command.request_id))
            return self._read(command)


@contextmanager
def open_sandbox_command_journal(path: str | Path, *, max_records: int = 10000):
    """Open a dedicated trusted local database, never a broker connection."""
    _integer(max_records, 1, min(MAX_INT64, 1_000_000), "command budget")
    with closing(sqlite3.connect(str(Path(path).absolute()), isolation_level=None, timeout=5.0)) as connection:
        _prepare_db(connection)
        yield SandboxCommandJournal(connection, max_records)
