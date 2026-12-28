"""Non-fatal findings about a netlist, delivered as data (architecture §8, §17).

Diagnostics are computed once when a :class:`~netlistmod.document.document.Netlist` is built and are
never raised. Their codes and severities are fixed by decision 0006.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Literal

from netlistmod.dialects import _XYCE, Dialect
from netlistmod.document.index import (
    _SWEEP_LOOKUP,
    Index,
    Reference,
    Scope,
    _lookup,
    _model_level,
    _path_element,
    definition_scope,
    model_binning,
    model_set,
    scope_data,
    scope_replaces_ground,
    step_quantity,
    walk_nodes,
)
from netlistmod.document.instance_params import MissingParam, instance_params
from netlistmod.document.lines import Line
from netlistmod.document.models import (
    model_type_allowed,
    model_type_outcome,
    model_type_requirement,
)
from netlistmod.document.names import instance_name, is_automatic_global, is_ground, net_name
from netlistmod.document.non_strict import non_strict_forms
from netlistmod.model._numbers import reads_as_number
from netlistmod.model.nodes import (
    AcDirective,
    BehavioralSource,
    Capacitor,
    Cccs,
    Ccvs,
    Component,
    CurrentSwitch,
    DataTable,
    DcDirective,
    FraProbe,
    FrequencyAnalyzer,
    GlobalDirective,
    GlobalParamStatement,
    IcDirective,
    IndentedLine,
    Inductor,
    LibCall,
    MeasureDirective,
    ModelStatement,
    NodesetDirective,
    OpDirective,
    OptionsDirective,
    PrintDirective,
    Resistor,
    StepDirective,
    SubcktDefinition,
    SubcktInstance,
    Title,
    TitleDirective,
    TopLevelItem,
    TranDirective,
    Transistor,
    UnknownDirective,
    Vcvs,
    VoltageSource,
    element_phrase,
)
from netlistmod.model.values import Formula, NumericValue
from netlistmod.model.xyce_levels import LevelNodes, default_level, level_nodes
from netlistmod.source import SourceText, Span

Severity = Literal["warning", "info"]
# Whether an untyped `.PREPROCESS` line is xyce's `.PREPROCESS ADDRESISTORS` (decision 0028 item
# 1) or `.PREPROCESS REMOVEUNUSED` (decision 0031 item 10), the grammar's only untyped forms of
# it, which `UNTYPED_DIRECTIVE_PRESERVED` names so; on ngspice and LTspice a `.preprocess` line is
# any unknown directive. Both are named `.PREPROCESS` as written, so the message names the two.
_UNTYPED_PREPROCESS: dict[Dialect, bool] = {
    Dialect.NGSPICE: False,
    Dialect.LTSPICE: False,
    _XYCE: True,
}


class DiagnosticCode(StrEnum):
    """The code of a diagnostic (architecture §17)."""

    UNRESOLVED_MODEL = "UNRESOLVED_MODEL"
    UNRESOLVED_SUBCKT = "UNRESOLVED_SUBCKT"
    UNRESOLVED_PARAM = "UNRESOLVED_PARAM"
    UNRESOLVED_ELEMENT = "UNRESOLVED_ELEMENT"
    DUPLICATE_DEFINITION = "DUPLICATE_DEFINITION"
    DUPLICATE_ELEMENT = "DUPLICATE_ELEMENT"
    SUBCKT_PORT_MISMATCH = "SUBCKT_PORT_MISMATCH"
    PARAM_USED_BEFORE_DEFINITION = "PARAM_USED_BEFORE_DEFINITION"
    MODEL_TYPE_MISMATCH = "MODEL_TYPE_MISMATCH"
    ENDS_NAME_MISMATCH = "ENDS_NAME_MISMATCH"
    DIALECT_GATED_SYNTAX = "DIALECT_GATED_SYNTAX"
    RKM_SOLVER_MISMATCH = "RKM_SOLVER_MISMATCH"
    UNTYPED_DIRECTIVE_PRESERVED = "UNTYPED_DIRECTIVE_PRESERVED"
    NODE_INTO_INSTANCE = "NODE_INTO_INSTANCE"
    CONTROL_SOURCE_MISMATCH = "CONTROL_SOURCE_MISMATCH"
    UNRESOLVED_NODE = "UNRESOLVED_NODE"
    FRA_PROBE_IN_IMPEDANCE_MODE = "FRA_PROBE_IN_IMPEDANCE_MODE"
    FRA_RANGE_MISSING = "FRA_RANGE_MISSING"
    INDENTED_LINE_IGNORED = "INDENTED_LINE_IGNORED"
    LIB_EXTRA_ENTRIES = "LIB_EXTRA_ENTRIES"
    NUMERIC_MODEL_NAME = "NUMERIC_MODEL_NAME"
    UNRESOLVED_DATA = "UNRESOLVED_DATA"
    ANALYSIS_IGNORED = "ANALYSIS_IGNORED"
    STEPPED_ANALYSIS_FIELD = "STEPPED_ANALYSIS_FIELD"
    STEP_IGNORED = "STEP_IGNORED"
    STEPS_WITH_OP = "STEPS_WITH_OP"
    IC_WITH_NODESET = "IC_WITH_NODESET"
    MEASURE_MODE_MISMATCH = "MEASURE_MODE_MISMATCH"
    CONDITION_IGNORED = "CONDITION_IGNORED"
    PRINT_TYPE_MISMATCH = "PRINT_TYPE_MISMATCH"
    NODE_COUNT_MISMATCH = "NODE_COUNT_MISMATCH"
    DIGIT_LEADING_MODEL = "DIGIT_LEADING_MODEL"
    MODEL_IGNORED = "MODEL_IGNORED"
    MISSING_INSTANCE_PARAM = "MISSING_INSTANCE_PARAM"
    NON_STRICT_SYNTAX = "NON_STRICT_SYNTAX"
    TITLE_LOOKS_LIKE_STATEMENT = "TITLE_LOOKS_LIKE_STATEMENT"
    TITLE_IGNORED = "TITLE_IGNORED"
    ENDL_NAME_MISMATCH = "ENDL_NAME_MISMATCH"


@dataclass(frozen=True, slots=True)
class Diagnostic:
    """One finding: its code, severity, a message, and where it is (1-based line and column)."""

    code: DiagnosticCode
    severity: Severity
    message: str
    span: Span
    line: int
    column: int


_UNRESOLVED: dict[str, tuple[DiagnosticCode, str]] = {
    "model": (DiagnosticCode.UNRESOLVED_MODEL, "model"),
    "subckt": (DiagnosticCode.UNRESOLVED_SUBCKT, "subcircuit"),
    "param": (DiagnosticCode.UNRESOLVED_PARAM, "parameter"),
    "element": (DiagnosticCode.UNRESOLVED_ELEMENT, "element"),
    "node": (DiagnosticCode.UNRESOLVED_NODE, "node"),
    # An xyce call of a user-defined function is reported as a parameter is: a `.FUNC` is
    # scoped like a `.PARAM` (scoping.md S8), and Xyce stops on an unknown one (X-M1 B6).
    "function": (DiagnosticCode.UNRESOLVED_PARAM, "function"),
    # An xyce `DATA=` field (decision 0028 item 8); Xyce stops on an unknown table.
    "data": (DiagnosticCode.UNRESOLVED_DATA, "`.DATA` table"),
}
# The reference kinds looked up in their own scope only.
_OWN_SCOPE = frozenset({"element", "node", "data"})
_ORDER = {code: position for position, code in enumerate(DiagnosticCode)}
# The solver version whose behaviour a message states (validated_on of the rule tables).
_SOLVER: dict[Dialect, str] = {
    Dialect.NGSPICE: "ngspice 47",
    Dialect.LTSPICE: "LTspice 26.1.1",
    _XYCE: "Xyce 7.10",
}
# The rules below are looked up only when a netlist has what they judge, so a dialect without an
# entry (xyce, until its milestone defines the construct) fails loudly instead of reading as
# another dialect.


@dataclass(frozen=True, slots=True)
class _InstanceNodeRule:
    """How a node named ``<instance>:<node>`` reaches into an instance: LTspice (``names.md``
    N11) and Xyce (decision 0027 item 4; ``[xyce-ref]`` §2.3.1.2 p182-183)."""

    # Whether a port of the definition is reached too (LTspice joins it; Xyce keeps a net of its
    # own, as for a missing node).
    ports: bool
    # Whether the solver stops on a path to ground, a global or nothing (LTspice); Xyce reads it
    # as a net of its own.
    stops_on_global: bool
    # Where the rule is documented, for the message.
    cited: str


# Whether, and how, a node named `<instance>:<node>` reaches into an instance; ngspice: never.
_INSTANCE_NODES: dict[Dialect, _InstanceNodeRule | None] = {
    Dialect.NGSPICE: None,
    Dialect.LTSPICE: _InstanceNodeRule(ports=True, stops_on_global=True, cited=""),
    _XYCE: _InstanceNodeRule(
        ports=False, stops_on_global=False, cited=" (Xyce reference manual §2.3.1.2 p182)"
    ),
}
# The separator of an instance path in a name an expression reads (decision 0016 item 6):
# ngspice `x1.n` and `v.x1.vq`; LTspice and Xyce `X1:n` and `X1:Vq`.
_EXPRESSION_PATHS: dict[Dialect, str] = {Dialect.NGSPICE: ".", Dialect.LTSPICE: ":", _XYCE: ":"}
# What the solver does with a `.ends` that names another subcircuit.
_ENDS_NAME_RULE: dict[Dialect, str] = {
    Dialect.NGSPICE: "ngspice does not check the name (ngspice manual §2.6.2)",
    Dialect.LTSPICE: f"{_SOLVER[Dialect.LTSPICE]} does not check the name",
    _XYCE: f"{_SOLVER[_XYCE]} does not check the name",
}
# Whether an expression's reads of nodes and sources are judged as Xyce reads them (decision 0032
# item 7): a read that resolves to nothing stops Xyce, a path into an instance is classified as
# an `.IC` condition's is, and an `I()` read of an element whose current Xyce does not read is a
# `CONTROL_SOURCE_MISMATCH`. ngspice and LTspice keep decision 0016 item 6's findings.
_XYCE_READS: dict[Dialect, bool] = {Dialect.NGSPICE: False, Dialect.LTSPICE: False, _XYCE: True}
# Whether a device accessor in an expression (`R1:R`, `rm:rsh`) stops the solver, which reads
# accessors only on `.PRINT` and `.MEASURE` lines (decision 0032 item 7; [xyce-ref] §2.2.2 p172).
_ACCESSOR_STOPS: dict[Dialect, bool] = {
    Dialect.NGSPICE: False,
    Dialect.LTSPICE: False,
    _XYCE: True,
}
# Whether an undefined controlling source of an F, H or W line stops the solver, said in the
# message (decision 0032 item 5; X-M5 B5 probes: Xyce 7.10 aborts, "refers to unknown solution
# node"). ngspice and LTspice keep the plain message.
_CONTROL_SOURCE_STOPS: dict[Dialect, bool] = {
    Dialect.NGSPICE: False,
    Dialect.LTSPICE: False,
    _XYCE: True,
}
# Whether a numeric value is checked against the dialect's number rules (ngspice only).
_VALUE_CHECKS: dict[Dialect, bool] = {Dialect.NGSPICE: True, Dialect.LTSPICE: False, _XYCE: False}
# What a repeated `.param`, `.model`, `.subckt` or (xyce) function in one scope stops the solver.
_REPEAT_STOPS: dict[Dialect, frozenset[str]] = {
    Dialect.NGSPICE: frozenset(),
    Dialect.LTSPICE: frozenset({"parameter", "model", "subcircuit"}),
    _XYCE: frozenset({"model", "subcircuit", "function"}),
}
# Whether the solver sorts the words of an R, C or L line by looking names up (xyce; decision
# 0027 item 5): a word in the model's place that names no model but a parameter is the value to
# Xyce, and a `.model` whose name reads as a number is taken as the model.
_LOOKUP_SORTS: dict[Dialect, bool] = {Dialect.NGSPICE: False, Dialect.LTSPICE: False, _XYCE: True}
# The severity and the rule of a repeated parameter where the solver runs on.
# What the solver does with two `.step` lines of one quantity (ngspice reads no `.step`).
_STEP_REPEATS: dict[Dialect, str | None] = {
    Dialect.NGSPICE: None,
    Dialect.LTSPICE: f"{_SOLVER[Dialect.LTSPICE]} stops with an error",
    # xm2-tasks 5.1 point 16 (observed).
    _XYCE: f"{_SOLVER[_XYCE]} nests the two sweeps of one quantity, silently",
}
# Whether the netlist's directives are checked against what the solver runs (decision 0028 item
# 9): repeated analyses, steps and their tables, options, conditions and measurements. The
# checks are Xyce's; ngspice and LTspice keep their findings unchanged.
_DIRECTIVE_CHECKS: dict[Dialect, bool] = {
    Dialect.NGSPICE: False,
    Dialect.LTSPICE: False,
    _XYCE: True,
}
_PARAM_REPEATS: dict[Dialect, tuple[Severity, str]] = {
    Dialect.NGSPICE: ("info", "the last assignment is used"),
    # Not reached: a repeated parameter stops LTspice (`_REPEAT_STOPS`); the entry keeps the table
    # whole, so a change there cannot fall through to another dialect's rule.
    Dialect.LTSPICE: ("warning", f"{_SOLVER[Dialect.LTSPICE]} stops with an error"),
    _XYCE: (
        "warning",
        "Xyce 7.10 uses the first definition, as its own warning says (the Xyce reference manual "
        "§2.1.26 p120 says the last)",
    ),
}


# Whether the solver reads a `.title` line after line 1.
_READS_TITLE: dict[Dialect, bool] = {
    Dialect.NGSPICE: True,
    Dialect.LTSPICE: True,
    _XYCE: False,
}


def collect_diagnostics(
    index: Index, source: SourceText, *, indented: tuple[Span, ...] = ()
) -> tuple[Diagnostic, ...]:
    """Compute every diagnostic of a netlist, in source order (decision 0006 items 7 and 8).

    ``indented`` holds the xyce indented lines inside continued statements (the parse result's
    ``indented_comments``), which are reported as an :class:`IndentedLine` is."""
    found = _part_findings(index, source)
    for part in index.sections:
        found.extend(_part_findings(part, source))
    found.extend(_section_findings(index, source))
    found.extend(_indented_finding(index, span) for span in indented)
    found.sort(key=lambda entry: (entry[3].start, entry[3].end, _ORDER[entry[0]]))
    diagnostics = []
    for code, severity, message, span in found:
        line_number, column = source.position(span.start)
        diagnostics.append(Diagnostic(code, severity, message, span, line_number, column))
    return tuple(diagnostics)


def _part_findings(index: Index, source: SourceText) -> list[Finding]:
    """The findings of a netlist, of the lines of a library outside its sections, or of one
    section."""
    found: list[Finding] = []
    found.extend(
        (DiagnosticCode.NON_STRICT_SYNTAX, "warning", form.message, form.span)
        for form in non_strict_forms(index, source)
    )
    binning = model_binning(index.root)
    supplied, missing = instance_params(index)
    found.extend(_missing_param_finding(index, entry) for entry in missing)
    for reference in index.references:
        if reference in supplied:
            continue  # every instance passes it (decision 0040 item 1)
        found.extend(_reference_findings(index, reference))
        if _NODE_COUNT_CHECKS[index.dialect]:
            found.extend(_node_count_findings(index, reference, binning))
    for scope in index.scopes:
        found.extend(_duplicate_findings(scope))
        if scope.elements and _INSTANCE_NODES[index.dialect] is not None:
            found.extend(_instance_node_findings(index, scope))
    for line in index.lines.walk():
        item = line.item
        if isinstance(item, SubcktDefinition) and item.ends.name is not None:
            if index.root.fold(item.ends.name) != index.root.fold(item.name):
                assert item.ends.name_span is not None
                checks = _ENDS_NAME_RULE[index.dialect]
                found.append(
                    (
                        DiagnosticCode.ENDS_NAME_MISMATCH,
                        "info",
                        f"`.ends {item.ends.name}` closes subcircuit `{item.name}`; {checks}",
                        item.ends.name_span,
                    )
                )
        if isinstance(item, Title) and item.command_span is not None:
            name = source.text[item.command_span.start : item.command_span.end]
            found.append(
                (
                    DiagnosticCode.TITLE_LOOKS_LIKE_STATEMENT,
                    "warning",
                    f"line 1 is the title, so its `{name}` is not read as a statement; if this "
                    "file is a library, load it with Library, and otherwise put a title line "
                    "before it",
                    item.command_span,
                )
            )
        if isinstance(item, TitleDirective) and not _READS_TITLE[index.dialect]:
            found.append(
                (
                    DiagnosticCode.TITLE_IGNORED,
                    "warning",
                    f"{_SOLVER[index.dialect]} does not know `.title`: it ignores this line, with "
                    "a warning",
                    Span(item.span.start, item.span.start + len(".title")),
                )
            )
        if isinstance(item, LibCall) and len(item.entries) > 1:
            found.append(
                (
                    DiagnosticCode.LIB_EXTRA_ENTRIES,
                    "info",
                    f"this `.LIB` call names {len(item.entries)} entries; "
                    f"{_SOLVER[index.dialect]} loads only the first, `{item.entries[0].name}`, "
                    "and ignores the rest with a warning",
                    Span(item.entries[1].span.start, item.entries[-1].span.end),
                )
            )
        if isinstance(item, ModelStatement):
            found.extend(_numeric_model_findings(index, item))
        if isinstance(item, IndentedLine):
            found.append(
                _indented_finding(index, Span(item.span.start, item.span.start + len(item.text)))
            )
        if isinstance(item, UnknownDirective):
            span = item.name_span or item.span
            named = item.name
            if _UNTYPED_PREPROCESS[index.dialect] and index.root.fold(item.name) == ".preprocess":
                # Only these forms are untyped: REPLACEGROUND is a `PreprocessDirective`.
                named = ".PREPROCESS ADDRESISTORS` or `REMOVEUNUSED"
            found.append(
                (
                    DiagnosticCode.UNTYPED_DIRECTIVE_PRESERVED,
                    "info",
                    f"`{named}` is not typed by the library and is preserved verbatim",
                    span,
                )
            )
        # Bodies are walked as their own lines, so a definition contributes only its header.
        for value in walk_nodes(item, NumericValue, bodies=False):
            if _VALUE_CHECKS[index.dialect]:
                found.extend(_value_findings(value))
    if index.dialect is Dialect.LTSPICE:
        found.extend(_fra_range_findings(index))
    if _DIRECTIVE_CHECKS[index.dialect]:
        found.extend(_directive_findings(index))
    return found


# What the solver does with a section name that an earlier section has.
_SECTION_REPEATS: dict[Dialect, str] = {
    Dialect.NGSPICE: "ngspice reads only the first when a netlist calls it",
    Dialect.LTSPICE: (
        "LTspice reads every one when a netlist calls it, and stops on a name that two of them "
        "define"
    ),
    _XYCE: (
        "Xyce reads every one when a netlist calls it, and stops on a subcircuit that two of "
        "them define"
    ),
}
# Who checks the name on `.endl`; None where the grammar refuses another name.
_ENDL_NAME_RULE: dict[Dialect, str | None] = {
    Dialect.NGSPICE: "ngspice does not check the name",
    Dialect.LTSPICE: "LTspice does not check the name",
    _XYCE: None,
}


def _section_findings(index: Index, source: SourceText) -> Iterator[Finding]:
    """The findings on the sections of a library themselves: a repeated name, and a closing line
    that names another section."""
    first: dict[str, int] = {}
    for part in index.sections:
        section = part.section
        assert section is not None
        name = part.root.fold(section.name)
        if name in first:
            yield (
                DiagnosticCode.DUPLICATE_DEFINITION,
                "warning",
                f"section `{section.name}` is defined again (line {first[name]} has it); "
                f"{_SECTION_REPEATS[index.dialect]}, and an edit in either is refused",
                section.name_span,
            )
        first.setdefault(name, source.position(section.name_span.start)[0])
        rule = _ENDL_NAME_RULE[index.dialect]
        closing = section.end_name
        if rule is not None and closing is not None and part.root.fold(closing.name) != name:
            yield (
                DiagnosticCode.ENDL_NAME_MISMATCH,
                "info",
                f"`.endl {closing.name}` closes section `{section.name}`; {rule}",
                closing.span,
            )


def _indented_finding(index: Index, span: Span) -> tuple[DiagnosticCode, Severity, str, Span]:
    """An xyce indented line (decision 0027 item 1): on its own, an :class:`IndentedLine`, or
    between a statement and its `+` line, where it is one of the statement's comments."""
    return (
        DiagnosticCode.INDENTED_LINE_IGNORED,
        "warning",
        f"this line begins with blanks, so {_SOLVER[index.dialect]} reads it as a comment and "
        "ignores it (Xyce users' manual §4.1.3.1 p43); remove the indentation if it is meant as "
        "a statement",
        span,
    )


def _reference_findings(
    index: Index, reference: Reference
) -> list[tuple[DiagnosticCode, Severity, str, Span]]:
    findings: list[tuple[DiagnosticCode, Severity, str, Span]] = []
    scope = index.scope(reference.scope)
    if reference in index.condition_nodes:
        return _condition_findings(index, scope, reference)
    read = (
        _XYCE_READS[index.dialect]
        and reference.kind in ("node", "element")
        and _is_formula_read(reference)
    )
    # An F, H or W controlling source written as a path into an instance (`X1:Vq`) is judged as
    # an `I()` read's path is (X-M5 R1): Xyce stops on a missing element and on one whose current
    # it does not read.
    control_path = (
        _XYCE_READS[index.dialect]
        and reference.kind == "element"
        and reference.target is None
        and _is_control_source(reference)
    )
    if read or control_path:
        judged = _read_findings(index, scope, reference, control=control_path)
        if judged is not None:
            return judged
    owner = reference.owner
    if (
        index.dialect is Dialect.NGSPICE
        and reference.kind == "model"
        and isinstance(owner, Capacitor)
        and owner.charge is not None
    ):
        # ngspice 47 runs the charge form and never looks the model up, so neither a missing
        # model nor its type matters (decision 0038 item 1).
        return [
            (
                DiagnosticCode.MODEL_IGNORED,
                "warning",
                f"`{owner.designator}` names the model `{reference.name}` beside its charge "
                f"`q=`: {_SOLVER[index.dialect]} runs the charge and ignores the model, without "
                f"a word; remove it with remove_model",
                reference.span,
            )
        ]
    if (
        _ACCESSOR_STOPS[index.dialect]
        and reference.kind == "param"
        and reference.target is None
        and ":" in reference.name
        and reference not in index.sweep_targets
    ):
        return [
            (
                DiagnosticCode.UNRESOLVED_PARAM,
                "warning",
                f"`{reference.name}` reads a device parameter, which Xyce reads only on `.PRINT` "
                "and `.MEASURE` lines; it stops on it here (Xyce reference manual §2.2.2 p172)",
                reference.span,
            )
        ]
    if reference.target is None and reference.kind in _UNRESOLVED:
        code, noun = _UNRESOLVED[reference.kind]
        sweep = index.sweep_targets.get(reference)
        if sweep is not None:
            noun = sweep.noun
        searched = (scope,) if reference.kind in _OWN_SCOPE else tuple(scope.chain())
        where = ", ".join(candidate.describe() for candidate in searched)
        message = f"{noun} `{reference.name}` is not defined (searched: {where})"
        severity: Severity = "warning"
        into = _into_instance(index, scope, reference) if sweep is None and not read else None
        if sweep is not None and sweep.device:
            # The device is found, so an include changes nothing: Xyce stops on the path.
            head, _, device = reference.name.rpartition(":")
            message += (
                f"; it names device `{device}` inside instance `{head}`, not one of its parameters"
            )
        elif sweep is not None and sweep.included:
            severity = "info"
            message += (
                "; it names an element inside an instance whose definition may be in an "
                "`.include` or `.lib` file, which is not read"
            )
        elif into is not None:
            severity = "info"
            what = "a node" if reference.kind == "node" else "a source"
            message += (
                f"; it names {what} inside instance `{into}`, which {_SOLVER[index.dialect]} "
                "reads and the library does not resolve"
            )
        elif any(candidate.may_define_elsewhere for candidate in searched):
            severity = "info"
            message += _elsewhere(index, "defined")
        message += _model_place_note(index, scope, reference)
        control = (
            _CONTROL_SOURCE_STOPS[index.dialect]
            and reference.kind == "element"
            and _is_control_source(reference)
        )
        if severity == "warning" and (
            sweep is not None or reference.kind == "data" or read or control
        ):
            # Observed (X-M2 B5 probes): an undefined sweep target or table stops Xyce 7.10, and
            # so does an expression's read of an undefined node or source (decision 0032 item 7)
            # and an undefined controlling source of an F, H or W (item 5; X-M5 B5 probes).
            message += f"; {_SOLVER[index.dialect]} stops on it"
        if sweep is not None and sweep.device:
            message += f"; write `{reference.name}:<param>`"
        findings.append((code, severity, message, reference.span))
    if reference in index.late_param_uses:
        findings.append(
            (
                DiagnosticCode.PARAM_USED_BEFORE_DEFINITION,
                "warning",
                f"parameter `{reference.name}` is used before its `.param` definition"
                f"{' (ngspice manual §2.11.1)' if index.dialect is Dialect.NGSPICE else ''}; "
                f"{_SOLVER[index.dialect]} still resolves it",
                reference.span,
            )
        )
    target = reference.target
    bins = index.model_bins.get(reference)
    checked = bins or ((target,) if isinstance(target, ModelStatement) else ())
    if reference.kind != "model" or not isinstance(owner, Component):
        checked = ()
    for model in checked:
        assert isinstance(owner, Component)
        if model_type_allowed(owner, model.model_type, index.dialect):
            continue
        cited = " (ngspice manual §2.5)" if index.dialect is Dialect.NGSPICE else ""
        # A set of bins is checked bin by bin (decision 0031 item 8).
        named = (
            f"model set `{reference.name}`, whose bin `{model.name}` has type"
            if bins
            else f"model `{model.name}` of type"
        )
        findings.append(
            (
                DiagnosticCode.MODEL_TYPE_MISMATCH,
                "warning",
                f"`{owner.designator}` refers to {named} `{model.model_type}`, but "
                f"{element_phrase(owner)} takes {model_type_requirement(owner, index.dialect)}"
                f"{cited}{model_type_outcome(owner, index.dialect)}",
                reference.span,
            )
        )
    if (
        index.dialect is Dialect.NGSPICE
        and reference.kind == "model"
        and isinstance(owner, Resistor)
        and owner.value is not None
        and owner.value.span.end <= reference.span.start
        and reference.name[:1].isdigit()
    ):
        findings.append(
            (
                DiagnosticCode.DIGIT_LEADING_MODEL,
                "warning",
                f"`{owner.designator}` names the model `{reference.name}`, which starts with a "
                f"digit: {_SOLVER[index.dialect]} uses it only here, after a plain number; before "
                "the value or without one it reads the name as a number and ignores the model; "
                "rename the model so it begins with a letter",
                reference.span,
            )
        )
    if (
        reference.kind == "element"
        and isinstance(owner, Cccs | Ccvs | CurrentSwitch)
        and any(reference.span == source.span for source in owner.control)
        and target is not None
        and isinstance(target, Component)
        and not isinstance(target, VoltageSource)
    ):
        findings.append(
            (
                DiagnosticCode.CONTROL_SOURCE_MISMATCH,
                "warning",
                f"`{owner.designator}` is controlled by `{reference.name}`, "
                f"{element_phrase(target)}, but the {_reference_for(owner, index.dialect)} "
                f"names an independent voltage source (`V`); "
                f"{_control_outcome(target, reference.name, index.dialect)}",
                reference.span,
            )
        )
    if (
        reference.kind == "element"
        and isinstance(owner, FraProbe)
        and isinstance(target, FrequencyAnalyzer)
        and target.impedance is not None
    ):
        findings.append(
            (
                DiagnosticCode.FRA_PROBE_IN_IMPEDANCE_MODE,
                "warning",
                f"`{owner.designator}` probes for `{target.designator}`, which measures an "
                f"impedance (`{target.impedance.name}`); {_SOLVER[index.dialect]} stops on a probe "
                'in that mode ("FRA Probe not supported")',
                reference.span,
            )
        )
    if (
        reference.kind == "subckt"
        and isinstance(reference.target, SubcktDefinition)
        and isinstance(owner, SubcktInstance)
        and len(owner.nodes) != len(reference.target.ports)
    ):
        findings.append(
            (
                DiagnosticCode.SUBCKT_PORT_MISMATCH,
                "warning",
                f"`{owner.designator}` connects {len(owner.nodes)} nodes, but subcircuit "
                f"`{reference.target.name}` has {len(reference.target.ports)} ports",
                reference.span,
            )
        )
    return findings


# What the solver does with an instance that leaves out a parameter without a default.
_MISSING_PARAM: dict[Dialect, str] = {
    Dialect.LTSPICE: f"{_SOLVER[Dialect.LTSPICE]} stops on it",
    _XYCE: (
        f"{_SOLVER[_XYCE]} stops on it, or silently uses the value that an earlier instance of "
        "the subcircuit passes"
    ),
}


def _missing_param_finding(index: Index, entry: MissingParam) -> Finding:
    """An X line that leaves out a parameter its definition reads (decision 0040 item 1)."""
    definition = entry.definition
    searched = tuple(definition.chain())
    severity: Severity = "warning"
    message = (
        f"`{entry.instance.designator}` does not pass `{entry.name}`, which "
        f"{definition.describe()} reads without a default (searched: "
        f"{', '.join(candidate.describe() for candidate in searched)})"
    )
    if any(candidate.may_define_elsewhere for candidate in searched):
        severity = "info"
        message += _elsewhere(index, "defined")
    else:
        message += f"; {_MISSING_PARAM[index.dialect]}"
    return (DiagnosticCode.MISSING_INSTANCE_PARAM, severity, message, entry.instance.subckt.span)


def _elsewhere(index: Index, done: str) -> str:
    """The end of a finding on a name that text the library does not read may define."""
    if index.section is not None:
        return (
            f"; it may be {done} in the netlist that calls this section, or in another section, "
            "file or opaque block, which is not read with it"
        )
    if index.sections:
        return (
            f"; it may be {done} in the netlist that includes this library, or in a section, "
            "another file or an opaque block, which is not read with it"
        )
    if index.library:
        return (
            f"; it may be {done} in the netlist that includes this library, or in another file or "
            "an opaque block, which is not read"
        )
    return (
        f"; it may be {done} in an `.include` or `.lib` file or an opaque block, which is not read"
    )


def _model_place_note(index: Index, scope: Scope, reference: Reference) -> str:
    """On xyce, what Xyce does with an R, C or L word in the model's place that names no model
    but a visible parameter: it reads it as the value (xm1-tasks 5.1 point 9(b))."""
    owner = reference.owner
    if (
        reference.kind != "model"
        or not _LOOKUP_SORTS[index.dialect]
        or not isinstance(owner, Resistor | Capacitor | Inductor)
    ):
        return ""
    key = scope.fold(reference.name)
    if not any(key in candidate.params for candidate in scope.chain()):
        return ""
    return (
        f"; a parameter `{reference.name}` is visible, and {_SOLVER[index.dialect]} reads the word "
        "as the value (and stops if the line gives another one); write it in braces, "
        f"`{{{reference.name}}}`, if it is meant as the value"
    )


def _numeric_model_findings(
    index: Index, item: ModelStatement
) -> list[tuple[DiagnosticCode, Severity, str, Span]]:
    """On xyce, a `.model` whose name reads as a number (xm1-tasks 5.1 point 9(c)): the library
    reads such a word in an R, C or L line as the value, never a model (decision 0024 item 7),
    while Xyce takes it as this model."""
    if not _LOOKUP_SORTS[index.dialect] or not reads_as_number(item.name):
        return []
    return [
        (
            DiagnosticCode.NUMERIC_MODEL_NAME,
            "warning",
            f"model name `{item.name}` reads as a number: the library reads `{item.name}` on an "
            f"element line as a value, while {_SOLVER[index.dialect]} takes it as this model; "
            "rename the model so it begins with a letter",
            item.name_span,
        )
    ]


# Whether a transistor line's node count is checked against its model's LEVEL (decision 0031 item
# 5): Xyce ends the nodes by the model's level; ngspice and LTspice count by letter only.
_NODE_COUNT_CHECKS: dict[Dialect, bool] = {
    Dialect.NGSPICE: False,
    Dialect.LTSPICE: False,
    _XYCE: True,
}
# The fixed nodes of every transistor line, before which no name can be the model.
_FIXED_NODES = 3
# The parameter that selects a level's `tnodeout` range when the line sets it.
_TNODEOUT = "tnodeout"


def _node_count_findings(index: Index, reference: Reference, binning: bool) -> list[Finding]:
    """On xyce, a Q, M, J or Z line whose node count its model's LEVEL does not take (decision
    0031 item 5; xm4-tasks 5.1 points 4, 11 and 20), from ``xyce-levels.json``.

    First, a node after the fixed three that names a visible model whose level takes the count
    of nodes before it: Xyce takes that node as the model (point 4), so the line's own model is
    not checked. Otherwise each model the line resolves to (each bin of a set, named) whose level
    is known: a count outside the level's range (its ``tnodeout`` range when the line sets
    ``TNODEOUT=``). Silent when the model is unresolved or its level unknown. Topology stays the
    nodes written (P4)."""
    owner = reference.owner
    if reference.kind != "model" or not isinstance(owner, Transistor):
        return []
    scope = index.scope(reference.scope)
    kind = type(owner)
    default = default_level()
    tnodeout = any(scope.fold(param.name) == _TNODEOUT for param in owner.params)
    solver = _SOLVER[index.dialect]
    for position, node in enumerate(owner.nodes[_FIXED_NODES:], start=_FIXED_NODES):
        found = _lookup(scope, "models", node.name)
        candidates = found[1][:1] if found else model_set(scope, node.name, kind, binning=binning)
        for model in candidates:
            assert isinstance(model, ModelStatement)
            # Only a model of a type the letter takes ends the nodes: Xyce runs `Q1 c b 0 rx qn`
            # beside `.model rx r` (X-M4 R1).
            if not model_type_allowed(owner, model.model_type, index.dialect):
                continue
            level = _model_level(model, default, index.dialect)
            nodes = None if level is None else level_nodes(kind.__name__, level)
            if nodes is None or not _takes(nodes, position, tnodeout):
                continue
            return [
                (
                    DiagnosticCode.NODE_COUNT_MISMATCH,
                    "warning",
                    f"node `{node.name}` of `{owner.designator}` names model `{model.name}`, "
                    f"whose level {level} takes {_counts(nodes, tnodeout)}: after the {position} "
                    f"nodes before it, {solver} takes `{node.name}` as the model, not "
                    f"`{reference.name}`, and stops on the words after it; rename the node or "
                    "the model",
                    node.span,
                )
            ]
    bins = index.model_bins.get(reference)
    target = reference.target
    models = bins or ((target,) if isinstance(target, ModelStatement) else ())
    count = len(owner.nodes)
    findings: list[Finding] = []
    for model in models:
        level = _model_level(model, default, index.dialect)
        nodes = None if level is None else level_nodes(kind.__name__, level)
        if nodes is None or _takes(nodes, count, tnodeout):
            continue
        least, most = nodes.range(tnodeout)
        named = (
            f"bin `{model.name}` of model set `{reference.name}`"
            if bins
            else (f"model `{model.name}`")
        )
        message = (
            f"`{owner.designator}` connects {count} nodes, but {named} is level {level}, which "
            f"takes {_counts(nodes, tnodeout)}"
        )
        span = reference.span
        if count < least:
            message += f"; {solver} stops on the line"
        else:
            extra = owner.nodes[most:]
            span = Span(extra[0].span.start, extra[-1].span.end)
            which = ", ".join(f"`{node.name}`" for node in extra)
            numbers = f"node {most + 1}" if len(extra) == 1 else f"nodes {most + 1} to {count}"
            outcome = {
                "dropped": f"{solver} silently drops {numbers} ({which})",
                "joined": (
                    f"{solver} joins {numbers} ({which}) to internal nodes of the device, which "
                    "makes a different circuit"
                ),
                "stops": f"{solver} stops on the line",
                None: f"what {solver} does with {numbers} ({which}) was not observed",
            }[nodes.extra]
            message += f"; {outcome}"
        findings.append((DiagnosticCode.NODE_COUNT_MISMATCH, "warning", message, span))
    return findings


def _takes(nodes: LevelNodes, count: int, tnodeout: bool) -> bool:
    least, most = nodes.range(tnodeout)
    return least <= count <= most


def _counts(nodes: LevelNodes, tnodeout: bool) -> str:
    """``4 nodes``, ``4 to 6 nodes``, ``5 to 7 nodes with `TNODEOUT=```."""
    least, most = nodes.range(tnodeout)
    counts = f"{least} nodes" if least == most else f"{least} to {most} nodes"
    if tnodeout and nodes.tnodeout is not None:
        counts += " with `TNODEOUT=`"
    return counts


# The parameters every enabled LTspice `@` needs in a `.fra` run; `flist=` does not replace them.
_FRA_RANGE = ("fstart", "fend")


def _fra_range_findings(index: Index) -> list[tuple[DiagnosticCode, Severity, str, Span]]:
    """Each ``@`` without ``fstart=`` or ``fend=``, when the netlist runs ``.fra`` (top level
    only): LTspice stops on it ("Missing parameter"). An ``@`` with ``enabled=`` is left alone,
    since the library does not read the value; LTspice skips a disabled one."""
    root = index.root
    if not any(
        isinstance(line.item, UnknownDirective) and root.fold(line.item.name) == ".fra"
        for line in root.lines
    ):
        return []
    findings: list[tuple[DiagnosticCode, Severity, str, Span]] = []
    for line in index.lines.walk():
        item = line.item
        if not isinstance(item, FrequencyAnalyzer):
            continue
        given = {root.fold(param.name) for param in item.params}
        if "enabled" in given:
            continue
        missing = [f"`{name}=`" for name in _FRA_RANGE if name not in given]
        if missing:
            findings.append(
                (
                    DiagnosticCode.FRA_RANGE_MISSING,
                    "warning",
                    f"`{item.designator}` has no {' and no '.join(missing)}; "
                    f'{_SOLVER[index.dialect]} stops on it in a `.fra` run ("Missing '
                    'parameter"), and `flist=` does not replace them',
                    item.designator_span,
                )
            )
    return findings


# What each solver does with a controlling source that is not a V (decision 0015 item 5): where
# the dialect's manual describes the F, H or W line.
_CONTROL_REFERENCES: dict[Dialect, dict[type, str]] = {
    Dialect.NGSPICE: {
        Cccs: "ngspice manual §4.2.3",
        Ccvs: "ngspice manual §4.2.4",
        CurrentSwitch: "ngspice manual §3.3.15",
    },
    Dialect.LTSPICE: {
        Cccs: "LTspice reference",
        Ccvs: "LTspice reference",
        CurrentSwitch: "LTspice reference",
    },
    _XYCE: {
        Cccs: "Xyce reference manual §2.3.13 p234",
        Ccvs: "Xyce reference manual §2.3.15 p237",
        CurrentSwitch: "Xyce reference manual §2.3.22 p762",
    },
}


def _reference_for(owner: Component, dialect: Dialect) -> str:
    return _CONTROL_REFERENCES[dialect][type(owner)]


def _xyce_reads_current(target: Component) -> bool:
    """Whether Xyce reads the current through ``target``: one xyce table, shared by F, H, W and
    the ``I()`` reads (decision 0032 item 5)."""
    return isinstance(target, Vcvs | Ccvs | Inductor) or (
        isinstance(target, BehavioralSource) and target.quantity == "v"
    )


# The non-V elements whose current each dialect's solver reads as a controlling source.
_CONTROL_RUNS: dict[Dialect, Callable[[Component], bool]] = {
    Dialect.NGSPICE: lambda target: isinstance(target, Vcvs | Ccvs),
    Dialect.LTSPICE: lambda target: isinstance(target, Vcvs | Ccvs | Inductor),
    _XYCE: _xyce_reads_current,
}


def _control_outcome(target: Component, name: str, dialect: Dialect) -> str:
    """What the dialect's solver does with this controlling source (review R2)."""
    if _CONTROL_RUNS[dialect](target):
        return f"{_SOLVER[dialect]} runs it, with the current through `{name}`"
    return f"{_SOLVER[dialect]} stops on it"


def _into_instance(index: Index, scope: Scope, reference: Reference) -> str | None:
    """The instance of the scope that an unresolved name reaches into, if it names one.

    Both solvers read such a name and the library keeps it as text, a known limit (§7.8;
    decision 0016 item 6):

    - LTspice: ``X1:Vq`` for any element reference (a controlling source, an ``I()`` read, a
      ``K`` inductor, a ``.save I(...)``), and ``X1:n`` for a node an expression reads; Xyce
      the same, ``V(X1:n)`` (decision 0027 item 4);
    - ngspice: ``x1.n`` for a node an expression reads, and ``v.x1.vq`` (the device letter, the
      instance, the name) for a source it reads. ngspice stops on ``i(x1.vq)``, so that one
      stays a warning.
    """
    if reference.kind not in ("element", "node"):
        return None
    if _EXPRESSION_PATHS[index.dialect] == ":":
        head, colon, _ = reference.name.partition(":")
        if not colon:
            return None
    elif reference.kind == "node":
        head, dot, _ = reference.name.partition(".")
        if not dot:
            return None
    else:
        parts = reference.name.split(".")
        if len(parts) < 3 or len(parts[0]) != 1 or reference.owner is None:
            return None
        if not _is_expression_read(reference):
            return None
        head = parts[1]
    instance = next(iter(scope.elements.get(scope.fold(head), ())), None)
    return head if isinstance(instance, SubcktInstance) else None


def _is_formula_read(reference: Reference) -> bool:
    """Whether a reference stands inside one of its owner's formulas: an expression's read, not
    a controlling source or a condition's node."""
    return any(
        formula.span.start <= reference.span.start < formula.span.end
        for formula in walk_nodes(reference.owner, Formula, bodies=False)
    )


def _is_control_source(reference: Reference) -> bool:
    """Whether a reference is a controlling source of an F, H or W line."""
    owner = reference.owner
    return isinstance(owner, Cccs | Ccvs | CurrentSwitch) and any(
        reference.span == source.span for source in owner.control
    )


def _read_findings(
    index: Index, scope: Scope, reference: Reference, *, control: bool = False
) -> list[Finding] | None:
    """What Xyce does with an expression's read of a node or a source (decision 0032 item 7), or
    ``None`` when the read is reported as any unresolved reference is, with Xyce's stop.

    - A path into an instance is classified as an `.IC` condition's node is: an internal node
      is `NODE_INTO_INSTANCE`, a warning (info in an included definition); a port, a global or a
      missing node `UNRESOLVED_NODE`, a warning, since Xyce stops on it.
    - ``I(X1:Vq)`` is checked through the instances; it stays unresolved (§7.8), as info when
      the device is found, and a device Xyce reads no current of is `CONTROL_SOURCE_MISMATCH`.
    - ``I()`` of an element outside the shared table (``_xyce_reads_current``) is
      `CONTROL_SOURCE_MISMATCH`, a warning.
    - With ``control``, the reference is an F, H or W controlling source written as a path
      (X-M5 R1): judged as an ``I()`` path is, and any element found that is not a V gets the
      controlling-source `CONTROL_SOURCE_MISMATCH` (decision 0015 item 5).
    """
    solver = _SOLVER[index.dialect]
    name = reference.name
    target = reference.target
    if reference.kind == "node":
        if target is not None:
            return []
        instance = _into_instance(index, scope, reference)
        if instance is None:
            return None
        rule = _INSTANCE_NODES[index.dialect]
        assert rule is not None  # xyce reads paths into instances
        reading = _reading_of_instance_node(index, scope, name, rule)
        if reading == "joined":
            return [
                (
                    DiagnosticCode.NODE_INTO_INSTANCE,
                    "warning",
                    f"node `{name}` names an instance; {solver} reads that node inside the "
                    f"instance{rule.cited}, and the library does not resolve it",
                    reference.span,
                )
            ]
        if reading == "unknown":
            return [
                (
                    DiagnosticCode.NODE_INTO_INSTANCE,
                    "info",
                    f"node `{name}` names an instance; {solver} reads that node inside the "
                    "instance if the included definition has it as an internal node, and the "
                    "library does not resolve it",
                    reference.span,
                )
            ]
        return [
            (
                DiagnosticCode.UNRESOLVED_NODE,
                "warning",
                f"node `{name}` names instance `{instance}`, but none of its internal nodes (a "
                f"port, a global or a missing node); {solver} reads only an internal node "
                "through an instance in an expression, and stops on it",
                reference.span,
            )
        ]
    findings: list[Finding] = []
    if target is None:
        instance = _into_instance(index, scope, reference)
        if instance is None:
            return None
        target, included = _path_element(scope, name)
        if target is None:
            if included:
                message = (
                    f"source `{name}` names an element inside instance `{instance}`, whose "
                    "definition may be in an `.include` or `.lib` file, which is not read"
                )
                return [(DiagnosticCode.UNRESOLVED_ELEMENT, "info", message, reference.span)]
            message = (
                f"source `{name}` names no element inside instance `{instance}`; {solver} "
                "stops on it"
            )
            return [(DiagnosticCode.UNRESOLVED_ELEMENT, "warning", message, reference.span)]
        findings.append(
            (
                DiagnosticCode.UNRESOLVED_ELEMENT,
                "info",
                f"source `{name}` names `{target.designator}` inside instance `{instance}`, "
                f"which {solver} reads and the library does not resolve",
                reference.span,
            )
        )
    if control:
        if isinstance(target, Component) and not isinstance(target, VoltageSource):
            owner = reference.owner
            assert isinstance(owner, Component)
            findings.append(
                (
                    DiagnosticCode.CONTROL_SOURCE_MISMATCH,
                    "warning",
                    f"`{owner.designator}` is controlled by `{name}`, {element_phrase(target)}, "
                    f"but the {_reference_for(owner, index.dialect)} names an independent "
                    f"voltage source (`V`); {_control_outcome(target, name, index.dialect)}",
                    reference.span,
                )
            )
        return findings
    if (
        isinstance(target, Component)
        and not isinstance(target, VoltageSource)
        and not _CONTROL_RUNS[index.dialect](target)
    ):
        findings.append(
            (
                DiagnosticCode.CONTROL_SOURCE_MISMATCH,
                "warning",
                f"`I({name})` reads the current through {element_phrase(target)}, but "
                f"{solver} reads in an expression only the current through a V, E, H or L or a "
                'B with `V=`, and stops on it ("Illegal use of lead current")',
                reference.span,
            )
        )
    return findings


def _is_expression_read(reference: Reference) -> bool:
    """Whether an element reference is an ``i()`` read in a behavioural expression."""
    owner = reference.owner
    formulas = [
        getattr(owner, "expression", None),
        getattr(owner, "charge", None),
        getattr(owner, "flux", None),
        getattr(owner, "value", None),
    ]
    return any(
        isinstance(formula, Formula)
        and formula.span.start <= reference.span.start < formula.span.end
        for formula in formulas
    )


def _instance_node_findings(
    index: Index, scope: Scope
) -> list[tuple[DiagnosticCode, Severity, str, Span]]:
    """LTspice and Xyce nodes named ``<instance>:<node>``, which the library keeps as nets of
    their own."""
    findings: list[tuple[DiagnosticCode, Severity, str, Span]] = []
    solver = _SOLVER[scope.dialect]
    rule_of = _INSTANCE_NODES[scope.dialect]
    assert rule_of is not None
    for elements in scope.elements.values():
        for element in elements:
            for node in element.nodes:
                reading = _reading_of_instance_node(index, scope, node.name, rule_of)
                if reading == "joined":
                    severity: Severity = "warning"
                    rule = f"{solver} connects it to that node inside the instance{rule_of.cited}"
                elif reading == "unknown":
                    severity = "info"
                    rule = (
                        f"{solver} connects it to a node of that name in the included definition"
                        if rule_of.ports
                        else f"{solver} connects it to that node inside the instance if the "
                        "included definition has it as an internal node"
                    )
                elif reading == "stopped":
                    severity = "warning"
                    rule = f"{solver} stops: the part after the instance is not a local node"
                else:
                    continue
                findings.append(
                    (
                        DiagnosticCode.NODE_INTO_INSTANCE,
                        severity,
                        f"node `{node.name}` names an instance; {rule}, and the library keeps it "
                        "as a separate net",
                        node.span,
                    )
                )
    return findings


def _reading_of_instance_node(
    index: Index, scope: Scope, name: str, rule: _InstanceNodeRule
) -> Literal["joined", "unknown", "stopped"] | None:
    """How the solver reads ``<instance>:<node>`` from ``scope``, if it names an instance there:
    LTspice ``names.md`` N11; Xyce decision 0027 item 4, where only an internal node of the
    definition (a node of a body element that is not a port, ground or a global) is joined, and
    a port, a global, ground or a missing node is a net of its own."""
    head, colon, rest = name.partition(":")
    if not colon:
        return None
    key = scope.fold(head)
    instance = next(
        (
            element
            for elements in scope.elements.values()
            for element in elements
            if isinstance(element, SubcktInstance)
            and instance_name(element.designator, scope.dialect) == key
        ),
        None,
    )
    if instance is None:
        return None
    child = definition_scope(scope, instance.subckt.name)
    if ":" not in rest and (not rest or _is_global(index, rest)):
        return "stopped" if rule.stops_on_global else None
    if child is None:
        included = any(candidate.may_define_elsewhere for candidate in scope.chain())
        return "unknown" if included else None
    if ":" in rest:
        return _reading_of_instance_node(index, child, rest, rule)
    assert child.definition is not None
    ports = {child.fold(port.name) for port in child.definition.ports}
    local = {
        child.fold(node.name)
        for elements in child.elements.values()
        for element in elements
        for node in element.nodes
    }
    local = local | ports if rule.ports else local - ports
    return "joined" if child.fold(rest) in local else None


def _is_global(index: Index, name: str) -> bool:
    """Whether a node name means the same net everywhere: ground or a global node."""
    grounded = is_ground(name, index.dialect, replace_ground=index.replace_ground)
    if grounded or is_automatic_global(name, index.dialect):
        return True
    return any(
        isinstance(line.item, GlobalDirective)
        and any(index.root.fold(node.name) == index.root.fold(name) for node in line.item.nodes)
        for line in index.lines
    )


def _duplicate_findings(scope: Scope) -> list[tuple[DiagnosticCode, Severity, str, Span]]:
    findings: list[tuple[DiagnosticCode, Severity, str, Span]] = []
    where = scope.describe()
    tables: tuple[tuple[Mapping[str, tuple[object, ...]], str], ...] = (
        (scope.params, "parameter"),
        (scope.models, "model"),
        (scope.subckts, "subcircuit"),
        (scope.functions, "function"),
    )
    defaults = {id(p) for p in (scope.definition.params if scope.definition is not None else ())}
    global_params = {
        id(assignment)
        for line in scope.lines
        if isinstance(line.item, GlobalParamStatement)
        for assignment in line.item.assignments
    }
    for table, noun in tables:
        for definitions in table.values():
            for repeated in definitions[1:]:
                name, span = _name_of(repeated)
                fatal = noun in _REPEAT_STOPS[scope.dialect]
                severity: Severity = "warning"
                if fatal:
                    rule = f"{_SOLVER[scope.dialect]} stops with an error"
                    if scope.dialect is Dialect.LTSPICE and noun == "model":
                        rule += " if an element uses it and the definitions differ"
                    elif scope.dialect is Dialect.LTSPICE and noun == "subcircuit":
                        rule += " if an instance uses it"
                elif noun == "parameter":
                    severity, rule = _PARAM_REPEATS[scope.dialect]
                    if scope.dialect is _XYCE and id(definitions[0]) in defaults:
                        rule = (
                            "Xyce 7.10 uses the `PARAMS:` default, or an instance's value, so "
                            "this `.param` is shadowed"
                        )
                    elif (
                        scope.dialect is _XYCE
                        and id(repeated) in global_params
                        and id(definitions[0]) not in global_params
                    ):
                        rule = "Xyce 7.10 uses the `.param`, not the `.global_param`"
                else:
                    rule = "ngspice uses the first definition"
                findings.append(
                    (
                        DiagnosticCode.DUPLICATE_DEFINITION,
                        severity,
                        f"{noun} `{name}` is defined again in {where}; {rule}",
                        span,
                    )
                )
    seen: dict[tuple[str, ...], Line] = {}
    for line in scope.lines:
        if isinstance(line.item, StepDirective):
            step = line.item
            quantity = (
                step_quantity(scope, step)
                if _SWEEP_LOOKUP[scope.dialect]
                else (step.kind, scope.fold(step.name))
            )
            if quantity in seen:
                repeat = _STEP_REPEATS[scope.dialect]
                assert repeat is not None  # only LTspice and xyce read `.step`
                if _SWEEP_LOOKUP[scope.dialect]:
                    repeat = f"line {seen[quantity].first_line} sweeps it already; {repeat}"
                findings.append(
                    (
                        DiagnosticCode.DUPLICATE_DEFINITION,
                        "warning",
                        f"`.step` sweeps `{step.name}` again; {repeat}",
                        step.name_span,
                    )
                )
            seen.setdefault(quantity, line)
    if _DIRECTIVE_CHECKS[scope.dialect]:
        findings.extend(_directive_repeat_findings(scope))
    for elements in scope.elements.values():
        for repeated in elements[1:]:
            findings.append(
                (
                    DiagnosticCode.DUPLICATE_ELEMENT,
                    "warning",
                    f"element `{repeated.designator}` repeats a designator in {where} "
                    f"(case-insensitive); {_SOLVER[scope.dialect]} stops with an error",
                    repeated.designator_span,
                )
            )
    return findings


def _name_of(definition: object) -> tuple[str, Span]:
    name: str = getattr(definition, "name")
    span: Span = getattr(definition, "name_span")
    return name, span


def _value_findings(value: NumericValue) -> list[tuple[DiagnosticCode, Severity, str, Span]]:
    findings: list[tuple[DiagnosticCode, Severity, str, Span]] = []
    if value.notation == "rkm":
        findings.append(
            (
                DiagnosticCode.DIALECT_GATED_SYNTAX,
                "info",
                f"`{value.text}` is RKM notation, which ngspice reads only in LT compatibility "
                "mode",
                value.span,
            )
        )
    if value.solver_mismatch:
        findings.append(
            (
                DiagnosticCode.RKM_SOLVER_MISMATCH,
                "warning",
                f"`{value.text}` is read per IEC 60062, but ngspice reads it differently",
                value.span,
            )
        )
    return findings


# --- xyce directives (decision 0028 item 9; xm2-tasks 5.1 points 10, 15, 16, 21, 24, 26, 27) ---

# The analyses of which Xyce runs only the last line (point 15, observed; `.NOISE` and `.HB`,
# untyped lines, take part as the B5 and X-M2.1 probes show); `.OP` gives way to any of them.
_LAST_WINS = ("tran", "ac", "dc", "noise", "hb")
# What Xyce 7.10 does with a field of each analysis that reads a stepped parameter (point 10;
# the R1 review's probes): it reads a `.TRAN` field once, and stops on an `.AC` or `.DC` one
# ("Attempt to evaluate expression {p}, which contains unknowns").
_STEPPED_FIELD: dict[type, str] = {
    TranDirective: "reads this `{keyword}` field once, so the sweep does not change it",
    AcDirective: "stops on this `{keyword}` field: it cannot evaluate a stepped parameter there",
    DcDirective: "stops on this `{keyword}` field: it cannot evaluate a stepped parameter there",
}

Finding = tuple[DiagnosticCode, Severity, str, Span]


def _analysis_kind(item: TopLevelItem, root: Scope) -> str | None:
    if isinstance(item, TranDirective):
        return "tran"
    if isinstance(item, AcDirective):
        return "ac"
    if isinstance(item, DcDirective):
        return "dc"
    if isinstance(item, OpDirective):
        return "op"
    if isinstance(item, UnknownDirective):
        return {".noise": "noise", ".hb": "hb"}.get(root.fold(item.name))
    return None


def _keyword(item: TopLevelItem) -> tuple[str, Span]:
    if isinstance(item, UnknownDirective):
        return item.name, item.name_span or item.span
    keyword: str = getattr(item, "keyword")
    span: Span = getattr(item, "keyword_span")
    return keyword, span


def _directive_findings(index: Index) -> list[Finding]:
    """The xyce findings about what Xyce 7.10 runs: analyses it ignores, `.STEP` lines that do not
    act as written, `.IC` beside `.NODESET`, and `.MEAS` modes without their analysis."""
    root = index.root
    solver = _SOLVER[index.dialect]
    analyses = [(line, kind) for line in root.lines if (kind := _analysis_kind(line.item, root))]
    ranked = [(line, kind) for line, kind in analyses if kind in _LAST_WINS]
    runs: tuple[Line, str] | None = ranked[-1] if ranked else None
    if runs is None:
        runs = next(((line, kind) for line, kind in analyses if kind == "op"), None)
    findings: list[Finding] = []
    if runs is not None:
        findings.extend(_ignored_analyses(analyses, runs, solver))
    steps = [line for line in root.lines if isinstance(line.item, StepDirective)]
    findings.extend(_step_findings(index, steps, runs, solver))
    findings.extend(_ic_nodeset_findings(index, solver))
    findings.extend(_measure_findings(index, runs, solver))
    rules = _PRINT_RULES[index.dialect]
    assert rules is not None  # only xyce has directive checks and a `PrintDirective`
    findings.extend(_print_findings(index, analyses, rules, solver))
    return findings


def _ignored_analyses(
    analyses: list[tuple[Line, str]], runs: tuple[Line, str], solver: str
) -> list[Finding]:
    """`ANALYSIS_IGNORED`: of `.TRAN`, `.AC`, `.DC`, `.NOISE` and `.HB` Xyce runs the last
    line's analysis; `.OP` gives way to any of them; every `.DC` line joins the first into one
    nested sweep, the first line innermost (point 15; the B5 and X-M2.1 probes)."""
    last, kind = runs
    last_keyword = _keyword(last.item)[0]
    first_dc = next((line for line, found in analyses if found == "dc"), None)
    findings: list[Finding] = []
    for line, found in analyses:
        keyword, span = _keyword(line.item)
        if found == "dc" and kind == "dc":
            if line is first_dc:
                continue
            assert first_dc is not None
            message = (
                f"this `{keyword}` line joins the `.DC` on line {first_dc.first_line} into one "
                f"nested sweep: {solver} runs every `.DC` line as one analysis, the sweeps of the "
                "earlier lines innermost"
            )
        elif line is last or (found == "op" and kind == "op"):
            continue
        elif found == "op":
            message = (
                f"{solver} ignores `{keyword}` when the netlist has another analysis, and runs "
                f"`{last_keyword}` (line {last.first_line})"
            )
        else:
            message = (
                f"{solver} runs only the last analysis line, `{last_keyword}` on line "
                f"{last.first_line}, and ignores this `{keyword}`"
            )
        findings.append((DiagnosticCode.ANALYSIS_IGNORED, "warning", message, span))
    return findings


def _step_findings(
    index: Index, steps: list[Line], runs: tuple[Line, str] | None, solver: str
) -> list[Finding]:
    """`STEPPED_ANALYSIS_FIELD` (point 10), `STEP_IGNORED` and `STEPS_WITH_OP` (point 16)."""
    findings: list[Finding] = []
    lines = {id(line.item): line for line in index.lines}
    stepped = {
        id(reference.target): lines[id(reference.owner)]
        for reference in index.sweep_targets
        if isinstance(reference.owner, StepDirective)
        and reference.kind == "param"
        and reference.target is not None
    }
    for reference in index.references:
        owner = reference.owner
        if (
            reference.kind == "param"
            and reference not in index.sweep_targets
            and isinstance(owner, TranDirective | AcDirective | DcDirective)
            and id(reference.target) in stepped
        ):
            findings.append(
                (
                    DiagnosticCode.STEPPED_ANALYSIS_FIELD,
                    "warning",
                    f"parameter `{reference.name}` is swept by the `.STEP` on line "
                    f"{stepped[id(reference.target)].first_line}, but {solver} "
                    + _STEPPED_FIELD[type(owner)].format(keyword=owner.keyword),
                    reference.span,
                )
            )
    tables = [line for line in steps if isinstance(line.item, StepDirective) and line.item.data]
    if tables:
        for line in steps:
            if line not in tables:
                keyword, span = _keyword(line.item)
                findings.append(
                    (
                        DiagnosticCode.STEP_IGNORED,
                        "warning",
                        f"{solver} drops this `{keyword}` line: a `.STEP DATA=` line (line "
                        f"{tables[0].first_line}) makes it ignore every other `.STEP` line",
                        span,
                    )
                )
    if len(steps) > 1 and runs is not None and runs[1] == "op":
        keyword, span = _keyword(runs[0].item)
        findings.append(
            (
                DiagnosticCode.STEPS_WITH_OP,
                "warning",
                f"{solver} aborts on an `{keyword}` analysis with {len(steps)} `.STEP` lines; "
                "one `.STEP` line, or another analysis, runs",
                span,
            )
        )
    return findings


def _ic_nodeset_findings(index: Index, solver: str) -> list[Finding]:
    """`IC_WITH_NODESET` (point 24): Xyce aborts on `.IC` or `.DCVOLT` with `.NODESET`, in any
    scope."""
    ics = [line for line in index.lines.walk() if isinstance(line.item, IcDirective)]
    if not ics:
        return []
    keyword = _keyword(ics[0].item)[0]
    findings: list[Finding] = []
    for line in index.lines.walk():
        if isinstance(line.item, NodesetDirective):
            findings.append(
                (
                    DiagnosticCode.IC_WITH_NODESET,
                    "warning",
                    f"the netlist has `{keyword}` (line {ics[0].first_line}) and "
                    f"`{line.item.keyword}`; {solver} aborts when both stand in one netlist",
                    line.item.keyword_span,
                )
            )
    return findings


def _measure_findings(index: Index, runs: tuple[Line, str] | None, solver: str) -> list[Finding]:
    """`MEASURE_MODE_MISMATCH` (point 26): a `.MEAS` mode whose analysis Xyce does not run (the
    B5 probes). FFT needs a `.TRAN` that runs as well as a `.FFT` line: under any other analysis
    Xyce stops ("… do not agree"), and under `.TRAN` without a `.FFT` line it stops with "No .FFT
    statement in netlist" (the X-M2.1 R1 probes). No mode is `.HB`'s, so when `.HB` runs every
    mode disagrees and Xyce stops (the X-M2.1 probes)."""
    root = index.root
    if index.library and runs is None:
        return []  # the netlist that includes the library has the analysis
    fft = any(
        isinstance(line.item, UnknownDirective) and root.fold(line.item.name) == ".fft"
        for line in root.lines
    )
    findings: list[Finding] = []
    for line in root.lines:
        item = line.item
        if not isinstance(item, MeasureDirective) or item.analysis is None:
            continue
        assert item.analysis_span is not None
        mode = root.fold(item.analysis)
        # A mode needs the analysis of its name, FFT a `.TRAN` (point 26).
        needed = "tran" if mode == "fft" else mode.removesuffix("_cont")
        assert needed in _LAST_WINS and needed != "hb", mode
        if runs is not None and runs[1] == needed:
            if mode == "fft" and not fft:
                message = (
                    f"`{item.analysis}` measures a `.FFT` line, and the netlist has none; "
                    f'{solver} stops ("No .FFT statement in netlist")'
                )
                findings.append(
                    (DiagnosticCode.MEASURE_MODE_MISMATCH, "warning", message, item.analysis_span)
                )
            continue
        if runs is None:
            ran = "the netlist has no analysis"
        else:
            ran = f"{solver} runs `{_keyword(runs[0].item)[0]}` (line {runs[0].first_line})"
        if needed == "dc" and runs is not None and runs[1] == "op":
            outcome = "it reports the measurement as FAILED"
        else:
            outcome = "it stops: the analysis and the measure mode do not agree"
        findings.append(
            (
                DiagnosticCode.MEASURE_MODE_MISMATCH,
                "warning",
                f"`{item.analysis}` needs a `.{needed.upper()}` analysis, but {ran}; {outcome}",
                item.analysis_span,
            )
        )
    return findings


@dataclass(frozen=True, slots=True)
class _PrintRule:
    """What Xyce 7.10 does with a `.PRINT` type (decision 0029 item 5; the X-M2.1 C3 probes):
    ``first`` holds the kinds of the first analysis line it accepts the type under (it stops on
    any other), ``prints`` the analyses whose run the line writes, and ``names`` names them; a
    type whose output needs another command (`.SENS`, a sampling analysis, a homotopy option)
    has ``prints`` ``None``, and only the first line is checked."""

    first: frozenset[str]
    prints: frozenset[str] | None = None
    names: str = ""


def _analysis_type(kind: str, names: str) -> _PrintRule:
    return _PrintRule(frozenset({kind, "op"}), frozenset({kind}), names)


_HB_TYPE = _analysis_type("hb", "an `.HB` analysis")
# The print types of the manual's closed list, by case-folded name. `.OP` as the first analysis
# accepts every type but TRANADJOINT; an `.OP` run is a DC operating point, which `.PRINT DC`
# writes.
_XYCE_PRINT_RULES: dict[str, _PrintRule] = {
    "tran": _analysis_type("tran", "a `.TRAN` analysis"),
    "ac": _analysis_type("ac", "an `.AC` analysis"),
    "ac_ic": _analysis_type("ac", "an `.AC` analysis"),
    "dc": _PrintRule(frozenset({"dc", "op"}), frozenset({"dc", "op"}), "a `.DC` or `.OP` analysis"),
    "noise": _analysis_type("noise", "a `.NOISE` analysis"),
    "hb": _HB_TYPE,
    "hb_fd": _HB_TYPE,
    "hb_ic": _HB_TYPE,
    "hb_startup": _HB_TYPE,
    "hb_td": _HB_TYPE,
    "es": _PrintRule(frozenset({"tran", "dc", "op"})),
    "pce": _PrintRule(frozenset({"tran", "dc", "op"})),
    "homotopy": _PrintRule(frozenset({"tran", "ac", "dc", "op", "hb"})),
    "sens": _PrintRule(frozenset({"tran", "ac", "dc", "op"})),
    "tranadjoint": _PrintRule(frozenset({"tran"})),
}
# Which dialects check a `.PRINT` type (`PRINT_TYPE_MISMATCH`): only xyce has a `PrintDirective`.
# The keys of `_XYCE_PRINT_RULES` are the grammar's PRINT_TYPE_KW list (a test ties them).
_PRINT_RULES: dict[Dialect, dict[str, _PrintRule] | None] = {
    Dialect.NGSPICE: None,
    Dialect.LTSPICE: None,
    _XYCE: _XYCE_PRINT_RULES,
}


def _print_findings(
    index: Index, analyses: list[tuple[Line, str]], rules: dict[str, _PrintRule], solver: str
) -> list[Finding]:
    """`PRINT_TYPE_MISMATCH` (decision 0029 item 5; the X-M2.1 C3 probes). Xyce checks every
    `.PRINT` type against the first analysis line that is not `.OP` (`.OP` when it is the only
    analysis), and stops on a type that does not agree with it; it then runs the last line, as
    `ANALYSIS_IGNORED` says, and writes nothing for a type of another analysis."""
    root = index.root
    ranked = [(line, kind) for line, kind in analyses if kind != "op"] or analyses
    if not ranked:
        return []
    (first, first_kind), (last, last_kind) = ranked[0], ranked[-1]
    findings: list[Finding] = []
    for line in root.lines:
        item = line.item
        if not isinstance(item, PrintDirective):
            continue
        rule = rules[root.fold(item.print_type)]
        if first_kind not in rule.first:
            which = "the only analysis" if first_kind == "op" else "the first analysis but `.OP`"
            message = (
                f"print type `{item.print_type}` does not agree with `{_keyword(first.item)[0]}` "
                f"(line {first.first_line}), {which}: {solver} checks every `.PRINT` type "
                f'against that line, and stops ("Analysis type {first_kind.upper()} and print '
                f'type {item.print_type.upper()} are inconsistent")'
            )
        elif rule.prints is not None and last_kind not in rule.prints:
            message = (
                f"print type `{item.print_type}` writes the results of {rule.names}, but "
                f"{solver} runs `{_keyword(last.item)[0]}` (line {last.first_line}), and writes "
                "nothing for this line"
            )
        else:
            continue
        findings.append(
            (DiagnosticCode.PRINT_TYPE_MISMATCH, "warning", message, item.print_type_span)
        )
    return findings


def _condition_findings(index: Index, scope: Scope, reference: Reference) -> list[Finding]:
    """The node of an xyce `.IC`, `.DCVOLT` or `.NODESET` condition (decision 0028 items 2 and
    6; points 5, 24 and 25): a path into an instance is `NODE_INTO_INSTANCE`, as on a device line
    (decision 0027 item 4); a node nothing in the scope connects is `UNRESOLVED_NODE`, since Xyce
    ignores its condition; a global node in a body's condition is `CONDITION_IGNORED`."""
    owner = reference.owner
    assert isinstance(owner, IcDirective | NodesetDirective)
    solver = _SOLVER[index.dialect]
    name = reference.name
    rule = _INSTANCE_NODES[index.dialect]
    assert rule is not None  # only xyce makes condition nodes references
    reading = _reading_of_instance_node(index, scope, name, rule)
    if reading == "joined":
        return [
            (
                DiagnosticCode.NODE_INTO_INSTANCE,
                "warning",
                f"node `{name}` names an instance; {solver} applies the `{owner.keyword}` "
                f"condition to that node inside the instance{rule.cited}, and the library does "
                "not resolve it",
                reference.span,
            )
        ]
    if reading == "unknown":
        return [
            (
                DiagnosticCode.NODE_INTO_INSTANCE,
                "info",
                f"node `{name}` names an instance; {solver} applies the `{owner.keyword}` "
                "condition to that node inside the instance if the included definition has it as "
                "an internal node, and the library does not resolve it",
                reference.span,
            )
        ]
    if reference.target is None:
        severity: Severity = "warning"
        message = (
            f"node `{name}` is not connected to anything in {scope.describe()}; {solver} ignores "
            f"the `{owner.keyword}` condition on it, with a warning"
        )
        if scope.may_define_elsewhere:
            severity = "info"
            message += _elsewhere(index, "connected")
        return [(DiagnosticCode.UNRESOLVED_NODE, severity, message, reference.span)]
    grounded = is_ground(name, index.dialect, replace_ground=index.replace_ground)
    if scope.definition is not None and not grounded and _is_global(index, name):
        return [
            (
                DiagnosticCode.CONDITION_IGNORED,
                "warning",
                f"node `{name}` is global, and {solver} ignores a `{owner.keyword}` condition on "
                f"a global node in a subcircuit body ({scope.describe()}), with a warning; move "
                "the condition to the top level",
                reference.span,
            )
        ]
    return []


def _directive_repeat_findings(scope: Scope) -> list[Finding]:
    """`DUPLICATE_DEFINITION` for repeated xyce options, conditions, measurements and tables,
    saying which one Xyce 7.10 uses (points 21, 24, 26 and 27)."""
    solver = _SOLVER[scope.dialect]
    where = scope.describe()
    findings: list[Finding] = []
    options: set[tuple[str, str]] = set()
    conditions: dict[type, set[str]] = {IcDirective: set(), NodesetDirective: set()}
    results: set[str] = set()
    for line in scope.lines:
        item = line.item
        if isinstance(item, OptionsDirective):
            # `.OPTION SCALE=`, the one item without a package, is PARSER's SCALE (observed).
            package = scope.fold(item.package.name) if item.package is not None else "parser"
            # Two OUTPUT lines both apply (point 21, observed), so they are not repeats.
            if package == "output":
                continue
            for option in item.options:
                option_key = (package, scope.fold(option.name))
                if option_key in options:
                    named = f" of package `{item.package.name}`" if item.package else ""
                    findings.append(
                        (
                            DiagnosticCode.DUPLICATE_DEFINITION,
                            "warning",
                            f"option `{option.name}`{named} is set again; {solver} uses the "
                            "first value, with a warning",
                            option.name_span,
                        )
                    )
                options.add(option_key)
        elif isinstance(item, IcDirective | NodesetDirective):
            seen = conditions[type(item)]
            for condition in item.conditions:
                if condition.node is None:
                    continue
                net = net_name(
                    condition.node.name, scope.dialect, replace_ground=scope_replaces_ground(scope)
                )
                if net in seen:
                    what = (
                        "a `.NODESET` value"
                        if isinstance(item, NodesetDirective)
                        else ("an initial condition (`.IC` or `.DCVOLT`)")
                    )
                    findings.append(
                        (
                            DiagnosticCode.DUPLICATE_DEFINITION,
                            "warning",
                            f"node `{condition.node.name}` is given {what} again in {where}; "
                            f"{solver} uses the last value",
                            condition.node.span,
                        )
                    )
                seen.add(net)
        elif isinstance(item, MeasureDirective):
            key = scope.fold(item.result)
            if key in results:
                findings.append(
                    (
                        DiagnosticCode.DUPLICATE_DEFINITION,
                        "warning",
                        f"measurement `{item.result}` is defined again; {solver} uses the last "
                        "definition, with a warning",
                        item.result_span,
                    )
                )
            results.add(key)
    for tables in scope_data(scope).values():
        for table in tables[1:]:
            assert isinstance(table, DataTable)
            findings.append(
                (
                    DiagnosticCode.DUPLICATE_DEFINITION,
                    "warning",
                    f"`.DATA` table `{table.name.name}` is defined again; {solver} uses the last "
                    "definition",
                    table.name.span,
                )
            )
    return findings
