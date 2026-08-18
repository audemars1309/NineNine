"""Evaluation runner.

Executes a benchmark against a variant by driving the SAME orchestrator with
different PipelineOptions — so ablations are real (the pipeline with components
toggled), never re-implemented. Records per-question results and aggregates.
"""

from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from app.models.evaluation import EvaluationResult, EvaluationRun
from app.services.chat_service import build_orchestrator
from app.services.evaluation.benchmarks import benchmark_questions
from app.services.models_registry import get_all_models
from app.services.orchestrator import PipelineOptions

# Standard RAG uses a fixed mid model; Direct LLM uses the strongest model.
_STANDARD = dict(
    cache_enabled=False, retrieval_enabled=True, adaptive_enabled=False,
    compression_enabled=False, routing_enabled=False, verification_enabled=False,
    escalation_enabled=False,
)

VARIANTS: dict[str, dict] = {
    "direct_llm": {
        "name": "Direct LLM", "category": "baseline", "forced_tier": "large",
        "options": dict(cache_enabled=False, retrieval_enabled=False, adaptive_enabled=False,
                        compression_enabled=False, routing_enabled=False,
                        verification_enabled=False, escalation_enabled=False),
    },
    "standard_rag": {"name": "Standard RAG", "category": "baseline", "forced_tier": "medium",
                     "options": {**_STANDARD}},
    "rag_cache": {"name": "RAG + Cache", "category": "ablation", "forced_tier": "medium",
                  "options": {**_STANDARD, "cache_enabled": True}},
    "rag_adaptive": {"name": "RAG + Adaptive Retrieval", "category": "ablation", "forced_tier": "medium",
                     "options": {**_STANDARD, "adaptive_enabled": True}},
    "rag_compression": {"name": "RAG + Compression", "category": "ablation", "forced_tier": "medium",
                        "options": {**_STANDARD, "compression_enabled": True}},
    "rag_routing": {"name": "RAG + Model Routing", "category": "ablation", "forced_tier": None,
                    "options": {**_STANDARD, "routing_enabled": True}},
    "rag_verification": {"name": "RAG + Verification", "category": "ablation", "forced_tier": "medium",
                         "options": {**_STANDARD, "verification_enabled": True, "escalation_enabled": True}},
    "full_ninenine": {"name": "Full NineNine", "category": "system", "forced_tier": None,
                      "options": dict(cache_enabled=True, retrieval_enabled=True, adaptive_enabled=True,
                                      compression_enabled=True, routing_enabled=True,
                                      verification_enabled=True, escalation_enabled=True)},
}


def list_variants() -> list[dict]:
    return [
        {"key": k, "name": v["name"], "category": v["category"]} for k, v in VARIANTS.items()
    ]


class EvaluationRunner:
    def __init__(self, session: Session) -> None:
        self._session = session

    def _forced_model_name(self, tier: str | None) -> str | None:
        if not tier:
            return None
        for m in get_all_models(self._session):
            if m.enabled and m.tier == tier:
                return m.model_name
        return None

    def run(
        self,
        *,
        user_id: uuid.UUID,
        kb_id: uuid.UUID,
        name: str,
        variant: str,
        benchmark: str,
        forced_model: str | None = None,
    ) -> EvaluationRun:
        if variant == "model":
            if not forced_model:
                raise ValueError("A model must be specified for a model comparison run.")
            opts = PipelineOptions(
                cache_enabled=False, retrieval_enabled=True, adaptive_enabled=True,
                compression_enabled=True, routing_enabled=False,
                verification_enabled=True, escalation_enabled=False, forced_model=forced_model,
                adaptive_pipeline=False,
            )
        else:
            spec = VARIANTS.get(variant)
            if not spec:
                raise ValueError(f"Unknown variant: {variant}")
            forced_model = self._forced_model_name(spec["forced_tier"])
            # Ablations must execute exactly the toggled stages, so the per-query
            # fast path (which can skip compression) is disabled for evaluation.
            opts = PipelineOptions(
                **spec["options"], forced_model=forced_model, adaptive_pipeline=False
            )

        run = EvaluationRun(
            user_id=user_id, knowledge_base_id=kb_id, name=name, variant=variant,
            benchmark=benchmark, forced_model=forced_model, status="running",
        )
        self._session.add(run)
        self._session.flush()

        orchestrator = build_orchestrator(self._session)
        results: list[EvaluationResult] = []
        for category, question in benchmark_questions(benchmark):
            final = None
            for event in orchestrator.stream(
                kb_id=kb_id, query=question, options=opts, user_id=user_id, source="eval"
            ):
                if event.get("event_type") == "final":
                    final = event
            if final is None:
                continue
            a = final["analysis"]
            result = EvaluationResult(
                run_id=run.id, category=category, question=question, answer=final["answer"],
                model=a["llm"]["model"],
                prompt_tokens=a["llm"]["prompt_tokens"],
                completion_tokens=a["llm"]["completion_tokens"],
                total_tokens=a["llm"]["total_tokens"],
                cost_usd=a["cost"]["actual_usd"], baseline_cost_usd=a["cost"]["baseline_usd"],
                latency_ms=a["latency_ms"],
                grounding_score=a["grounding"].get("score"),
                citation_coverage=a["grounding"].get("citation_coverage"),
                retrieval_confidence=a.get("retrieval", {}).get("confidence"),
                cache_hit=a["cache"]["hit"], escalated=a["escalation"]["occurred"],
            )
            self._session.add(result)
            results.append(result)

        run.total_questions = len(results)
        run.aggregates = self._aggregate(results)
        run.status = "completed"
        self._session.flush()
        return run

    @staticmethod
    def _aggregate(results: list[EvaluationResult]) -> dict:
        if not results:
            return {"note": "no results"}
        n = len(results)

        def mean(vals: list[float]) -> float:
            return round(sum(vals) / len(vals), 6) if vals else 0.0

        groundings = [r.grounding_score for r in results if r.grounding_score is not None]
        coverages = [r.citation_coverage for r in results if r.citation_coverage is not None]
        return {
            "questions": n,
            "avg_cost_usd": mean([r.cost_usd for r in results]),
            "avg_baseline_usd": mean([r.baseline_cost_usd for r in results]),
            "total_cost_usd": round(sum(r.cost_usd for r in results), 6),
            "total_baseline_usd": round(sum(r.baseline_cost_usd for r in results), 6),
            "avg_total_tokens": mean([float(r.total_tokens) for r in results]),
            "avg_latency_ms": round(mean([float(r.latency_ms) for r in results])),
            "avg_grounding": round(sum(groundings) / len(groundings), 4) if groundings else None,
            "avg_citation_coverage": round(sum(coverages) / len(coverages), 4) if coverages else None,
            "cache_hit_rate": round(sum(1 for r in results if r.cache_hit) / n, 3),
            "escalation_rate": round(sum(1 for r in results if r.escalated) / n, 3),
            "accuracy": None,  # unavailable: no labeled ground truth
        }
