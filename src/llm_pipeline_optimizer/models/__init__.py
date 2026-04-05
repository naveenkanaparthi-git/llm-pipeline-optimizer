"""Data models for LLM Pipeline Optimizer."""

__version__ = "0.1.0"

from .optimization import (
    BenchmarkResult,
    OptimizationReport,
    OptimizationSuggestion,
    OptimizedQuery,
)
from .query import (
    AntiPattern,
    QueryAnalysis,
    QueryComplexity,
    QueryDialect,
    SlowQueryInput,
)

__all__ = [
    "AntiPattern",
    "QueryAnalysis",
    "QueryComplexity",
    "QueryDialect",
    "SlowQueryInput",
    "BenchmarkResult",
    "OptimizationReport",
    "OptimizationSuggestion",
    "OptimizedQuery",
]
