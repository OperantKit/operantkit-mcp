"""MCP layer: tool registration, schemas, and a stdio round trip."""

from __future__ import annotations

import sys
from pathlib import Path

import anyio
import pytest
from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

TOOLS = {
    "check_dsl",
    "simulate",
    "dsl_to_method",
    "method_to_dsl",
    "summarize_okl",
    "analyze_okl",
    "fit_probability_discounting",
}
FI_OKL = str(Path(__file__).parent / "fixtures" / "fi30s.okl.txt")


async def _with_session(fn):
    params = StdioServerParameters(command=sys.executable, args=["-m", "operantkit_mcp"])
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            return await fn(session)


@pytest.mark.integration
def test_lists_tools_with_output_schema():
    async def go(session):
        return (await session.list_tools()).tools

    tools = anyio.run(_with_session, go)
    assert {t.name for t in tools} == TOOLS
    for t in tools:
        assert t.output_schema is not None, t.name
        assert t.input_schema["type"] == "object"


@pytest.mark.integration
def test_call_returns_structured_content():
    async def go(session):
        return (
            await session.call_tool("check_dsl", {"source": "FR 5"}),
            await session.call_tool("simulate", {"source": "FR3", "exit_reinforcers": 2}),
        )

    check, sim = anyio.run(_with_session, go)
    assert check.structured_content["canonical"] == "FR5"
    assert sim.structured_content["reinforcers_per_operandum"] == [2]
    assert not sim.is_error


@pytest.mark.integration
def test_bad_exit_is_tool_error():
    async def go(session):
        return await session.call_tool("simulate", {"source": "FR3"})

    r = anyio.run(_with_session, go)
    assert r.is_error


@pytest.mark.integration
def test_same_output_path_twice_returns_error_data(tmp_path):
    out = str(tmp_path / "a.okl")
    args = {"source": "Conc(VI30s, VI60s, COD=2s)", "exit_time": 60, "output_path": out}

    async def go(session):
        return (
            await session.call_tool("simulate", args),
            await session.call_tool("simulate", args),
            await session.call_tool("simulate", {**args, "overwrite": True}),
        )

    first, second, third = anyio.run(_with_session, go)
    assert not first.is_error
    assert not second.is_error
    assert second.structured_content["ok"] is False
    assert second.structured_content["error"]["type"] == "FileExistsError"
    assert not third.is_error
    assert third.structured_content["ok"] is True


@pytest.mark.integration
def test_okl_tools_over_stdio(tmp_path):
    png = tmp_path / "fi.png"

    async def go(session):
        return (
            await session.call_tool("summarize_okl", {"path": FI_OKL}),
            await session.call_tool(
                "analyze_okl",
                {"path": FI_OKL, "analyses": ["prps", "irt"], "png_path": str(png)},
            ),
            await session.call_tool("analyze_okl", {"path": FI_OKL, "analyses": ["magic"]}),
            await session.call_tool(
                "analyze_okl", {"path": FI_OKL, "analyses": ["irt"], "whole_log": True}
            ),
            await session.call_tool("analyze_okl", {"path": FI_OKL, "phase": "nope"}),
        )

    summary, analysis, bad, whole, no_phase = anyio.run(_with_session, go)
    assert summary.structured_content["counts"]["response"] == 132
    assert analysis.structured_content["prps"]["n"] == 4
    assert analysis.structured_content["irt"]["n"] == 131
    assert analysis.structured_content["bouts"] is None
    assert png.is_file()
    assert bad.is_error
    assert whole.structured_content["irt"]["n"] == 131
    assert no_phase.is_error


@pytest.mark.integration
def test_probability_discounting_over_stdio(tmp_path):
    good, bad = tmp_path / "p.csv", tmp_path / "bad.csv"
    good.write_text("probability,value\n0.9,90\n0.5,50\n0.1,10\n")
    bad.write_text("probability,value\n90,90\n50,50\n")

    async def go(session):
        return (
            await session.call_tool("fit_probability_discounting", {"path": str(good), "amount": 100}),
            await session.call_tool("fit_probability_discounting", {"path": str(bad), "amount": 100}),
        )

    fit, error = anyio.run(_with_session, go)
    assert not fit.is_error
    # Values equal to the expected value p * V: h = 1.
    assert fit.structured_content["h"] == pytest.approx(1.0, abs=1e-6)
    assert error.is_error
    assert "line 2: probability '90'" in error.content[0].text


def test_unparseable_input_over_stdio_is_error_data_not_a_crash():
    # Inputs for which older contingency-dsl raises RecursionError /
    # OverflowError instead of DslError.
    deep = "(" * 500 + "FR 5" + ")" * 500
    huge = "FR " + "9" * 400

    async def go(session):
        return (
            await session.call_tool("check_dsl", {"source": deep}),
            await session.call_tool("check_dsl", {"source": huge}),
            await session.call_tool("simulate", {"source": deep, "exit_reinforcers": 1}),
            await session.call_tool("check_dsl", {"source": "FR 5"}),
        )

    deep_r, huge_r, sim, after = anyio.run(_with_session, go)
    for r in (deep_r, huge_r):
        assert not r.is_error
        assert r.structured_content["ok"] is False
        assert r.structured_content["error"]["type"] in {
            "RecursionError",
            "OverflowError",
            "ParseError",
            "SemanticError",
        }
        assert r.structured_content["error"]["message"]
    assert sim.is_error
    assert after.structured_content["canonical"] == "FR5"
