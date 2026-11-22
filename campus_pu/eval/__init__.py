"""CAMPUS.PU evaluation: the benchmark, the metrics and the runner."""

from .benchmark import BenchmarkQuestion, load_benchmark
from .metrics import (
    Metrics,
    answer_keyword_recall,
    citation_accuracy,
    refusal_accuracy,
)
from .runner import EvalReport, run_benchmark

__all__ = [
    "BenchmarkQuestion",
    "EvalReport",
    "Metrics",
    "answer_keyword_recall",
    "citation_accuracy",
    "load_benchmark",
    "refusal_accuracy",
    "run_benchmark",
]
