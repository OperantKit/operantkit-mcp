"""Analyze discounting data from one CSV with ``session_analyzer``.

session_analyzer is imported inside the functions: with a version that does
not have these analyses the server still starts and its other tools work.

Failures are raised as ToolError: the server sends the text of any other
exception to its log only, not to the client.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from mcp.server.mcpserver.exceptions import ToolError


@dataclass(frozen=True)
class ProbabilityDiscountingFit:
    """Fit of v = V / (1 + h * theta), theta = (1 / p) - 1 (Rachlin et al., 1991)."""

    path: str
    amount: float
    h: float
    r_squared: float
    n: int


@contextmanager
def _analysis_of(path: str) -> Iterator[None]:
    """Name the file in content errors, and the package when it lacks the analysis."""
    if not Path(path).is_file():
        raise ToolError(f"CSV file not found: {path}")
    try:
        yield
    except ImportError as exc:
        raise ToolError(
            f"this tool needs a newer operantkit-session-analyzer than the installed one ({exc})"
        ) from exc
    except (OSError, RuntimeError, ValueError) as exc:
        raise ToolError(f"{path}: {exc}") from exc


def fit_probability_discounting(path: str, amount: float) -> ProbabilityDiscountingFit:
    """Fit probability discounting to a CSV with the columns probability and value."""
    with _analysis_of(path):
        from session_analyzer.analytics import fit_hyperbolic_probability_discounting
        from session_analyzer.csv_input import read_probability_csv

        probabilities, values = read_probability_csv(path)
        fit = fit_hyperbolic_probability_discounting(probabilities, values, amount=amount)
    return ProbabilityDiscountingFit(
        path=str(Path(path).resolve()),
        amount=amount,
        h=fit.h,
        r_squared=fit.r_squared,
        n=fit.n,
    )
