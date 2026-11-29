"""Research gate: agent influence can only subtract from a proposal."""

from __future__ import annotations

from .wire import ResearchDossier, TradeProposal


def research_gate(proposal: TradeProposal, dossier: ResearchDossier) -> TradeProposal | None:
    """Return the proposal unchanged on a ``pass`` dossier, otherwise ``None``.

    The dossier can veto a deterministic proposal but can never change its
    instrument, side, levels, or size. A dossier for a different setup is an
    integrity error, not a veto.
    """
    if (
        proposal.dossier_id != dossier.dossier_id
        or proposal.signal_id != dossier.signal_id
        or proposal.setup_id != dossier.setup_id
        or proposal.instrument != dossier.instrument
    ):
        raise ValueError("dossier does not belong to this proposal")
    if dossier.completed_at_ts > proposal.valid_from_ts:
        raise ValueError("dossier completed after the proposal became valid")
    return proposal if dossier.disposition == "pass" else None
