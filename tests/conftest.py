"""Shared pytest fixtures for LLM Pipeline Optimizer tests."""

from __future__ import annotations

import json
from typing import Any, Dict
from unittest.mock import MagicMock

import pytest

from llm_pipeline_optimizer.config import Config
from llm_pipeline_optimizer.core.analyzer import QueryAnalyzer
from llm_pipeline_optimizer.core.benchmarker import QueryBenchmarker
from llm_pipeline_optimizer.core.optimizer import PipelineOptimizer
from llm_pipeline_optimizer.models.optimization import (
    BenchmarkResult,
    OptimizationReport,
    OptimizationSuggestion,
    OptimizedQuery,
)
from llm_pipeline_optimizer.models.query import QueryDialect, SlowQueryInput

# ---------------------------------------------------------------------------
# Config fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def config() -> Config:
    """Return a test Config with a dummy API key."""
    return Config(
        anthropic_api_key="test-key-abc123",
        claude_model="claude-sonnet-4-6",
        max_tokens=1024,
        benchmark_runs=2,
    )


# ---------------------------------------------------------------------------
# Query fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def simple_query() -> SlowQueryInput:
    """A simple single-table query with SELECT *."""
    return SlowQueryInput(
        sql="SELECT * FROM orders WHERE status = 'pending'",
        dialect=QueryDialect.GENERIC,
    )


@pytest.fixture()
def complex_query() -> SlowQueryInput:
    """A multi-join query with several anti-patterns."""
    return SlowQueryInput(
        sql="""
        SELECT *
        FROM orders o
        JOIN customers c ON o.customer_id = c.id
        JOIN products p ON o.product_id = p.id
        JOIN categories cat ON p.category_id = cat.id
        WHERE YEAR(o.created_at) = 2024
          AND c.email LIKE '%@gmail.com'
          AND o.status NOT IN (SELECT status FROM cancelled_orders)
        ORDER BY o.created_at DESC
        """,
        dialect=QueryDialect.POSTGRES,
        avg_execution_ms=4500.0,
    )


@pytest.fixture()
def query_with_schema() -> SlowQueryInput:
    """A query that includes DDL schema context."""
    return SlowQueryInput(
        sql="SELECT customer_id, SUM(amount) FROM orders GROUP BY customer_id",
        dialect=QueryDialect.POSTGRES,
        schema_context=(
            "CREATE TABLE orders (id BIGINT, customer_id INT, amount NUMERIC, "
            "created_at TIMESTAMP);"
        ),
    )


@pytest.fixture()
def duckdb_query() -> SlowQueryInput:
    """A query compatible with DuckDB for benchmarking tests."""
    return SlowQueryInput(
        sql="SELECT id, amount FROM orders WHERE amount > 500",
        dialect=QueryDialect.DUCKDB,
    )


# ---------------------------------------------------------------------------
# Model fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def sample_suggestion() -> OptimizationSuggestion:
    """A sample high-impact optimization suggestion."""
    return OptimizationSuggestion(
        title="Add index on created_at",
        description="An index on orders.created_at will speed up range scans.",
        impact="high",
        category="indexing",
        before_snippet="-- no index",
        after_snippet="CREATE INDEX idx_orders_created_at ON orders (created_at);",
        estimated_improvement_pct=60.0,
    )


@pytest.fixture()
def sample_report(
    simple_query: SlowQueryInput, sample_suggestion: OptimizationSuggestion
) -> OptimizationReport:
    """A pre-built OptimizationReport for assertion tests."""
    return OptimizationReport(
        query_id=simple_query.query_id,
        analysis_summary="Query uses SELECT * — specify required columns.",
        anti_patterns_found=["select_star"],
        complexity_score=5.0,
        suggestions=[sample_suggestion],
        optimized_query=OptimizedQuery(
            original_sql=simple_query.sql,
            optimized_sql="SELECT id, status, amount FROM orders WHERE status = 'pending'",
            explanation="Replaced SELECT * with explicit column list.",
            changes_made=["Replaced SELECT * with column list"],
            confidence_score=0.92,
        ),
        model_used="claude-sonnet-4-6",
        processing_time_ms=850.0,
        token_usage={"input_tokens": 350, "output_tokens": 512},
    )


@pytest.fixture()
def benchmark_result() -> BenchmarkResult:
    """A sample benchmark timing result."""
    return BenchmarkResult(
        query_label="original",
        runs=3,
        min_ms=12.5,
        max_ms=18.3,
        avg_ms=15.1,
        median_ms=14.9,
        rows_returned=42,
    )


# ---------------------------------------------------------------------------
# Analyzer fixture
# ---------------------------------------------------------------------------


@pytest.fixture()
def analyzer() -> QueryAnalyzer:
    """A QueryAnalyzer instance."""
    return QueryAnalyzer()


# ---------------------------------------------------------------------------
# Benchmarker fixture
# ---------------------------------------------------------------------------


@pytest.fixture()
def benchmarker() -> QueryBenchmarker:
    """A DuckDB-backed QueryBenchmarker."""
    bm = QueryBenchmarker(memory_limit="256MB", threads=1)
    yield bm
    bm.close()


# ---------------------------------------------------------------------------
# Mocked Claude response fixture
# ---------------------------------------------------------------------------


@pytest.fixture()
def mock_claude_response() -> Dict[str, Any]:
    """The dict that a mocked Claude API call should return as JSON."""
    return {
        "analysis_summary": "Query uses SELECT * and a non-sargable predicate.",
        "anti_patterns_found": ["select_star", "non_sargable"],
        "complexity_score": 35.0,
        "suggestions": [
            {
                "title": "Replace SELECT *",
                "description": "Specify only needed columns to reduce I/O.",
                "impact": "high",
                "category": "rewriting",
                "before_snippet": "SELECT *",
                "after_snippet": "SELECT id, status, amount",
                "estimated_improvement_pct": 30.0,
            }
        ],
        "optimized_query": {
            "optimized_sql": "SELECT id, status FROM orders WHERE status = 'pending'",
            "explanation": "Replaced SELECT * with explicit columns.",
            "changes_made": ["Replaced SELECT * with column list"],
            "confidence_score": 0.9,
        },
    }


@pytest.fixture()
def mock_optimizer(
    config: Config, mock_claude_response: Dict[str, Any]
) -> PipelineOptimizer:
    """
    A PipelineOptimizer whose ClaudeService is mocked.

    The mock returns `mock_claude_response` instead of calling the real API.
    """
    optimizer = PipelineOptimizer(config, enable_benchmarking=False)
    optimizer.start_session()

    # Build a fake Anthropic SDK response object
    fake_usage = MagicMock()
    fake_usage.input_tokens = 400
    fake_usage.output_tokens = 300

    fake_content = MagicMock()
    fake_content.text = json.dumps(mock_claude_response)

    fake_response = MagicMock()
    fake_response.content = [fake_content]
    fake_response.usage = fake_usage

    fake_client = MagicMock()
    fake_client.messages.create.return_value = fake_response

    optimizer.claude_service._client = fake_client
    return optimizer
