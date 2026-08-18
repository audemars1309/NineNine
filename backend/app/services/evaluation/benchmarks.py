"""Built-in benchmark question sets.

These are unlabeled question sets spanning the required categories. They measure
what is measurable without ground truth — grounding, citation coverage, cost,
tokens, latency, cache, escalation, retrieval confidence. Answer *accuracy*
requires labeled data and is reported as unavailable; grounding is the quality
proxy. Run a benchmark against any knowledge base.
"""

from __future__ import annotations

# category -> questions. Kept small so a full ablation sweep stays fast.
_SUPPORT_QUESTIONS: dict[str, list[str]] = {
    "simple_factual": [
        "What is the refund period?",
        "How long is the warranty?",
    ],
    "multi_hop": [
        "If I buy electronics and they break, what are my refund and warranty options?",
    ],
    "multi_document": [
        "Summarize the refund, warranty, and shipping policies.",
    ],
    "ambiguous": [
        "What about returns?",
    ],
    "unanswerable": [
        "What is the CEO's home address?",
    ],
    "contradictory": [
        "Is shipping always free regardless of order value?",
    ],
    "long_context": [
        "Explain every policy that applies when returning a defective electronic item "
        "purchased with express shipping, including timeframes and conditions.",
    ],
    "repeated": [
        "What is the refund period?",
        "What is the refund period?",
    ],
}

BENCHMARKS: dict[str, dict] = {
    "support_policies": {
        "name": "Support Policies",
        "description": "General policy Q&A across all required categories.",
        "categories": _SUPPORT_QUESTIONS,
    },
}


def list_benchmarks() -> list[dict]:
    return [
        {
            "key": key,
            "name": b["name"],
            "description": b["description"],
            "categories": list(b["categories"].keys()),
            "total_questions": sum(len(q) for q in b["categories"].values()),
        }
        for key, b in BENCHMARKS.items()
    ]


def benchmark_questions(key: str) -> list[tuple[str, str]]:
    """Return (category, question) pairs for a benchmark key."""
    b = BENCHMARKS.get(key)
    if not b:
        return []
    return [(cat, q) for cat, questions in b["categories"].items() for q in questions]
