"""DSL tools: syntax check, Method-section compilation, and extraction.

Each function is pure (no MCP dependency) and returns a dataclass so the
MCP layer can publish an output schema and structured content.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal, TypeVar

from contingency_dsl import DslError, analyze, format_program, from_dict, parse, to_dict
from contingency_dsl.annotations.apparatus.extension import ApparatusExtension
from contingency_dsl.annotations.measurement.extension import MeasurementExtension
from contingency_dsl.annotations.stimulus.extension import StimulusExtension
from contingency_dsl.annotations.subjects.extension import SubjectsExtension
from contingency_dsl.annotations.temporal.extension import TemporalExtension
from contingency_dsl.extensions import ExtensionRegistry
from contingency_dsl2procedure import compile_method
from contingency_procedure2dsl import extract_all

ANNOTATIONS = ExtensionRegistry.build(
    ApparatusExtension(),
    MeasurementExtension(),
    StimulusExtension(),
    SubjectsExtension(),
    TemporalExtension(),
)

MethodStyle = Literal["jeab", "jaba"]

#: Longest DSL source (or Method text) a tool accepts, in characters.
MAX_SOURCE_CHARS = 100_000

T = TypeVar("T")


def parse_source(source: str):
    """Parse DSL source with the five standard annotation extensions."""
    return parse(source, extensions=ANNOTATIONS)


@dataclass(frozen=True)
class DslErrorInfo:
    """A parse or semantic error, reported as data rather than raised."""

    type: str
    message: str


def guarded(source: str, work: Callable[[str], T], *also: type[Exception]) -> T | DslErrorInfo:
    """Run ``work(source)``; return a :class:`DslErrorInfo` instead of raising.

    Every tool that parses or prints DSL goes through here, so a source that is
    too long, nested deeper than the parser can recurse, or holds a number the
    printer cannot convert comes back as error data even when the installed
    contingency-dsl raises something other than ``DslError`` for it.
    ``also`` adds exception types (e.g. ``ScheduleConfigError``) to report as is.
    """
    if len(source) > MAX_SOURCE_CHARS:
        return DslErrorInfo(
            "ValueError",
            f"input is {len(source)} characters; the limit is {MAX_SOURCE_CHARS}",
        )
    try:
        return work(source)
    except (DslError, *also) as exc:
        return DslErrorInfo(type(exc).__name__, str(exc))
    except RecursionError:
        return DslErrorInfo(
            "RecursionError",
            "the expression is nested too deeply to process; reduce the nesting depth",
        )
    except OverflowError as exc:
        return DslErrorInfo(
            "OverflowError", f"a number in the expression is too large to process ({exc})"
        )
    except ValueError as exc:
        return DslErrorInfo("ValueError", f"a value in the expression is not valid ({exc})")


@dataclass(frozen=True)
class CheckDslResult:
    """Outcome of :func:`check_dsl`."""

    ok: bool
    canonical: str | None = None
    ast: dict[str, Any] | None = None
    warnings: list[str] = field(default_factory=list)
    error: DslErrorInfo | None = None


def check_dsl(source: str) -> CheckDslResult:
    """Parse and analyze a contingency-dsl expression.

    Returns the canonical (normalized) DSL string and the AST on success.
    Syntax and semantic errors, and inputs the parser or printer cannot handle
    (too long, nested too deeply, numbers too large), are returned in ``error``
    instead of raised.
    """

    def work(text: str) -> CheckDslResult:
        result = analyze(parse_source(text))
        return CheckDslResult(
            ok=True,
            canonical=format_program(result.program),
            ast=to_dict(result.program),
            warnings=list(result.warnings),
        )

    outcome = guarded(source, work)
    if isinstance(outcome, DslErrorInfo):
        return CheckDslResult(ok=False, error=outcome)
    return outcome


@dataclass(frozen=True)
class ReferenceInfo:
    """One bibliography entry collected during Method compilation."""

    key: str
    text: str


@dataclass(frozen=True)
class MethodResult:
    """Outcome of :func:`dsl_to_method`."""

    subjects: str
    apparatus: str
    procedure: str
    references: list[ReferenceInfo]
    markdown: str


def dsl_to_method(source: str, style: MethodStyle = "jeab") -> MethodResult:
    """Compile a DSL expression into a Method section (JEAB English or J-ABA Japanese).

    Raises ``ValueError`` when the DSL does not parse or cannot be compiled
    (too long, nested too deeply, numbers too large).
    """
    method = guarded(
        source, lambda text: compile_method(to_dict(parse_source(text)), style=style)
    )
    if isinstance(method, DslErrorInfo):
        raise ValueError(f"{method.type}: {method.message}")
    citation_format = method.style.citation_format
    return MethodResult(
        subjects=method.subjects,
        apparatus=method.apparatus,
        procedure=method.procedure,
        references=[ReferenceInfo(r.key, r.format(citation_format)) for r in method.references],
        markdown=method.to_text(),
    )


@dataclass(frozen=True)
class ExtractedSchedule:
    """One schedule recognized in Method-section text."""

    dsl: str | None
    confidence: float
    span: list[int]
    source_text: str


@dataclass(frozen=True)
class ExtractedParam:
    """One program-level parameter (e.g. COD, LH) recognized in the text."""

    name: str
    value: float | None
    unit: str | None


@dataclass(frozen=True)
class MethodToDslResult:
    """Outcome of :func:`method_to_dsl`."""

    dsl: str | None
    schedules: list[ExtractedSchedule]
    params: list[ExtractedParam]
    unrecognized_fragments: list[str]


def _program_to_dsl(program: dict[str, Any]) -> str | None:
    """Print an extracted program; ``None`` when it cannot be printed as DSL."""
    try:
        return format_program(from_dict(program))
    except (KeyError, TypeError, ValueError, OverflowError, RecursionError, DslError):
        return None


def _schedule_to_dsl(schedule_ast: dict[str, Any]) -> str | None:
    return _program_to_dsl(
        {"type": "Program", "param_decls": [], "bindings": [], "schedule": schedule_ast}
    )


def method_to_dsl(text: str) -> MethodToDslResult:
    """Extract a DSL expression from Method-section prose (rule-based layer only).

    No LLM is called. Fragments the rules could not map are listed in
    ``unrecognized_fragments`` for the caller to read. A schedule whose values
    cannot be printed as DSL (e.g. a number too large) gets ``dsl=None``.
    Raises ``ValueError`` when ``text`` is longer than ``MAX_SOURCE_CHARS``.
    """
    if len(text) > MAX_SOURCE_CHARS:
        raise ValueError(f"text is {len(text)} characters; the limit is {MAX_SOURCE_CHARS}")
    report = extract_all(text)
    program = report.to_program()
    dsl = _program_to_dsl(program) if program["schedule"] else None
    return MethodToDslResult(
        dsl=dsl,
        schedules=[
            ExtractedSchedule(
                dsl=_schedule_to_dsl(s.ast),
                confidence=s.confidence,
                span=list(s.span),
                source_text=s.source_text,
            )
            for s in report.schedules
        ],
        params=[
            ExtractedParam(
                name=str(p.ast.get("name", "")),
                value=p.ast.get("value"),
                unit=p.ast.get("time_unit"),
            )
            for p in report.params
            if p.ast.get("type") == "ParamDecl"
        ],
        unrecognized_fragments=list(report.unrecognized_fragments),
    )
