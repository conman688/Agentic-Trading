import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from pydantic import ValidationError
from trading_contracts import (
    MAX_WIRE_BYTES,
    MarketBar,
    TradeProposal,
    canonical_wire,
    parse_wire,
    wire_sha256,
)

from .conftest import build_all, rebuild

MODELS = sorted(build_all())


def test_eight_contracts(valid):
    assert len(valid) == 8


@pytest.mark.parametrize("name", MODELS)
def test_canonical_round_trip(valid, name):
    model = valid[name]
    wire = canonical_wire(model)
    assert parse_wire(type(model), wire) == model
    assert canonical_wire(parse_wire(type(model), wire)) == wire
    assert json.loads(wire) == json.loads(json.dumps(json.loads(wire), sort_keys=True))
    assert len(wire_sha256(model)) == 64


@pytest.mark.parametrize("name", MODELS)
def test_extra_field_rejected(valid, name):
    body = json.loads(canonical_wire(valid[name]))
    body["unexpected"] = 1
    with pytest.raises(ValidationError):
        parse_wire(type(valid[name]), json.dumps(body).encode())


def test_wire_uses_utc_and_decimal_strings(valid):
    body = json.loads(canonical_wire(valid["MarketBar"]))
    assert body["bar_end_ts"] == "2026-11-02T21:00:00.000000Z"
    assert body["close"] == "100.123456789012"
    assert body["volume"] == "1234567"


def test_decimal_trailing_zeros_canonicalize(valid):
    bar = rebuild(valid["MarketBar"], high=Decimal("101.5000"))
    assert json.loads(canonical_wire(bar))["high"] == "101.5"
    assert wire_sha256(bar) == wire_sha256(valid["MarketBar"])


def bar_wire(valid, **changes) -> bytes:
    body = json.loads(canonical_wire(valid["MarketBar"]))
    body.update(changes)
    return json.dumps(body).encode()


@pytest.mark.parametrize("value", [
    "2026-11-02T22:00:00+01:00",
    "2026-11-02T21:00:00",
    "2026-11-02T21:00:00.0000001Z",
    "2026-11-02 21:00:00Z",
])
def test_non_utc_text_rejected(valid, value):
    with pytest.raises(ValidationError):
        parse_wire(MarketBar, bar_wire(valid, bar_end_ts=value))


def test_non_utc_datetime_rejected(valid):
    naive = datetime(2026, 11, 2, 21, 0)
    offset = datetime(2026, 11, 2, 22, 0, tzinfo=timezone(timedelta(hours=1)))
    for value in (naive, offset):
        with pytest.raises(ValidationError, match="UTC timestamp"):
            rebuild(valid["MarketBar"], bar_end_ts=value)


@pytest.mark.parametrize("value", [
    100.5, 100, "1e2", "NaN", "Infinity", "01.5", "+1", "1.0000000000001",
    "10000000000000000",
])
def test_bad_decimal_wire_rejected(valid, value):
    with pytest.raises(ValidationError):
        parse_wire(MarketBar, bar_wire(valid, close=value))


@pytest.mark.parametrize("value", [Decimal("NaN"), Decimal("Infinity"), 100.5])
def test_bad_decimal_python_rejected(valid, value):
    with pytest.raises(ValidationError):
        rebuild(valid["MarketBar"], close=value)


def test_duplicate_key_rejected(valid):
    wire = canonical_wire(valid["MarketBar"])
    duplicated = wire[:-1] + b',"close":"100"}'
    with pytest.raises(ValueError, match="duplicate JSON key"):
        parse_wire(MarketBar, duplicated)


@pytest.mark.parametrize("constant", ["NaN", "Infinity", "-Infinity"])
def test_json_constant_rejected(valid, constant):
    wire = canonical_wire(valid["MarketBar"])
    with pytest.raises(ValueError, match="invalid JSON constant"):
        parse_wire(MarketBar, wire[:-1] + f',"extra":{constant}}}'.encode())


def test_oversized_wire_rejected():
    with pytest.raises(ValueError, match="size limit"):
        parse_wire(MarketBar, b" " * (MAX_WIRE_BYTES + 1))


def test_models_are_frozen(valid):
    with pytest.raises(ValidationError):
        valid["TradeProposal"].quantity = Decimal("1000")


def test_broker_paper_requires_whole_shares(valid):
    with pytest.raises(ValidationError, match="whole US equity shares"):
        rebuild(valid["TradeProposal"], quantity=Decimal("10.5"))


def test_broker_paper_requires_dossier(valid):
    with pytest.raises(ValidationError, match="research gate"):
        rebuild(valid["TradeProposal"], dossier_id=None)


def crypto_proposal(valid, **changes) -> TradeProposal:
    btc = {"instrument_id": "alpaca:crypto:BTC-USD", "asset_class": "crypto_spot",
           "venue": "alpaca", "symbol": "BTC-USD", "quote_currency": "USD"}
    return rebuild(valid["TradeProposal"], asset_class="crypto_spot",
                   calendar_days_per_year=365, calendar_id="24x7", instrument=btc,
                   quantity=Decimal("0.015"), **changes)


def test_crypto_is_shadow_only(valid):
    with pytest.raises(ValidationError, match="whole US equity shares"):
        crypto_proposal(valid)
    shadow = crypto_proposal(valid, intent_mode="shadow_only", dossier_id=None)
    assert shadow.quantity == Decimal("0.015")


def test_annualization_must_match_asset_class(valid):
    with pytest.raises(ValidationError, match="annualization"):
        rebuild(valid["MarketBar"], calendar_days_per_year=365)


def test_proposal_slippage_bound(valid):
    with pytest.raises(ValidationError, match="slippage"):
        rebuild(valid["TradeProposal"], entry_limit=Decimal("100.26"))


def test_risk_audit_verdict_must_match_checks(valid):
    audit = valid["RiskAuditResult"]
    failing = tuple(c if c.code != "liquidity" else rebuild(c, passed=False)
                    for c in audit.checks)
    with pytest.raises(ValidationError, match="risk decision"):
        rebuild(audit, checks=failing)
    assert rebuild(audit, checks=failing, allowed=False).allowed is False
    with pytest.raises(ValidationError, match="mandated check"):
        rebuild(audit, checks=audit.checks[1:])


def test_bar_must_be_available_by_cutoff(valid):
    with pytest.raises(ValidationError, match="available at the cutoff"):
        rebuild(valid["MarketBar"], as_of_ts=valid["MarketBar"].source.available_at_ts
                - timedelta(microseconds=1))


RECEIPT_REJECTS = [
    ({"protection": "unknown"}, "unknown protection"),
    ({"protection": "flat"}, "flat requires"),
    ({"covered_stop_qty": Decimal("9")}, "exact stop quantity"),
    ({"protection": "simulated_stop"}, "broker-derived protection"),
    ({"asset_class": "crypto_spot", "calendar_days_per_year": 365}, "match artifact class"),
    ({"protection": "unprotected_alert", "position_qty": Decimal("0")}, "nonzero position"),
    ({"cumulative_entry_qty": Decimal("0")}, "positive cumulative entry"),
    ({"parent_order_id": None}, "parent ID"),
    ({"related_order_ids": ("order-tp", "order-stop")}, "unique and exclude"),
    ({"ledger": "shadow_det"}, "shadow receipts"),
]


@pytest.mark.parametrize(("changes", "message"), RECEIPT_REJECTS)
def test_receipt_protection_states_rejected(valid, changes, message):
    with pytest.raises(ValidationError, match=message):
        rebuild(valid["ExecutionReceipt"], **changes)


def test_receipt_protection_states_accepted(valid):
    receipt = valid["ExecutionReceipt"]
    rebuild(receipt, protection="unknown", covered_stop_qty=None)
    rebuild(receipt, protection="unprotected_alert", covered_stop_qty=Decimal("0"))
    rebuild(receipt, entry_state="canceled", protection="flat", position_qty=Decimal("0"),
            covered_stop_qty=Decimal("0"), cumulative_entry_qty=Decimal("0"))
    rebuild(receipt, ledger="shadow_agent", protection="simulated_stop",
            parent_order_id=None, related_order_ids=())
