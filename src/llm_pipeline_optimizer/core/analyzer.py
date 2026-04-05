"""Static SQL query analysis engine."""

from __future__ import annotations

import logging
from typing import List

from ..models.query import QueryAnalysis, QueryComplexity, SlowQueryInput
from ..services.sql_parser import SQLParser

logger = logging.getLogger(__name__)

# Human-readable descriptions for each anti-pattern
ANTI_PATTERN_DESCRIPTIONS: dict = {
    "select_star": (
        "SELECT * fetches all columns including unused ones — specify only needed columns"
    ),
    "missing_where": (
        "Query has no WHERE clause — may perform a costly full table scan"
    ),
    "cartesian_join": (
        "JOIN without ON/USING creates a cartesian product — add a join condition"
    ),
    "nested_subquery": (
        "Deeply nested subqueries reduce readability and performance — use CTEs instead"
    ),
    "non_sargable": (
        "Predicate applies a function to an indexed column preventing index use"
    ),
    "leading_wildcard": (
        "LIKE '%value' cannot use a B-tree index — consider a full-text search index"
    ),
    "inefficient_not_in": (
        "NOT IN with a subquery is slow on NULLs — use NOT EXISTS or LEFT JOIN IS NULL"
    ),
    "redundant_distinct": (
        "DISTINCT may be unnecessary if the result set is already unique"
    ),
    "order_by_in_subquery": (
        "ORDER BY inside a subquery is meaningless and wastes sort resources"
    ),
    "union_instead_of_union_all": (
        "UNION deduplicates rows with extra work — use UNION ALL if duplicates are fine"
    ),
    "implicit_conversion": (
        "Implicit type conversion prevents index use — align column and literal types"
    ),
}


class QueryAnalyzer:
    """
    Perform static analysis on SQL queries.

    Combines AST-based parsing (via SQLParser) with rule-based heuristics
    to produce a QueryAnalysis report without any LLM calls.
    """

    def __init__(self, dialect: str = "generic") -> None:
        """Initialize the analyzer for a given SQL dialect."""
        self.dialect = dialect
        self.parser = SQLParser(dialect=dialect)

    def analyze(self, query: SlowQueryInput) -> QueryAnalysis:
        """
        Run comprehensive static analysis on a slow query.

        Args:
            query: The slow query input to analyze.

        Returns:
            QueryAnalysis with detected issues and suggestions.
        """
        sql = query.sql
        qid = query.query_id

        logger.info("Analyzing query %s (%d chars)", qid, len(sql))

        anti_patterns = self.parser.detect_anti_patterns(sql)
        complexity = self.parser.get_complexity(sql)
        table_count = self.parser.count_tables(sql)
        join_count = self.parser.count_joins(sql)
        has_agg = self.parser.has_aggregations(sql)
        has_window = self.parser.has_window_functions(sql)
        cost_score = self.parser.estimate_cost_score(sql)
        subquery_depth = self.parser.get_subquery_depth(sql)

        suggestions = self._generate_suggestions(
            anti_patterns=anti_patterns,
            complexity=complexity,
            join_count=join_count,
            has_aggregations=has_agg,
            has_window_functions=has_window,
        )

        return QueryAnalysis(
            query_id=qid,
            anti_patterns=anti_patterns,
            complexity=complexity,
            table_count=table_count,
            join_count=join_count,
            subquery_depth=subquery_depth,
            has_aggregations=has_agg,
            has_window_functions=has_window,
            estimated_cost_score=cost_score,
            suggestions=suggestions,
        )

    def _generate_suggestions(
        self,
        anti_patterns: List[str],
        complexity: str,
        join_count: int,
        has_aggregations: bool,
        has_window_functions: bool,
    ) -> List[str]:
        """Produce human-readable rule-based suggestions from analysis data."""
        suggestions: List[str] = []

        for pattern in anti_patterns:
            desc = ANTI_PATTERN_DESCRIPTIONS.get(pattern)
            if desc:
                suggestions.append(desc)

        if complexity in (
            QueryComplexity.COMPLEX.value,
            QueryComplexity.VERY_COMPLEX.value,
        ):
            suggestions.append(
                "Consider restructuring complex logic into CTEs for readability and optimizer hints"
            )

        if join_count >= 4:
            suggestions.append(
                f"Query has {join_count} JOINs — verify join order and consider "
                "materializing intermediate results"
            )

        if has_aggregations:
            suggestions.append(
                "Ensure GROUP BY columns are indexed and filter rows with WHERE before aggregating"
            )

        if has_window_functions:
            suggestions.append(
                "Window functions are expensive — partition and order by indexed columns"
            )

        return suggestions

    def get_summary(self, analysis: QueryAnalysis) -> str:
        """Return a one-line human-readable analysis summary."""
        parts = [
            f"Complexity: {analysis.complexity.upper()}",
            f"Tables: {analysis.table_count}",
            f"Joins: {analysis.join_count}",
        ]
        if analysis.anti_patterns:
            parts.append(f"Anti-patterns: {len(analysis.anti_patterns)}")

        label = (
            "HIGH"
            if analysis.is_high_cost
            else ("MED" if analysis.estimated_cost_score > 40 else "LOW")
        )
        parts.append(f"Cost: {analysis.estimated_cost_score:.0f}/100 ({label})")
        return " | ".join(parts)

    def describe_anti_pattern(self, pattern: str) -> str:
        """Return the human-readable description for an anti-pattern name."""
        return ANTI_PATTERN_DESCRIPTIONS.get(pattern, pattern.replace("_", " ").title())
