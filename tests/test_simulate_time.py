"""Time-based schedules must advance between responses, not only at them."""

from __future__ import annotations

import pytest

from operantkit_mcp.simulate import simulate

pytestmark = pytest.mark.unit


class TestTimeAdvancesWithoutResponses:
    def test_dro_reinforces_pauses_longer_than_the_interval(self):
        # Mean IRT 20 s; about 60 % of IRTs exceed 10 s, so DRO 10-s pays.
        r = simulate("DRO 10s", exit_time=600, seed=0, virtual_rate_hz=0.05)
        assert r.reinforcers_per_operandum[0] >= 10

    def test_ft_delivers_on_time_regardless_of_responding(self):
        # FT times each interval from the previous delivery: about 600 / 5.
        r = simulate("FT 5s", exit_time=600, seed=0, virtual_rate_hz=0.05)
        assert 110 <= r.reinforcers_per_operandum[0] <= 120

    def test_ft_needs_no_responses(self):
        r = simulate("FT 5s", exit_reinforcers=10, seed=0, virtual_rate_hz=0.0001)
        assert r.responses_per_operandum == [0]
        assert r.reinforcers_per_operandum == [10]
        assert 50.0 <= r.session_seconds <= 51.0

    def test_session_ends_at_the_time_limit(self):
        r = simulate("DRO 10s", exit_time=600, seed=0, virtual_rate_hz=0.05)
        assert 600.0 <= r.session_seconds < 601.0


_FH = ' @algorithm("fleshler-hoffman", seed=1)'
_TICKS = (0.001, 0.01, 0.1, 1.0)
_TICK_SCHEDULES = ("VI 30 s" + _FH, "FI 30 s", "FR 10")


def _response_times(okl_path: str) -> list[float]:
    times = []
    with open(okl_path, encoding="utf-8") as f:
        for line in f:
            if line.startswith("#"):
                continue
            fields = line.rstrip("\n").split("\t")
            if len(fields) > 1 and fields[1] == "response":
                times.append(float(fields[0]))
    return times


class TestTickSizeDoesNotRoundResponses:
    """``tick_seconds`` paces time-based events; it must not move responses."""

    def test_response_times_do_not_depend_on_the_tick(self, tmp_path):
        runs = {}
        for tick in (0.01, 1.0):
            path = tmp_path / f"fr10_{tick}.okl"
            simulate("FR 10", exit_time=60, seed=0, tick_seconds=tick, output_path=str(path))
            runs[tick] = _response_times(str(path))
        assert runs[1.0] == pytest.approx(runs[0.01], abs=1e-9)

    @pytest.mark.parametrize("source", _TICK_SCHEDULES)
    def test_counts_do_not_depend_on_the_tick(self, source):
        results = {
            tick: simulate(source, exit_time=600, seed=0, tick_seconds=tick) for tick in _TICKS
        }
        responses = {t: r.responses_per_operandum for t, r in results.items()}
        reinforcers = {t: r.reinforcers_per_operandum for t, r in results.items()}
        assert len({tuple(v) for v in responses.values()}) == 1, responses
        assert len({tuple(v) for v in reinforcers.values()}) == 1, reinforcers

    @pytest.mark.parametrize(
        "source", ("DRL 2 s", "DRO 5 s", "Conc(VI 30 s, VI 60 s)" + _FH, "FT 30 s")
    )
    def test_counts_of_other_schedules_do_not_depend_on_the_tick(self, source):
        results = {
            tick: simulate(source, exit_time=600, seed=0, tick_seconds=tick)
            for tick in (0.01, 0.1, 1.0)
        }
        responses = {t: r.responses_per_operandum for t, r in results.items()}
        reinforcers = {t: r.reinforcers_per_operandum for t, r in results.items()}
        assert len({tuple(v) for v in responses.values()}) == 1, responses
        assert len({tuple(v) for v in reinforcers.values()}) == 1, reinforcers

    @pytest.mark.parametrize("tick", (0.01, 0.1, 0.5, 0.7, 1.0))
    def test_fixed_time_is_at_most_one_tick_late_per_interval(self, tick):
        # With no responses, only the tick can notice that an FT interval has elapsed.
        def run(t: float) -> float:
            return simulate(
                "FT 5s", exit_reinforcers=10, seed=0, virtual_rate_hz=0.0001, tick_seconds=t
            ).session_seconds

        late = run(tick) - run(0.001)
        assert -1e-6 <= late <= 10 * tick + 1e-6


_SEEDED_VI = 'VI 30 s @algorithm("fleshler-hoffman", seed=1)'


class TestSessionDoesNotOverrunExitTime:
    """A timed session stops at ``exit_time``, never a tick or a reinforcer later."""

    @pytest.mark.parametrize(
        ("source", "tick"),
        [
            # Summing 0.1 falls just short of the limit, so one more tick overshot it.
            (_SEEDED_VI, 0.1),
            # A 0.5-s reinforcer moves the 1-s grid off the limit.
            ("FR 10", 1.0),
            # A reinforcer that starts just before the limit runs past it.
            ("DRL 2 s", 0.01),
        ],
    )
    def test_one_hour_session_ends_at_the_limit(self, source, tick):
        r = simulate(source, exit_time=3600.0, seed=0, tick_seconds=tick)
        assert r.session_seconds == 3600.0

    @pytest.mark.parametrize("tick", (0.01, 0.1, 0.5, 1.0))
    @pytest.mark.parametrize("source", (_SEEDED_VI, "FI 30 s", "FR 10"))
    def test_session_seconds_never_exceed_exit_time(self, source, tick):
        r = simulate(source, exit_time=600.0, seed=0, tick_seconds=tick)
        assert r.session_seconds == 600.0

    def test_reinforcement_count_exit_is_not_capped(self):
        r = simulate("FR 10", exit_reinforcers=5, seed=0, tick_seconds=1.0)
        assert r.reinforcers_per_operandum == [5]
        assert r.session_seconds > 0
