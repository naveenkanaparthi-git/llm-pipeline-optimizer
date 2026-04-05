"""Unit tests for core analysis and optimization components."""

from __future__ import annotations

import pytest

from llm_pipeline_optimizer.config import Config, reset_config
from llm_pipeline_optimizer.core.analyzer import QueryAnalyzer
from llm_pipeline_optimizer.models.optimization import (
    BenchmarkResult,
    OptimizationReport,
    OptimizedQuery,
)
from llm_pipeline_optimizer.models.query import (
    QueryAnalysis,
    QueryComplexity,
    QueryDialect,
    SlowQueryInput,
)
from llm_pipeline_optimizer.services.metrics import MetricsCollector
from llm_pipeline_optimizer.services.sql_parser import SQLParser

# ===========================================================================
# Config tests
# ===========================================================================


class TestConfig:
    """Tests for the Config dataclass."""

    def test_default_model(self) -> None:
        cfg = Config(anthropic_api_key="key")
        assert "claude" in cfg.claude_model

    def test_validate_missing_key(self) -> None:
        cfg = Config(anthropic_api_key="")
        with pytest.raises(ValueError, match="ANTHROPIC_API_KEY"):
            cfg.validate()

    def test_validate_bad_temperature(self) -> None:
        cfg = Config(anthropic_api_key="x", temperature=2.0)
        with pytest.raises(ValueError, match="temperature"):
            cfg.validate()

    def test_is_api_configured_false(self) -> None:
        cfg = Config(anthropic_api_key="")
        assert cfg.is_api_configured() is False

    def test_is_api_configured_true(self) -> None:
        cfg = Config(anthropic_api_key="sk-real-key")
        assert cfg.is_api_configured() is True

    def test_from_env(self) -> None:
        cfg = Config.from_env()
        assert isinstance(cfg, Config)

    def test_reset_config(self) -> None:
        reset_config()  # should not raise


# ===========================================================================
# SlowQueryInput model tests
# ===========================================================================


class TestSlowQueryInput:
    """Tests for the SlowQueryInput Pydantic model."""

    def test_auto_id(self) -> None:
        q = SlowQueryInput(sql="SELECT 1")
        assert q.query_id and len(q.query_id) >= 4

    def test_custom_id(self) -> None:
        q = SlowQueryInput(sql="SELECT 1", query_id="abc123")
        assert q.query_id == "abc123"

    def test_default_dialect(self) -> None:
        q = SlowQueryInput(sql="SELECT 1")
        assert q.dialect == QueryDialect.GENERIC.value

    def test_requires_sql(self) -> None:
        with pytest.raises(Exception):
            SlowQueryInput(sql="")

    def test_optional_fields_default_none(self) -> None:
        q = SlowQueryInput(sql="SELECT 1")
        assert q.schema_context is None
        assert q.execution_plan is None
        assert q.avg_execution_ms is None


# ===========================================================================
# QueryAnalysis model tests
# ===========================================================================


class TestQueryAnalysis:
    """Tests for the QueryAnalysis model."""

    def test_is_high_cost_true(self) -> None:
        a = QueryAnalysis(query_id="x", estimated_cost_score=80.0)
        assert a.is_high_cost is True

    def test_is_high_cost_false(self) -> None:
        a = QueryAnalysis(query_id="x", estimated_cost_score=50.0)
        assert a.is_high_cost is False

    def test_anti_pattern_count(self) -> None:
        a = QueryAnalysis(query_id="x", anti_patterns=["select_star", "missing_where"])
        assert a.anti_pattern_count == 2


# ===========================================================================
# OptimizationReport model tests
# ===========================================================================


class TestOptimizationReport:
    """Tests for the OptimizationReport model."""

    def test_high_impact_count(self, sample_report: OptimizationReport) -> None:
        assert sample_report.high_impact_count == 1

    def test_has_optimized_query(self, sample_report: OptimizationReport) -> None:
        assert sample_report.has_optimized_query is True

    def test_speedup_none_without_benchmarks(
        self, sample_report: OptimizationReport
    ) -> None:
        assert sample_report.speedup_factor is None

    def test_speedup_factor_with_benchmarks(self) -> None:
        report = OptimizationReport(
            query_id="q1",
            original_benchmark=BenchmarkResult(
                query_label="original",
                runs=3,
                min_ms=10.0,
                max_ms=20.0,
                avg_ms=15.0,
                median_ms=14.0,
            ),
            optimized_benchmark=BenchmarkResult(
                query_label="optimized",
                runs=3,
                min_ms=4.0,
                max_ms=8.0,
                avg_ms=5.0,
                median_ms=5.0,
            ),
        )
        assert report.speedup_factor == pytest.approx(3.0, rel=0.01)

    def test_to_summary_dict_keys(self, sample_report: OptimizationReport) -> None:
        d = sample_report.to_summary_dict()
        required = {
            "report_id",
            "query_id",
            "timestamp",
            "analysis_summary",
            "suggestion_count",
            "high_impact_count",
            "has_optimized_query",
        }
        assert required.issubset(d.keys())

    def test_total_suggestions(self, sample_report: OptimizationReport) -> None:
        assert sample_report.total_suggestions == 1


# ===========================================================================
# OptimizedQuery tests
# ===========================================================================


class TestOptimizedQuery:
    """Tests for the OptimizedQuery model."""

    def test_was_modified_true(self) -> None:
        oq = OptimizedQuery(
            original_sql="SELECT * FROM t",
            optimized_sql="SELECT id FROM t",
            explanation="Removed star",
        )
        assert oq.was_modified is True

    def test_was_modified_false(self) -> None:
        sql = "SELECT id FROM t"
        oq = OptimizedQuery(
            original_sql=sql, optimized_sql=sql, explanation="No change"
        )
        assert oq.was_modified is False


# ===========================================================================
# BenchmarkResult tests
# ===========================================================================


class TestBenchmarkResult:
    """Tests for BenchmarkResult model."""

    def test_variance(self, benchmark_result: BenchmarkResult) -> None:
        assert benchmark_result.variance_ms == pytest.approx(18.3 - 12.5, rel=0.01)


# ===========================================================================
# SQLParser tests
# ===========================================================================


class TestSQLParser:
    """Unit tests for the SQLParser service."""

    @pytest.fixture()
    def parser(self) -> SQLParser:
        return SQLParser()

    def test_detect_select_star(self, parser: SQLParser) -> None:
        patterns = parser.detect_anti_patterns("SELECT * FROM orders")
        assert "select_star" in patterns

    def test_detect_leading_wildcard(self, parser: SQLParser) -> None:
        patterns = parser.detect_anti_patterns(
            "SELECT id FROM t WHERE name LIKE '%smith'"
        )
        assert "leading_wildcard" in patterns

    def test_detect_not_in_subquery(self, parser: SQLParser) -> None:
        patterns = parser.detect_anti_patterns(
            "SELECT id FROM t WHERE status NOT IN (SELECT status FROM cancelled)"
        )
        assert "inefficient_not_in" in patterns

    def test_no_false_positives_simple(self, parser: SQLParser) -> None:
        patterns = parser.detect_anti_patterns(
            "SELECT id, name FROM users WHERE active = 1"
        )
        assert "select_star" not in patterns

    def test_count_tables_single(self, parser: SQLParser) -> None:
        assert parser.count_tables("SELECT * FROM orders") == 1

    def test_count_tables_join(self, parser: SQLParser) -> None:
        sql = "SELECT * FROM orders o JOIN customers c ON o.customer_id = c.id"
        assert parser.count_tables(sql) == 2

    def test_count_joins(self, parser: SQLParser) -> None:
        sql = "SELECT * FROM a JOIN b ON a.id=b.a_id JOIN c ON b.id=c.b_id"
        assert parser.count_joins(sql) == 2

    def test_has_aggregations_true(self, parser: SQLParser) -> None:
        assert parser.has_aggregations("SELECT COUNT(*) FROM orders") is True

    def test_has_aggregations_false(self, parser: SQLParser) -> None:
        assert parser.has_aggregations("SELECT id FROM orders") is False

    def test_has_window_functions(self, parser: SQLParser) -> None:
        sql = "SELECT id, ROW_NUMBER() OVER (PARTITION BY cat ORDER BY id) FROM t"
        assert parser.has_window_functions(sql) is True

    def test_complexity_simple(self, parser: SQLParser) -> None:
        result = parser.get_complexity("SELECT id FROM t WHERE id = 1")
        assert result == QueryComplexity.SIMPLE.value

    def test_complexity_very_complex(self, parser: SQLParser) -> None:
        sql = """
        SELECT a.*, b.*, c.*, d.*,
               ROW_NUMBER() OVER (PARTITION BY a.id ORDER BY b.ts DESC) AS rn,
               SUM(c.amount) OVER (PARTITION BY d.region) AS regional_total
        FROM alpha a
        JOIN beta b ON a.id = b.a_id
        JOIN gamma c ON b.id = c.b_id
        JOIN delta d ON c.id = d.c_id
        JOIN epsilon e ON d.id = e.d_id
        WHERE a.status IN (SELECT DISTINCT status FROM status_codes WHERE active = 1)
          AND b.created_at BETWEEN (SELECT MIN(ts) FROM events) AND (SELECT MAX(ts) FROM events)
        GROUP BY a.id, b.id, c.id, d.id
        HAVING SUM(c.amount) > 100
        """
        result = parser.get_complexity(sql)
        assert result in (
            QueryComplexity.COMPLEX.value,
            QueryComplexity.VERY_COMPLEX.value,
        )

    def test_estimate_cost_score_range(self, parser: SQLParser) -> None:
        score = parser.estimate_cost_score("SELECT * FROM a JOIN b ON a.id=b.id")
        assert 0.0 <= score <= 100.0

    def test_normalize_returns_string(self, parser: SQLParser) -> None:
        result = parser.normalize("select id,name from orders where id=1")
        assert isinstance(result, str) and len(result) > 0

    def test_extract_table_references(self, parser: SQLParser) -> None:
        sql = "SELECT * FROM orders o JOIN customers c ON o.cid = c.id"
        tables = parser.extract_table_references(sql)
        assert "orders" in tables and "customers" in tables

    def test_get_subquery_depth_flat(self, parser: SQLParser) -> None:
        assert parser.get_subquery_depth("SELECT id FROM t WHERE x = 1") == 0

    def test_get_subquery_depth_nested(self, parser: SQLParser) -> None:
        sql = "SELECT * FROM t WHERE id IN (SELECT id FROM t2 WHERE val IN (SELECT val FROM t3))"
        depth = parser.get_subquery_depth(sql)
        assert depth >= 1


# ===========================================================================
# QueryAnalyzer tests
# ===========================================================================


class TestQueryAnalyzer:
    """Unit tests for QueryAnalyzer."""

    def test_analyze_returns_query_analysis(
        self, analyzer: QueryAnalyzer, simple_query: SlowQueryInput
    ) -> None:
        result = analyzer.analyze(simple_query)
        assert isinstance(result, QueryAnalysis)
        assert result.query_id == simple_query.query_id

    def test_analyze_detects_select_star(
        self, analyzer: QueryAnalyzer, simple_query: SlowQueryInput
    ) -> None:
        result = analyzer.analyze(simple_query)
        assert "select_star" in result.anti_patterns

    def test_analyze_complex_query(
        self, analyzer: QueryAnalyzer, complex_query: SlowQueryInput
    ) -> None:
        result = analyzer.analyze(complex_query)
        assert result.join_count >= 3
        assert result.table_count >= 4
        assert len(result.anti_patterns) >= 1

    def test_analyze_has_suggestions(
        self, analyzer: QueryAnalyzer, complex_query: SlowQueryInput
    ) -> None:
        result = analyzer.analyze(complex_query)
        assert len(result.suggestions) >= 1

    def test_get_summary_format(
        self, analyzer: QueryAnalyzer, simple_query: SlowQueryInput
    ) -> None:
        analysis = analyzer.analyze(simple_query)
        summary = analyzer.get_summary(analysis)
        assert "Complexity" in summary and "Tables" in summary

    def test_describe_anti_pattern_known(self, analyzer: QueryAnalyzer) -> None:
        desc = analyzer.describe_anti_pattern("select_star")
        assert "SELECT *" in desc or "column" in desc.lower()

    def test_describe_anti_pattern_unknown(self, analyzer: QueryAnalyzer) -> None:
        desc = analyzer.describe_anti_pattern("unknown_pattern")
        assert isinstance(desc, str)


# ===========================================================================
# MetricsCollector tests
# ===========================================================================


class TestMetricsCollector:
    """Unit tests for MetricsCollector and SessionMetrics."""

    def test_start_session(self) -> None:
        mc = MetricsCollector()
        session = mc.start_session("s1")
        assert session.session_id == "s1"
        assert session.queries_processed == 0

    def test_record_query(self) -> None:
        mc = MetricsCollector()
        mc.start_session("s1")
        mc.record_query(
            session_id="s1",
            suggestions_count=3,
            high_impact_count=1,
            processing_ms=500.0,
            token_usage={"input_tokens": 200, "output_tokens": 100},
        )
        session = mc.get_session("s1")
        assert session.queries_processed == 1
        assert session.total_suggestions == 3
        assert session.total_input_tokens == 200

    def test_record_error(self) -> None:
        mc = MetricsCollector()
        mc.start_session("s1")
        mc.record_error("s1", "timeout error")
        session = mc.get_session("s1")
        assert session.error_count == 1

    def test_get_summary(self) -> None:
        mc = MetricsCollector()
        mc.start_session("s2")
        summary = mc.get_summary("s2")
        assert summary["session_id"] == "s2"

    def test_get_summary_unknown_session(self) -> None:
        mc = MetricsCollector()
        assert mc.get_summary("nope") == {}

    def test_time_operation(self) -> None:
        mc = MetricsCollector()
        with mc.time_operation("test_op") as timer:
            _ = sum(range(1000))
        assert timer.elapsed_ms >= 0.0

    def test_total_tokens(self) -> None:
        mc = MetricsCollector()
        mc.start_session("s3")
        mc.record_query("s3", 1, 0, 100.0, {"input_tokens": 300, "output_tokens": 150})
        session = mc.get_session("s3")
        assert session.total_tokens == 450

    def test_reset(self) -> None:
        mc = MetricsCollector()
        mc.start_session("s4")
        mc.reset()
        assert mc.get_session("s4") is None
        assert mc.all_points() == []
