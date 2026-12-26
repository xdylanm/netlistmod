"""Edits of a netlist read with ``strict=False``: lines added without `.end`, functions without
parentheses, and ``set_model``'s default (M23; decision 0041 items 7 to 9).

The tests run on ngspice and LTspice; ``test_xyce_non_strict_edits.py`` runs the cases that xyce
has too.
"""

from __future__ import annotations

import inspect
from collections.abc import Callable

import pytest

from netlistmod import (
    Batch,
    Edit,
    EditError,
    Netlist,
    ParseError,
    Placement,
    Span,
    TopologyError,
)
from netlistmod.edit.plan import SlotCheck
from netlistmod.model.nodes import End
from tests.support.dialect_runs import is_xyce
from tests.support.dialects import current_dialect, is_ltspice

Operation = Callable[[Netlist], Netlist]


def _netlist(text: str, *, strict: bool = False) -> Netlist:
    return Netlist.from_text(text, dialect=current_dialect(), strict=strict)


def _save_line() -> str:
    return ".print tran v(a)" if is_xyce(current_dialect()) else ".save v(a)"


def _batch(netlist: Netlist, *steps: Callable[[Batch], None]) -> Netlist:
    with netlist.batch() as batch:
        for step in steps:
            step(batch)
    return batch.result


def _add_op(netlist: Netlist) -> Netlist:
    return netlist.directives.add(".op")


def _last(netlist: Netlist) -> Placement:
    return Placement.after(netlist.lines[-1])


def _four_additions(netlist: Netlist) -> Netlist:
    return _batch(
        netlist,
        lambda b: b.set_value("R1", "2k"),
        lambda b: b.set_param("R1", "tc1", "1"),
        lambda b: b.directives.add(".op"),
        lambda b: b.add_model_statement("m", "D"),
    )


def _replace_op(netlist: Netlist) -> Netlist:
    return netlist.directives.replace(netlist.lines[-1], ".ac dec 5 1 1k")


# (id, text, edit, expected), after the title; `\n` is the file's line end.
def _cases() -> list[tuple[str, str, Operation, str]]:
    save = _save_line()
    return [
        ("add", "R1 a 0 1k", _add_op, "R1 a 0 1k\n.op\n"),
        ("add after a line end", "R1 a 0 1k\n", _add_op, "R1 a 0 1k\n.op\n"),
        ("after a comment", "R1 a 0 1k ; c", _add_op, "R1 a 0 1k ; c\n.op\n"),
        ("after a comment line", "R1 a 0 1k\n* c", _add_op, "R1 a 0 1k\n* c\n.op\n"),
        (
            "after .ends",
            "X1 a 0 s\n.subckt s p q\nR1 p q 1k\n.ends",
            _add_op,
            "X1 a 0 s\n.subckt s p q\nR1 p q 1k\n.ends\n.op\n",
        ),
        ("after an open plus", "R1 a 0 1k\n+", _add_op, "R1 a 0 1k\n+\n.op\n"),
        ("four additions", "R1 a 0 1k", _four_additions, "R1 a 0 2k tc1=1\n.op\n.model m D\n"),
        (
            "after the last line",
            "R1 a 0 1k\n.op",
            lambda n: n.directives.add(save, placement=_last(n)),
            f"R1 a 0 1k\n.op\n{save}\n",
        ),
        (
            "before the last line",
            "R1 a 0 1k\n.op",
            lambda n: n.directives.add(save, placement=Placement.before(n.lines[-1])),
            f"R1 a 0 1k\n{save}\n.op",
        ),
        (
            "after the title",
            "R1 a 0 1k\n.op",
            lambda n: n.directives.add(save, placement=Placement.AFTER_TITLE),
            f"{save}\nR1 a 0 1k\n.op",
        ),
        (
            "after the last .param",
            ".param k=1\nR1 a 0 1k\n.op",
            lambda n: n.directives.add(save, placement=Placement.AFTER_LAST_PARAM),
            f".param k=1\n{save}\nR1 a 0 1k\n.op",
        ),
        (
            "a new .param",
            "R1 a 0 1k\n.op",
            lambda n: n.params.set("k", "1"),
            ".param k=1\nR1 a 0 1k\n.op",
        ),
        (
            "an include",
            "R1 a 0 1k\n.op",
            lambda n: n.add_include("m.lib"),
            '.include "m.lib"\nR1 a 0 1k\n.op',
        ),
        (
            "remove the last line",
            "R1 a 0 1k\n.op",
            lambda n: n.directives.remove(n.lines[-1]),
            "R1 a 0 1k\n",
        ),
        ("replace the last line", "R1 a 0 1k\n.op", _replace_op, "R1 a 0 1k\n.ac dec 5 1 1k\n"),
        (
            "remove then add",
            "R1 a 0 1k\n.op",
            lambda n: _batch(
                n,
                lambda b: b.directives.remove(n.lines[-1]),
                lambda b: b.directives.add(".tran 1u 1m"),
            ),
            "R1 a 0 1k\n.tran 1u 1m\n",
        ),
        (
            "add then remove",
            "R1 a 0 1k\n.op",
            lambda n: _batch(
                n,
                lambda b: b.directives.add(".tran 1u 1m"),
                lambda b: b.directives.remove(n.lines[-1]),
            ),
            "R1 a 0 1k\n.tran 1u 1m\n",
        ),
        ("a value adds no line end", "R1 a 0 1k", lambda n: n.set_value("R1", "2k"), "R1 a 0 2k"),
    ]


def check_lines_are_added_at_the_end(newline: str) -> None:
    for name, text, edit, expected in _cases():
        before = f"t\n{text}".replace("\n", newline)
        edited = edit(_netlist(before))
        assert edited.text == f"t\n{expected}".replace("\n", newline), name
        assert not edited.strict, name
        edited.verify()


@pytest.mark.parametrize("newline", ["\n", "\r\n"], ids=["lf", "crlf"])
def test_lines_added_without_end(newline: str) -> None:
    check_lines_are_added_at_the_end(newline)


def check_the_slot_checks_hold_with_the_added_line_end() -> None:
    netlist = _netlist("t\nR1 a 0 1k")
    with pytest.raises(TopologyError):
        netlist.directives.add("R2 a 0 1k")
    with pytest.raises(EditError):
        netlist.directives.add(".include m.lib")
    end = len(netlist.text)
    wrong = Edit(
        Span(end, end), ".op\n", "wrong", (SlotCheck((End,), "the `.end` line"),), own_line=True
    )
    with pytest.raises(EditError, match="the `.end` line"):
        netlist.apply([wrong])
    assert netlist.text == "t\nR1 a 0 1k"


def test_the_slot_checks_hold_with_the_added_line_end() -> None:
    check_the_slot_checks_hold_with_the_added_line_end()


# Functions without parentheses (decision 0041 item 7).

_FUNCTION = "V1 a 0 DC 3 SIN 0 1 1k"


def _args(netlist: Netlist) -> Netlist:
    for key, value in ((2, "2k"), (3, "0"), (4, "0"), (5, "30")):
        netlist = netlist.set_stimulus_arg("V1", key, value)
    return netlist


@pytest.mark.parametrize(
    ("line", "edit", "expected"),
    [
        (_FUNCTION, _args, "V1 a 0 DC 3 SIN 0 1 2k 0 0 30"),
        ("V1 a 0 SIN 0,1,1k", lambda n: n.set_stimulus_arg("V1", 3, "7"), "V1 a 0 SIN 0,1,1k, 7"),
        (_FUNCTION, lambda n: n.set_dc("V1", "5"), "V1 a 0 DC 5 SIN 0 1 1k"),
        (_FUNCTION, lambda n: n.set_ac("V1", "1"), "V1 a 0 DC 3 AC 1 SIN 0 1 1k"),
        (_FUNCTION, lambda n: n.remove_stimulus("V1"), "V1 a 0 DC 3"),
        (_FUNCTION, lambda n: n.set_stimulus("V1", "PULSE 0 1 1u"), "V1 a 0 DC 3 PULSE 0 1 1u"),
        (_FUNCTION, lambda n: n.set_stimulus("V1", "PULSE(0 1 1u)"), "V1 a 0 DC 3 PULSE(0 1 1u)"),
    ],
    ids=["args", "append", "set_dc", "set_ac", "remove", "bare-stimulus", "stimulus"],
)
def test_edits_of_a_function_without_parentheses(line: str, edit: Operation, expected: str) -> None:
    edited = edit(_netlist(f"t\n{line}\n.end\n"))
    assert edited.text == f"t\n{expected}\n.end\n"
    assert not edited.strict


@pytest.mark.ngspice_only
def test_an_argument_goes_before_the_pwl_parameters() -> None:
    edited = _netlist("t\nV1 a 0 PWL 0 0 1m 1 r=0\n.end\n").set_stimulus_arg("V1", 4, "7")
    assert edited.text == "t\nV1 a 0 PWL 0 0 1m 1 7 r=0\n.end\n"


def test_a_stimulus_with_ac_after_it_is_refused() -> None:
    with pytest.raises(EditError):
        _netlist(f"t\n{_FUNCTION}\n.end\n").set_stimulus("V1", "PULSE 0 1 1u AC 1")


def test_a_strict_netlist_refuses_a_stimulus_without_parentheses() -> None:
    netlist = _netlist(f"t\n{_FUNCTION}\n.end\n").to_strict()
    with pytest.raises(EditError, match="the arguments of `PULSE` go in parentheses; strict=False"):
        netlist.set_stimulus("V1", "PULSE 0 1 1u")


# `set_model` to an undefined model (decision 0041 item 9).

_MODELS = "t\nV1 a 0 1\nD1 a 0 dm\n.model dm D\n.model rm R\n.end\n"


@pytest.mark.parametrize("batched", [False, True], ids=["netlist", "batch"])
@pytest.mark.parametrize("strict", [True, False], ids=["strict", "non-strict"])
@pytest.mark.parametrize("allow", [None, True, False])
def test_set_model_to_an_undefined_model(strict: bool, allow: bool | None, batched: bool) -> None:
    netlist = _netlist(_MODELS, strict=strict)

    def set_model(name: str) -> Netlist:
        if not batched:
            return netlist.set_model("D1", name, allow_external=allow)
        return _batch(netlist, lambda b: b.set_model("D1", name, allow_external=allow))

    if allow is True or (allow is None and not strict):
        edited = set_model("other")
        assert "D1 a 0 other\n" in edited.text
        assert [d.code.value for d in edited.diagnostics if d.code.value.startswith("UNRES")] == [
            "UNRESOLVED_MODEL"
        ]
    else:
        with pytest.raises(EditError, match="pass allow_external=True"):
            set_model("other")
    # A visible model of another type is refused in every case.
    with pytest.raises(EditError, match="rm"):
        set_model("rm")


# Every edit method keeps the mode of the netlist.


def _mode_netlist() -> tuple[str, dict[str, Operation]]:
    """A netlist and one successful call of each public edit method."""
    table = "E1 te 0 a 0 TABLE=(0 0, 1 1)" if is_ltspice() else "E1 te 0 TABLE {V(a)} = (0,0) (1,1)"
    model_line = "R3 a 0 1k" if is_ltspice() else "R3 a 0 rm 1k"
    text = (
        f"t\n.param rx=1 ry=2\nV1 a 0 1\nR1 a 0 1k\nR2 a 0 1k\n{model_line}\nL1 a 0 1u\n"
        f"L2 b 0 1u\nK1 L1 L2 0.5\nB1 bo 0 V=V(a)\n{table}\nE2 po 0 POLY(1) a 0 0 1\n"
        "S1 so 0 a 0 sm\nX1 a 0 s k=1\nD1 a 0 dm\n.model dm D(is=1e-14)\n.model sm SW\n"
        ".model rm R\n.model unused D\n.subckt s p q k=1\nR1 p q {k}\n.ends\n.op\n.end\n"
    )
    calls: dict[str, Operation] = {
        "set_value": lambda n: n.set_value("R1", "2k"),
        "set_formula": lambda n: n.set_formula("R1", "rx"),
        "set_param": lambda n: n.set_param("R1", "tc1", "1"),
        "set_model": lambda n: n.set_model("D1", "unused"),
        "set_expression": lambda n: n.set_expression("B1", "2*V(a)"),
        "set_table": lambda n: n.set_table("E1", [("0", "0"), ("2", "2")]),
        "set_poly_coefficients": lambda n: n.set_poly_coefficients("E2", ["0", "2"]),
        "set_switch_state": lambda n: n.set_switch_state("S1", "on"),
        "remove_value": lambda n: n.remove_value("R3"),
        "remove_model": lambda n: n.remove_model("R3"),
        "remove_param": lambda n: n.remove_param("X1", "k"),
        "remove_model_param": lambda n: n.remove_model_param("dm", "is"),
        "set_dc": lambda n: n.set_dc("V1", "2"),
        "set_ac": lambda n: n.set_ac("V1", "1"),
        "set_stimulus": lambda n: n.set_stimulus("V1", "SIN 0 1 1k"),
        "set_stimulus_arg": lambda n: n.set_stimulus("V1", "SIN 0 1 1k").set_stimulus_arg(
            "V1", 0, "1"
        ),
        "remove_stimulus": lambda n: n.set_stimulus("V1", "SIN 0 1 1k").remove_stimulus("V1"),
        "set_coupling": lambda n: n.set_coupling("K1", "0.9"),
        "set_instance_param": lambda n: n.set_instance_param("X1", "k", "2"),
        "set_model_param": lambda n: n.set_model_param("dm", "n", "1"),
        "remove_param_statement": lambda n: n.remove_param_statement("ry"),
        "add_model_statement": lambda n: n.add_model_statement("new", "D"),
        "remove_model_statement": lambda n: n.remove_model_statement("unused"),
        "add_include": lambda n: n.add_include("m.lib"),
        "params.set": lambda n: n.params.set("rz", "3"),
        "directives.add": lambda n: n.directives.add(".op"),
        "directives.replace": lambda n: n.directives.replace(n.lines[-2], ".tran 1u 1m"),
        "directives.remove": lambda n: n.directives.remove(n.lines[-2]),
        "directives.set": lambda n: n.directives.set(".tran 1u 1m"),
        "batch": lambda n: _batch(n, lambda b: b.set_value("R1", "3k")),
        "apply": lambda n: n.apply([Edit(Span(0, 1), "u")]),
    }
    return text, calls


def test_the_mode_cases_cover_every_edit_method() -> None:
    taking = {
        name
        for name, member in inspect.getmembers(Netlist, inspect.isfunction)
        if "in_definition" in inspect.signature(member).parameters
    }
    _, calls = _mode_netlist()
    others = {"add_include", "params.set", "batch", "apply"}
    others |= {f"directives.{name}" for name in ("add", "replace", "remove", "set")}
    assert set(calls) == taking | others


@pytest.mark.parametrize("name", list(_mode_netlist()[1]))
def test_every_edit_method_keeps_the_mode(name: str) -> None:
    if is_ltspice() and name in ("remove_value", "remove_model"):
        pytest.skip("an LTspice R, C or L takes no model, so neither has a case")
    text, calls = _mode_netlist()
    for strict in (True, False):
        netlist = _netlist(text, strict=strict)
        if strict and name in ("set_model", "set_stimulus", "set_stimulus_arg", "remove_stimulus"):
            continue  # these cases write what only non-strict mode reads
        assert calls[name](netlist).strict is strict


def test_a_strict_netlist_stays_strict_after_an_edit() -> None:
    netlist = _netlist("t\nR1 a 0 1k\n.end\n", strict=True)
    with pytest.raises(EditError):
        netlist.apply([Edit(Span(netlist.text.index(".end"), len(netlist.text)), "")])
    with pytest.raises(ParseError):
        _netlist("t\nR1 a 0 1k\n", strict=True)


@pytest.mark.parametrize("batched", [False, True], ids=["netlist", "batch"])
def test_edits_of_a_model_with_noiseless(batched: bool) -> None:
    if not is_ltspice():
        return
    netlist = _netlist("t\n.model dm D(Is=1 noiseless)\n.end\n")

    def apply(*steps: tuple[str, ...]) -> Netlist:
        if batched:
            return _batch(netlist, *(lambda b, s=step: getattr(b, s[0])(*s[1:]) for step in steps))
        result = netlist
        for step in steps:
            result = getattr(result, step[0])(*step[1:])
        return result

    added = apply(("set_model_param", "dm", "N", "2"))
    assert added.text == "t\n.model dm D(Is=1 N=2 noiseless)\n.end\n"
    removed = apply(("remove_model_param", "dm", "noiseless"))
    assert removed.text == "t\n.model dm D(Is=1)\n.end\n"
    assert removed.to_strict().signature() == netlist.signature()
    with pytest.raises(EditError, match="does not parse(.|\n)*stops on the flag at this level"):
        apply(("set_model_param", "dm", "level", "2"))
