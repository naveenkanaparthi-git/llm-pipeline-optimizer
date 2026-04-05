# LLM Pipeline Optimizer — Architecture

## System Overview

```mermaid
C4Context
    title LLM Pipeline Optimizer — System Context

    Person(user, "Data Engineer", "Submits slow SQL queries for optimization")
    System(optimizer, "LLM Pipeline Optimizer", "Analyzes queries, calls Claude API, benchmarks results")
    System_Ext(claude, "Anthropic Claude API", "Provides AI-powered optimization suggestions")
    System_Ext(duckdb, "DuckDB (in-memory)", "Benchmarks original vs optimized SQL")

    Rel(user, optimizer, "Submits slow queries via CLI or Python API")
    Rel(optimizer, claude, "Sends structured prompts, receives JSON optimization reports")
    Rel(optimizer, duckdb, "Executes queries for before/after timing")
```

## Component Diagram

```mermaid
C4Component
    title LLM Pipeline Optimizer — Internal Components

    Container_Boundary(core, "Core Layer") {
        Component(optimizer, "PipelineOptimizer", "Python class", "Orchestrates all three pipeline stages")
        Component(analyzer, "QueryAnalyzer", "Python class", "Static SQL analysis without API calls")
        Component(benchmarker, "QueryBenchmarker", "Python class", "DuckDB timing and comparison")
    }

    Container_Boundary(services, "Services Layer") {
        Component(parser, "SQLParser", "sqlglot-based", "AST parsing, anti-pattern detection, cost scoring")
        Component(claude, "ClaudeService", "anthropic SDK", "Claude API client with structured JSON prompts")
        Component(metrics, "MetricsCollector", "Python class", "Session-scoped token and latency tracking")
    }

    Container_Boundary(models, "Data Models") {
        Component(query_m, "SlowQueryInput", "Pydantic v2", "Input query with context")
        Component(analysis_m, "QueryAnalysis", "Pydantic v2", "Static analysis results")
        Component(report_m, "OptimizationReport", "Pydantic v2", "Full optimization output")
    }

    Rel(optimizer, analyzer, "Calls for static analysis")
    Rel(optimizer, claude, "Calls for LLM optimization")
    Rel(optimizer, benchmarker, "Optionally benchmarks")
    Rel(analyzer, parser, "Uses for SQL parsing")
    Rel(claude, metrics, "Records token usage")
```

## Optimization Pipeline

```mermaid
flowchart TD
    A[SlowQueryInput] --> B[Stage 1: Static Analysis]
    B --> B1[SQLParser: anti-pattern detection]
    B --> B2[Complexity scoring]
    B --> B3[Cost estimation 0-100]
    B1 & B2 & B3 --> C[QueryAnalysis]
    C --> D[Stage 2: Claude LLM]
    D --> D1[Build structured prompt\nwith query + schema + plan]
    D1 --> D2[Anthropic Claude API\nclaude-sonnet-4-6]
    D2 --> D3[Parse JSON response]
    D3 --> E[OptimizationReport\nwith suggestions + rewritten SQL]
    E --> F{Benchmarking\nenabled?}
    F -- yes --> G[Stage 3: DuckDB Benchmark]
    G --> G1[Execute original SQL\n× N runs]
    G --> G2[Execute optimized SQL\n× N runs]
    G1 & G2 --> H[BenchmarkResult\nspeedup factor]
    H --> I[Final Report]
    F -- no --> I
```

## Anti-Pattern Detection

The `SQLParser` uses sqlglot AST traversal to detect 11 anti-patterns:

| Anti-Pattern | Detection Method | Performance Impact |
|---|---|---|
| `select_star` | AST `Star` node | Medium — excess I/O |
| `missing_where` | AST + text | HIGH — full table scan |
| `cartesian_join` | JOIN without ON/USING | CRITICAL — O(n²) rows |
| `nested_subquery` | AST depth > 2 | High — repeated scans |
| `leading_wildcard` | Text `LIKE '%` | High — no index use |
| `inefficient_not_in` | Text `NOT IN (SELECT` | High — NULL semantics |
| `order_by_in_subquery` | AST subquery + ORDER | Low — wasted sort |
| `union_instead_of_union_all` | AST `Union` node | Medium — dedup cost |

## Data Flow

```
User Input (SQL + optional: dialect, schema DDL, EXPLAIN plan, avg_ms)
    ↓
SlowQueryInput (Pydantic validated)
    ↓
QueryAnalyzer.analyze()
    ├─ SQLParser.detect_anti_patterns()   → List[str]
    ├─ SQLParser.get_complexity()         → "simple"|"moderate"|"complex"|"very_complex"
    ├─ SQLParser.count_tables()           → int
    ├─ SQLParser.count_joins()            → int
    └─ SQLParser.estimate_cost_score()    → float 0-100
    ↓
QueryAnalysis (Pydantic)
    ↓
ClaudeService.optimize_query(query, analysis)
    ├─ Build prompt (system + user with SQL + schema + plan + timing)
    ├─ anthropic.Anthropic().messages.create(...)
    └─ _parse_response() → OptimizationReport
    ↓
OptimizationReport
    ├─ analysis_summary: str
    ├─ anti_patterns_found: List[str]
    ├─ suggestions: List[OptimizationSuggestion]
    └─ optimized_query: OptimizedQuery
    ↓ (optional)
QueryBenchmarker.compare_queries(original_sql, optimized_sql)
    ├─ DuckDB execute × N runs → original BenchmarkResult
    └─ DuckDB execute × N runs → optimized BenchmarkResult
    ↓
Final OptimizationReport with speedup_factor
```
