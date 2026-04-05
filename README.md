# LLM Pipeline Optimizer

[![CI](https://github.com/naveenkanaparthi-git/llm-pipeline-optimizer/actions/workflows/ci.yml/badge.svg)](https://github.com/naveenkanaparthi-git/llm-pipeline-optimizer/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Code style: black](https://img.shields.io/badge/code%20style-black-000000.svg)](https://github.com/psf/black)
[![Linting: ruff](https://img.shields.io/badge/linting-ruff-red.svg)](https://github.com/astral-sh/ruff)
[![Anthropic Claude](https://img.shields.io/badge/AI-Claude%20Sonnet-8a2be2.svg)](https://www.anthropic.com)

> **AI-powered SQL query optimizer** that combines static AST analysis with Anthropic Claude to detect anti-patterns, rewrite slow queries, and benchmark improvements using DuckDB — all in a single Python library.

---

## Why LLM Pipeline Optimizer?

Every data team has a backlog of slow queries. Traditional query tuners give you EXPLAIN plans and generic index suggestions. **LLM Pipeline Optimizer** goes further:

1. **Static analysis first** — detects 11 SQL anti-patterns via sqlglot AST traversal (no API cost)
2. **Claude AI optimization** — sends your query (+ schema, execution plan, timing) to Claude for deep, context-aware recommendations with before/after SQL snippets
3. **DuckDB benchmarking** — executes original and optimized queries to measure real speedup
4. **Structured output** — everything returns typed Pydantic models so you can build dashboards, Slack bots, or CI gates on top

No query optimizer prompt-hacking. No hallucinated table names. Structured JSON contracts, validated every time.

---

## Architecture

```mermaid
flowchart TD
    A[SlowQueryInput\nSQL + dialect + schema + EXPLAIN] --> B[Stage 1: Static Analysis]
    B --> B1[SQLParser\nanti-pattern detection via AST]
    B --> B2[Complexity scoring\nsimple → very_complex]
    B --> B3[Cost estimation\n0–100 score]
    B1 & B2 & B3 --> C[QueryAnalysis\nPydantic model]
    C --> D[Stage 2: Claude LLM\nAnthropic claude-sonnet-4-6]
    D --> E[OptimizationReport\nsuggestions + rewritten SQL]
    E --> F{Benchmark\nenabled?}
    F -- yes --> G[Stage 3: DuckDB\nbefore/after timing]
    G --> H[speedup_factor\nBenchmarkResult]
    H --> I[Final Report]
    F -- no --> I
```

---

## Features

- **11 Anti-pattern Detectors** — SELECT *, cartesian joins, leading wildcards, NOT IN subqueries, ORDER BY in subquery, and more
- **6 SQL Dialects** — BigQuery, Snowflake, PostgreSQL, MySQL, Spark, DuckDB
- **Claude AI Integration** — structured JSON prompts with schema context, execution plans, and timing data
- **DuckDB Benchmarking** — in-memory multi-run timing with statistical summaries (min, max, avg, median)
- **Session Metrics** — track API tokens, latency, and error rates across optimization batches
- **Pydantic v2 Models** — fully typed I/O, JSON-serializable, ready for REST APIs
- **Batch Optimization** — process entire slow-query logs in one call
- **Zero-hallucination Design** — Claude responds in strict JSON; malformed responses fall back gracefully
- **Analyze-only Mode** — run static analysis without any API calls (free, instant)

---

## Quickstart

### 1. Install

```bash
git clone https://github.com/naveenkanaparthi-git/llm-pipeline-optimizer
cd llm-pipeline-optimizer
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
```

### 2. Configure

```bash
cp .env.example .env
# Edit .env and set your ANTHROPIC_API_KEY
```

Get your API key at [console.anthropic.com](https://console.anthropic.com).

### 3. Optimize a query (Python API)

```python
from llm_pipeline_optimizer import PipelineOptimizer, SlowQueryInput, Config

config = Config.from_env()  # reads ANTHROPIC_API_KEY from .env
optimizer = PipelineOptimizer(config)
optimizer.start_session()

query = SlowQueryInput(
    sql="""
    SELECT *
    FROM orders o
    JOIN customers c ON o.customer_id = c.id
    WHERE YEAR(o.created_at) = 2024
      AND c.email LIKE '%@gmail.com'
    """,
    dialect="postgres",
    avg_execution_ms=3200.0,
)

report = optimizer.optimize(query)

print(report.analysis_summary)
# → "Query uses SELECT * and a non-sargable predicate on created_at.
#    The LIKE '%@...' pattern cannot use a B-tree index."

for s in report.suggestions:
    print(f"[{s.impact.upper()}] {s.title}")
# → [HIGH] Replace SELECT * with column list
# → [HIGH] Rewrite YEAR() predicate for index use
# → [MEDIUM] Use NOT EXISTS instead of LIKE for email matching

print(report.optimized_query.optimized_sql)
# → WITH filtered_orders AS (
#       SELECT id, customer_id, amount, status, created_at
#       FROM orders
#       WHERE created_at >= '2024-01-01' AND created_at < '2025-01-01'
#   )
#   SELECT fo.id, fo.amount, c.email, c.name
#   FROM filtered_orders fo
#   JOIN customers c ON fo.customer_id = c.id
#   WHERE c.email LIKE '%@gmail.com'
```

---

## Python API Reference

### `SlowQueryInput`

| Field | Type | Required | Description |
|---|---|---|---|
| `sql` | `str` | Yes | The SQL query to optimize |
| `dialect` | `QueryDialect` | No | SQL dialect (default: `generic`) |
| `schema_context` | `str or None` | No | DDL schema for additional context |
| `execution_plan` | `str or None` | No | EXPLAIN output from your database |
| `avg_execution_ms` | `float or None` | No | Current average execution time |
| `query_id` | `str` | No | Auto-generated 8-char ID |

### `OptimizationReport`

| Property | Type | Description |
|---|---|---|
| `analysis_summary` | `str` | Claude's 1-3 sentence summary |
| `anti_patterns_found` | `List[str]` | Detected anti-pattern names |
| `suggestions` | `List[OptimizationSuggestion]` | Actionable recommendations |
| `optimized_query` | `OptimizedQuery or None` | Rewritten SQL with explanation |
| `speedup_factor` | `float or None` | DuckDB benchmark speedup (if enabled) |
| `high_impact_count` | `int` | Number of high-impact suggestions |
| `processing_time_ms` | `float` | Total Claude API latency |
| `token_usage` | `Dict[str, int]` | Input + output token counts |

### `OptimizationSuggestion`

| Field | Type | Description |
|---|---|---|
| `title` | `str` | Short suggestion title |
| `description` | `str` | Detailed explanation |
| `impact` | `str` | `"high"`, `"medium"`, or `"low"` |
| `category` | `str` | `indexing`, `rewriting`, `partitioning`, `caching`, `materialization` |
| `before_snippet` | `str or None` | Original SQL fragment |
| `after_snippet` | `str or None` | Optimized SQL fragment |
| `estimated_improvement_pct` | `float or None` | Estimated % improvement |

---

## Static Analysis: Anti-Pattern Reference

| Anti-Pattern | What It Means | Performance Impact |
|---|---|---|
| `select_star` | `SELECT *` fetches unused columns | Medium — excess I/O and network |
| `missing_where` | No WHERE clause — full table scan | Critical |
| `cartesian_join` | JOIN without ON/USING — O(n²) rows | Critical |
| `nested_subquery` | Subquery nesting depth > 2 | High — repeated scans |
| `leading_wildcard` | `LIKE '%value'` can't use B-tree index | High |
| `inefficient_not_in` | `NOT IN (SELECT ...)` with NULL issues | High |
| `order_by_in_subquery` | ORDER BY inside subquery is useless | Low — wasted sort |
| `union_instead_of_union_all` | UNION deduplicates with extra sort | Medium |
| `non_sargable` | Function on indexed column blocks index | High |
| `redundant_distinct` | DISTINCT on already-unique data | Medium |
| `implicit_conversion` | Type mismatch prevents index use | High |

---

## Advanced Usage

### Analyze without API call

```python
from llm_pipeline_optimizer import PipelineOptimizer, SlowQueryInput, Config

config = Config(anthropic_api_key="")  # no key needed for static analysis
optimizer = PipelineOptimizer(config)

query = SlowQueryInput(sql="SELECT * FROM orders WHERE YEAR(created_at) = 2024")
analysis = optimizer.analyze_only(query)

print(analysis.anti_patterns)         # ['select_star', 'non_sargable']
print(analysis.complexity)            # 'simple'
print(analysis.estimated_cost_score)  # 25.0
```

### Batch optimization

```python
queries = [
    SlowQueryInput(sql=sql1, dialect="bigquery"),
    SlowQueryInput(sql=sql2, dialect="snowflake", avg_execution_ms=8000.0),
    SlowQueryInput(sql=sql3, schema_context=ddl),
]

reports = optimizer.optimize_batch(queries)

for report in reports:
    print(f"{report.query_id}: {report.high_impact_count} high-impact suggestions")
```

### With DuckDB benchmarking

```python
optimizer = PipelineOptimizer(config, enable_benchmarking=True)
optimizer.start_session()

report = optimizer.optimize(query, benchmark=True)

if report.speedup_factor:
    print(f"Speedup: {report.speedup_factor:.2f}x")
    print(f"Before: {report.original_benchmark.avg_ms:.1f} ms")
    print(f"After:  {report.optimized_benchmark.avg_ms:.1f} ms")
```

### With schema context

```python
ddl = """
CREATE TABLE orders (
    id          BIGINT PRIMARY KEY,
    customer_id BIGINT,
    amount      NUMERIC(12,2),
    status      VARCHAR(50),
    created_at  TIMESTAMP
);
CREATE INDEX idx_orders_created_at ON orders (created_at);
"""

query = SlowQueryInput(
    sql="SELECT * FROM orders WHERE YEAR(created_at) = 2024",
    schema_context=ddl,
    dialect="postgres",
    avg_execution_ms=4500.0,
)

report = optimizer.optimize(query)
# Claude now knows about the existing index and will recommend
# rewriting YEAR(created_at) = 2024 to use the index range scan.
```

### With execution plan context

```python
explain_output = """
Seq Scan on orders  (cost=0.00..18450.00 rows=950000 width=64)
  Filter: (date_part('year'::text, created_at) = 2024::double precision)
JIT:
  Functions: 2
  Options: Inlining true, Optimization true, Expressions true, Deforming true
"""

query = SlowQueryInput(
    sql="SELECT * FROM orders WHERE YEAR(created_at) = 2024",
    execution_plan=explain_output,
    dialect="postgres",
    avg_execution_ms=12000.0,
)

report = optimizer.optimize(query)
# Claude receives the EXPLAIN output and will note that a Seq Scan
# is occurring and recommend an index range rewrite.
```

### Export report as JSON

```python
import json

report = optimizer.optimize(query)
print(json.dumps(report.to_summary_dict(), indent=2))

# Full report (all fields)
print(report.model_dump_json(indent=2))
```

### Session metrics

```python
optimizer.start_session()

# Optimize multiple queries...
for query in slow_queries:
    optimizer.optimize(query)

metrics = optimizer.get_session_metrics()
print(f"Total queries:      {metrics.total_queries}")
print(f"Total input tokens: {metrics.total_input_tokens}")
print(f"Total output tokens:{metrics.total_output_tokens}")
print(f"Total API latency:  {metrics.total_latency_ms:.0f} ms")
print(f"Error count:        {metrics.error_count}")
```

---

## Configuration Reference

All settings can be set via environment variables or passed to `Config` directly.

| Variable | Default | Description |
|---|---|---|
| `ANTHROPIC_API_KEY` | — | **Required.** Your Anthropic API key |
| `CLAUDE_MODEL` | `claude-sonnet-4-6` | Claude model to use |
| `MAX_TOKENS` | `4096` | Maximum response tokens |
| `TEMPERATURE` | `0.1` | Response temperature (0=deterministic) |
| `DUCKDB_MEMORY_LIMIT` | `1GB` | DuckDB memory limit |
| `DUCKDB_THREADS` | `4` | DuckDB thread count |
| `BENCHMARK_RUNS` | `3` | Number of timing runs per query |
| `OUTPUT_FORMAT` | `rich` | Output format: `rich`, `json`, `plain` |
| `VERBOSE` | `false` | Enable debug logging |

You can also instantiate `Config` directly without environment variables:

```python
from llm_pipeline_optimizer import Config

config = Config(
    anthropic_api_key="sk-ant-...",
    claude_model="claude-sonnet-4-6",
    max_tokens=4096,
    temperature=0.1,
    benchmark_runs=5,
)
```

---

## Supported SQL Dialects

| Dialect | Value | Notes |
|---|---|---|
| Generic | `generic` | Default — dialect-agnostic |
| PostgreSQL | `postgres` | Includes EXPLAIN plan support |
| BigQuery | `bigquery` | Standard SQL with BigQuery extensions |
| Snowflake | `snowflake` | Snowflake SQL dialect |
| MySQL | `mysql` | MySQL 8+ |
| Apache Spark | `spark` | Spark SQL / Databricks |
| DuckDB | `duckdb` | DuckDB analytical SQL |

---

## Project Structure

```
llm-pipeline-optimizer/
├── src/llm_pipeline_optimizer/
│   ├── __init__.py              # Public API exports
│   ├── config.py                # Config dataclass + env loading
│   ├── core/
│   │   ├── analyzer.py          # Static query analysis
│   │   ├── benchmarker.py       # DuckDB timing
│   │   └── optimizer.py         # Main orchestrator
│   ├── models/
│   │   ├── query.py             # SlowQueryInput, QueryAnalysis
│   │   └── optimization.py      # OptimizationReport, suggestions
│   └── services/
│       ├── claude_service.py    # Anthropic API client
│       ├── sql_parser.py        # sqlglot-based SQL analysis
│       └── metrics.py           # Session metrics tracking
├── tests/
│   ├── conftest.py              # Shared fixtures + mocked Claude
│   ├── unit/test_core.py        # 35+ unit tests
│   └── integration/
│       └── test_integration.py  # 20+ integration tests
├── data/sample/
│   ├── slow_queries.sql         # Example queries to optimize
│   └── schema.sql               # Example DDL schema
├── docs/architecture.md         # C4 architecture diagrams
├── .github/workflows/ci.yml     # GitHub Actions CI
├── pyproject.toml               # Build config + tool settings
├── requirements.txt
├── Makefile
└── README.md
```

---

## Development

### Prerequisites

- Python 3.11+
- An Anthropic API key (only needed for LLM optimization, not static analysis or tests)

### Setup

```bash
git clone https://github.com/naveenkanaparthi-git/llm-pipeline-optimizer
cd llm-pipeline-optimizer
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
cp .env.example .env
# Open .env and set ANTHROPIC_API_KEY
```

### Running tests

```bash
# All tests (Claude is mocked — no API key required)
pytest tests/ -v --tb=short

# Unit tests only (pure Python, no I/O)
pytest tests/unit/ -v

# Integration tests (uses DuckDB in-memory, Claude is mocked)
pytest tests/integration/ -v

# With coverage report
make test-cov
# Opens htmlcov/index.html
```

All tests pass **without a real Anthropic API key** — the `ClaudeService` is replaced with a `unittest.mock.MagicMock` in `tests/conftest.py` that returns a realistic `OptimizationReport`.

### Code quality

```bash
make format      # black auto-format (line length 88)
make lint        # ruff auto-fix (E, F, I rules)
make typecheck   # mypy strict mode
make pre-push    # runs format + lint + typecheck + test in sequence
```

### Adding a new anti-pattern detector

1. Open `src/llm_pipeline_optimizer/services/sql_parser.py`
2. Add a detection method `_detect_my_pattern(self, ast) -> bool`
3. Register it in `ANTI_PATTERN_CHECKS` dict with an impact weight
4. Add a test case in `tests/unit/test_core.py`
5. Document it in the Anti-Pattern Reference table above

### Adding a new dialect

The `QueryDialect` enum lives in `src/llm_pipeline_optimizer/models/query.py`. Add the new dialect value there. The `SQLParser` passes the dialect string to `sqlglot.parse()` automatically.

---

## How the Claude Prompt Works

The optimizer uses a two-message prompt:

**System message** — sets Claude's role as a senior database engineer and specifies the required JSON output schema (analysis_summary, suggestions array, optimized_query object).

**User message** — contains:
- The raw SQL query
- Detected anti-patterns from static analysis (pre-computed, so Claude doesn't have to re-detect)
- Schema DDL (if provided) so Claude knows column types and indexes
- EXPLAIN plan output (if provided) so Claude can see actual query costs
- Average execution time (if provided) as a benchmark anchor

Claude is instructed to return strict JSON. The response is parsed with `json.loads()` and validated against the `OptimizationReport` Pydantic schema. If parsing fails, the optimizer returns a partial report with the raw Claude response attached for debugging.

---

## Performance Notes

- **Static analysis** runs in < 5 ms for typical queries (sqlglot AST traversal)
- **Claude API** p50 latency is ~800 ms for claude-sonnet-4-6 with a typical prompt
- **DuckDB benchmarking** is designed for in-memory synthetic data; production timings will differ
- Set `BENCHMARK_RUNS=5` or higher for more stable timing on fast queries

---

## Security

- Never commit your `.env` file — it is listed in `.gitignore`
- The `bandit` linter is included in dev dependencies and checks for common security issues
- No query data is stored; everything is in-memory

---

## Tech Stack

| Component | Technology |
|---|---|
| AI Optimization | Anthropic Claude (`claude-sonnet-4-6`) |
| SQL Parsing | [sqlglot](https://github.com/tobymao/sqlglot) |
| Benchmarking | [DuckDB](https://duckdb.org/) |
| Data Models | [Pydantic v2](https://docs.pydantic.dev/) |
| CLI | [Typer](https://typer.tiangolo.com/) + [Rich](https://rich.readthedocs.io/) |
| Testing | pytest + unittest.mock |
| Formatting | black + ruff |
| Type Checking | mypy |
| CI | GitHub Actions |

---

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for detailed setup instructions and code style guidelines.

1. Fork the repo and create a feature branch: `git checkout -b feat/my-feature`
2. Write your changes with tests covering new behavior
3. Run `make pre-push` — all checks must pass before submitting
4. Open a PR against `main` with a clear description of the change and why it matters

Bug reports and feature requests are welcome via GitHub Issues.

---

## Roadmap

- [ ] PostgreSQL `pg_stat_statements` integration for automatic slow-query extraction
- [ ] Snowflake `QUERY_HISTORY` connector
- [ ] Slack/Teams notification integration for batch reports
- [ ] REST API server mode (FastAPI)
- [ ] Materialized view recommendation engine
- [ ] Cost estimation for BigQuery slot usage
- [ ] VS Code extension for inline query optimization

---

## License

MIT License — see [LICENSE](LICENSE) for details.

---

## Author

**Naveen Kanaparthi** — Data Engineer & AI/ML Practitioner
- GitHub: [@naveenkanaparthi-git](https://github.com/naveenkanaparthi-git)
- Email: naveenkanaparthi9@gmail.com
