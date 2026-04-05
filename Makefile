.PHONY: install format lint typecheck test test-cov clean help

help:
	@echo "LLM Pipeline Optimizer — Development Commands"
	@echo "=============================================="
	@echo "  install    Install all dependencies"
	@echo "  format     Auto-format with black"
	@echo "  lint       Lint with ruff (auto-fix)"
	@echo "  typecheck  Type-check with mypy"
	@echo "  test       Run all tests"
	@echo "  test-cov   Run tests with coverage report"
	@echo "  clean      Remove build artifacts"

install:
	pip install --upgrade pip
	pip install -e ".[dev]"

format:
	black src/ tests/ --line-length 88

lint:
	ruff check src/ tests/ --fix

typecheck:
	mypy src/ --ignore-missing-imports --no-strict-optional

test:
	pytest tests/ -v --tb=short

test-cov:
	pytest tests/ -v --tb=short --cov=src --cov-report=term-missing --cov-report=html

pre-push: format lint typecheck test
	@echo "All checks passed — ready to push!"

clean:
	rm -rf build/ dist/ *.egg-info/ .pytest_cache/ .mypy_cache/ htmlcov/ .coverage
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
