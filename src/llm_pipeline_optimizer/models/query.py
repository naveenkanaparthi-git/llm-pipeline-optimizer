"""Query input and analysis data models."""

from __future__ import annotations

import uuid
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class QueryDialect(str, Enum):
    """Supported SQL dialects."""

    BIGQUERY = "bigquery"
    SNOWFLAKE = "snowflake"
    POSTGRES = "postgres"
    MYSQL = "mysql"
    SPARK = "spark"
    DUCKDB = "duckdb"
    GENERIC = "generic"


class AntiPattern(str, Enum):
    """Common SQL anti-patterns that hurt performance."""

    SELECT_STAR = "select_star"
    MISSING_WHERE = "missing_where"
    CARTESIAN_JOIN = "cartesian_join"
    NESTED_SUBQUERY = "nested_subquery"
    NON_SARGABLE = "non_sargable"
    IMPLICIT_CONVERSION = "implicit_conversion"
    LEADING_WILDCARD = "leading_wildcard"
    INEFFICIENT_NOT_IN = "inefficient_not_in"
    REDUNDANT_DISTINCT = "redundant_distinct"
    ORDER_BY_IN_SUBQUERY = "order_by_in_subquery"
    UNION_INSTEAD_OF_UNION_ALL = "union_instead_of_union_all"


class QueryComplexity(str, Enum):
    """Query complexity classification levels."""

    SIMPLE = "simple"
    MODERATE = "moderate"
    COMPLEX = "complex"
    VERY_COMPLEX = "very_complex"


class SlowQueryInput(BaseModel):
    """Input model representing a slow SQL query for optimization."""

    query_id: str = Field(
        default_factory=lambda: str(uuid.uuid4())[:8],
        description="Unique identifier for this query",
    )
    sql: str = Field(..., min_length=1, description="The SQL query to optimize")
    dialect: QueryDialect = Field(
        default=QueryDialect.GENERIC, description="SQL dialect"
    )
    schema_context: Optional[str] = Field(
        None, description="DDL schema definitions for additional context"
    )
    execution_plan: Optional[str] = Field(
        None, description="EXPLAIN/EXPLAIN ANALYZE output if available"
    )
    avg_execution_ms: Optional[float] = Field(
        None, ge=0.0, description="Average execution time in milliseconds"
    )
    metadata: Dict[str, Any] = Field(
        default_factory=dict, description="Additional metadata"
    )

    model_config = {"use_enum_values": True}


class QueryAnalysis(BaseModel):
    """Results of static analysis performed on a SQL query."""

    query_id: str
    anti_patterns: List[str] = Field(default_factory=list)
    complexity: str = Field(default=QueryComplexity.SIMPLE.value)
    table_count: int = 0
    join_count: int = 0
    subquery_depth: int = 0
    has_aggregations: bool = False
    has_window_functions: bool = False
    estimated_cost_score: float = Field(
        default=0.0, ge=0.0, le=100.0, description="Estimated cost 0-100"
    )
    suggestions: List[str] = Field(default_factory=list)

    model_config = {"use_enum_values": True}

    @property
    def is_high_cost(self) -> bool:
        """Return True if the query has a high estimated cost score."""
        return self.estimated_cost_score > 70.0

    @property
    def anti_pattern_count(self) -> int:
        """Return the number of detected anti-patterns."""
        return len(self.anti_patterns)
