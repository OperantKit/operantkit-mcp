"""Fixed input/output tests for each tool function."""

from __future__ import annotations

import pytest

from operantkit_mcp.dsl_tools import MAX_SOURCE_CHARS, check_dsl, dsl_to_method, method_to_dsl
from operantkit_mcp.simulate import simulate

pytestmark = pytest.mark.unit

CONC = "Conc(VI30s, VI60s, COD=2s)"
# Inputs that make the dsl-py parser or printer raise something other than
# DslError (RecursionError / OverflowError / ValueError in older versions).
DEEP = "(" * 500 + "FR 5" + ")" * 500
HUGE_NUMBER = "FR " + "9" * 400
BAD_NUMBER = "FR 1.2.3"
TOO_LONG = "FR 5" + " " * MAX_SOURCE_CHARS
NON_DSL_ERROR_INPUTS = [DEEP, HUGE_NUMBER, BAD_NUMBER, TOO_LONG]
NON_DSL_ERROR_IDS = ["deep", "huge-number", "bad-number", "too-long"]
CONC_PROCEDURE = (
    "Responses were reinforced under a concurrent VI 30-s VI 60-s schedule. "
    "A 2-s changeover delay was in effect."
)


class TestCheckDsl:
    def test_normalizes_spacing(self):
        r = check_dsl("FR 5")
        assert r.ok is True
        assert r.canonical == "FR5"
        assert r.ast["schedule"] == {"type": "Atomic", "dist": "F", "domain": "R", "value": 5.0}
        assert r.error is None

    def test_compound_round_trips(self):
        assert check_dsl(CONC).canonical == CONC

    def test_parse_error_is_data_not_exception(self):
        r = check_dsl("FR5 FR")
        assert r.ok is False
        assert r.canonical is None
        assert r.error.type == "ParseError"
        assert "line 1, col 5" in r.error.message

    @pytest.mark.parametrize(
        ("source", "error_type", "words"),
        [
            (DEEP, "RecursionError", "nested too deeply"),
            (HUGE_NUMBER, "OverflowError", "too large"),
            (BAD_NUMBER, "ValueError", "1.2.3"),
            (TOO_LONG, "ValueError", str(MAX_SOURCE_CHARS)),
        ],
        ids=NON_DSL_ERROR_IDS,
    )
    def test_non_dsl_error_is_data_not_exception(self, source, error_type, words):
        # A dsl-py that already rejects these with ParseError / SemanticError
        # is fine too; what matters is that the tool returns data.
        r = check_dsl(source)
        assert r.ok is False
        assert r.canonical is None
        assert r.ast is None
        assert r.error.type in {error_type, "ParseError", "SemanticError"}
        if r.error.type == error_type:
            assert words in r.error.message, r.error

    def test_input_at_the_length_limit_is_accepted(self):
        source = "FR 5" + " " * (MAX_SOURCE_CHARS - 4)
        assert check_dsl(source).ok is True


class TestSimulate:
    def test_fr_exits_after_requested_reinforcers(self):
        r = simulate("FR3", exit_reinforcers=4, seed=0)
        assert r.reinforcers_per_operandum == [4]
        assert r.responses_per_operandum == [12]
        assert r.counts["response"] == 12

    def test_same_seed_gives_identical_result(self):
        a = simulate("FI30s", exit_reinforcers=5, seed=0)
        b = simulate("FI30s", exit_reinforcers=5, seed=0)
        assert a == b
        assert a.reinforcers_per_operandum == [5]
        assert a.session_seconds >= 150.0

    def test_concurrent_gets_one_operandum_per_component(self):
        r = simulate("Conc(VI30s, VI60s)", exit_time=300.0, seed=1)
        assert len(r.responses_per_operandum) == 2
        assert all(n > 0 for n in r.responses_per_operandum)

    def test_writes_okl_when_path_given(self, tmp_path):
        out = tmp_path / "fr3.txt"
        r = simulate("FR3", exit_reinforcers=2, output_path=str(out))
        assert r.okl_path == str(out.resolve())
        assert out.read_text().strip()

    def test_existing_output_path_is_error_data(self, tmp_path):
        out = tmp_path / "a.okl"
        first = simulate("FR3", exit_reinforcers=2, output_path=str(out))
        before = out.read_bytes()
        second = simulate("FR3", exit_reinforcers=2, output_path=str(out))
        assert first.ok is True and first.error is None
        assert second.ok is False
        assert second.error.type == "FileExistsError"
        assert str(out) in second.error.message
        assert second.okl_path is None
        assert out.read_bytes() == before

    def test_overwrite_replaces_existing_log(self, tmp_path):
        out = tmp_path / "a.okl"
        first = simulate("FR3", exit_reinforcers=2, output_path=str(out))
        before = out.read_text()
        again = simulate("FR3", exit_reinforcers=2, output_path=str(out), overwrite=True)
        assert again.ok is True
        assert again.reinforcers_per_operandum == first.reinforcers_per_operandum
        assert out.read_text() == before

    @pytest.mark.parametrize(
        "kwargs",
        [{}, {"exit_reinforcers": 1, "exit_time": 1.0}, {"exit_reinforcers": 0}, {"exit_time": -1.0}],
    )
    def test_rejects_bad_exit(self, kwargs):
        with pytest.raises(ValueError):
            simulate("FR3", **kwargs)

    def test_rejects_bad_dsl(self):
        with pytest.raises(ValueError, match="ParseError"):
            simulate("FR5 FR", exit_reinforcers=1)

    @pytest.mark.parametrize("source", NON_DSL_ERROR_INPUTS, ids=NON_DSL_ERROR_IDS)
    def test_non_dsl_error_is_value_error(self, source):
        with pytest.raises(ValueError, match=r"^\w+Error: ") as info:
            simulate(source, exit_reinforcers=1)
        assert type(info.value) is ValueError


class TestDslToMethod:
    def test_jeab_procedure_text(self):
        m = dsl_to_method(CONC)
        assert m.procedure == CONC_PROCEDURE
        assert "fleshler_hoffman_1962" in [r.key for r in m.references]
        assert m.markdown.startswith("## Method")

    def test_jaba_style_is_japanese(self):
        m = dsl_to_method("FR5", style="jaba")
        assert any("぀" <= ch <= "ヿ" or "一" <= ch <= "鿿" for ch in m.procedure)

    def test_bad_dsl_raises_value_error(self):
        with pytest.raises(ValueError):
            dsl_to_method("FR5 FR")

    @pytest.mark.parametrize("source", NON_DSL_ERROR_INPUTS, ids=NON_DSL_ERROR_IDS)
    def test_non_dsl_error_is_value_error(self, source):
        with pytest.raises(ValueError, match=r"^\w+Error: ") as info:
            dsl_to_method(source)
        assert type(info.value) is ValueError


class TestMethodToDsl:
    def test_round_trip_from_dsl_to_method(self):
        r = method_to_dsl(CONC_PROCEDURE)
        assert r.dsl == "COD = 2s\nConc(VI30s, VI60s)"
        assert r.schedules[0].dsl == "Conc(VI30s, VI60s)"
        assert r.schedules[0].source_text == "concurrent VI 30-s VI 60-s schedule"
        assert [(p.name, p.value, p.unit) for p in r.params] == [("COD", 2.0, "s")]
        assert check_dsl(r.dsl).ok

    def test_unprintable_number_gives_none_not_exception(self):
        r = method_to_dsl("Responses were reinforced under an FR " + "9" * 400 + " schedule.")
        assert r.dsl is None or check_dsl(r.dsl).ok
        assert all(s.dsl is None or check_dsl(s.dsl).ok for s in r.schedules)

    def test_too_long_text_is_value_error(self):
        with pytest.raises(ValueError, match=str(MAX_SOURCE_CHARS)):
            method_to_dsl("x" * (MAX_SOURCE_CHARS + 1))

    def test_no_schedule_gives_none(self):
        r = method_to_dsl("Subjects were four pigeons.")
        assert r.dsl is None
        assert r.schedules == []
