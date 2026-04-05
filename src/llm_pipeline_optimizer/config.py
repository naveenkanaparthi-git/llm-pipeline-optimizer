"""Configuration management for LLM Pipeline Optimizer."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Optional

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

_config: Optional["Config"] = None


@dataclass
class Config:
    """Application configuration loaded from environment variables."""

    # Anthropic API
    anthropic_api_key: str = field(
        default_factory=lambda: os.getenv("ANTHROPIC_API_KEY", "")
    )
    claude_model: str = field(
        default_factory=lambda: os.getenv("CLAUDE_MODEL", "claude-sonnet-4-6")
    )
    max_tokens: int = 4096
    temperature: float = 0.1

    # Optimization settings
    max_query_length: int = 50_000
    optimization_timeout: int = 30
    enable_benchmarking: bool = True
    benchmark_runs: int = 3

    # DuckDB settings
    duckdb_memory_limit: str = "1GB"
    duckdb_threads: int = 4

    # Output settings
    output_format: str = "rich"  # rich, json, plain
    verbose: bool = False

    def validate(self) -> None:
        """Validate that required configuration values are present."""
        if not self.anthropic_api_key:
            raise ValueError(
                "ANTHROPIC_API_KEY environment variable is required. "
                "Get your key at https://console.anthropic.com"
            )
        if self.max_tokens < 256:
            raise ValueError("max_tokens must be at least 256")
        if not 0.0 <= self.temperature <= 1.0:
            raise ValueError("temperature must be between 0.0 and 1.0")

    @classmethod
    def from_env(cls) -> "Config":
        """Create a Config instance populated from environment variables."""
        return cls()

    def is_api_configured(self) -> bool:
        """Return True if the Anthropic API key is set."""
        return bool(self.anthropic_api_key)


def get_config() -> Config:
    """Return the global singleton Config instance."""
    global _config
    if _config is None:
        _config = Config.from_env()
    return _config


def reset_config() -> None:
    """Reset the global config (useful for testing)."""
    global _config
    _config = None
