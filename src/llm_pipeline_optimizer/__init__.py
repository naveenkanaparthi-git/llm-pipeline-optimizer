"""LLM Pipeline Optimizer — AI-powered SQL query optimization using Claude."""

__version__ = "0.1.0"
__author__ = "Naveen Kanaparthi"
__email__ = "naveenkanaparthi9@gmail.com"

from .config import Config, get_config
from .core.analyzer import QueryAnalyzer
from .core.optimizer import PipelineOptimizer
from .models.optimization import OptimizationReport
from .models.query import QueryDialect, SlowQueryInput

__all__ = [
    "__version__",
    "Config",
    "get_config",
    "QueryAnalyzer",
    "PipelineOptimizer",
    "SlowQueryInput",
    "QueryDialect",
    "OptimizationReport",
]
