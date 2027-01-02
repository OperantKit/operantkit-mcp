"""Read and analyze OKL v1 session logs.

``summarize_okl`` uses only ``session_recorder.read_log``. ``analyze_okl``
adds the descriptive analyses and the cumulative record from
``session_analyzer``.

Both count over the time a schedule was in effect, as split by
``session_recorder.schedule_sections``: responses made before the session
starts or after it ends (habituation, a post-session period) are ordinary
``response`` lines and would otherwise be mixed in. A log without
``state_change`` lines does not say when a schedule was in effect and is
used whole.
"""

from __future__ import annotations

import math
import statistics
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from experiment_core.events import ReinforcerStartEvent, ResponseEvent
from session_analyzer import plot_cumulative_record
from session_analyzer.analytics import (
    BoutMetrics,
    PRPMetrics,
    analyze_bouts,
    analyze_prps,
    compute_prps,
    estimate_single_observation_gml,
)
from session_recorder import (
    PhaseSection,
    ScheduleSection,
    SessionEvent,
    SessionLog,
    phase_sections,
    read_log,
    read_provenance,
    schedule_sections,
)

Analysis = Literal["prps", "irt", "bouts", "matching"]
ANALYSES: tuple[str, ...] = ("prps", "irt", "bouts", "matching")


@dataclass(frozen=True)
class OperandumSummary:
    """Responses and reinforcer deliveries on one operandum (None = unlabelled)."""

    operandum: int | None
    responses: int
    reinforcers: int


@dataclass(frozen=True)
class PhaseMarkerSummary:
    kind: str
    timestamp: float
    label: str
    context: dict[str, str]


@dataclass(frozen=True)
class PhaseSummary:
    """One phase of the log.

    ``end_time`` and ``ended_by`` are None if the log does not record them;
    ``seconds`` of a phase that was not closed runs to the last line of the
    log. ``has_schedule`` is None if the log has no ``state_change`` line.
    """

    label: str
    context: dict[str, str]
    start_time: float
    end_time: float | None
    seconds: float
    ended_by: str | None
    has_schedule: bool | None
    responses: int
    reinforcers: int


@dataclass(frozen=True)
class OklSummary:
    """Header fields and event counts of one OKL v1 log.

    ``session_seconds``, ``counts`` and ``operanda`` cover the time a schedule
    was in effect, or the whole log if it has no ``state_change`` line.
    ``log_seconds`` runs from the session start in the header to the last line.

    ``versions`` are those of the software that wrote the log, by package;
    ``seed`` is that of the virtual subject and ``schedule_seed`` the one for
    the values that ``dsl`` gives no seed for. They are empty or None when the
    header does not have them.
    """

    path: str
    session_name: str
    dsl: str | None
    versions: dict[str, str]
    seed: int | None
    schedule_seed: int | None
    clock_type: str
    session_seconds: float
    log_seconds: float
    counts: dict[str, int]
    operanda: list[OperandumSummary]
    phases: list[PhaseSummary]
    phase_markers: list[PhaseMarkerSummary]
    notes: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class IrtSummary:
    """Inter-response times pooled over all operanda, in seconds."""

    n: int
    mean: float
    median: float
    std: float
    min: float
    max: float


@dataclass(frozen=True)
class MatchingSummary:
    """One-condition Generalized Matching Law estimate for operanda 0 and 1.

    sensitivity and bias come from the closed form that sets log b = 0
    (bias = 1.0); fit several conditions for a real bias estimate.
    """

    responses: list[int]
    reinforcers: list[int]
    response_proportion: float
    reinforcer_proportion: float
    log_response_ratio: float | None
    log_reinforcer_ratio: float | None
    sensitivity: float | None
    bias: float | None


@dataclass(frozen=True)
class OklAnalysis:
    """Results of the requested analyses. Analyses not requested or not computable are None."""

    path: str
    analyses: list[str]
    irt: IrtSummary | None = None
    prps: PRPMetrics | None = None
    prp_values: list[float] | None = None
    bouts: BoutMetrics | None = None
    matching: MatchingSummary | None = None
    png_path: str | None = None
    notes: list[str] = field(default_factory=list)


def _load(path: str) -> SessionLog:
    p = Path(path)
    if not p.is_file():
        raise ValueError(f"OKL file not found: {path}")
    return read_log(p)


def _times(events: Iterable[SessionEvent], kind: type) -> list[float]:
    return sorted(e.timestamp for e in events if isinstance(e, kind))


def _count(events: Iterable[SessionEvent], kind: type) -> int:
    return sum(isinstance(e, kind) for e in events)


def _per_operandum(events: Iterable[SessionEvent]) -> list[OperandumSummary]:
    responses: Counter[int | None] = Counter()
    reinforcers: Counter[int | None] = Counter()
    for e in events:
        if isinstance(e, ResponseEvent):
            responses[e.operandum] += 1
        elif isinstance(e, ReinforcerStartEvent):
            reinforcers[e.operandum] += 1
    keys = sorted(set(responses) | set(reinforcers), key=lambda k: -1 if k is None else k)
    return [OperandumSummary(k, responses[k], reinforcers[k]) for k in keys]


def _last_time(log: SessionLog) -> float:
    """Time of the last line, phase lines included."""
    times = [r.timestamp for r in log.raw_records] + [m.timestamp for m in log.phase_markers]
    return float(max(times, default=log.meta.timestamp))


def _session_seconds(log: SessionLog, sections: Sequence[ScheduleSection]) -> float:
    seconds = 0.0
    for s in sections:
        if s.start_time is None:  # no state_change line: the whole log
            last = max((e.timestamp for e in log.events), default=log.meta.timestamp)
            return float(last - log.meta.timestamp)
        end = _last_time(log) if s.end_time is None else s.end_time
        seconds += end - s.start_time
    return seconds


def _schedule_notes(log: SessionLog, sections: Sequence[ScheduleSection]) -> list[str]:
    """What a reader of values that cover ``sections`` has to know."""
    notes: list[str] = []
    total = _count(log.events, ResponseEvent)
    outside = total - sum(_count(s.events, ResponseEvent) for s in sections)
    if outside:
        notes.append(
            f"{outside} of {total} responses were made while no schedule was in effect "
            "and are not counted"
        )
    if len(sections) > 1:
        notes.append(
            f"a schedule was in effect in {len(sections)} separate stretches; "
            "the values cover all of them"
        )
    return notes


def _phase_summary(phase: PhaseSection, last_time: float) -> PhaseSummary:
    end = last_time if phase.end_time is None else phase.end_time
    return PhaseSummary(
        label=phase.label,
        context=dict(phase.context),
        start_time=phase.start_time,
        end_time=phase.end_time,
        seconds=end - phase.start_time,
        ended_by=phase.ended_by,
        has_schedule=phase.has_schedule,
        responses=_count(phase.events, ResponseEvent),
        reinforcers=_count(phase.events, ReinforcerStartEvent),
    )


def summarize_okl(path: str) -> OklSummary:
    """Summarize an OKL v1 log: header, duration, counts per event type, operandum and phase.

    The duration and the counts cover the time a schedule was in effect;
    ``phases`` gives those of each phase, with or without a schedule.
    """
    log = _load(path)
    meta = log.meta
    sections = schedule_sections(log)
    last_time = _last_time(log)
    origin = read_provenance(meta.metadata)
    dsl = meta.metadata.get("dsl") or meta.metadata.get("schedule.spec_dsl")
    return OklSummary(
        path=str(Path(path).resolve()),
        session_name=meta.session_name,
        dsl=str(dsl) if dsl is not None else None,
        versions=dict(origin.versions),
        seed=origin.seed,
        schedule_seed=origin.schedule_seed,
        clock_type=meta.clock_type,
        session_seconds=_session_seconds(log, sections),
        log_seconds=float(last_time - meta.timestamp),
        counts=dict(sorted(Counter(r.type for s in sections for r in s.raw_records).items())),
        operanda=_per_operandum(e for s in sections for e in s.events),
        phases=[_phase_summary(p, last_time) for p in phase_sections(log)],
        phase_markers=[
            PhaseMarkerSummary(m.kind, m.timestamp, m.label, dict(m.context))
            for m in log.phase_markers
        ],
        notes=_schedule_notes(log, sections),
    )


def _select(
    log: SessionLog, phase: str | None, whole_log: bool
) -> tuple[list[list[SessionEvent]], list[str]]:
    """The stretches of the log to analyze, and notes on that choice."""
    if whole_log:
        return [log.events], []
    if phase is None:
        sections = schedule_sections(log)
        return [s.events for s in sections], _schedule_notes(log, sections)
    phases = phase_sections(log)
    found = [p.events for p in phases if p.label == phase]
    if not found:
        labels = ", ".join(dict.fromkeys(p.label for p in phases))
        known = f"found: {labels}" if labels else "the log has no phases"
        raise ValueError(f"no phase {phase!r} ({known})")
    # Overlapping phases would count the events they share twice.
    is_open = 0
    for marker in log.phase_markers:
        if marker.label != phase:
            continue
        is_open = is_open + 1 if marker.kind == "enter" else max(is_open - 1, 0)
        if is_open > 1:
            raise ValueError(f"phase {phase!r} is entered again before it ends")
    if len(found) == 1:
        return found, []
    return found, [f"phase {phase!r} occurs {len(found)} times; the values cover all of them"]


def _irt_summary(irts: list[float]) -> IrtSummary | None:
    if not irts:
        return None
    return IrtSummary(
        n=len(irts),
        mean=statistics.fmean(irts),
        median=statistics.median(irts),
        std=statistics.pstdev(irts),
        min=min(irts),
        max=max(irts),
    )


def _matching(operanda: list[OperandumSummary]) -> MatchingSummary | None:
    by_index = {o.operandum: o for o in operanda}
    if set(by_index) != {0, 1}:
        return None
    b = [by_index[0].responses, by_index[1].responses]
    r = [by_index[0].reinforcers, by_index[1].reinforcers]
    gml = estimate_single_observation_gml(b[0], b[1], r[0], r[1])
    log_b = math.log10(b[0] / b[1]) if b[0] > 0 and b[1] > 0 else None
    log_r = math.log10(r[0] / r[1]) if r[0] > 0 and r[1] > 0 else None
    return MatchingSummary(
        responses=b,
        reinforcers=r,
        response_proportion=b[0] / sum(b) if sum(b) else 0.0,
        reinforcer_proportion=r[0] / sum(r) if sum(r) else 0.0,
        log_response_ratio=log_b,
        log_reinforcer_ratio=log_r,
        sensitivity=gml[0] if gml else None,
        bias=gml[1] if gml else None,
    )


def analyze_okl(
    path: str,
    analyses: list[str] | None = None,
    png_path: str | None = None,
    phase: str | None = None,
    whole_log: bool = False,
) -> OklAnalysis:
    """Run descriptive analyses on an OKL v1 log and optionally plot its cumulative record.

    Only the time a schedule was in effect is used. ``phase`` uses the phase
    of that label instead, with or without a schedule, and ``whole_log`` the
    whole log. If the choice covers several stretches, inter-response times
    and pauses are measured within each and pooled.

    ``analyses`` is any subset of ``prps``, ``irt``, ``bouts``, ``matching``
    (default: all). IRTs are pooled over operanda. ``matching`` needs
    operanda 0 and 1. When ``png_path`` is given, the cumulative record is
    written there as PNG; without responses no file is written and the
    returned ``png_path`` is None.
    """
    if phase is not None and whole_log:
        raise ValueError("phase and whole_log cannot be combined")
    requested = list(ANALYSES) if analyses is None else list(analyses)
    unknown = [a for a in requested if a not in ANALYSES]
    if unknown:
        raise ValueError(f"unknown analyses {unknown}; choose from {list(ANALYSES)}")
    log = _load(path)
    stretches, notes = _select(log, phase, whole_log)
    irts: list[float] = []
    prp_values: list[float] = []
    for events in stretches:
        responses = _times(events, ResponseEvent)
        irts += [b - a for a, b in zip(responses, responses[1:], strict=False)]
        prp_values += compute_prps(_times(events, ReinforcerStartEvent), responses)
    result: dict[str, object] = {}

    if "irt" in requested:
        result["irt"] = _irt_summary(irts)
        if result["irt"] is None:
            notes.append("irt: fewer than 2 responses")
    if "prps" in requested:
        result["prp_values"] = prp_values
        result["prps"] = analyze_prps(prp_values)
        if result["prps"] is None:
            notes.append("prps: no reinforcer followed by a response")
    if "bouts" in requested:
        result["bouts"] = analyze_bouts(irts)
        if result["bouts"] is None:
            notes.append("bouts: too few IRTs for the two-component fit")
    if "matching" in requested:
        result["matching"] = _matching(_per_operandum(e for events in stretches for e in events))
        if result["matching"] is None:
            notes.append("matching: needs responses on exactly operanda 0 and 1")

    out_png = None
    if png_path is not None:
        if any(_count(events, ResponseEvent) for events in stretches):
            target = Path(png_path)
            target.parent.mkdir(parents=True, exist_ok=True)
            plot_cumulative_record(Path(path), target, phase=phase, whole_log=whole_log)
            out_png = str(target.resolve())
        else:
            notes.append("png: no responses to plot; no file written")

    return OklAnalysis(
        path=str(Path(path).resolve()),
        analyses=requested,
        png_path=out_png,
        notes=notes,
        **result,  # type: ignore[arg-type]
    )
