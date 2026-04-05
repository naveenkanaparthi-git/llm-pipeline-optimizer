"""Claude API integration for SQL query optimization."""

from __future__ import annotations

import json
import logging
import time
from typing import Any, Dict, Optional, Tuple

from ..config import Config
from ..models.optimization import (
    OptimizationReport,
    OptimizationSuggestion,
    OptimizedQuery,
)
from ..models.query import QueryAnalysis, SlowQueryInput

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """\
You are an expert SQL query optimizer and database performance engineer with 15+ years \
of experience tuning queries on BigQuery, Snowflake, PostgreSQL, Spark, and DuckDB.

Analyze the given SQL query and return ONLY valid JSON matching this exact schema:
{
  "analysis_summary": "<string: 1-3 sentence analysis>",
  "anti_patterns_found": ["<string>", ...],
  "complexity_score": <float 0-100>,
  "suggestions": [
    {
      "title": "<string>",
      "description": "<string>",
      "impact": "high|medium|low",
      "category": "indexing|rewriting|partitioning|caching|materialization",
      "before_snippet": "<string or null>",
      "after_snippet": "<string or null>",
      "estimated_improvement_pct": <float or null>
    }
  ],
  "optimized_query": {
    "optimized_sql": "<full optimized SQL>",
    "explanation": "<string>",
    "changes_made": ["<string>", ...],
    "confidence_score": <float 0-1>
  }
}
Return ONLY the JSON object. No markdown, no prose outside the JSON."""

USER_TEMPLATE = """\
Optimize this SQL query.

Dialect: {dialect}
Query ID: {query_id}

Original SQL:
```sql
{sql}
```
{schema_block}
{plan_block}
{timing_block}

Focus on: anti-pattern elimination, index utilization, join order, CTE rewrites, \
predicate pushdown, partition pruning, and aggregation optimization."""


class ClaudeService:
    """
    Client wrapper around the Anthropic Claude API.

    Sends SQL queries for AI-powered optimization analysis and parses
    the structured JSON response into typed OptimizationReport objects.
    """

    def __init__(self, config: Config) -> None:
        """Initialize the Claude service with application config."""
        self.config = config
        self._client: Optional[Any] = None

    def _get_client(self) -> Any:
        """Lazily initialize and return the Anthropic client."""
        if self._client is None:
            try:
                import anthropic

                self._client = anthropic.Anthropic(
                    api_key=self.config.anthropic_api_key
                )
            except ImportError as exc:
                raise ImportError(
                    "anthropic package is required: pip install anthropic"
                ) from exc
        return self._client

    def optimize_query(
        self,
        query: SlowQueryInput,
        analysis: QueryAnalysis,
    ) -> Tuple[OptimizationReport, Dict[str, int]]:
        """
        Send a query to Claude for optimization and return a report.

        Args:
            query: The slow query input with SQL and context.
            analysis: Static analysis results to include as context.

        Returns:
            Tuple of (OptimizationReport, token_usage dict).
        """
        client = self._get_client()

        schema_block = (
            f"\nSchema context:\n```sql\n{query.schema_context}\n```"
            if query.schema_context
            else ""
        )
        plan_block = (
            f"\nExecution plan:\n```\n{query.execution_plan}\n```"
            if query.execution_plan
            else ""
        )
        timing_block = (
            f"\nCurrent avg execution: {query.avg_execution_ms:.1f}ms"
            if query.avg_execution_ms
            else ""
        )

        user_message = USER_TEMPLATE.format(
            dialect=query.dialect,
            query_id=query.query_id,
            sql=query.sql,
            schema_block=schema_block,
            plan_block=plan_block,
            timing_block=timing_block,
        )

        t0 = time.time()
        response = client.messages.create(
            model=self.config.claude_model,
            max_tokens=self.config.max_tokens,
            temperature=self.config.temperature,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_message}],
        )
        elapsed_ms = (time.time() - t0) * 1000

        token_usage: Dict[str, int] = {
            "input_tokens": response.usage.input_tokens,
            "output_tokens": response.usage.output_tokens,
        }

        report = self._parse_response(response.content[0].text, query.query_id)
        report.model_used = self.config.claude_model
        report.processing_time_ms = elapsed_ms
        report.token_usage = token_usage

        if report.optimized_query:
            report.optimized_query.original_sql = query.sql

        return report, token_usage

    def _parse_response(self, raw: str, query_id: str) -> OptimizationReport:
        """Parse Claude's JSON response into an OptimizationReport."""
        text = raw.strip()
        # Strip markdown fences if present
        if text.startswith("```"):
            lines = text.splitlines()
            text = "\n".join(lines[1:])
            if text.rstrip().endswith("```"):
                text = text.rstrip()[:-3].rstrip()

        try:
            data: Dict[str, Any] = json.loads(text)
        except json.JSONDecodeError as exc:
            logger.error("JSON parse failed: %s", exc)
            return OptimizationReport(
                query_id=query_id,
                analysis_summary=f"Response parse error: {exc}",
            )

        suggestions = [
            OptimizationSuggestion(
                title=s.get("title", "Untitled"),
                description=s.get("description", ""),
                impact=s.get("impact", "medium"),
                category=s.get("category", "rewriting"),
                before_snippet=s.get("before_snippet"),
                after_snippet=s.get("after_snippet"),
                estimated_improvement_pct=s.get("estimated_improvement_pct"),
            )
            for s in data.get("suggestions", [])
        ]

        optimized_query: Optional[OptimizedQuery] = None
        if oq_data := data.get("optimized_query"):
            optimized_query = OptimizedQuery(
                original_sql="",
                optimized_sql=oq_data.get("optimized_sql", ""),
                explanation=oq_data.get("explanation", ""),
                changes_made=oq_data.get("changes_made", []),
                confidence_score=float(oq_data.get("confidence_score", 0.8)),
            )

        return OptimizationReport(
            query_id=query_id,
            analysis_summary=data.get("analysis_summary", ""),
            anti_patterns_found=data.get("anti_patterns_found", []),
            complexity_score=float(data.get("complexity_score", 0.0)),
            suggestions=suggestions,
            optimized_query=optimized_query,
        )
