"""summarize_okl and analyze_okl count over the time a schedule was in effect.

The log has 60 s of habituation, an FR 5 session of 51 s that ends at the
fifth reinforcer, and 59 s after the session.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from operantkit_mcp.okl_tools import analyze_okl, summarize_okl

pytestmark = pytest.mark.unit

FIXTURES = Path(__file__).parent / "fixtures"
HEADER = """\
# OKL v1
# session_name = "s"
# clock_type = "ManualClock"
# session_start = 0.0
# events:
#   response          : id:int operandum:int? device_time:float?
#   reinforcer_start  : id:int potency:float operandum:int?
#   reinforcer_end    : id:int operandum:int?
#   state_change      : from:str to:str
#   phase_enter       : label:str name:str? time:str? location:str? cue:str?
#   phase_exit        : label:str ended_by:str?
# ---
"""
RUN = "state_change\tIDLE\tRUNNING"
FINISH = "state_change\tRUNNING\tFINISHED"


class Log:
    """Collects OKL lines; numbers responses and reinforcers."""

    def __init__(self) -> None:
        self.lines: list[str] = []
        self.responses = 0
        self.reinforcers = 0

    def add(self, t: float, line: str) -> None:
        self.lines.append(f"{t}\t{line}")

    def respond(self, *times: float, operandum: str = "-") -> None:
        for t in times:
            self.responses += 1
            self.add(t, f"response\t{self.responses}\t{operandum}\t-")

    def reinforce(self, t: float, operandum: str = "-") -> None:
        self.reinforcers += 1
        n = self.reinforcers
        self.add(t, f"reinforcer_start\t{n}\t1.0\t{operandum}")
        self.add(t, "state_change\tRUNNING\tREINFORCING")
        self.add(t + 1, f"reinforcer_end\t{n}\t{operandum}")
        self.add(t + 1, "state_change\tREINFORCING\tRUNNING")

    def write(self, path: Path) -> str:
        path.write_text(HEADER + "\n".join(self.lines) + "\n", encoding="utf-8")
        return str(path)


def _habituation(log: Log) -> None:
    log.add(0.0, "phase_enter\thabituation\t-\t-\t-\t-")
    log.respond(*(2.5 + 5 * i for i in range(12)))
    log.add(60.0, "phase_exit\thabituation\texperimenter")


def _training(log: Log, start: float = 60.0, label: str = "training") -> None:
    log.add(start, f"phase_enter\t{label}\tctxA\t-\t-\t-")
    log.add(start, RUN)
    for i in range(1, 26):
        log.respond(start + 2 * i)
        if i % 5 == 0:
            log.reinforce(start + 2 * i)
    log.add(start + 51, FINISH)
    log.add(start + 51, f"phase_exit\t{label}\treinforcers")


@pytest.fixture
def phases(tmp_path):
    log = Log()
    _habituation(log)
    _training(log)
    log.add(111.0, "phase_enter\tpost\t-\t-\t-\t-")
    log.respond(130.0, 150.0)
    log.add(170.0, "phase_exit\tpost\ttime")
    return log.write(tmp_path / "phases.okl")


@pytest.fixture
def training_only(tmp_path):
    log = Log()
    _training(log)
    return log.write(tmp_path / "training.okl")


@pytest.fixture
def two_sessions(tmp_path):
    log = Log()
    _training(log, 0.0, "A")
    _training(log, 1000.0, "B")
    return log.write(tmp_path / "two.okl")


class TestSummarize:
    def test_counts_cover_the_schedule_only(self, phases):
        s = summarize_okl(phases)
        assert s.session_seconds == 51.0
        assert s.counts["response"] == 25
        assert s.counts["reinforcer_start"] == 5
        assert [(o.operandum, o.responses, o.reinforcers) for o in s.operanda] == [(None, 25, 5)]

    def test_log_seconds_runs_to_the_last_line(self, phases):
        assert summarize_okl(phases).log_seconds == 170.0

    def test_each_phase(self, phases):
        got = [
            (p.label, p.start_time, p.end_time, p.seconds, p.responses, p.reinforcers, p.ended_by)
            for p in summarize_okl(phases).phases
        ]
        assert got == [
            ("habituation", 0.0, 60.0, 60.0, 12, 0, "experimenter"),
            ("training", 60.0, 111.0, 51.0, 25, 5, "reinforcers"),
            ("post", 111.0, 170.0, 59.0, 2, 0, "time"),
        ]

    def test_phase_says_whether_a_schedule_was_in_effect(self, phases):
        s = summarize_okl(phases)
        assert [p.has_schedule for p in s.phases] == [False, True, False]
        assert s.phases[1].context == {"name": "ctxA"}
        assert len(s.phase_markers) == 6

    def test_says_how_many_responses_were_left_out(self, phases, training_only):
        assert summarize_okl(phases).notes == [
            "14 of 39 responses were made while no schedule was in effect and are not counted"
        ]
        assert summarize_okl(training_only).notes == []

    def test_open_phase_runs_to_the_last_line(self, tmp_path):
        log = Log()
        _habituation(log)
        log.add(60.0, "phase_enter\ttraining\t-\t-\t-\t-")
        log.add(60.0, RUN)
        log.respond(62.0, 65.0)
        s = summarize_okl(log.write(tmp_path / "open.okl"))
        last = s.phases[-1]
        assert (last.end_time, last.seconds, last.ended_by) == (None, 5.0, None)
        assert s.session_seconds == 5.0
        assert s.counts["response"] == 2

    def test_several_sessions_are_added_up(self, two_sessions):
        s = summarize_okl(two_sessions)
        assert s.session_seconds == 102.0
        assert s.counts["response"] == 50
        assert s.notes == [
            "a schedule was in effect in 2 separate stretches; the values cover all of them"
        ]

    def test_log_whose_schedule_never_started(self, tmp_path):
        log = Log()
        log.respond(1.0)
        log.add(2.0, "state_change\tIDLE\tFINISHED")
        s = summarize_okl(log.write(tmp_path / "never.okl"))
        assert (s.session_seconds, s.log_seconds, s.counts, s.operanda) == (0.0, 2.0, {}, [])
        assert s.notes == [
            "1 of 1 responses were made while no schedule was in effect and are not counted"
        ]

    def test_log_without_state_changes_is_counted_whole(self, tmp_path):
        log = Log()
        _habituation(log)
        log.respond(70.0)
        log.add(80.0, "phase_enter\tpost\t-\t-\t-\t-")
        log.add(90.0, "phase_exit\tpost\ttime")
        s = summarize_okl(log.write(tmp_path / "bare.okl"))
        assert s.session_seconds == 70.0  # to the last event, not to the phase line at 90 s
        assert s.log_seconds == 90.0
        assert s.counts == {"response": 13}
        assert [p.has_schedule for p in s.phases] == [None, None]
        assert s.notes == []

    def test_empty_log(self, tmp_path):
        path = tmp_path / "empty.okl"
        path.write_text(HEADER, encoding="utf-8")
        s = summarize_okl(str(path))
        assert (s.session_seconds, s.log_seconds, s.phases) == (0.0, 0.0, [])


class TestAnalyze:
    def test_default_covers_the_schedule_only(self, phases, training_only):
        a = analyze_okl(phases)
        assert (a.irt.n, a.irt.mean, a.irt.max) == (24, 2.0, 2.0)
        assert a.prp_values == [2.0, 2.0, 2.0, 2.0]
        assert (a.prps.n, a.prps.mean) == (4, 2.0)
        assert a.bouts == analyze_okl(training_only).bouts
        assert any(n.startswith("14 of 39 responses") for n in a.notes)

    def test_phase(self, phases):
        a = analyze_okl(phases, analyses=["irt"], phase="habituation")
        assert (a.irt.n, a.irt.mean) == (11, 5.0)
        assert a.notes == []

    def test_whole_log(self, phases):
        a = analyze_okl(phases, analyses=["irt", "prps"], whole_log=True)
        assert a.irt.n == 38
        assert a.prp_values == [2.0, 2.0, 2.0, 2.0, 20.0]
        assert a.notes == []

    def test_unknown_phase_names_the_phases_in_the_log(self, phases, tmp_path):
        with pytest.raises(ValueError, match="'nope'.*habituation, training, post"):
            analyze_okl(phases, phase="nope")
        with pytest.raises(ValueError, match="no phases"):
            analyze_okl(str(FIXTURES / "fi30s.okl.txt"), phase="nope")

    def test_phase_and_whole_log_exclude_each_other(self, phases):
        with pytest.raises(ValueError, match="cannot be combined"):
            analyze_okl(phases, phase="training", whole_log=True)

    def test_phase_entered_again_before_it_ends(self, tmp_path):
        log = Log()
        for t in (0.0, 5.0):
            log.add(t, "phase_enter\tx\t-\t-\t-\t-")
            log.respond(t + 1)
        log.add(10.0, "phase_exit\tx\t-")
        log.add(11.0, "phase_exit\tx\t-")
        path = log.write(tmp_path / "nested.okl")
        with pytest.raises(ValueError, match="entered again"):
            analyze_okl(path, phase="x")

    def test_repeated_phase_is_pooled(self, tmp_path):
        log = Log()
        for start in (0.0, 100.0):
            log.add(start, "phase_enter\tx\t-\t-\t-\t-")
            log.respond(start + 1, start + 4)
            log.add(start + 5, "phase_exit\tx\t-")
        a = analyze_okl(log.write(tmp_path / "again.okl"), analyses=["irt"], phase="x")
        assert (a.irt.n, a.irt.mean) == (2, 3.0)
        assert a.notes == ["phase 'x' occurs 2 times; the values cover all of them"]

    def test_nothing_is_measured_across_two_sessions(self, two_sessions):
        a = analyze_okl(two_sessions, analyses=["irt", "prps"])
        assert (a.irt.n, a.irt.max) == (48, 2.0)
        assert a.prp_values == [2.0] * 8

    def test_matching_counts_the_schedule_only(self, tmp_path):
        log = Log()
        log.respond(1.0, 2.0, 3.0, operandum="0")
        log.add(10.0, RUN)
        log.respond(11.0, 12.0, operandum="0")
        log.reinforce(12.0, operandum="0")
        log.respond(14.0, operandum="1")
        log.reinforce(14.0, operandum="1")
        log.add(15.0, FINISH)
        log.respond(16.0, operandum="1")
        m = analyze_okl(log.write(tmp_path / "conc.okl"), analyses=["matching"]).matching
        assert (m.responses, m.reinforcers) == ([2, 1], [1, 1])


class TestCumulativeRecord:
    def _png(self, tmp_path, log, name, **kwargs):
        out = tmp_path / name
        a = analyze_okl(log, analyses=[], png_path=str(out), **kwargs)
        assert a.png_path == str(out.resolve())
        return out.read_bytes()

    def test_draws_the_schedule_only(self, tmp_path, phases, training_only):
        drawn = self._png(tmp_path, phases, "a.png")
        assert drawn == self._png(tmp_path, training_only, "b.png")
        assert drawn != self._png(tmp_path, phases, "c.png", whole_log=True)
        assert drawn != self._png(tmp_path, phases, "d.png", phase="habituation")

    def test_nothing_to_draw(self, tmp_path, phases):
        log = Log()
        log.add(0.0, "phase_enter\tquiet\t-\t-\t-\t-")
        log.add(9.0, "phase_exit\tquiet\t-")
        out = tmp_path / "plots" / "quiet.png"
        a = analyze_okl(log.write(tmp_path / "quiet.okl"), analyses=[], png_path=str(out))
        assert a.png_path is None
        assert a.notes == ["png: no responses to plot; no file written"]
        assert not out.exists()
