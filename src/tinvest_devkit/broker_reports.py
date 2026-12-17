"""Read existing broker report tasks without generating or polling new tasks."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Callable

from t_tech.invest.grpc import operations_pb2

from tinvest_devkit.catalog import require_uid
from tinvest_devkit.mapper import money_value_to_decimal, quotation_to_decimal
from tinvest_devkit.order_reads import OrderMoney

DEFAULT_MAX_REPORT_PAGES = 100
DEFAULT_MAX_REPORT_ROWS = 100_000


class BrokerReportError(ValueError):
    """Report identity, pagination or wire contract could not be verified."""


@dataclass(frozen=True)
class ReportTime:
    """Exact protobuf UTC timestamp, including sub-microsecond precision."""
    seconds: int
    nanos: int


@dataclass(frozen=True)
class BrokerReportRow:
    trade_id: str
    order_id: str
    figi: str
    execute_sign: str
    trade_datetime: ReportTime | None
    exchange: str
    class_code: str
    direction: str
    name: str
    ticker: str
    price: OrderMoney | None
    quantity: int
    order_amount: OrderMoney | None
    aci_value: Decimal | None
    total_order_amount: OrderMoney | None
    broker_commission: OrderMoney | None
    exchange_commission: OrderMoney | None
    exchange_clearing_commission: OrderMoney | None
    repo_rate: Decimal | None
    party: str
    clear_value_date: ReportTime | None
    sec_value_date: ReportTime | None
    broker_status: str
    separate_agreement_type: str
    separate_agreement_number: str
    separate_agreement_date: str
    delivery_type: str


@dataclass(frozen=True)
class BrokerReportPage:
    task_id: str
    page: int
    reported_items_count: int
    reported_pages_count: int
    rows: tuple[BrokerReportRow, ...]


@dataclass(frozen=True)
class BrokerReportSnapshot:
    """Provider-count-checked report, not proof of account or ledger coverage."""
    task_id: str
    reported_items_count: int
    reported_pages_count: int
    pages_read: int
    rows: tuple[BrokerReportRow, ...]


def validate_page(task_id: str, page: int) -> None:
    require_uid(task_id, "task_id")
    if type(page) is not int or not 0 <= page <= 2_147_483_647:
        raise ValueError("page must be a non-negative int32")


def _money(row, name):
    if not row.HasField(name):
        return None
    value = getattr(row, name)
    return OrderMoney(money_value_to_decimal(value), value.currency)


def _quotation(row, name):
    return quotation_to_decimal(getattr(row, name)) if row.HasField(name) else None


def _time(row, name):
    if not row.HasField(name):
        return None
    value = getattr(row, name)
    if not -62135596800 <= value.seconds <= 253402300799 or not 0 <= value.nanos < 1_000_000_000:
        raise BrokerReportError("invalid report timestamp")
    return ReportTime(value.seconds, value.nanos)


def _row(value):
    return BrokerReportRow(
        value.trade_id, value.order_id, value.figi, value.execute_sign,
        _time(value, "trade_datetime"), value.exchange, value.class_code,
        value.direction, value.name, value.ticker, _money(value, "price"),
        value.quantity, _money(value, "order_amount"), _quotation(value, "aci_value"),
        _money(value, "total_order_amount"), _money(value, "broker_commission"),
        _money(value, "exchange_commission"), _money(value, "exchange_clearing_commission"),
        _quotation(value, "repo_rate"), value.party, _time(value, "clear_value_date"),
        _time(value, "sec_value_date"), value.broker_status, value.separate_agreement_type,
        value.separate_agreement_number, value.separate_agreement_date, value.delivery_type,
    )


def map_report_page(response, task_id: str, page: int, *, max_rows: int) -> BrokerReportPage:
    validate_page(task_id, page)
    if not isinstance(response, operations_pb2.BrokerReportResponse):
        raise BrokerReportError("wire report response required")
    if response.WhichOneof("payload") != "get_broker_report_response":
        raise BrokerReportError("unexpected broker report response variant")
    report = response.get_broker_report_response
    if report.task_id != task_id or report.page != page:
        raise BrokerReportError("report task or page identity mismatch")
    if not 0 <= len(report.broker_report) <= report.itemsCount <= max_rows:
        raise BrokerReportError("report row count exceeds declared total or local budget")
    if report.pagesCount < 0:
        raise BrokerReportError("invalid reported page count")
    return BrokerReportPage(task_id, page, report.itemsCount, report.pagesCount,
                            tuple(_row(row) for row in report.broker_report))


def validate_budget(value: int, name: str, maximum: int) -> None:
    if type(value) is not int or not 1 <= value <= maximum:
        raise ValueError(f"{name} must be a positive integer no greater than {maximum}")


def collect_report(fetch: Callable[[int], BrokerReportPage], task_id: str, *,
                   max_pages: int, max_rows: int) -> BrokerReportSnapshot:
    """Zero-based responses only; accept count/last-index ambiguity only if
    exact item total and contiguous page sequence agree. Never deduplicate rows.
    """
    validate_page(task_id, 0)
    validate_budget(max_pages, "max_pages", DEFAULT_MAX_REPORT_PAGES)
    validate_budget(max_rows, "max_rows", DEFAULT_MAX_REPORT_ROWS)
    rows = []
    counts = None
    for page in range(max_pages):
        result = fetch(page)
        if result.task_id != task_id or result.page != page:
            raise BrokerReportError("report task or page identity mismatch")
        current = (result.reported_items_count, result.reported_pages_count)
        if counts is None:
            counts = current
        elif counts != current:
            raise BrokerReportError("report totals changed between pages")
        total, declared = current
        if not 0 <= total <= max_rows or not 0 <= declared <= max_pages:
            raise BrokerReportError("report exceeds local budget")
        if not result.rows and (total != 0 or page != 0):
            raise BrokerReportError("unexpected empty report page")
        rows.extend(result.rows)
        if len(rows) > total:
            raise BrokerReportError("report contains more rows than declared")
        if len(rows) == total:
            if declared not in (page, page + 1):
                raise BrokerReportError("report item and page totals disagree")
            return BrokerReportSnapshot(task_id, total, declared, page + 1, tuple(rows))
        if page >= declared:
            raise BrokerReportError("report ended before declared item total")
    raise BrokerReportError("report page budget exhausted")
