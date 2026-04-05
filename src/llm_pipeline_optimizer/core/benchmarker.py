"""DuckDB-based SQL query benchmarking."""

from __future__ import annotations

import logging
import statistics
import time
from typing import List, Optional, Tuple

from ..models.optimization import BenchmarkResult

logger = logging.getLogger(__name__)


class QueryBenchmarker:
    """
    Benchmark SQL queries using a DuckDB in-memory database.

    Runs each query multiple times to collect stable timing statistics,
    then compares original vs. optimized query performance.
    """

    def __init__(
        self,
        memory_limit: str = "1GB",
        threads: int = 4,
    ) -> None:
        """Initialize the benchmarker with DuckDB resource limits."""
        self.memory_limit = memory_limit
        self.threads = threads
        self._conn: Optional[object] = None

    def _get_conn(self) -> object:
        """Lazily create and configure the DuckDB in-memory connection."""
        if self._conn is None:
            try:
                import duckdb

                conn = duckdb.connect(":memory:")
                conn.execute(f"SET memory_limit='{self.memory_limit}'")
                conn.execute(f"SET threads={self.threads}")
                self._conn = conn
            except ImportError as exc:
                raise ImportError(
                    "duckdb is required for benchmarking: pip install duckdb"
                ) from exc
        return self._conn

    def setup_schema(self, ddl: str) -> bool:
        """
        Execute DDL statements to prepare the schema for benchmarking.

        Args:
            ddl: One or more SQL DDL statements separated by semicolons.

        Returns:
            True if all statements executed successfully, False otherwise.
        """
        conn = self._get_conn()
        try:
            for stmt in ddl.split(";"):
                stmt = stmt.strip()
                if stmt:
                    conn.execute(stmt)  # type: ignore[union-attr]
            return True
        except Exception as exc:
            logger.warning("Schema setup failed: %s", exc)
            return False

    def benchmark_query(
        self,
        sql: str,
        label: str = "query",
        runs: int = 3,
    ) -> Optional[BenchmarkResult]:
        """
        Execute a query multiple times and collect timing statistics.

        Args:
            sql: The SQL query to benchmark.
            label: A label for this benchmark result.
            runs: Number of times to execute the query.

        Returns:
            BenchmarkResult with timing stats, or None if all runs failed.
        """
        conn = self._get_conn()
        timings: List[float] = []
        rows_returned = 0

        for i in range(runs):
            try:
                t0 = time.perf_counter()
                result = conn.execute(sql).fetchall()  # type: ignore[union-attr]
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                timings.append(elapsed_ms)
                if i == 0:
                    rows_returned = len(result)
                logger.debug("  run %d/%d: %.2f ms", i + 1, runs, elapsed_ms)
            except Exception as exc:
                logger.warning("Benchmark run %d failed: %s", i + 1, exc)

        if not timings:
            return None

        return BenchmarkResult(
            query_label=label,
            runs=len(timings),
            min_ms=min(timings),
            max_ms=max(timings),
            avg_ms=statistics.mean(timings),
            median_ms=statistics.median(timings),
            rows_returned=rows_returned,
        )

    def compare_queries(
        self,
        original_sql: str,
        optimized_sql: str,
        runs: int = 3,
    ) -> Tuple[Optional[BenchmarkResult], Optional[BenchmarkResult]]:
        """
        Benchmark both original and optimized queries for comparison.

        Args:
            original_sql: The original slow query.
            optimized_sql: The AI-optimized query.
            runs: Number of benchmark runs per query.

        Returns:
            Tuple of (original BenchmarkResult, optimized BenchmarkResult).
        """
        logger.info("Benchmarking original query (%d runs)...", runs)
        original = self.benchmark_query(original_sql, label="original", runs=runs)

        logger.info("Benchmarking optimized query (%d runs)...", runs)
        optimized = self.benchmark_query(optimized_sql, label="optimized", runs=runs)

        if original and optimized and optimized.avg_ms > 0:
            speedup = original.avg_ms / optimized.avg_ms
            logger.info(
                "Speedup: %.2fx  (%.1f ms -> %.1f ms)",
                speedup,
                original.avg_ms,
                optimized.avg_ms,
            )

        return original, optimized

    def generate_sample_data(self, table_name: str, rows: int = 10_000) -> bool:
        """
        Populate a sample table with synthetic data for benchmarking.

        Args:
            table_name: Name of the table to create.
            rows: Number of rows to generate.

        Returns:
            True if successful, False otherwise.
        """
        conn = self._get_conn()
        try:
            conn.execute(f"""
                CREATE OR REPLACE TABLE {table_name} AS
                SELECT
                    range              AS id,
                    'user_' || (range % 1000)::VARCHAR AS username,
                    (range % 100)      AS category_id,
                    RANDOM() * 1000.0  AS amount,
                    DATE '2024-01-01' + INTERVAL (range % 365) DAY AS created_at
                FROM range(1, {rows} + 1)
                """)  # type: ignore[union-attr]
            logger.info("Generated %d rows in table '%s'", rows, table_name)
            return True
        except Exception as exc:
            logger.warning("Sample data generation failed: %s", exc)
            return False

    def close(self) -> None:
        """Close the DuckDB connection and release resources."""
        if self._conn is not None:
            try:
                self._conn.close()  # type: ignore[union-attr]
            except Exception:
                pass
            self._conn = None

    def __del__(self) -> None:
        """Ensure DuckDB connection is closed on garbage collection."""
        self.close()
