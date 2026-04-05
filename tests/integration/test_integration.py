"""Integration tests — use mocked Claude API to avoid real network calls."""

from __future__ import annotations

import json
from typing import Any, Dict

import pytest

from llm_pipeline_optimizer.core.benchmarker import QueryBenchmarker
from llm_pipeline_optimizer.core.optimizer import PipelineOptimizer
from llm_pipeline_optimizer.models.optimization import OptimizationReport
from llm_pipeline_optimizer.models.query import SlowQueryInput
from llm_pipeline_optimizer.services.claude_service import ClaudeService

# ===========================================================================
# Full pipeline integration (mocked Claude)
# ===========================================================================


class TestPipelineIntegration:
    """Integration tests that wire up the full optimizer with a mocked API."""

    def test_optimize_simple_query(
        self,
        mock_optimizer: PipelineOptimizer,
        simple_query: SlowQueryInput,
    ) -> None:
        report = mock_optimizer.optimize(simple_query)
        assert isinstance(report, OptimizationReport)
        assert report.query_id == simple_query.query_id

    def test_report_has_suggestions(
        self,
        mock_optimizer: PipelineOptimizer,
        simple_query: SlowQueryInput,
    ) -> None:
        report = mock_optimizer.optimize(simple_query)
        assert report.total_suggestions >= 1

    def test_report_has_optimized_query(
        self,
        mock_optimizer: PipelineOptimizer,
        simple_query: SlowQueryInput,
    ) -> None:
        report = mock_optimizer.optimize(simple_query)
        assert report.has_optimized_query
        assert report.optimized_query.optimized_sql != ""

    def test_report_original_sql_backfilled(
        self,
        mock_optimizer: PipelineOptimizer,
        simple_query: SlowQueryInput,
    ) -> None:
        report = mock_optimizer.optimize(simple_query)
        assert report.optimized_query.original_sql == simple_query.sql

    def test_anti_patterns_populated(
        self,
        mock_optimizer: PipelineOptimizer,
        simple_query: SlowQueryInput,
    ) -> None:
        report = mock_optimizer.optimize(simple_query)
        assert len(report.anti_patterns_found) >= 1

    def test_token_usage_recorded(
        self,
        mock_optimizer: PipelineOptimizer,
        simple_query: SlowQueryInput,
    ) -> None:
        report = mock_optimizer.optimize(simple_query)
        assert report.token_usage.get("input_tokens", 0) > 0

    def test_batch_optimization(
        self,
        mock_optimizer: PipelineOptimizer,
        simple_query: SlowQueryInput,
        complex_query: SlowQueryInput,
    ) -> None:
        reports = mock_optimizer.optimize_batch([simple_query, complex_query])
        assert len(reports) == 2
        assert all(isinstance(r, OptimizationReport) for r in reports)

    def test_session_metrics_updated(
        self,
        mock_optimizer: PipelineOptimizer,
        simple_query: SlowQueryInput,
    ) -> None:
        mock_optimizer.optimize(simple_query)
        metrics = mock_optimizer.get_session_metrics()
        assert metrics["queries_processed"] >= 1

    def test_analyze_only_no_api(
        self,
        mock_optimizer: PipelineOptimizer,
        complex_query: SlowQueryInput,
    ) -> None:
        analysis = mock_optimizer.analyze_only(complex_query)
        assert analysis.join_count >= 3
        assert "select_star" in analysis.anti_patterns

    def test_high_impact_count_positive(
        self,
        mock_optimizer: PipelineOptimizer,
        simple_query: SlowQueryInput,
    ) -> None:
        report = mock_optimizer.optimize(simple_query)
        # mock_claude_response has 1 high-impact suggestion
        assert report.high_impact_count >= 1


# ===========================================================================
# ClaudeService JSON parsing
# ===========================================================================


class TestClaudeServiceParsing:
    """Test that ClaudeService correctly parses various JSON response formats."""

    @pytest.fixture()
    def service(self, config: Any) -> ClaudeService:
        return ClaudeService(config)

    def test_parse_valid_response(
        self, service: ClaudeService, mock_claude_response: Dict[str, Any]
    ) -> None:
        raw = json.dumps(mock_claude_response)
        report = service._parse_response(raw, query_id="q1")
        assert report.analysis_summary != ""
        assert len(report.suggestions) == 1
        assert report.optimized_query is not None

    def test_parse_markdown_wrapped(
        self, service: ClaudeService, mock_claude_response: Dict[str, Any]
    ) -> None:
        raw = "```json\n" + json.dumps(mock_claude_response) + "\n```"
        report = service._parse_response(raw, query_id="q1")
        assert report.analysis_summary != ""

    def test_parse_invalid_json(self, service: ClaudeService) -> None:
        report = service._parse_response("{invalid json}", query_id="q1")
        assert "parse error" in report.analysis_summary.lower()

    def test_parse_empty_suggestions(self, service: ClaudeService) -> None:
        raw = json.dumps(
            {
                "analysis_summary": "Clean query",
                "anti_patterns_found": [],
                "complexity_score": 5.0,
                "suggestions": [],
                "optimized_query": {
                    "optimized_sql": "SELECT id FROM t",
                    "explanation": "Already optimal",
                    "changes_made": [],
                    "confidence_score": 0.95,
                },
            }
        )
        report = service._parse_response(raw, query_id="q2")
        assert report.total_suggestions == 0
        assert report.has_optimized_query

    def test_parse_missing_optimized_query(self, service: ClaudeService) -> None:
        raw = json.dumps(
            {
                "analysis_summary": "Partial response",
                "anti_patterns_found": ["select_star"],
                "complexity_score": 20.0,
                "suggestions": [],
            }
        )
        report = service._parse_response(raw, query_id="q3")
        assert report.has_optimized_query is False


# ===========================================================================
# DuckDB Benchmarker integration
# ===========================================================================


class TestBenchmarkerIntegration:
    """Integration tests for the DuckDB benchmarker."""

    def test_benchmark_simple_select(self, benchmarker: QueryBenchmarker) -> None:
        result = benchmarker.benchmark_query("SELECT 1 AS x", runs=2)
        assert result is not None
        assert result.runs == 2
        assert result.avg_ms >= 0.0

    def test_benchmark_with_sample_data(self, benchmarker: QueryBenchmarker) -> None:
        benchmarker.generate_sample_data("bench_orders", rows=500)
        result = benchmarker.benchmark_query(
            "SELECT id, amount FROM bench_orders WHERE amount > 500", runs=2
        )
        assert result is not None
        assert result.rows_returned >= 0

    def test_compare_queries_returns_two_results(
        self, benchmarker: QueryBenchmarker
    ) -> None:
        orig, opt = benchmarker.compare_queries("SELECT 1", "SELECT 2", runs=2)
        assert orig is not None
        assert opt is not None

    def test_setup_schema(self, benchmarker: QueryBenchmarker) -> None:
        ddl = "CREATE TABLE IF NOT EXISTS schema_test (id INT, val VARCHAR)"
        ok = benchmarker.setup_schema(ddl)
        assert ok is True

    def test_generate_sample_data_row_count(
        self, benchmarker: QueryBenchmarker
    ) -> None:
        benchmarker.generate_sample_data("count_test", rows=100)
        result = benchmarker.benchmark_query(
            "SELECT COUNT(*) AS n FROM count_test", runs=1
        )
        assert result is not None
        assert result.rows_returned == 1  # COUNT returns 1 row

    def test_benchmark_failed_query_returns_none(
        self, benchmarker: QueryBenchmarker
    ) -> None:
        result = benchmarker.benchmark_query(
            "SELECT * FROM nonexistent_table_xyz", runs=2
        )
        assert result is None
