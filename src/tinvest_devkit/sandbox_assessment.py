"""Assess observed sandbox effects without asserting command causation or retrying."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from .offline_execution import OrderIntent
from .sandbox_command_journal import CommandKind, SandboxCommand
from .sandbox_observation import OrderStatus, SandboxObservation, reconcile_order


class Effect(str, Enum):
    ORDER_OBSERVED = "ORDER_OBSERVED"
    CANCELLATION_OBSERVED = "CANCELLATION_OBSERVED"
    REPLACEMENT_OBSERVED = "REPLACEMENT_OBSERVED"
    INCONCLUSIVE = "INCONCLUSIVE"
    CONFLICT = "CONFLICT"


@dataclass(frozen=True)
class CommandAssessment:
    effect: Effect
    reason: str


def assess_command(command: SandboxCommand, *, original: OrderIntent | None = None,
                   prior: SandboxObservation | None = None,
                   current: SandboxObservation | None = None,
                   replacement: SandboxObservation | None = None) -> CommandAssessment:
    """Compare independently obtained observations. Never mutate the journal.

    An observed effect does not establish which command caused it. Missing
    observations and active orders cannot prove a command was rejected.
    """
    if type(command) is not SandboxCommand:
        raise ValueError("explicit ordinary sandbox command required")
    if command.kind is CommandKind.SUBMIT:
        if original is not None or prior is not None or replacement is not None:
            raise ValueError("submit accepts only current observation")
        if current is None:
            return CommandAssessment(Effect.INCONCLUSIVE, "NO_ORDER_OBSERVATION")
        try:
            reconcile_order(command.intent, current)
        except ValueError:
            return CommandAssessment(Effect.CONFLICT, "ORDER_IDENTITY_MISMATCH")
        return CommandAssessment(Effect.ORDER_OBSERVED, "REQUEST_MATCHED")
    if type(original) is not OrderIntent or original.account_id != command.account_id:
        raise ValueError("matching original intent required")
    if command.kind is CommandKind.CANCEL and replacement is not None:
        raise ValueError("cancel must not contain a replacement observation")
    if command.kind is CommandKind.REPLACE:
        if (command.intent.instrument_uid != original.instrument_uid
                or command.intent.side is not original.side
                or command.intent.request_id == original.request_id):
            raise ValueError("matching distinct replacement intent required")
    try:
        if prior is not None:
            reconcile_order(original, prior)
            if prior.exchange_order_id != command.target_exchange_id:
                raise ValueError("target mismatch")
        if current is not None:
            reconcile_order(original, current, prior)
            if current.exchange_order_id != command.target_exchange_id:
                raise ValueError("target mismatch")
        if replacement is not None:
            reconcile_order(command.intent, replacement)
            if replacement.exchange_order_id == command.target_exchange_id:
                raise ValueError("replacement reused target ID")
    except ValueError:
        return CommandAssessment(Effect.CONFLICT, "OBSERVATION_MISMATCH")
    if command.kind is CommandKind.CANCEL:
        if current is not None and current.status is OrderStatus.CANCELLED:
            return CommandAssessment(Effect.CANCELLATION_OBSERVED, "TARGET_CANCELLED")
        return CommandAssessment(Effect.INCONCLUSIVE, "CANCELLATION_NOT_OBSERVED")
    if (current is not None and current.status is OrderStatus.CANCELLED
            and replacement is not None and replacement.status is not OrderStatus.REJECTED):
        return CommandAssessment(Effect.REPLACEMENT_OBSERVED, "OLD_CANCELLED_NEW_OBSERVED")
    return CommandAssessment(Effect.INCONCLUSIVE, "REPLACEMENT_NOT_FULLY_OBSERVED")

@dataclass(frozen=True)
class CommandInspection:
    assessment: CommandAssessment
    current: SandboxObservation | None
    replacement: SandboxObservation | None
    unavailable: tuple[str, ...]


def inspect_uncertain_command(client, journal, command: SandboxCommand, *,
                              original: OrderIntent | None = None,
                              prior: SandboxObservation | None = None) -> CommandInspection:
    """Read sandbox state for a claimed command. Does not send or update anything.

    Missing or unavailable responses remain inconclusive. An identity mismatch
    is a conflict. The caller retains the journal and independently resolves it.
    """
    from .order_reads import OrderIdKind
    from .sandbox_command_journal import CommandState

    preflight = assess_command(command, original=original, prior=prior)
    if preflight.effect is Effect.CONFLICT:
        raise ValueError("prior observation does not match command")
    record = journal.get(command)
    if record is None or record.state not in (CommandState.DISPATCHED, CommandState.UNKNOWN):
        raise ValueError("only an uncertain claimed command can be inspected")
    unavailable = []

    def read(label, order_id, kind):
        try:
            return client.get_order_state(command.account_id, order_id, id_kind=kind)
        except RuntimeError:
            unavailable.append(label)
            return None

    try:
        if command.kind is CommandKind.SUBMIT:
            current = read("current", command.request_id, OrderIdKind.REQUEST)
            replacement = None
        else:
            current = read("current", command.target_exchange_id, OrderIdKind.EXCHANGE)
            replacement = (read("replacement", command.request_id, OrderIdKind.REQUEST)
                           if command.kind is CommandKind.REPLACE else None)
        assessment = assess_command(command, original=original, prior=prior,
                                    current=current, replacement=replacement)
    except ValueError:
        return CommandInspection(CommandAssessment(Effect.CONFLICT, "INVALID_BROKER_OBSERVATION"),
                                 None, None, tuple(unavailable))
    return CommandInspection(assessment, current, replacement, tuple(unavailable))
