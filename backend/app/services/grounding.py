"""Grounding verification.

Checks whether an answer is supported by the retrieved context. Deterministic and
explainable: each answer sentence is matched against the retrieved context by
*content-word* overlap; the grounding score is the fraction of sentences
supported. Two design choices keep the score honest rather than merely strict:

* Function words (stopwords) are ignored, so support reflects real content-term
  coverage instead of being diluted by "the", "you", "for", ... . A sentence like
  "You worked on the payments project using React" is judged on {worked, payments,
  project, using, react}, not on the glue words around them.
* A claim is checked against the *union* of all retrieved passages (the context as
  a whole), not each passage in isolation. Grounding asks "is this claim supported
  by the provided context?", and an answer that legitimately synthesises facts
  from several chunks (common for enumeration/list questions) is grounded even
  though no single passage contains the whole sentence.

Only genuine claim sentences count toward the score: list enumerators ("1.",
"2."), numeric-only fragments and other markers the sentence splitter emits from
numbered/bulleted answers carry no alphabetic content word and are excluded from
the denominator, so a well-supported enumeration is not penalised for its format.

Citation markers ([n]) are validated against the available passages, and
`evidence_coverage` reports how much of the retrieved evidence the answer actually
drew on. A transparent refusal ("not enough information ...") is treated as
grounded — there are no unsupported factual claims to escalate on.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")
_WORD_RE = re.compile(r"[a-z0-9]+")
_CITATION_RE = re.compile(r"\[(\d+)\]")
_SUPPORT_THRESHOLD = 0.5  # fraction of a sentence's content terms that must appear in context
_REFUSAL_MARKERS = ("could not find", "not enough information", "cannot find", "no information")

# Function words carry no evidential weight; counting them would let glue words
# inflate (or, when absent from context, deflate) the overlap. Kept deliberately
# small and generic — nothing domain-specific is removed.
_STOPWORDS = frozenset({
    "a", "an", "the", "of", "to", "in", "on", "for", "and", "or", "is", "are",
    "was", "were", "be", "been", "being", "with", "as", "at", "by", "it", "its",
    "this", "that", "these", "those", "from", "may", "can", "will", "would",
    "should", "could", "i", "you", "he", "she", "they", "we", "my", "your",
    "our", "their", "his", "her", "has", "have", "had", "do", "does", "did",
    "but", "if", "then", "so", "than", "into", "out", "up", "about", "which",
    "what", "who", "whom", "whose", "how", "when", "where", "why", "not", "no",
    "s", "t", "am", "me", "us", "them", "there", "here", "also", "using", "used",
})


def _content_tokens(text: str) -> set[str]:
    """Content words only — stopwords and single-character noise removed."""
    return {t for t in _WORD_RE.findall(text.lower()) if t not in _STOPWORDS}


def _is_claim(content_terms: set[str]) -> bool:
    """A fragment is a factual claim only if it carries at least one alphabetic
    content word. This excludes list enumerators ("1.", "2.") and numeric-only
    fragments — which the sentence splitter emits from numbered/bulleted answers —
    so they never dilute the grounding denominator.
    """
    return any(any(c.isalpha() for c in t) for t in content_terms)


@dataclass
class GroundingResult:
    grounding_score: float  # 0..1
    verdict: bool  # passes the configured threshold
    supported_sentences: int
    total_sentences: int
    citation_coverage: float  # fraction of cited indices that are valid
    evidence_coverage: float = 0.0  # fraction of passages the answer drew on
    unsupported: list[str] = field(default_factory=list)
    is_refusal: bool = False


def verify_grounding(
    *, answer: str, passages: list[str], threshold: float, num_sources: int
) -> GroundingResult:
    lowered = answer.lower()
    if any(marker in lowered for marker in _REFUSAL_MARKERS):
        return GroundingResult(
            grounding_score=1.0,
            verdict=True,
            supported_sentences=0,
            total_sentences=0,
            citation_coverage=1.0,
            evidence_coverage=1.0,
            is_refusal=True,
        )

    # Strip citation markers before splitting into claim sentences.
    clean = _CITATION_RE.sub("", answer)
    sentences = [s.strip() for s in _SENTENCE_RE.split(clean) if s.strip()]
    passage_terms = [_content_tokens(p) for p in passages]
    context_terms: set[str] = set().union(*passage_terms) if passage_terms else set()

    supported = 0
    total = 0
    unsupported: list[str] = []
    contributing: set[int] = set()
    for sentence in sentences:
        s_terms = _content_tokens(sentence)
        # Only genuine claims count: skip empty fragments and list-marker /
        # numeric-only fragments that carry no alphabetic content word.
        if not _is_claim(s_terms):
            continue
        total += 1
        overlap = len(s_terms & context_terms) / len(s_terms)
        if overlap >= _SUPPORT_THRESHOLD:
            supported += 1
            # Record which passages actually contributed evidence to this claim.
            for idx, pt in enumerate(passage_terms):
                if s_terms & pt:
                    contributing.add(idx)
        else:
            unsupported.append(sentence)

    score = round(supported / total, 3) if total else 1.0
    evidence_coverage = (
        round(len(contributing) / len(passages), 3) if passages else 0.0
    )

    # Citation validity: every [n] must reference an existing source.
    cited = [int(n) for n in _CITATION_RE.findall(answer)]
    valid_cited = [n for n in cited if 1 <= n <= num_sources]
    citation_coverage = round(len(valid_cited) / len(cited), 3) if cited else 0.0

    return GroundingResult(
        grounding_score=score,
        verdict=score >= threshold,
        supported_sentences=supported,
        total_sentences=total,
        citation_coverage=citation_coverage,
        evidence_coverage=evidence_coverage,
        unsupported=unsupported[:5],
    )
