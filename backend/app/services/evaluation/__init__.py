"""Evaluation lab: benchmarks, variant/ablation configs, and the run engine."""

from app.services.evaluation.benchmarks import BENCHMARKS, list_benchmarks
from app.services.evaluation.runner import VARIANTS, EvaluationRunner, list_variants

__all__ = ["BENCHMARKS", "list_benchmarks", "VARIANTS", "EvaluationRunner", "list_variants"]
