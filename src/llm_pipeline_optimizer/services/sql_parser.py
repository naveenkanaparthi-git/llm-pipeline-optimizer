"""SQL parsing and static analysis utilities using sqlglot."""

from __future__ import annotations

import logging
from typing import List, Optional, Set

import sqlglot
import sqlglot.expressions as exp
from sqlglot import ParseError

from ..models.query import AntiPattern, QueryComplexity, QueryDialect

logger = logging.getLogger(__name__)

# Map our dialect enum to sqlglot dialect strings
DIALECT_MAP: dict = {
    QueryDialect.BIGQUERY: "bigquery",
    QueryDialect.SNOWFLAKE: "snowflake",
    QueryDialect.POSTGRES: "postgres",
    QueryDialect.MYSQL: "mysql",
    QueryDialect.SPARK: "spark",
    QueryDialect.DUCKDB: "duckdb",
    QueryDialect.GENERIC: None,
}

# Aggregation function names for detection
AGG_FUNCTIONS = {"SUM", "COUNT", "AVG", "MIN", "MAX", "STDDEV", "VARIANCE", "MEDIAN"}


class SQLParser:
    """
    Parse and analyze SQL queries using the sqlglot library.

    Supports multiple SQL dialects and provides AST-based detection
    of anti-patterns, complexity estimation, and cost scoring.
    """

    def __init__(self, dialect: str = QueryDialect.GENERIC) -> None:
        """Initialize the parser for a specific SQL dialect."""
        self.dialect_key = dialect
        self.dialect = DIALECT_MAP.get(dialect)  # type: ignore[arg-type]

    def parse(self, sql: str) -> Optional[exp.Expression]:
        """Parse a SQL string into a sqlglot AST."""
        try:
            return sqlglot.parse_one(sql, dialect=self.dialect)
        except (ParseError, Exception) as exc:
            logger.debug("SQL parse warning for dialect=%s: %s", self.dialect, exc)
            return None

    # ------------------------------------------------------------------
    # Anti-pattern detection
    # ------------------------------------------------------------------

    def detect_anti_patterns(self, sql: str) -> List[str]:
        """Detect SQL anti-patterns and return a deduplicated list of names."""
        patterns: Set[str] = set()
        ast = self.parse(sql)

        if ast is not None:
            patterns.update(self._ast_based_patterns(ast, sql))
        else:
            patterns.update(self._text_based_patterns(sql))

        return sorted(patterns)

    def _ast_based_patterns(self, ast: exp.Expression, sql: str) -> Set[str]:
        """Use the AST for accurate anti-pattern detection."""
        found: Set[str] = set()

        # SELECT *
        for _ in ast.find_all(exp.Star):
            found.add(AntiPattern.SELECT_STAR.value)
            break

        # Cartesian JOIN (no ON / USING)
        for join in ast.find_all(exp.Join):
            has_on = join.args.get("on") is not None
            has_using = join.args.get("using") is not None
            kind = str(join.args.get("kind", "")).upper()
            if not has_on and not has_using and kind not in ("CROSS", "NATURAL"):
                found.add(AntiPattern.CARTESIAN_JOIN.value)
                break

        # Deeply nested subqueries
        if self._get_subquery_depth(ast) > 2:
            found.add(AntiPattern.NESTED_SUBQUERY.value)

        # UNION without ALL (deduplication cost)
        for union in ast.find_all(exp.Union):
            distinct = union.args.get("distinct")
            if distinct is not False:
                found.add(AntiPattern.UNION_INSTEAD_OF_UNION_ALL.value)
                break

        # ORDER BY inside a subquery
        for subq in ast.find_all(exp.Subquery):
            inner = subq.this
            if isinstance(inner, exp.Select) and inner.args.get("order"):
                found.add(AntiPattern.ORDER_BY_IN_SUBQUERY.value)
                break

        # Text-based checks that complement AST detection
        found.update(self._text_based_patterns(sql, skip_star=True))

        return found

    def _text_based_patterns(self, sql: str, skip_star: bool = False) -> Set[str]:
        """Fallback text-based detection for patterns hard to catch via AST."""
        found: Set[str] = set()
        upper = sql.upper()

        if not skip_star and "SELECT *" in upper:
            found.add(AntiPattern.SELECT_STAR.value)

        if "LIKE '%" in upper:
            found.add(AntiPattern.LEADING_WILDCARD.value)

        if " NOT IN " in upper and "SELECT" in upper:
            found.add(AntiPattern.INEFFICIENT_NOT_IN.value)

        # Heuristic: no WHERE clause in a query that has FROM
        if "FROM " in upper and " WHERE " not in upper and " JOIN " not in upper:
            found.add(AntiPattern.MISSING_WHERE.value)

        return found

    # ------------------------------------------------------------------
    # Structural analysis helpers
    # ------------------------------------------------------------------

    def count_tables(self, sql: str) -> int:
        """Count unique table references in the query."""
        ast = self.parse(sql)
        if ast is None:
            return 0
        tables: Set[str] = set()
        for table in ast.find_all(exp.Table):
            name = str(table.name).lower()
            if name:
                tables.add(name)
        return len(tables)

    def count_joins(self, sql: str) -> int:
        """Count the number of JOIN clauses."""
        ast = self.parse(sql)
        if ast is None:
            return sql.upper().count(" JOIN ")
        return len(list(ast.find_all(exp.Join)))

    def has_aggregations(self, sql: str) -> bool:
        """Return True if the query contains aggregation functions."""
        sql_upper = sql.upper()
        return any(
            f" {fn}(" in f" {sql_upper}" or f"\n{fn}(" in f"\n{sql_upper}"
            for fn in AGG_FUNCTIONS
        )

    def has_window_functions(self, sql: str) -> bool:
        """Return True if the query uses window (OVER) functions."""
        ast = self.parse(sql)
        if ast is None:
            return "OVER (" in sql.upper() or "OVER(" in sql.upper()
        return any(True for _ in ast.find_all(exp.Window))

    def _get_subquery_depth(self, node: exp.Expression, depth: int = 0) -> int:
        """Recursively determine the maximum subquery nesting depth."""
        max_depth = depth
        for child in node.walk():
            if isinstance(child, exp.Subquery) and child is not node:
                child_depth = self._get_subquery_depth(child, depth + 1)
                max_depth = max(max_depth, child_depth)
        return max_depth

    def get_subquery_depth(self, sql: str) -> int:
        """Public method to get maximum subquery nesting depth."""
        ast = self.parse(sql)
        if ast is None:
            return max(sql.upper().count("SELECT") - 1, 0)
        return self._get_subquery_depth(ast)

    def extract_table_references(self, sql: str) -> List[str]:
        """Extract all unique table names referenced in the query."""
        ast = self.parse(sql)
        if ast is None:
            return []
        tables: Set[str] = set()
        for table in ast.find_all(exp.Table):
            name = str(table.name)
            if name:
                tables.add(name)
        return sorted(tables)

    # ------------------------------------------------------------------
    # Complexity and cost estimation
    # ------------------------------------------------------------------

    def get_complexity(self, sql: str) -> str:
        """Classify query complexity as simple / moderate / complex / very_complex."""
        joins = self.count_joins(sql)
        tables = self.count_tables(sql)
        has_agg = self.has_aggregations(sql)
        has_window = self.has_window_functions(sql)
        upper = sql.upper()

        score = 0
        score += joins * 2
        score += tables
        score += 3 if has_agg else 0
        score += 5 if has_window else 0
        score += 4 if "HAVING" in upper else 0
        score += 2 if "CASE WHEN" in upper else 0
        score += (upper.count("SELECT") - 1) * 3  # subqueries

        if score <= 3:
            return QueryComplexity.SIMPLE.value
        if score <= 8:
            return QueryComplexity.MODERATE.value
        if score <= 15:
            return QueryComplexity.COMPLEX.value
        return QueryComplexity.VERY_COMPLEX.value

    def estimate_cost_score(self, sql: str) -> float:
        """Estimate query cost as a score from 0 (cheap) to 100 (expensive)."""
        score = 0.0
        score += min(self.count_joins(sql) * 10.0, 40.0)
        score += min(self.count_tables(sql) * 5.0, 20.0)
        score += len(self.detect_anti_patterns(sql)) * 5.0
        score += 10.0 if self.has_window_functions(sql) else 0.0
        score += 5.0 if self.has_aggregations(sql) else 0.0
        return min(score, 100.0)

    def normalize(self, sql: str) -> str:
        """Normalize and pretty-print SQL."""
        ast = self.parse(sql)
        if ast is None:
            return sql
        try:
            return ast.sql(pretty=True, dialect=self.dialect)
        except Exception:
            return sql
