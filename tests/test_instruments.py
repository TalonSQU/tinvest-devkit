from types import SimpleNamespace

import pytest
from t_tech.invest import InstrumentIdType, Quotation

from tinvest_devkit.client import (
    InstrumentResolutionError,
    TInvestReadClient,
)
from tinvest_devkit.config import Settings
from tinvest_devkit.mapper import map_instrument, map_instrument_candidate


def sdk_instrument(
    uid="uid-1",
    ticker="SBER",
    class_code="TQBR",
):
    return SimpleNamespace(
        uid=uid,
        ticker=ticker,
        figi="BBG000000001",
        class_code=class_code,
        instrument_type="share",
        name="Sberbank",
        lot=10,
        currency="rub",
        min_price_increment=Quotation(units=0, nano=10_000_000),
        api_trade_available_flag=True,
        position_uid="position-1",
    )


class FakeInstrumentsService:
    def __init__(self, *, instruments=(), instrument=None):
        self.instruments = list(instruments)
        self.instrument = instrument
        self.find_requests = []
        self.get_requests = []

    def find_instrument(self, **kwargs):
        self.find_requests.append(kwargs)
        return SimpleNamespace(instruments=self.instruments)

    def get_instrument_by(self, **kwargs):
        self.get_requests.append(kwargs)
        return SimpleNamespace(instrument=self.instrument)


class FakeSdkClient:
    def __init__(self, token, service):
        self.instruments = service

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def client_for(service):
    return TInvestReadClient(
        Settings(token="synthetic", account_id=None),
        client_factory=lambda token: FakeSdkClient(token, service),
    )


def test_map_instrument_preserves_uid_lot_currency_and_tick():
    instrument = map_instrument(sdk_instrument())

    assert instrument.uid == "uid-1"
    assert instrument.lot == 10
    assert instrument.currency == "rub"
    assert str(instrument.min_price_increment) == "0.01"
    assert instrument.api_trade_available is True


def test_map_instrument_rejects_missing_uid():
    with pytest.raises(ValueError, match="canonical UID"):
        map_instrument(sdk_instrument(uid=""))


def test_get_instrument_requests_uid_and_checks_response_identity():
    service = FakeInstrumentsService(instrument=sdk_instrument())
    instrument = client_for(service).get_instrument("uid-1")

    assert instrument.uid == "uid-1"
    assert service.get_requests == [{
        "id_type": InstrumentIdType.INSTRUMENT_ID_TYPE_UID,
        "id": "uid-1",
    }]


def test_get_instrument_rejects_mismatched_uid():
    service = FakeInstrumentsService(instrument=sdk_instrument(uid="other"))

    with pytest.raises(InstrumentResolutionError, match="different instrument UID"):
        client_for(service).get_instrument("uid-1")


def test_resolve_instrument_requires_unique_ticker_and_class():
    service = FakeInstrumentsService(instruments=[
        sdk_instrument(uid="ru", class_code="TQBR"),
        sdk_instrument(uid="us", class_code="SPBXM"),
    ], instrument=sdk_instrument(uid="ru", class_code="TQBR"))

    with pytest.raises(InstrumentResolutionError, match="ambiguous") as error:
        client_for(service).resolve_instrument(" sber ")
    assert service.get_requests == []

    assert {item.class_code for item in error.value.candidates} == {"TQBR", "SPBXM"}
    selected = client_for(service).resolve_instrument("SBER", class_code="TQBR")
    assert selected.uid == "ru"
    assert service.find_requests[0] == {"query": "sber"}
    assert len(service.get_requests) == 1


def test_resolve_instrument_rejects_no_exact_ticker_match():
    service = FakeInstrumentsService(instruments=[sdk_instrument(ticker="SBERP")])

    with pytest.raises(InstrumentResolutionError, match="No T-Invest instrument"):
        client_for(service).resolve_instrument("SBER")


def test_resolve_instrument_requires_nonempty_ticker():
    service = FakeInstrumentsService()

    with pytest.raises(ValueError, match="ticker is required"):
        client_for(service).resolve_instrument("  ")


def test_resolve_instrument_collapses_identical_duplicates():
    service = FakeInstrumentsService(instruments=[
        sdk_instrument(), sdk_instrument(), sdk_instrument(ticker="OTHER"),
    ], instrument=sdk_instrument())
    assert client_for(service).resolve_instrument(" sber ", class_code="tqbr").uid == "uid-1"


def test_resolve_instrument_rejects_conflict_even_if_last_matches_first():
    first = sdk_instrument()
    conflict = sdk_instrument()
    conflict.lot = 20
    service = FakeInstrumentsService(instruments=[first, conflict, sdk_instrument()])
    with pytest.raises(InstrumentResolutionError, match="conflicting metadata"):
        client_for(service).resolve_instrument("SBER")


def test_resolve_instrument_preserves_invalid_record_precedence():
    conflict = sdk_instrument()
    conflict.lot = 20
    service = FakeInstrumentsService(instruments=[
        sdk_instrument(), conflict, sdk_instrument(uid=""),
    ])
    with pytest.raises(ValueError, match="canonical UID"):
        client_for(service).resolve_instrument("SBER")


def test_resolve_instrument_sorts_unique_ambiguous_candidates():
    service = FakeInstrumentsService(instruments=[
        sdk_instrument(uid="z"), sdk_instrument(uid="b", class_code="SPBXM"),
        sdk_instrument(uid="a"), sdk_instrument(uid="z"),
    ])
    with pytest.raises(InstrumentResolutionError, match="ambiguous") as error:
        client_for(service).resolve_instrument("SBER")
    assert [item.uid for item in error.value.candidates] == ["b", "a", "z"]


def test_resolve_instrument_large_unique_set_maps_once(monkeypatch):
    from tinvest_devkit import client as client_module

    calls = []
    original = client_module.map_instrument_candidate

    def counted(value):
        calls.append(value.uid)
        return original(value)

    monkeypatch.setattr(client_module, "map_instrument_candidate", counted)
    instruments = [sdk_instrument(uid=f"uid-{i:04d}") for i in range(1000)]
    with pytest.raises(InstrumentResolutionError, match="ambiguous") as error:
        client_for(FakeInstrumentsService(instruments=instruments)).resolve_instrument("SBER")
    assert len(error.value.candidates) == 1000
    assert calls == [value.uid for value in instruments]


def test_resolve_instrument_matches_baseline_on_synthetic_cases():
    from itertools import product

    def baseline(values):
        matches = [map_instrument_candidate(value) for value in values]
        by_uid = {value.uid: value for value in matches}
        if any(previous != current for uid, current in by_uid.items()
               for previous in matches if previous.uid == uid):
            return ("conflict", ())
        if not by_uid:
            return ("missing", ())
        if len(by_uid) > 1:
            return ("ambiguous", tuple(sorted(by_uid.values(),
                    key=lambda item: (item.class_code, item.uid))))
        return ("unique", tuple(by_uid))

    def current(values):
        try:
            full = values[-1] if values else None
            return ("unique", (client_for(FakeInstrumentsService(
                instruments=values, instrument=full)).resolve_instrument("SBER").uid,))
        except InstrumentResolutionError as error:
            if "conflicting metadata" in str(error):
                return ("conflict", ())
            if "ambiguous" in str(error):
                return ("ambiguous", error.candidates)
            return ("missing", ())

    first = sdk_instrument()
    conflict = sdk_instrument()
    conflict.lot = 20
    second = sdk_instrument(uid="uid-2")
    for size in range(5):
        for values in product((first, conflict, second), repeat=size):
            assert current(values) == baseline(values)


def test_resolve_instrument_short_does_not_invent_full_metadata():
    short = sdk_instrument()
    del short.currency
    del short.min_price_increment
    full = sdk_instrument()
    full.currency = "usd"
    full.min_price_increment = Quotation(units=0, nano=100_000_000)
    service = FakeInstrumentsService(instruments=[short], instrument=full)
    result = client_for(service).resolve_instrument("SBER")
    assert result.currency == "usd"
    assert str(result.min_price_increment) == "0.1"
    assert len(service.find_requests) == len(service.get_requests) == 1


@pytest.mark.parametrize("full", [
    sdk_instrument(uid="different"),
    sdk_instrument(ticker="OTHER"),
    sdk_instrument(class_code="OTHER"),
    None,
])
def test_resolution_rejects_mismatched_full_card(full):
    service = FakeInstrumentsService(instruments=[sdk_instrument()], instrument=full)
    with pytest.raises(InstrumentResolutionError):
        client_for(service).resolve_instrument("SBER")
    assert len(service.get_requests) == 1
