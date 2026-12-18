"""Run a deterministic offline order preview. No broker, token or network."""
from __future__ import annotations

import argparse
from decimal import Decimal
import json
from pathlib import Path

from tinvest_devkit.offline_execution import (
    BookLevel, CashAsset, CashInstrument, ExchangeBook, Kind, OrderIntent,
    RiskLimits, Side, TimeInForce, preview_order,
)
from tinvest_devkit.simulation_journal import open_simulation_journal


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--journal", type=Path, help="Dedicated local SQLite file")
    parser.add_argument("--confirm-digest", help="Digest from the preview to record locally")
    args = parser.parse_args()
    if (args.journal is None) != (args.confirm_digest is None):
        parser.error("--journal and --confirm-digest must be supplied together")

    # All identifiers, prices and balances are synthetic.
    uid = "00000000-0000-0000-0000-000000000003"
    account = "synthetic-account"
    now = 10_000_000_000
    instrument = CashInstrument(uid, CashAsset.SHARE, "rub", 10, Decimal("0.01"))
    book = ExchangeBook(uid, "rub", now - 1, (BookLevel(Decimal("99"), 4),),
                        (BookLevel(Decimal("100"), 2), BookLevel(Decimal("101"), 3)))
    limits = RiskLimits(account, uid, "rub", 10, Decimal("10000"), Decimal("10005"),
                        10, Decimal("5"), 100, True)
    intent = OrderIntent("00000000-0000-0000-0000-000000000001",
                         "00000000-0000-0000-0000-000000000002",
                         account, uid, Side.BUY, Kind.LIMIT, 3,
                         Decimal("101"), TimeInForce.DAY)
    preview = preview_order(intent, instrument, book, limits, as_of_ns=now)
    result = {"mode": "offline", "outcome": preview.outcome.value,
              "digest": preview.digest, "filled_lots": preview.filled_lots,
              "gross": str(preview.gross), "recorded": False}
    if args.confirm_digest is not None:
        if args.confirm_digest != preview.digest:
            parser.error("confirmation does not match preview")
        with open_simulation_journal(args.journal) as journal:
            journal.confirm(intent, instrument, book, limits, as_of_ns=now,
                            approved_digest=args.confirm_digest)
        result["recorded"] = True
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
