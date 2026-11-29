import pytest
from hypothesis import given
from hypothesis import strategies as st
from trading_contracts import ResearchDossier, canonical_wire, parse_wire, research_gate

from .conftest import digest, rebuild

PROSE = st.text(min_size=1, max_size=400).filter(lambda text: text.strip())
TERMS = ("instrument", "side", "quantity", "entry_limit", "stop_trigger",
         "take_profit_limit", "reference_ask", "max_slippage_bps", "intent_mode", "account_id")


@given(bull=PROSE, bear=PROSE, invalidation=PROSE,
       disposition=st.sampled_from(["pass", "veto", "abstain"]))
def test_dossier_prose_cannot_alter_proposal(valid, bull, bear, invalidation, disposition):
    proposal = valid["TradeProposal"]
    before = canonical_wire(proposal)
    dossier = rebuild(valid["ResearchDossier"], bull_case=bull, bear_case=bear,
                      invalidation=invalidation, disposition=disposition)
    assert parse_wire(ResearchDossier, canonical_wire(dossier)) == dossier

    result = research_gate(proposal, dossier)

    assert canonical_wire(proposal) == before
    if disposition == "pass":
        assert result is proposal
        assert all(getattr(result, t) == getattr(proposal, t) for t in TERMS)
    else:
        assert result is None


@pytest.mark.parametrize("changes", [
    {"setup_id": digest("other-setup")},
    {"signal_id": digest("other-signal")},
    {"dossier_id": digest("other-dossier")},
])
def test_mismatched_dossier_is_an_error(valid, changes):
    with pytest.raises(ValueError, match="does not belong"):
        research_gate(valid["TradeProposal"], rebuild(valid["ResearchDossier"], **changes))


def test_late_dossier_is_an_error(valid):
    late = rebuild(valid["ResearchDossier"], completed_at_ts=valid["TradeProposal"].valid_from_ts
                   .replace(microsecond=1))
    with pytest.raises(ValueError, match="completed after"):
        research_gate(valid["TradeProposal"], late)
