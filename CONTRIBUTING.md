# Contributing to LLM Pipeline Optimizer

Thank you for your interest in contributing!

## Development Setup

```bash
git clone https://github.com/naveenkanaparthi-git/llm-pipeline-optimizer
cd llm-pipeline-optimizer
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
cp .env.example .env
# Add your ANTHROPIC_API_KEY to .env
```

## Running Checks

```bash
make format      # Auto-format with black
make lint        # Lint with ruff
make typecheck   # Type-check with mypy
make test        # Run all tests
make pre-push    # Run all checks before pushing
```

## Testing

Tests are in `tests/`. Unit tests mock the Claude API so no API key is required.
Integration tests use DuckDB in-memory — also no external services needed.

```bash
pytest tests/ -v --tb=short
pytest tests/unit/ -v          # Unit tests only
pytest tests/integration/ -v   # Integration tests only
```

## Code Style

- Python 3.11+, type hints on every function
- Docstrings on all public functions and classes
- Line length: 88 characters (black default)
- Import order managed by ruff

## Submitting Changes

1. Create a feature branch: `git checkout -b feat/my-feature`
2. Make changes, run `make pre-push`
3. Commit: `git commit -m "feat: description"`
4. Push and open a PR against `main`
