"""Main pipeline orchestrator for LLM-powered SQL optimization."""

from __future__ import annotations

import logging
import time
import uuid
from typing import Any, Dict, List, Optional

from ..config import Config
from ..models.optimization import OptimizationReport
from ..models.query import QueryAnalysis, SlowQueryInput
from ..services.claude_service import ClaudeService
from ..services.metrics import MetricsCollector, SessionMetrics
from .analyzer import QueryAnalyzer
from .benchmarker import QueryBenchmarker

logger = logging.getLogger(__name__)


class PipelineOptimizer:
    """
    Orchestrate the full SQL optimization pipeline.

    Combines three stages:
      1. Static analysis  (QueryAnalyzer + SQLParser, no API calls)
      2. LLM optimization (ClaudeService -> Anthropic Claude API)
      3. Benchmarking     (QueryBenchmarker -> DuckDB, optional)

    Usage::

        config = Config.from_env()
        optimizer = PipelineOptimizer(config)
        optimizer.start_session()

        query = SlowQueryInput(sql="SELECT * FROM orders WHERE YEAR(created_at)=2024")
        report = optimizer.optimize(query)
        print(report.analysis_summary)
    """

    def __init__(
        self,
        config: Config,
        enable_benchmarking: bool = False,
    ) -> None:
        """
        Initialize the pipeline optimizer.

        Args:
            config: Application configuration (API keys, model, limits).
            enable_benchmarking: When True, benchmark original vs optimized SQL
                                 using DuckDB after each optimization.
        """
        self.config = config
        self.enable_benchmarking = enable_benchmarking

        self.analyzer = QueryAnalyzer()
        self.claude_service = ClaudeService(config)
        self.benchmarker: Optional[QueryBenchmarker] = (
            QueryBenchmarker(
                memory_limit=config.duckdb_memory_limit,
                threads=config.duckdb_threads,
            )
            if enable_benchmarking
            else None
        )
        self.metrics = MetricsCollector()
        self._session: Optional[SessionMetrics] = None

    # ------------------------------------------------------------------
    # Session management
    # ------------------------------------------------------------------

    def start_session(self) -> str:
        """
        Start a new named optimization session.

        Returns:
            The session ID string.
        """
        session_id = str(uuid.uuid4())[:8]
        self._session = self.metrics.start_session(session_id)
        logger.info("Optimization session started: %s", session_id)
        return session_id

    # ------------------------------------------------------------------
    # Single-query optimization
    # ------------------------------------------------------------------

    def optimize(
        self,
        query: SlowQueryInput,
        benchmark: bool = False,
    ) -> OptimizationReport:
        """
        Optimize a single SQL query through all pipeline stages.

        Args:
            query: Slow query input with SQL text and optional context.
            benchmark: If True, run DuckDB benchmarks after optimization.

        Returns:
            Complete OptimizationReport with suggestions and rewritten SQL.
        """
        t0 = time.time()

        # Stage 1: Static analysis (free, no API)
        with self.metrics.time_operation("static_analysis"):
            analysis: QueryAnalysis = self.analyzer.analyze(query)
        logger.info("Static analysis: %s", self.analyzer.get_summary(analysis))

        # Stage 2: Claude LLM optimization
        with self.metrics.time_operation("claude_api"):
            report, token_usage = self.claude_service.optimize_query(query, analysis)

        # Back-fill static findings if Claude didn't detect them
        if not report.anti_patterns_found:
            report.anti_patterns_found = analysis.anti_patterns

        # Stage 3: Optional DuckDB benchmarking
        if (
            benchmark
            and self.benchmarker
            and report.optimized_query
            and report.optimized_query.optimized_sql
        ):
            orig_bm, opt_bm = self.benchmarker.compare_queries(
                query.sql,
                report.optimized_query.optimized_sql,
                runs=self.config.benchmark_runs,
            )
            report.original_benchmark = orig_bm
            report.optimized_benchmark = opt_bm

        # Update session metrics
        sid = self._session.session_id if self._session else "standalone"
        self.metrics.record_query(
            session_id=sid,
            suggestions_count=len(report.suggestions),
            high_impact_count=report.high_impact_count,
            processing_ms=report.processing_time_ms,
            token_usage=token_usage,
        )

        elapsed_ms = (time.time() - t0) * 1000.0
        logger.info(
            "Query %s optimized in %.0f ms  |  suggestions=%d  high_impact=%d",
            query.query_id,
            elapsed_ms,
            report.total_suggestions,
            report.high_impact_count,
        )
        return report

    # ------------------------------------------------------------------
    # Batch optimization
    # ------------------------------------------------------------------

    def optimize_batch(
        self,
        queries: List[SlowQueryInput],
        benchmark: bool = False,
    ) -> List[OptimizationReport]:
        """
        Optimize a list of queries sequentially.

        Args:
            queries: List of slow query inputs to process.
            benchmark: If True, benchmark each query pair in DuckDB.

        Returns:
            List of OptimizationReports in the same order as input.
        """
        if not self._session:
            self.start_session()

        reports: List[OptimizationReport] = []
        total = len(queries)
        logger.info("Starting batch: %d queries", total)

        for idx, query in enumerate(queries, 1):
            logger.info("Processing %d/%d — query_id=%s", idx, total, query.query_id)
            try:
                report = self.optimize(query, benchmark=benchmark)
            except Exception as exc:
                logger.error("Failed to optimize %s: %s", query.query_id, exc)
                if self._session:
                    self.metrics.record_error(self._session.session_id, str(exc))
                report = OptimizationReport(
                    query_id=query.query_id,
                    analysis_summary=f"Optimization error: {str(exc)[:200]}",
                )
            reports.append(report)

        logger.info("Batch done. %s", self.get_session_metrics())
        return reports

    # ------------------------------------------------------------------
    # Analysis-only (no LLM)
    # ------------------------------------------------------------------

    def analyze_only(self, query: SlowQueryInput) -> QueryAnalysis:
        """
        Run static analysis without calling the Claude API.

        Args:
            query: The slow query input to analyze.

        Returns:
            QueryAnalysis with detected issues.
        """
        return self.analyzer.analyze(query)

    # ------------------------------------------------------------------
    # Metrics access
    # ------------------------------------------------------------------

    def get_session_metrics(self) -> Dict[str, Any]:
        """Return the current session's metrics as a plain dict."""
        if self._session is None:
            return {}
        return self.metrics.get_summary(self._session.session_id)
