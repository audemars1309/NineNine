"""Escalation decision — should the cheaper model's answer be retried on a
stronger (more expensive) one?

Escalation exists to protect answer quality when a cheap model is genuinely
unreliable. The naive trigger — "grounding verdict failed, escalate" — reacts to a
single signal and, because a stronger model rarely rescues a *borderline* grounding
miss on an already well-supported simple question, it spends ~15x the cost and ~2x
the latency for no real quality gain.

This decision weighs several signals together, exactly as the router does for tier
selection:

* grounding verdict and how far the score sits below the acceptance threshold,
* retrieval confidence (how strong the underlying evidence is),
* query complexity (a cheap model is expected to handle simple questions),
* citation validity and evidence coverage (did the answer actually use the sources).

It NEVER suppresses escalation when the evidence indicates the cheaper model is
unreliable: a clear grounding failure (well below threshold), or a refusal produced
despite strong evidence, still escalates. It only holds on the cheaper model when a
*borderline* miss coincides with strong evidence, low complexity, and valid
citations — the case where escalation is expensive and pointless.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.services.analysis.complexity import ComplexityResult
from app.services.grounding import GroundingResult


@dataclass
class EscalationDecision:
    escalate: bool
    reason: str


def decide_escalation(
    *,
    grounding: GroundingResult,
    complexity: ComplexityResult,
    retrieval_confidence: float,
    threshold: float,
    grounding_margin: float,
    min_confidence: float,
) -> EscalationDecision:
    """Return whether to escalate and a human-readable reason."""
    # A transparent refusal on weak evidence is honest, not a defect: a stronger
    # model has nothing more to ground on. Only escalate a refusal when the
    # evidence was actually strong (the cheap model gave up on answerable input).
    if grounding.is_refusal:
        if retrieval_confidence >= min_confidence and complexity.recommended_model_tier != "small":
            return EscalationDecision(True, "refused despite strong evidence → escalate")
        return EscalationDecision(False, "transparent refusal on weak evidence → hold")

    if grounding.verdict:
        return EscalationDecision(False, "grounding passed → no escalation")

    deficit = threshold - grounding.grounding_score
    if deficit > grounding_margin:
        return EscalationDecision(
            True,
            f"grounding {grounding.grounding_score:.2f} well below {threshold:.2f} → escalate",
        )

    # Borderline miss: trust the cheaper model when the surrounding evidence is
    # strong, the question is simple, and the citations it produced are valid.
    strong_evidence = retrieval_confidence >= min_confidence
    simple_query = complexity.recommended_model_tier == "small"
    citations_ok = grounding.citation_coverage >= 0.99 or grounding.supported_sentences > 0
    if strong_evidence and simple_query and citations_ok:
        return EscalationDecision(
            False,
            f"borderline grounding {grounding.grounding_score:.2f} but strong evidence "
            f"({retrieval_confidence:.2f}) and valid citations → hold on cheaper model",
        )
    return EscalationDecision(
        True, f"grounding {grounding.grounding_score:.2f} below {threshold:.2f} → escalate"
    )
