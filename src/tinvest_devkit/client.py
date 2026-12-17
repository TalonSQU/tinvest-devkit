from __future__ import annotations

import math
import time
from contextlib import contextmanager
from threading import current_thread
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from functools import partial
from typing import Any, Callable, Iterator, TypeVar

import grpc
from t_tech.invest import (
    CandleInterval,
    GetOperationsByCursorRequest,
    InstrumentIdType,
    OperationState,
)
from t_tech.invest.exceptions import RequestError

from tinvest_devkit._transport import DEFAULT_RPC_TIMEOUT_SECONDS, open_read_services, validate_rpc_timeout
from tinvest_devkit.config import Settings
from tinvest_devkit.broker_reports import (
    BrokerReportPage, BrokerReportSnapshot, DEFAULT_MAX_REPORT_PAGES,
    DEFAULT_MAX_REPORT_ROWS, collect_report, map_report_page, validate_budget, validate_page,
)
from tinvest_devkit.corporate_actions import (
    BondEvent, BondEventKind, CouponEvent, DividendEvent, EventCalendar,
    event_window, map_bond_events, map_coupons, map_dividends,
)
from tinvest_devkit.instrument_cards import (
    BondCard, CurrencyCard, DfaCard, EtfCard, FutureCard, IndicativeCard, ShareCard, StructuredNoteCard,
    map_bond, map_currency, map_dfa, map_dfas, map_etf, map_future, map_indicatives,
    map_share, map_structured_note,
)
from tinvest_devkit.instrument_reference import (
    FuturesMargin, TradingSchedule, map_futures_margin, map_trading_schedule,
    schedule_window,
)
from tinvest_devkit.market_history import (
    ClosePriceBatch, TradeSource, TradeTape, close_price_uids,
    map_close_prices, map_trade_tape, trade_window,
)
from tinvest_devkit.order_reads import (
    OrderIdKind, OrderPriceKind, OrderSnapshot, StopOrderSnapshot, OrderStatus, OrderWindow,
    map_order, map_orders, map_stop_orders, map_order_window, order_window,
)
from tinvest_devkit.catalog import (
    AssetCatalog, CatalogKind, CatalogScope, ClearingCertificate, OptionChain, OptionContract,
    map_asset_catalog, map_clearing_certificate, map_option, map_option_chain, require_uid,
)
from tinvest_devkit.mapper import (
    map_historic_candle,
    map_instrument,
    map_instrument_candidate,
    map_last_price,
    map_operation_item,
    map_order_book,
    map_trading_status,
    map_portfolio_response,
    map_positions_response,
    map_withdraw_limits,
)
from tinvest_devkit.models import (
    Account,
    HistoricCandle,
    Instrument,
    InstrumentCandidate,
    LastPrice,
    Operation,
    OrderBookSnapshot,
    TradingStatus,
    PortfolioSnapshot,
    PositionsSnapshot,
    SecurityPosition,
    WithdrawLimitsSnapshot,
)


T = TypeVar("T")

DEFAULT_MAX_OPERATION_PAGES = 100
MAX_ORDER_BOOK_DEPTH = 50


class OperationPaginationError(RuntimeError):
    """Raised when broker cursor pagination cannot be completed safely."""


class AccountScopeError(ValueError):
    """Raised when an exact broker account ID cannot be safely selected."""


class InstrumentResolutionError(ValueError):
    def __init__(
        self,
        message: str,
        *,
        candidates: tuple[InstrumentCandidate, ...] = (),
    ) -> None:
        super().__init__(message)
        self.candidates = candidates


class _SessionFactory:
    """A thread-bound borrow of services; never opens a replacement channel."""

    def __init__(self, token: str, services: Any):
        self._token = token
        self._services = services
        self._owner = current_thread()
        self._active = True
        self._busy = False

    @contextmanager
    def __call__(self, token: str):
        if not self._active:
            raise RuntimeError("read session is closed")
        if current_thread() is not self._owner:
            raise RuntimeError("read session belongs to another thread")
        if token != self._token:
            raise RuntimeError("read session token cannot change")
        if self._busy:
            raise RuntimeError("read session is already executing a request")
        self._busy = True
        try:
            yield self._services
        finally:
            self._busy = False

    def invalidate(self) -> None:
        self._active = False
        self._services = None
        self._token = ""


class TInvestReadClient:
    def __init__(
        self,
        settings: Settings,
        client_factory: Callable[
            [str],
            Any,
        ] | None = None,
        *,
        rpc_timeout_seconds: float = DEFAULT_RPC_TIMEOUT_SECONDS,
        retry_attempts: int = 3,
        retry_delay_seconds: float = 0.5,
        sleep_func: Callable[
            [float],
            None,
        ] = time.sleep,
    ) -> None:
        if (isinstance(retry_attempts, bool) or not isinstance(retry_attempts, int)
                or retry_attempts < 1):
            raise ValueError("retry_attempts must be an integer and at least 1")
        if (isinstance(retry_delay_seconds, bool)
                or not isinstance(retry_delay_seconds, (int, float))):
            raise ValueError("retry_delay_seconds must be finite and non-negative")
        try:
            valid_delay = math.isfinite(retry_delay_seconds) and retry_delay_seconds >= 0
        except OverflowError:
            valid_delay = False
        if not valid_delay:
            raise ValueError("retry_delay_seconds must be finite and non-negative")

        timeout = validate_rpc_timeout(rpc_timeout_seconds)
        self.settings = settings
        self._rpc_timeout_seconds = timeout
        self.client_factory = (
            partial(open_read_services, timeout=timeout)
            if client_factory is None else client_factory
        )
        self.retry_attempts = (
            retry_attempts
        )
        self.retry_delay_seconds = (
            retry_delay_seconds
        )
        self.sleep_func = sleep_func

    @contextmanager
    def session(self) -> Iterator[TInvestReadClient]:
        """Borrow one read-only transport for sequential calls in this thread.

        The parent retains its existing per-call behavior. A child and any
        AccountReadScope derived from it cannot perform RPCs after context exit.
        Do not share the child between threads or nest sessions. Custom factories
        own their channel/deadline semantics just as for ordinary calls.
        """
        if isinstance(self.client_factory, _SessionFactory):
            raise RuntimeError("nested read sessions are not supported")
        settings = self.settings
        with self.client_factory(settings.token) as services:
            factory = _SessionFactory(settings.token, services)
            try:
                yield TInvestReadClient(
                    settings, client_factory=factory,
                    rpc_timeout_seconds=self._rpc_timeout_seconds,
                    retry_attempts=self.retry_attempts,
                    retry_delay_seconds=self.retry_delay_seconds,
                    sleep_func=self.sleep_func,
                )
            finally:
                factory.invalidate()

    def _call_with_retry(
        self,
        operation: Callable[[], T],
    ) -> T:
        for attempt in range(
            1,
            self.retry_attempts + 1,
        ):
            try:
                return operation()

            except RequestError as error:
                should_retry = (
                    error.code
                    == grpc.StatusCode.UNAVAILABLE
                    and attempt
                    < self.retry_attempts
                )

                if not should_retry:
                    raise

                delay = (
                    self.retry_delay_seconds
                    * (2 ** (attempt - 1))
                )

                self.sleep_func(delay)

        raise RuntimeError(
            "retry loop ended unexpectedly"
        )

    def _resolve_account_id(
        self,
        account_id: str | None,
    ) -> str:
        resolved_account_id = (
            account_id
            or self.settings.account_id
        )

        if not resolved_account_id:
            raise ValueError(
                "account_id is required"
            )

        return resolved_account_id

    def get_accounts(
        self,
    ) -> list[Account]:
        with self.client_factory(
            self.settings.token
        ) as client:
            response = (
                self._call_with_retry(
                    client.users.get_accounts
                )
            )

        return [
            Account(
                account_id=account.id,
                name=account.name,
                account_type=int(
                    account.type
                ),
                status=int(
                    account.status
                ),
            )
            for account in response.accounts
        ]

    def _get_instrument_on(self, client: Any, instrument_uid: str) -> Instrument:
        response = self._call_with_retry(
            lambda: client.instruments.get_instrument_by(
                id_type=InstrumentIdType.INSTRUMENT_ID_TYPE_UID,
                id=instrument_uid,
            )
        )
        raw_instrument = getattr(response, "instrument", None)
        if raw_instrument is None:
            raise InstrumentResolutionError(
                "GetInstrumentBy response has no instrument"
            )
        if raw_instrument.uid != instrument_uid:
            raise InstrumentResolutionError(
                "GetInstrumentBy returned a different instrument UID"
            )
        return map_instrument(raw_instrument)

    def get_asset_catalog(self, *, scope: CatalogScope = CatalogScope.BASE,
                          kind: CatalogKind | None = None) -> AssetCatalog:
        """List assets and their instrument identities in one read-only RPC."""
        if not isinstance(scope, CatalogScope):
            raise ValueError("scope must be a CatalogScope")
        if kind is not None and not isinstance(kind, CatalogKind):
            raise ValueError("kind must be a CatalogKind or None")
        with self.client_factory(self.settings.token) as client:
            response = self._call_with_retry(
                lambda: client.instruments.get_assets(scope=int(scope),
                                                       kind=None if kind is None else int(kind)))
        return map_asset_catalog(response, scope, kind)

    def get_clearing_certificate(self, asset_uid: str) -> ClearingCertificate:
        """Read a clearing certificate by asset UID, preserving nominal presence."""
        require_uid(asset_uid, "asset_uid")
        with self.client_factory(self.settings.token) as client:
            response = self._call_with_retry(
                lambda: client.instruments.get_clearing_certificate(asset_uid=asset_uid))
        return map_clearing_certificate(response, asset_uid)

    def get_option_chain(self, basic_asset_uid: str, *,
                         expected_position_uid: str | None = None) -> OptionChain:
        """Read options by asset UID, optionally checking underlying position UID."""
        require_uid(basic_asset_uid, "basic_asset_uid")
        if expected_position_uid is not None:
            require_uid(expected_position_uid, "expected_position_uid")
        with self.client_factory(self.settings.token) as client:
            response = self._call_with_retry(
                lambda: client.instruments.options_by(basic_asset_uid=basic_asset_uid))
        return map_option_chain(response, basic_asset_uid, expected_position_uid)

    def get_bond_coupons(self, instrument_uid: str, *, from_: datetime, to: datetime,
                         expected_figi: str | None = None) -> EventCalendar[CouponEvent]:
        """Reference coupon calendar filtered by payment date, not account receipts."""
        window = event_window(instrument_uid, from_, to)
        if expected_figi is not None:
            require_uid(expected_figi, "expected_figi")
        with self.client_factory(self.settings.token) as client:
            response = self._call_with_retry(lambda: client.instruments.get_bond_coupons(
                instrument_id=instrument_uid, from_=window.from_, to=window.to))
        return map_coupons(response, window, expected_figi)

    def get_dividends(self, instrument_uid: str, *, from_: datetime,
                      to: datetime) -> EventCalendar[DividendEvent]:
        """Reference dividend calendar filtered by record date; identity is request context."""
        window = event_window(instrument_uid, from_, to)
        with self.client_factory(self.settings.token) as client:
            response = self._call_with_retry(lambda: client.instruments.get_dividends(
                instrument_id=instrument_uid, from_=window.from_, to=window.to))
        return map_dividends(response, window)

    def get_bond_events(self, instrument_uid: str, *, from_: datetime, to: datetime,
                        kind: BondEventKind,
                        expected_response_id: str | None = None) -> EventCalendar[BondEvent]:
        """Read one event type; an alternate returned identity must be verified by caller."""
        window = event_window(instrument_uid, from_, to)
        if not isinstance(kind, BondEventKind):
            raise ValueError("kind must be a BondEventKind")
        if expected_response_id is not None:
            require_uid(expected_response_id, "expected_response_id")
        with self.client_factory(self.settings.token) as client:
            response = self._call_with_retry(lambda: client.instruments.get_bond_events(
                instrument_id=instrument_uid, from_=window.from_, to=window.to, kind=int(kind)))
        return map_bond_events(response, window, kind, expected_response_id)

    def get_option_card(self, instrument_uid: str) -> OptionContract:
        """Read a single option using the same model as OptionsBy."""
        require_uid(instrument_uid, "instrument_uid")
        with self.client_factory(self.settings.token) as client:
            response = self._call_with_retry(
                lambda: client.instruments.option_by(instrument_id=instrument_uid))
        if response.instrument.uid != instrument_uid:
            raise ValueError("option card returned a different instrument UID")
        return map_option(response.instrument)

    def get_structured_note_card(self, instrument_uid: str) -> StructuredNoteCard:
        """Read structured-note terms, not a payoff forecast."""
        require_uid(instrument_uid, "instrument_uid")
        with self.client_factory(self.settings.token) as client:
            response = self._call_with_retry(
                lambda: client.instruments.structured_note_by(instrument_id=instrument_uid))
        return map_structured_note(response.instrument, instrument_uid)

    def get_dfa_card(self, instrument_uid: str) -> DfaCard:
        """Read a digital financial asset card, not a crypto market order."""
        require_uid(instrument_uid, "instrument_uid")
        with self.client_factory(self.settings.token) as client:
            response = self._call_with_retry(
                lambda: client.instruments.dfa_by(instrument_id=instrument_uid))
        return map_dfa(response, instrument_uid)

    def list_dfa_cards(self) -> tuple[DfaCard, ...]:
        """Read the broker's DFA list; no completeness or trading-access guarantee."""
        with self.client_factory(self.settings.token) as client:
            response = self._call_with_retry(client.instruments.dfas)
        return map_dfas(response)

    def list_indicatives(self) -> tuple[IndicativeCard, ...]:
        """Read indicative instruments and raw index composition weights."""
        with self.client_factory(self.settings.token) as client:
            response = self._call_with_retry(client.instruments.indicatives)
        return map_indicatives(response)

    def get_share_card(self, instrument_uid: str) -> ShareCard:
        """Read a share's reference metadata by canonical UID."""
        require_uid(instrument_uid, "instrument_uid")
        with self.client_factory(self.settings.token) as client:
            response = self._call_with_retry(
                lambda: client.instruments.share_by(instrument_id=instrument_uid))
        return map_share(response.instrument, instrument_uid)

    def get_etf_card(self, instrument_uid: str) -> EtfCard:
        """Read fund metadata; fixed commission is not total expense or a trade fee."""
        require_uid(instrument_uid, "instrument_uid")
        with self.client_factory(self.settings.token) as client:
            response = self._call_with_retry(
                lambda: client.instruments.etf_by(instrument_id=instrument_uid))
        return map_etf(response.instrument, instrument_uid)

    def get_future_card(self, instrument_uid: str) -> FutureCard:
        """Read contract specification, not account collateral or trade permission."""
        require_uid(instrument_uid, "instrument_uid")
        with self.client_factory(self.settings.token) as client:
            response = self._call_with_retry(
                lambda: client.instruments.future_by(instrument_id=instrument_uid))
        return map_future(response.instrument, instrument_uid)

    def get_bond_card(self, instrument_uid: str) -> BondCard:
        """Read nominal, accrued coupon and other bond reference parameters."""
        require_uid(instrument_uid, "instrument_uid")
        with self.client_factory(self.settings.token) as client:
            response = self._call_with_retry(
                lambda: client.instruments.bond_by(instrument_id=instrument_uid))
        return map_bond(response.instrument, instrument_uid)

    def get_currency_card(self, instrument_uid: str) -> CurrencyCard:
        """Read quote denomination and settlement currency, not an FX rate."""
        require_uid(instrument_uid, "instrument_uid")
        with self.client_factory(self.settings.token) as client:
            response = self._call_with_retry(
                lambda: client.instruments.currency_by(instrument_id=instrument_uid))
        return map_currency(response.instrument, instrument_uid)

    def get_trading_schedule(self, exchange: str, *, from_: datetime,
                             to: datetime) -> TradingSchedule:
        """Read a specific broker venue calendar, not real-time trade permission."""
        require_uid(exchange, "exchange")
        start, end = schedule_window(from_, to)
        with self.client_factory(self.settings.token) as client:
            response = self._call_with_retry(
                lambda: client.instruments.trading_schedules(
                    exchange=exchange, from_=start, to=end))
        return map_trading_schedule(response, exchange, start, end)

    def get_futures_margin(self, instrument_uid: str) -> FuturesMargin:
        """Read broker reference margin and tick parameters; no account inference."""
        require_uid(instrument_uid, "instrument_uid")
        with self.client_factory(self.settings.token) as client:
            response = self._call_with_retry(
                lambda: client.instruments.get_futures_margin(instrument_id=instrument_uid))
        return map_futures_margin(response, instrument_uid)

    def get_instrument(self, instrument_uid: str) -> Instrument:
        if not isinstance(instrument_uid, str) or not instrument_uid.strip():
            raise ValueError("instrument_uid is required")
        with self.client_factory(self.settings.token) as client:
            return self._get_instrument_on(client, instrument_uid)

    def resolve_instrument(
        self,
        ticker: str,
        *,
        class_code: str | None = None,
    ) -> Instrument:
        normalized_ticker = ticker.strip()
        if not normalized_ticker:
            raise ValueError("ticker is required")
        ticker_key = normalized_ticker.casefold()
        class_key = class_code.casefold() if class_code is not None else None
        with self.client_factory(self.settings.token) as client:
            response = self._call_with_retry(
                lambda: client.instruments.find_instrument(query=normalized_ticker)
            )
            by_uid: dict[str, InstrumentCandidate] = {}
            conflicting = False
            for value in response.instruments:
                if value.ticker.casefold() != ticker_key:
                    continue
                if class_key is not None and value.class_code.casefold() != class_key:
                    continue
                candidate = map_instrument_candidate(value)
                previous = by_uid.get(candidate.uid)
                if previous is not None and previous != candidate:
                    conflicting = True
                by_uid[candidate.uid] = candidate

            # Validate every matching record before reporting metadata conflicts.
            if conflicting:
                raise InstrumentResolutionError(
                    "FindInstrument returned conflicting metadata for one UID"
                )
            if not by_uid:
                suffix = f" in class {class_code!r}" if class_code else ""
                raise InstrumentResolutionError(
                    f"No T-Invest instrument found for ticker {normalized_ticker!r}{suffix}."
                )
            if len(by_uid) > 1:
                candidates = tuple(sorted(
                    by_uid.values(), key=lambda item: (item.class_code, item.uid)
                ))
                raise InstrumentResolutionError(
                    f"Ticker {normalized_ticker!r} is ambiguous; specify class_code.",
                    candidates=candidates,
                )

            # FindInstrument returns InstrumentShort, which has neither
            # currency nor min_price_increment. Fetch the full card once.
            candidate = next(iter(by_uid.values()))
            instrument = self._get_instrument_on(client, candidate.uid)
            if (instrument.ticker.casefold() != candidate.ticker.casefold()
                    or instrument.class_code.casefold() != candidate.class_code.casefold()):
                raise InstrumentResolutionError(
                    "GetInstrumentBy identity differs from FindInstrument"
                )
            return instrument

    def for_account(
        self,
        account_id: str,
    ) -> AccountReadScope:
        """Validate and bind account-scoped reads to one broker account ID.

        This performs an explicit ``GetAccounts`` read and requires exactly one
        matching broker ID. The returned scope is narrower and read-only.
        """
        if not isinstance(account_id, str) or not account_id.strip():
            raise ValueError("account_id is required")
        matches = [
            account
            for account in self.get_accounts()
            if account.account_id == account_id
        ]
        if not matches:
            raise AccountScopeError(
                "account_id is not present in GetAccounts response"
            )
        if len(matches) != 1:
            raise AccountScopeError(
                "account_id is not unique in GetAccounts response"
            )
        return AccountReadScope(self, matches[0])

    def get_all_operations(
        self,
        *,
        account_id: str | None = None,
        max_pages: int = DEFAULT_MAX_OPERATION_PAGES,
    ) -> list[Operation]:
        if (
            isinstance(max_pages, bool)
            or not isinstance(max_pages, int)
            or max_pages < 1
        ):
            raise ValueError("max_pages must be at least 1")

        resolved_account_id = (
            self._resolve_account_id(
                account_id
            )
        )

        operations: list[
            Operation
        ] = []

        cursor = ""
        seen_cursors = {cursor}
        pages_read = 0

        with self.client_factory(
            self.settings.token
        ) as client:
            while True:
                pages_read += 1
                request = (
                    GetOperationsByCursorRequest(
                        account_id=(
                            resolved_account_id
                        ),
                        cursor=cursor,
                        limit=1000,
                        state=(
                            OperationState
                            .OPERATION_STATE_EXECUTED
                        ),
                        without_commissions=False,
                        without_trades=False,
                    )
                )

                response = (
                    self._call_with_retry(
                        lambda: (
                            client.operations
                            .get_operations_by_cursor(
                                request
                            )
                        )
                    )
                )

                operations.extend(
                    map_operation_item(
                        item
                    )
                    for item
                    in response.items
                )

                if not response.has_next:
                    break

                if not response.next_cursor:
                    raise OperationPaginationError(
                        "has_next=True "
                        "without next_cursor"
                    )

                if response.next_cursor in seen_cursors:
                    raise OperationPaginationError(
                        "broker returned a repeated operation cursor"
                    )

                if pages_read >= max_pages:
                    raise OperationPaginationError(
                        f"operation history exceeded max_pages={max_pages}"
                    )

                cursor = (
                    response.next_cursor
                )
                seen_cursors.add(cursor)

        return operations

    def get_last_prices(
        self,
        instrument_ids: list[str],
    ) -> list[LastPrice]:
        if not instrument_ids:
            return []

        with self.client_factory(
            self.settings.token
        ) as client:
            response = (
                self._call_with_retry(
                    lambda: (
                        client.market_data
                        .get_last_prices(
                            instrument_id=(
                                instrument_ids
                            )
                        )
                    )
                )
            )

        return [
            map_last_price(value)
            for value
            in response.last_prices
        ]

    def get_last_trades(self, instrument_uid: str, *, from_: datetime, to: datetime,
                        source: TradeSource = TradeSource.ALL) -> TradeTape:
        """Read a bounded anonymous trade window, not a complete historical archive."""
        require_uid(instrument_uid, "instrument_uid")
        if not isinstance(source, TradeSource):
            raise ValueError("source must be a TradeSource")
        start, end = trade_window(from_, to)
        with self.client_factory(self.settings.token) as client:
            response = self._call_with_retry(
                lambda: client.market_data.get_last_trades(
                    instrument_id=instrument_uid, from_=start, to=end, source=int(source)))
        return map_trade_tape(response, instrument_uid, start, end, source)

    def get_close_prices(self, instrument_uids: list[str] | tuple[str, ...]) -> ClosePriceBatch:
        """Read explicit UID batch; empty input never requests the entire market."""
        requested = close_price_uids(instrument_uids)
        if not requested:
            return ClosePriceBatch((), (), ())
        with self.client_factory(self.settings.token) as client:
            response = self._call_with_retry(
                lambda: client.market_data.get_close_prices(instrument_ids=requested))
        return map_close_prices(response, requested)

    def get_order_book(self, instrument_uid: str, *, depth: int = 20) -> OrderBookSnapshot:
        """Read a single book snapshot by canonical UID; no currency conversion."""
        self._validate_market_uid(instrument_uid)
        if type(depth) is not int or not 1 <= depth <= MAX_ORDER_BOOK_DEPTH:
            raise ValueError("depth must be an integer in [1, 50]")
        with self.client_factory(self.settings.token) as client:
            response = self._call_with_retry(
                lambda: client.market_data.get_order_book(instrument_id=instrument_uid, depth=depth))
        if response.instrument_uid != instrument_uid:
            raise InstrumentResolutionError("GetOrderBook returned a different instrument UID")
        if (not 1 <= response.depth <= depth or len(response.bids) > response.depth
                or len(response.asks) > response.depth):
            raise ValueError("GetOrderBook response exceeds requested depth or has invalid depth")
        return map_order_book(response)

    def get_trading_status(self, instrument_uid: str) -> TradingStatus:
        """Read instrument flags; these do not authorize any account or trade."""
        self._validate_market_uid(instrument_uid)
        with self.client_factory(self.settings.token) as client:
            response = self._call_with_retry(
                lambda: client.market_data.get_trading_status(instrument_id=instrument_uid))
        if response.instrument_uid != instrument_uid:
            raise InstrumentResolutionError("GetTradingStatus returned a different instrument UID")
        return map_trading_status(response)

    @staticmethod
    def _validate_market_uid(instrument_uid: str) -> None:
        if (not isinstance(instrument_uid, str) or not instrument_uid
                or any(c.isspace() for c in instrument_uid)):
            raise ValueError("canonical instrument_uid is required")

    def get_historical_candles(
        self,
        instrument_id: str,
        *,
        from_: datetime,
        to: datetime,
        interval: CandleInterval = (
            CandleInterval.CANDLE_INTERVAL_DAY
        ),
        limit: int | None = None,
    ) -> list[HistoricCandle]:
        if not instrument_id.strip():
            raise ValueError(
                "instrument_id is required"
            )

        if from_ >= to:
            raise ValueError(
                "from_ must be earlier than to"
            )

        with self.client_factory(
            self.settings.token
        ) as client:
            response = (
                self._call_with_retry(
                    lambda: (
                        client.market_data
                        .get_candles(
                            instrument_id=(
                                instrument_id
                            ),
                            from_=from_,
                            to=to,
                            interval=interval,
                            limit=limit,
                        )
                    )
                )
            )

        return [
            map_historic_candle(value)
            for value in response.candles
        ]

    def get_positions(
        self,
        *,
        account_id: str | None = None,
    ) -> PositionsSnapshot:
        resolved_account_id = (
            self._resolve_account_id(
                account_id
            )
        )

        with self.client_factory(
            self.settings.token
        ) as client:
            response = (
                self._call_with_retry(
                    lambda: (
                        client.operations
                        .get_positions(
                            account_id=(
                                resolved_account_id
                            )
                        )
                    )
                )
            )

        if response.account_id != resolved_account_id:
            raise AccountScopeError("GetPositions response account_id does not match the selected account")
        return map_positions_response(response)

    def get_withdraw_limits(self, *, account_id: str | None = None) -> WithdrawLimitsSnapshot:
        """Read broker withdrawal limits; do not infer a net withdrawable balance."""
        selected = require_uid(self.settings.account_id if account_id is None else account_id,
                               "account_id")
        with self.client_factory(self.settings.token) as client:
            response = self._call_with_retry(
                lambda: client.operations.get_withdraw_limits(account_id=selected))
        return map_withdraw_limits(response, selected)

    def get_portfolio(
        self,
        *,
        account_id: str | None = None,
    ) -> PortfolioSnapshot:
        resolved_account_id = (
            self._resolve_account_id(
                account_id
            )
        )

        with self.client_factory(
            self.settings.token
        ) as client:
            response = (
                self._call_with_retry(
                    lambda: (
                        client.operations
                        .get_portfolio(
                            account_id=(
                                resolved_account_id
                            )
                        )
                    )
                )
            )

        snapshot = map_portfolio_response(response)
        if snapshot.account_id != resolved_account_id:
            raise AccountScopeError(
                "GetPortfolio response account_id does not match the selected account"
            )
        return snapshot

    def get_broker_report_page(self, task_id: str, *, page: int = 0,
                               max_rows: int = DEFAULT_MAX_REPORT_ROWS) -> BrokerReportPage:
        """Read a pre-existing report task, not a request to generate a report."""
        validate_page(task_id, page)
        validate_budget(max_rows, "max_rows", DEFAULT_MAX_REPORT_ROWS)
        with self.client_factory(self.settings.token) as services:
            response = self._call_with_retry(
                lambda: services.operations.get_broker_report_page(task_id=task_id, page=page))
        return map_report_page(response, task_id, page, max_rows=max_rows)

    def get_broker_report(self, task_id: str, *,
                          max_pages: int = DEFAULT_MAX_REPORT_PAGES,
                          max_rows: int = DEFAULT_MAX_REPORT_ROWS) -> BrokerReportSnapshot:
        """Read all pages whose provider-declared totals can be reconciled."""
        validate_page(task_id, 0)
        validate_budget(max_pages, "max_pages", DEFAULT_MAX_REPORT_PAGES)
        validate_budget(max_rows, "max_rows", DEFAULT_MAX_REPORT_ROWS)
        with self.client_factory(self.settings.token) as services:
            def fetch(page):
                response = self._call_with_retry(
                    lambda: services.operations.get_broker_report_page(task_id=task_id, page=page))
                return map_report_page(response, task_id, page, max_rows=max_rows)
            return collect_report(fetch, task_id, max_pages=max_pages, max_rows=max_rows)

    def get_security_positions(
        self,
        *,
        account_id: str | None = None,
    ) -> list[SecurityPosition]:
        """Compatibility projection of the account-validated securities snapshot."""
        return list(self.get_positions(account_id=account_id).securities)


@dataclass(frozen=True)
class AccountReadScope:
    """Read-only facade whose account-scoped methods use one broker ID."""

    _client: TInvestReadClient
    account: Account

    @property
    def account_id(self) -> str:
        return self.account.account_id

    def get_positions(self) -> PositionsSnapshot:
        snapshot = self._client.get_positions(account_id=self.account_id)
        if snapshot.account_id != self.account_id:
            raise AccountScopeError(
                "GetPositions response account_id does not match the selected account"
            )
        return snapshot

    def get_security_positions(self) -> list[SecurityPosition]:
        return list(self.get_positions().securities)

    def get_withdraw_limits(self) -> WithdrawLimitsSnapshot:
        return self._client.get_withdraw_limits(account_id=self.account_id)

    def get_portfolio(self) -> PortfolioSnapshot:
        snapshot = self._client.get_portfolio(account_id=self.account_id)
        if snapshot.account_id != self.account_id:
            raise AccountScopeError(
                "GetPortfolio response account_id does not match the selected account"
            )
        return snapshot

    def get_all_operations(
        self,
        *,
        max_pages: int = DEFAULT_MAX_OPERATION_PAGES,
    ) -> list[Operation]:
        return self._client.get_all_operations(
            account_id=self.account_id,
            max_pages=max_pages,
        )

    def get_active_orders(self) -> tuple[OrderSnapshot, ...]:
        """GetOrders without history filters; not a historical order ledger."""
        with self._client.client_factory(self._client.settings.token) as services:
            response = self._client._call_with_retry(
                lambda: services.order_reads.get_active_orders(account_id=self.account_id))
        return map_orders(response.orders, self.account_id)

    def get_orders_in_window(self, *, from_: datetime, to: datetime,
                             statuses: tuple[OrderStatus, ...]) -> OrderWindow:
        """Read a filtered one-hour window; the broker restricts history to today."""
        start, end = order_window(from_, to, statuses)
        with self._client.client_factory(self._client.settings.token) as services:
            response = self._client._call_with_retry(
                lambda: services.order_reads.get_orders_in_window(
                    account_id=self.account_id, from_=start, to=end,
                    statuses=tuple(int(status) for status in statuses)))
        return map_order_window(response, self.account_id, start, end, statuses)

    def get_order_state(
        self, order_id: str, *, id_kind: OrderIdKind = OrderIdKind.EXCHANGE,
        price_kind: OrderPriceKind = OrderPriceKind.CURRENCY,
    ) -> OrderSnapshot:
        """Read a specific order and verify the corresponding returned identity."""
        require_uid(order_id, "order_id")
        if not isinstance(id_kind, OrderIdKind):
            raise ValueError("id_kind must be an OrderIdKind")
        if not isinstance(price_kind, OrderPriceKind):
            raise ValueError("price_kind must be an OrderPriceKind")
        with self._client.client_factory(self._client.settings.token) as services:
            response = self._client._call_with_retry(
                lambda: services.order_reads.get_order_state(
                    account_id=self.account_id, order_id=order_id,
                    id_kind=int(id_kind), price_kind=int(price_kind)))
        result = map_order(response, self.account_id, requested_price_kind=price_kind)
        returned = result.exchange_order_id if id_kind is OrderIdKind.EXCHANGE else result.request_id
        if returned != order_id:
            raise ValueError("GetOrderState returned a different order identity")
        return result

    def get_active_stop_orders(self) -> tuple[StopOrderSnapshot, ...]:
        """Read active stop orders, without time filters."""
        with self._client.client_factory(self._client.settings.token) as services:
            response = self._client._call_with_retry(
                lambda: services.order_reads.get_active_stop_orders(account_id=self.account_id))
        return map_stop_orders(response.stop_orders, self.account_id)
