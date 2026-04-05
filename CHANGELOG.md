# Changelog

All notable changes to **LLM Pipeline Optimizer** are documented here.

## [0.1.0] — 2026-04-05

### Added
- Initial release of LLM Pipeline Optimizer
- `QueryAnalyzer` — static SQL analysis with sqlglot AST parsing
- `SQLParser` — detects 11 SQL anti-patterns including SELECT *, cartesian joins,
  leading wildcards, NOT IN subqueries, and ORDER BY in subqueries
- `ClaudeService` — Anthropic Claude API integration with structured JSON prompt/parse
- `QueryBenchmarker` — DuckDB in-memory benchmarking with multi-run timing statistics
- `PipelineOptimizer` — three-stage orchestrator: static analysis → LLM → benchmark
- `MetricsCollector` — session-scoped metrics tracking tokens, latency, and errors
- Full Pydantic v2 data models for queries, analyses, and optimization reports
- 55+ pytest tests (unit + integration) with mocked Claude API
- GitHub Actions CI workflow
- Supports BigQuery, Snowflake, PostgreSQL, MySQL, Spark, DuckDB dialects
