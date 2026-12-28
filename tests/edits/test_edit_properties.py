"""Edit invariants over generated netlists (M6 T9, T5 tier, Hypothesis).

The circuits and formatting styles are the M5 generators of ``tests/document/test_topology.py``
(blanks, tabs, comments, ``+`` and ``\\\\`` continuations, directives, a subcircuit). The checks
take the dialect, so ``test_xyce_edit_properties.py`` runs them on xyce with its renderer (X-M8 B4),
and the class, so that each also runs on the circuit's body as a ``Library`` (M25). The body also
runs as the middle section of three (M26).
"""

from __future__ import annotations

import tempfile
from collections.abc import Callable
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from netlistmod import Dialect, EditError, EditPlan, Library, Netlist, Placement, Section
from netlistmod.edit import operations
from netlistmod.edit.plan import apply_edits, end_last_line
from netlistmod.edit.verify import check_outside
from tests.document.test_topology import _STYLES, _Circuit, _circuits, _render, _Style
from tests.support.dialect_runs import is_xyce
from tests.support.dialects import current_dialect

Operation = Callable[[Netlist], Netlist]
_VALUES = ["2k", "{rx*2}", "'rx+1'", "4.7e3", "1"]


Case = tuple[_Circuit, _Style, list[tuple[str, Operation]]]


# The class a check loads with: `Netlist`, or `Library` for the body without title and `.end`.
Kind = type[Netlist] | type[Library]


def _text(circuit: _Circuit, style: _Style, dialect: Dialect, kind: Kind) -> str:
    text = _render(circuit, style, dialect)
    return text if kind is Netlist else text.split("\n", 1)[1].removesuffix(".end\n")


def _load(circuit: _Circuit, style: _Style, dialect: Dialect, kind: Kind = Netlist) -> Netlist:
    return kind.from_text(_text(circuit, style, dialect, kind), dialect=dialect)  # type: ignore[return-value]


def _probe(dialect: Dialect) -> str:
    """A directive line to add: xyce has no `.save` and prints instead."""
    return ".print tran v(in)" if is_xyce(dialect) else ".save v(in)"


# The additions and removals of M22 are written so that each may be applied any number of times,
# in any order: an addition only when the name is absent, a removal only when it is present.
def _add_model(netlist: Netlist) -> Netlist:
    if "dnew" in netlist.scope().models:
        return netlist
    return netlist.add_model_statement("dnew", "D", {"is": "1e-14"})


def _remove_model(netlist: Netlist) -> Netlist:
    if "dnew" not in netlist.scope().models:
        return netlist
    return netlist.remove_model_statement("dnew")


def _remove_param_ry(netlist: Netlist) -> Netlist:
    if "ry" not in netlist.scope().params:
        return netlist
    return netlist.remove_param_statement("ry")


def _remove_instance_param(netlist: Netlist, designator: str) -> Netlist:
    instance = netlist.element(designator)
    if not any(param.name.lower() == "k" for param in instance.params):
        return netlist
    return netlist.remove_param(designator, "k")


@st.composite
def _operations(draw: st.DrawFn, circuit: _Circuit, dialect: Dialect) -> tuple[str, Operation]:
    """One allowed operation on ``circuit`` (described for failure messages)."""
    choices: list[tuple[str, Operation]] = []
    value = draw(st.sampled_from(_VALUES))
    for element in circuit.top:
        name = element.designator
        if element.letter == "V":
            choices.append((f"set_dc {name}", lambda n, d=name: n.set_dc(d, "2")))
            choices.append((f"set_ac {name}", lambda n, d=name: n.set_ac(d, "1", "90")))
        else:
            safe = value if element.letter != "C" or value[0].isdigit() else "1p"
            choices.append((f"set_value {name}", lambda n, d=name, v=safe: n.set_value(d, v)))
            choices.append((f"set_param {name}", lambda n, d=name: n.set_param(d, "m", "2")))
    for element in circuit.local:
        if element.letter != "V":
            name = element.designator
            choices.append(
                (
                    f"set_value {name} in sub",
                    lambda n, d=name: n.set_value(d, "3k", scope=("sub",), in_definition=True),
                )
            )
    for index in range(len(circuit.instances)):
        choices.append((f"X{index} k", lambda n, d=f"X{index}": n.set_instance_param(d, "k", "2")))
        choices.append(
            (f"remove X{index} k", lambda n, d=f"X{index}": _remove_instance_param(n, d))
        )
    choices += [
        ("params.set rx", lambda n: n.params.set("rx", "5k")),
        ("params.set ry", lambda n: n.params.set("ry", "{rx}")),
        (
            "params.set sub",
            lambda n: n.params.set("k", "1", scope=("sub",), in_definition=True),
        ),
        ("directives.set .tran", lambda n: n.directives.set(".tran 1u 1m")),
        ("add_model_statement", _add_model),
        ("remove_model_statement", _remove_model),
        ("remove_param_statement", _remove_param_ry),
    ]
    if is_xyce(dialect):
        # Xyce has no `.temp` (it is `.OPTIONS DEVICE TEMP=`, a repeatable directive).
        choices.append(("directives.set .ac", lambda n: n.directives.set(".ac dec 10 1 1k")))
    else:
        choices.append(("directives.set .temp", lambda n: n.directives.set(".temp 50")))
    return draw(st.sampled_from(choices))


@st.composite
def _cases(draw: st.DrawFn, dialect: Dialect | None = None) -> Case:
    """A circuit, a style and up to five operations, for ``dialect`` (the running one if None)."""
    dialect = current_dialect() if dialect is None else dialect
    circuit = draw(_circuits())
    style = draw(_STYLES)
    steps = draw(st.lists(_operations(circuit, dialect), min_size=1, max_size=5))
    return circuit, style, steps


def check_edits_preserve_the_signature(dialect: Dialect, case: Case, kind: Kind = Netlist) -> None:
    circuit, style, steps = case
    netlist = _load(circuit, style, dialect, kind)
    for _, operation in steps:
        netlist = operation(netlist)
        assert netlist.signature() == netlist.baseline
    fresh = kind.from_text(netlist.text, dialect=dialect)
    assert fresh.signature() == _load(circuit, style, dialect, kind).signature()


@settings(max_examples=120, deadline=None)
@given(_cases())
def test_any_sequence_of_allowed_edits_preserves_the_signature(case: Case) -> None:
    check_edits_preserve_the_signature(current_dialect(), case)


def check_each_operation_is_idempotent(dialect: Dialect, case: Case, kind: Kind = Netlist) -> None:
    circuit, style, steps = case
    netlist = _load(circuit, style, dialect, kind)
    for description, operation in steps:
        once = operation(netlist)
        assert operation(once).text == once.text, description
        netlist = once


@settings(max_examples=120, deadline=None)
@given(_cases())
def test_each_operation_is_idempotent(case: Case) -> None:
    check_each_operation_is_idempotent(current_dialect(), case)


def check_an_empty_plan_returns_identical_bytes(
    dialect: Dialect, circuit: _Circuit, style: _Style, kind: Kind = Netlist
) -> None:
    netlist = _load(circuit, style, dialect, kind)
    assert netlist.apply(EditPlan()).to_bytes() == netlist.to_bytes()
    with netlist.batch():
        pass


@settings(max_examples=60, deadline=None)
@given(_circuits(), _STYLES)
def test_an_empty_plan_returns_identical_bytes(circuit: _Circuit, style: _Style) -> None:
    check_an_empty_plan_returns_identical_bytes(current_dialect(), circuit, style)


def check_text_outside_the_edited_spans_is_unchanged(
    dialect: Dialect, circuit: _Circuit, style: _Style, value: str, kind: Kind = Netlist
) -> None:
    netlist = _load(circuit, style, dialect, kind)
    element = next(e for e in circuit.top)
    edits = (
        operations.set_dc(netlist, element.designator, "5")
        if element.letter == "V"
        else operations.set_param(netlist, element.designator, "temp", "0")
    )
    edits += operations.set_param_statement(netlist, "rnew", value)
    edits += operations.add_directive(netlist, _probe(dialect), placement=Placement.AFTER_TITLE)
    plan = EditPlan(edits)
    edited = netlist.apply(plan)
    assert edited.text == apply_edits(netlist.text, plan)
    check_outside(netlist.text, edited.text, plan)
    first = min(edit.span.start for edit in plan)
    last = max(edit.span.end for edit in plan)
    assert edited.text[:first] == netlist.text[:first]
    assert edited.text.endswith(netlist.text[last:])


@settings(max_examples=120, deadline=None)
@given(_circuits(), _STYLES, st.sampled_from(_VALUES))
def test_text_outside_the_edited_spans_is_unchanged(
    circuit: _Circuit, style: _Style, value: str
) -> None:
    check_text_outside_the_edited_spans_is_unchanged(current_dialect(), circuit, style, value)


def check_save_then_load_gives_the_same_items(
    dialect: Dialect, case: Case, kind: Kind = Netlist
) -> None:
    circuit, style, steps = case
    netlist = _load(circuit, style, dialect, kind)
    for _, operation in steps:
        netlist = operation(netlist)
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "edited.cir"
        netlist.save(path)
        loaded = kind.load(path, dialect=dialect)
    assert loaded.parse_result == netlist.parse_result
    assert loaded.to_bytes() == netlist.to_bytes()
    assert loaded.signature() == netlist.baseline


@settings(max_examples=60, deadline=None)
@given(_cases())
def test_save_then_load_gives_the_same_items(case: Case) -> None:
    check_save_then_load_gives_the_same_items(current_dialect(), case)


def check_an_addition_and_its_removal_give_the_original(
    dialect: Dialect, circuit: _Circuit, style: _Style, value: str, kind: Kind = Netlist
) -> None:
    netlist = _load(circuit, style, dialect, kind)
    added = netlist.add_model_statement("dnew", "D", {"is": "1e-14"})
    removed = added.remove_model_statement("dnew")
    assert removed.text == netlist.text
    with pytest.raises(EditError, match="no model `dnew`"):
        removed.remove_model_statement("dnew")
    added = netlist.params.set("rnew", value)
    removed = added.remove_param_statement("rnew")
    assert removed.text == netlist.text
    with pytest.raises(EditError, match="no parameter `rnew`"):
        removed.remove_param_statement("rnew")
    for index in range(len(circuit.instances)):
        added = netlist.set_instance_param(f"X{index}", "knew", "2")
        removed = added.remove_param(f"X{index}", "knew")
        assert removed.text == netlist.text
        with pytest.raises(EditError, match="has no parameter `knew`"):
            removed.remove_param(f"X{index}", "knew")


@settings(max_examples=60, deadline=None)
@given(_circuits(), _STYLES, st.sampled_from(_VALUES))
def test_an_addition_and_its_removal_give_the_original(
    circuit: _Circuit, style: _Style, value: str
) -> None:
    check_an_addition_and_its_removal_give_the_original(current_dialect(), circuit, style, value)


# Netlists read with strict=False (M23): no `.end`, and on ngspice and LTspice V lines whose
# function has no parentheses.
NonStrictCase = tuple[_Circuit, _Style, list[tuple[str, Operation]], bool, bool]


@st.composite
def _non_strict_cases(draw: st.DrawFn, dialect: Dialect | None = None) -> NonStrictCase:
    dialect = current_dialect() if dialect is None else dialect
    circuit, style, steps = draw(_cases(dialect))
    # On xyce a function without parentheses is strict syntax.
    bare = draw(st.booleans()) and not is_xyce(dialect)
    if bare:
        for element in (e for e in circuit.top if e.letter == "V"):
            name = element.designator
            steps.append(
                (f"arg {name}", lambda n, d=name: n.set_stimulus_arg(d, 2, "2k")),
            )
    return circuit, style, steps, bare, draw(st.booleans())


def check_an_edit_then_to_strict_gives_the_text_back(
    dialect: Dialect, case: NonStrictCase, kind: Kind = Netlist
) -> None:
    circuit, style, steps, bare, terminated = case
    text = _text(circuit, style, dialect, kind).removesuffix(".end\n")
    if bare:
        text = text.replace("DC 1", "DC 1 SIN 0 1 1k")
    if not terminated:
        text = text.removesuffix("\n")
    netlist = kind.from_text(text, dialect=dialect, strict=False)
    for _, operation in steps:
        netlist = operation(netlist)
        assert not netlist.strict
    strict = netlist.to_strict()
    assert strict.strict and strict.signature() == netlist.baseline
    kind.from_text(strict.text, dialect=dialect)

    # Putting back what each inserted text stands for gives the text back.
    plan = end_last_line(netlist.source, operations.strict_plan(netlist))
    pieces: list[str] = []
    old = new = 0
    for edit in plan.ordered():
        kept = edit.span.start - old
        pieces.append(strict.text[new : new + kept])
        new += kept
        assert strict.text[new : new + len(edit.text)] == edit.text
        assert edit.text in ("(", ")", "\n", ".end\n")
        replaced = netlist.text[edit.span.start : edit.span.end]
        assert not replaced.strip(" \t")
        pieces.append(replaced)
        new += len(edit.text)
        old = edit.span.end
    pieces.append(strict.text[new:])
    assert "".join(pieces) == netlist.text


@settings(max_examples=120, deadline=None)
@given(_non_strict_cases())
def test_an_edit_then_to_strict_gives_the_text_back(case: NonStrictCase) -> None:
    check_an_edit_then_to_strict_gives_the_text_back(current_dialect(), case)


@settings(max_examples=60, deadline=None)
@given(_cases())
def test_any_sequence_of_edits_of_a_library_preserves_the_signature(case: Case) -> None:
    check_edits_preserve_the_signature(current_dialect(), case, Library)


@settings(max_examples=60, deadline=None)
@given(_cases())
def test_each_operation_on_a_library_is_idempotent(case: Case) -> None:
    check_each_operation_is_idempotent(current_dialect(), case, Library)


@settings(max_examples=30, deadline=None)
@given(_circuits(), _STYLES)
def test_an_empty_plan_on_a_library_returns_identical_bytes(
    circuit: _Circuit, style: _Style
) -> None:
    check_an_empty_plan_returns_identical_bytes(current_dialect(), circuit, style, Library)


@settings(max_examples=60, deadline=None)
@given(_circuits(), _STYLES, st.sampled_from(_VALUES))
def test_text_outside_the_edited_spans_of_a_library_is_unchanged(
    circuit: _Circuit, style: _Style, value: str
) -> None:
    check_text_outside_the_edited_spans_is_unchanged(
        current_dialect(), circuit, style, value, Library
    )


@settings(max_examples=30, deadline=None)
@given(_cases())
def test_save_then_load_of_a_library_gives_the_same_items(case: Case) -> None:
    check_save_then_load_gives_the_same_items(current_dialect(), case, Library)


@settings(max_examples=30, deadline=None)
@given(_circuits(), _STYLES, st.sampled_from(_VALUES))
def test_an_addition_and_its_removal_give_the_original_library(
    circuit: _Circuit, style: _Style, value: str
) -> None:
    check_an_addition_and_its_removal_give_the_original(
        current_dialect(), circuit, style, value, Library
    )


def _around(dialect: Dialect, body: str) -> str:
    """``body`` as the middle section of three."""

    def section(name: str, lines: str) -> str:
        closing = f".endl {name}" if is_xyce(dialect) else ".endl"
        return f".lib {name}\n{lines}{closing}\n"

    return section("ss", "R1 a 0 1k\n") + section("tt", body) + section("ff", "R2 b 0 1k\n")


def _in_section(library: Library, operation: Operation) -> Library:
    """``operation`` on section ``tt``; an operation with nothing to do returns the section."""
    result: object = operation(library.section("tt"))  # type: ignore[arg-type]
    if isinstance(result, Section):
        return library
    assert isinstance(result, Library)
    return result


def check_edits_in_a_section_are_those_of_the_library(dialect: Dialect, case: Case) -> None:
    circuit, style, steps = case
    body = _text(circuit, style, dialect, Library)
    library = Library.from_text(_around(dialect, body), dialect=dialect)
    alone = Library.from_text(body, dialect=dialect)
    for description, operation in steps:
        library = _in_section(library, operation)
        alone = operation(alone)  # type: ignore[assignment, arg-type]
        assert library.text == _around(dialect, alone.text), description
        assert library.section("tt").signature() == alone.signature()
        again = _in_section(library, operation)
        assert again.text == library.text, description


@settings(max_examples=60, deadline=None)
@given(_cases())
def test_edits_in_a_section_are_those_of_a_library_of_its_lines(case: Case) -> None:
    check_edits_in_a_section_are_those_of_the_library(current_dialect(), case)


@settings(max_examples=60, deadline=None)
@given(_non_strict_cases())
def test_an_edit_of_a_library_then_to_strict_gives_the_text_back(case: NonStrictCase) -> None:
    check_an_edit_then_to_strict_gives_the_text_back(current_dialect(), case, Library)
