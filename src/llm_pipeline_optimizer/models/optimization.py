"""Optimization result and reporting data models."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class OptimizationSuggestion(BaseModel):
    """A single actionable optimization suggestion."""

    suggestion_id: str = Field(default_factory=lambda: str(uuid.uuid4())[:8])
    title: str = Field(..., description="Short title of the suggestion")
    description: str = Field(..., description="Detailed explanation")
    impact: str = Field(
        default="medium", description="Expected impact: high, medium, or low"
    )
    category: str = Field(
        default="rewriting",
        description="Category: indexing, rewriting, partitioning, caching, materialization",
    )
    before_snippet: Optional[str] = Field(None, description="Original SQL fragment")
    after_snippet: Optional[str] = Field(None, description="Optimized SQL fragment")
    estimated_improvement_pct: Optional[float] = Field(
        None, ge=0.0, le=100.0, description="Estimated improvement percentage"
    )

    @property
    def is_high_impact(self) -> bool:
        """Return True if this is a high-impact suggestion."""
        return self.impact == "high"


class OptimizedQuery(BaseModel):
    """An optimized version of the original query with explanation."""

    original_sql: str = Field(default="", description="Original SQL query")
    optimized_sql: str = Field(..., description="The optimized SQL query")
    explanation: str = Field(..., description="Explanation of what was changed and why")
    changes_made: List[str] = Field(
        default_factory=list, description="List of specific changes applied"
    )
    confidence_score: float = Field(
        default=0.8, ge=0.0, le=1.0, description="Optimizer confidence 0-1"
    )

    @property
    def was_modified(self) -> bool:
        """Return True if the optimized SQL differs from the original."""
        return self.optimized_sql.strip() != self.original_sql.strip()


class BenchmarkResult(BaseModel):
    """Execution timing results from DuckDB benchmarking."""

    query_label: str
    runs: int
    min_ms: float
    max_ms: float
    avg_ms: float
    median_ms: float
    rows_returned: int = 0

    @property
    def variance_ms(self) -> float:
        """Approximate variance between min and max."""
        return self.max_ms - self.min_ms


class OptimizationReport(BaseModel):
    """Complete optimization report for a single query."""

    report_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    query_id: str
    timestamp: str = Field(default_factory=lambda: datetime.utcnow().isoformat() + "Z")

    # Analysis section
    analysis_summary: str = ""
    anti_patterns_found: List[str] = Field(default_factory=list)
    complexity_score: float = Field(default=0.0, ge=0.0, le=100.0)

    # Optimization results
    suggestions: List[OptimizationSuggestion] = Field(default_factory=list)
    optimized_query: Optional[OptimizedQuery] = None

    # Benchmarks (populated when benchmarking is enabled)
    original_benchmark: Optional[BenchmarkResult] = None
    optimized_benchmark: Optional[BenchmarkResult] = None

    # Processing metadata
    model_used: str = ""
    processing_time_ms: float = 0.0
    token_usage: Dict[str, int] = Field(default_factory=dict)

    @property
    def speedup_factor(self) -> Optional[float]:
        """Calculate speedup factor if both benchmarks are available."""
        if (
            self.original_benchmark
            and self.optimized_benchmark
            and self.optimized_benchmark.avg_ms > 0
        ):
            return self.original_benchmark.avg_ms / self.optimized_benchmark.avg_ms
        return None

    @property
    def high_impact_count(self) -> int:
        """Count suggestions rated as high impact."""
        return sum(1 for s in self.suggestions if s.impact == "high")

    @property
    def total_suggestions(self) -> int:
        """Total number of suggestions provided."""
        return len(self.suggestions)

    @property
    def has_optimized_query(self) -> bool:
        """Return True if an optimized query was generated."""
        return self.optimized_query is not None

    def to_summary_dict(self) -> Dict[str, Any]:
        """Return a concise summary dictionary."""
        return {
            "report_id": self.report_id,
            "query_id": self.query_id,
            "timestamp": self.timestamp,
            "analysis_summary": self.analysis_summary,
            "anti_patterns_found": self.anti_patterns_found,
            "suggestion_count": self.total_suggestions,
            "high_impact_count": self.high_impact_count,
            "has_optimized_query": self.has_optimized_query,
            "speedup_factor": self.speedup_factor,
            "processing_time_ms": self.processing_time_ms,
            "model_used": self.model_used,
        }
