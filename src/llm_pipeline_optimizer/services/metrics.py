"""Metrics collection and session tracking for the optimization pipeline."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


@dataclass
class MetricPoint:
    """A single named metric measurement."""

    name: str
    value: float
    unit: str
    timestamp: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    labels: Dict[str, str] = field(default_factory=dict)


@dataclass
class SessionMetrics:
    """Accumulated metrics for one optimization session."""

    session_id: str
    start_time: float = field(default_factory=time.time)
    queries_processed: int = 0
    total_suggestions: int = 0
    high_impact_suggestions: int = 0
    api_calls: int = 0
    total_input_tokens: int = 0
    total_output_tokens: int = 0
    total_processing_ms: float = 0.0
    errors: List[str] = field(default_factory=list)

    @property
    def elapsed_seconds(self) -> float:
        """Seconds elapsed since the session started."""
        return time.time() - self.start_time

    @property
    def avg_processing_ms(self) -> float:
        """Average processing time per query in milliseconds."""
        if self.queries_processed == 0:
            return 0.0
        return self.total_processing_ms / self.queries_processed

    @property
    def total_tokens(self) -> int:
        """Total API tokens consumed in this session."""
        return self.total_input_tokens + self.total_output_tokens

    @property
    def error_count(self) -> int:
        """Number of errors recorded in this session."""
        return len(self.errors)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize session metrics to a plain dictionary."""
        return {
            "session_id": self.session_id,
            "queries_processed": self.queries_processed,
            "total_suggestions": self.total_suggestions,
            "high_impact_suggestions": self.high_impact_suggestions,
            "api_calls": self.api_calls,
            "total_input_tokens": self.total_input_tokens,
            "total_output_tokens": self.total_output_tokens,
            "total_tokens": self.total_tokens,
            "total_processing_ms": self.total_processing_ms,
            "avg_processing_ms": self.avg_processing_ms,
            "elapsed_seconds": self.elapsed_seconds,
            "error_count": self.error_count,
        }


class TimerContext:
    """Context manager for measuring elapsed time of a code block."""

    def __init__(self, name: str, points: List[MetricPoint]) -> None:
        """Prepare a timer for the given operation name."""
        self.name = name
        self._points = points
        self._start: float = 0.0
        self.elapsed_ms: float = 0.0

    def __enter__(self) -> "TimerContext":
        self._start = time.perf_counter()
        return self

    def __exit__(self, *_: Any) -> None:
        self.elapsed_ms = (time.perf_counter() - self._start) * 1000.0
        self._points.append(
            MetricPoint(name=self.name, value=self.elapsed_ms, unit="ms")
        )


class MetricsCollector:
    """
    Collect and aggregate metrics across optimization sessions.

    Maintains per-session counters and a global time-series of MetricPoints
    for later export or analysis.
    """

    def __init__(self) -> None:
        """Initialize an empty metrics collector."""
        self._sessions: Dict[str, SessionMetrics] = {}
        self._points: List[MetricPoint] = []

    def start_session(self, session_id: str) -> SessionMetrics:
        """Create and register a new session, returning its metrics object."""
        session = SessionMetrics(session_id=session_id)
        self._sessions[session_id] = session
        logger.debug("Metrics session started: %s", session_id)
        return session

    def get_session(self, session_id: str) -> Optional[SessionMetrics]:
        """Retrieve session metrics by ID, or None if not found."""
        return self._sessions.get(session_id)

    def record_query(
        self,
        session_id: str,
        suggestions_count: int,
        high_impact_count: int,
        processing_ms: float,
        token_usage: Dict[str, int],
    ) -> None:
        """Update session counters after processing one query."""
        session = self._sessions.get(session_id)
        if session is None:
            logger.warning("record_query: unknown session %s", session_id)
            return

        session.queries_processed += 1
        session.total_suggestions += suggestions_count
        session.high_impact_suggestions += high_impact_count
        session.api_calls += 1
        session.total_input_tokens += token_usage.get("input_tokens", 0)
        session.total_output_tokens += token_usage.get("output_tokens", 0)
        session.total_processing_ms += processing_ms

        self._points.append(
            MetricPoint(
                name="query.processing_time",
                value=processing_ms,
                unit="ms",
                labels={"session_id": session_id},
            )
        )

    def record_error(self, session_id: str, error: str) -> None:
        """Append an error message to the session error log."""
        session = self._sessions.get(session_id)
        if session:
            session.errors.append(error)

    def get_summary(self, session_id: str) -> Dict[str, Any]:
        """Return a serializable summary dict for the specified session."""
        session = self._sessions.get(session_id)
        if session is None:
            return {}
        return session.to_dict()

    def time_operation(self, name: str) -> TimerContext:
        """Return a context manager that times the enclosed block."""
        return TimerContext(name, self._points)

    def all_points(self) -> List[MetricPoint]:
        """Return all recorded metric points."""
        return list(self._points)

    def reset(self) -> None:
        """Clear all sessions and metric points (useful for testing)."""
        self._sessions.clear()
        self._points.clear()
