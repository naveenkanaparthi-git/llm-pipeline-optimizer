"""Command-line interface for LLM Pipeline Optimizer."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from .config import Config, get_config
from .core.optimizer import PipelineOptimizer
from .models.query import QueryDialect, SlowQueryInput

app = typer.Typer(
    name="llm-optimizer",
    help="AI-powered SQL query optimizer using Anthropic Claude.",
    add_completion=False,
)
console = Console()
err_console = Console(stderr=True)

logging.basicConfig(
    level=logging.WARNING,
    format="%(asctime)s %(levelname)s %(name)s — %(message)s",
)


def _build_config(
    api_key: Optional[str], model: Optional[str], verbose: bool
) -> Config:
    """Build a Config from CLI flags and environment."""
    cfg = get_config()
    if api_key:
        cfg.anthropic_api_key = api_key
    if model:
        cfg.claude_model = model
    cfg.verbose = verbose
    if verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    return cfg


def _print_report(report, output_format: str) -> None:
    """Print an OptimizationReport in the requested format."""
    if output_format == "json":
        console.print_json(report.model_dump_json())
        return

    # Rich formatted output
    console.print(
        Panel(
            f"[bold]Query ID:[/bold] {report.query_id}\n"
            f"[bold]Model:[/bold] {report.model_used}\n"
            f"[bold]Processing time:[/bold] {report.processing_time_ms:.0f} ms\n"
            f"[bold]Tokens:[/bold] {report.token_usage}",
            title="[cyan]Optimization Report[/cyan]",
        )
    )

    if report.analysis_summary:
        console.print(Panel(report.analysis_summary, title="[yellow]Analysis[/yellow]"))

    if report.anti_patterns_found:
        console.print(
            f"\n[red]Anti-patterns detected:[/red] {', '.join(report.anti_patterns_found)}"
        )

    if report.suggestions:
        table = Table(title="Suggestions", show_lines=True)
        table.add_column("Impact", style="bold", width=8)
        table.add_column("Category", width=16)
        table.add_column("Title")
        table.add_column("Est. Improvement", width=16)
        for s in report.suggestions:
            color = {"high": "red", "medium": "yellow", "low": "green"}.get(
                s.impact, "white"
            )
            pct = (
                f"{s.estimated_improvement_pct:.0f}%"
                if s.estimated_improvement_pct
                else "—"
            )
            table.add_row(
                Text(s.impact.upper(), style=color),
                s.category,
                s.title,
                pct,
            )
        console.print(table)

    if report.optimized_query:
        oq = report.optimized_query
        console.print(
            Panel(
                oq.optimized_sql,
                title=f"[green]Optimized SQL[/green] (confidence: {oq.confidence_score:.0%})",
            )
        )
        if oq.changes_made:
            console.print("[bold]Changes made:[/bold]")
            for change in oq.changes_made:
                console.print(f"  • {change}")

    if report.speedup_factor:
        console.print(
            f"\n[green bold]Speedup: {report.speedup_factor:.2f}x[/green bold]  "
            f"({report.original_benchmark.avg_ms:.1f} ms → "
            f"{report.optimized_benchmark.avg_ms:.1f} ms)"
        )


@app.command()
def optimize(
    sql: Optional[str] = typer.Argument(None, help="SQL query string to optimize"),
    file: Optional[Path] = typer.Option(
        None, "--file", "-f", help="SQL file to optimize"
    ),
    dialect: QueryDialect = typer.Option(
        QueryDialect.GENERIC, "--dialect", "-d", help="SQL dialect"
    ),
    schema: Optional[Path] = typer.Option(
        None, "--schema", "-s", help="DDL schema file for context"
    ),
    avg_ms: Optional[float] = typer.Option(
        None, "--avg-ms", help="Current average execution time (ms)"
    ),
    benchmark: bool = typer.Option(
        False, "--benchmark", "-b", help="Benchmark with DuckDB"
    ),
    output: str = typer.Option(
        "rich", "--output", "-o", help="Output format: rich|json|plain"
    ),
    api_key: Optional[str] = typer.Option(
        None, "--api-key", envvar="ANTHROPIC_API_KEY", help="Anthropic API key"
    ),
    model: Optional[str] = typer.Option(
        None, "--model", "-m", help="Claude model name"
    ),
    verbose: bool = typer.Option(
        False, "--verbose", "-v", help="Enable verbose logging"
    ),
) -> None:
    """Optimize a SQL query using Claude AI."""
    if not sql and not file:
        err_console.print(
            "[red]Error:[/red] Provide a SQL query string or --file path."
        )
        raise typer.Exit(1)

    # Load SQL
    if file:
        if not file.exists():
            err_console.print(f"[red]File not found:[/red] {file}")
            raise typer.Exit(1)
        sql_text = file.read_text()
    else:
        sql_text = sql or ""

    # Load schema
    schema_text = None
    if schema:
        if not schema.exists():
            err_console.print(f"[red]Schema file not found:[/red] {schema}")
            raise typer.Exit(1)
        schema_text = schema.read_text()

    cfg = _build_config(api_key, model, verbose)
    if not cfg.is_api_configured():
        err_console.print("[red]Error:[/red] ANTHROPIC_API_KEY is not set.")
        raise typer.Exit(1)

    query = SlowQueryInput(
        sql=sql_text,
        dialect=dialect,
        schema_context=schema_text,
        avg_execution_ms=avg_ms,
    )

    optimizer = PipelineOptimizer(cfg, enable_benchmarking=benchmark)
    optimizer.start_session()

    with console.status("[bold green]Optimizing query with Claude...[/bold green]"):
        try:
            report = optimizer.optimize(query, benchmark=benchmark)
        except Exception as exc:
            err_console.print(f"[red]Optimization failed:[/red] {exc}")
            raise typer.Exit(1)

    _print_report(report, output)


@app.command()
def analyze(
    sql: Optional[str] = typer.Argument(None, help="SQL query to analyze"),
    file: Optional[Path] = typer.Option(None, "--file", "-f", help="SQL file"),
    dialect: QueryDialect = typer.Option(QueryDialect.GENERIC, "--dialect", "-d"),
    output: str = typer.Option(
        "rich", "--output", "-o", help="Output format: rich|json"
    ),
) -> None:
    """Run static analysis only — no API call required."""
    if not sql and not file:
        err_console.print("[red]Error:[/red] Provide a SQL query or --file path.")
        raise typer.Exit(1)

    sql_text = file.read_text() if file else (sql or "")

    from .config import Config
    from .core.optimizer import PipelineOptimizer

    cfg = Config()  # no API key needed for static analysis
    optimizer = PipelineOptimizer(cfg, enable_benchmarking=False)

    query = SlowQueryInput(sql=sql_text, dialect=dialect)
    analysis = optimizer.analyze_only(query)

    if output == "json":
        console.print_json(analysis.model_dump_json())
        return

    console.print(
        Panel(
            f"[bold]Complexity:[/bold] {analysis.complexity.upper()}\n"
            f"[bold]Tables:[/bold] {analysis.table_count}\n"
            f"[bold]Joins:[/bold] {analysis.join_count}\n"
            f"[bold]Subquery depth:[/bold] {analysis.subquery_depth}\n"
            f"[bold]Has aggregations:[/bold] {analysis.has_aggregations}\n"
            f"[bold]Has window functions:[/bold] {analysis.has_window_functions}\n"
            f"[bold]Cost score:[/bold] {analysis.estimated_cost_score:.0f}/100",
            title="[cyan]Static Analysis[/cyan]",
        )
    )

    if analysis.anti_patterns:
        console.print(f"\n[red]Anti-patterns ({len(analysis.anti_patterns)}):[/red]")
        for p in analysis.anti_patterns:
            console.print(f"  • {p}")

    if analysis.suggestions:
        console.print("\n[yellow]Rule-based suggestions:[/yellow]")
        for s in analysis.suggestions:
            console.print(f"  → {s}")


if __name__ == "__main__":
    app()
