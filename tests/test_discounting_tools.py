"""Tools that read one CSV of discounting data."""

from __future__ import annotations

import sys
from types import ModuleType

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from operantkit_mcp.discounting_tools import fit_probability_discounting

pytestmark = pytest.mark.unit

# v = 100 / (1 + 2 * theta) at theta = 1/9, 1, 3 and 9 (h = 2 by construction).
PROBABILITY_CSV = "probability,value\n0.9,81.818182\n0.5,33.333333\n0.25,14.285714\n0.1,5.263158\n"


class TestFitProbabilityDiscounting:
    def test_recovers_h(self, tmp_path):
        path = tmp_path / "p.csv"
        path.write_text(PROBABILITY_CSV)
        fit = fit_probability_discounting(str(path), amount=100)
        assert fit.path == str(path.resolve())
        assert fit.amount == 100
        assert fit.h == pytest.approx(2.0, abs=1e-5)
        assert fit.r_squared == pytest.approx(1.0)
        assert fit.n == 4

    def test_bad_cell_names_the_file_and_line(self, tmp_path):
        path = tmp_path / "p.csv"
        path.write_text("probability,value\n0.9,90\n0.5,abc\n")
        with pytest.raises(ToolError) as exc_info:
            fit_probability_discounting(str(path), amount=100)
        assert str(exc_info.value) == f"{path}: line 3: value 'abc' is not a number"

    def test_missing_file_is_named(self, tmp_path):
        with pytest.raises(ToolError, match="CSV file not found"):
            fit_probability_discounting(str(tmp_path / "nope.csv"), amount=100)

    def test_bad_amount_is_reported(self, tmp_path):
        path = tmp_path / "p.csv"
        path.write_text(PROBABILITY_CSV)
        with pytest.raises(ToolError, match="amount must be positive"):
            fit_probability_discounting(str(path), amount=0)

    def test_older_session_analyzer_is_named(self, tmp_path, monkeypatch):
        path = tmp_path / "p.csv"
        path.write_text(PROBABILITY_CSV)
        # A session-analyzer without the reader: the import of its name fails.
        monkeypatch.setitem(
            sys.modules, "session_analyzer.csv_input", ModuleType("session_analyzer.csv_input")
        )
        with pytest.raises(ToolError, match="newer operantkit-session-analyzer"):
            fit_probability_discounting(str(path), amount=100)
