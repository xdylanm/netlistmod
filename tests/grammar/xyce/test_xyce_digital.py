"""The xyce digital device U and the DIG model (X-M7 B2; decision 0034 items 1 to 6 and 8;
xm7-tasks 5.1 points 1 to 35).

`U<name> <type>[(N)] <power> <ground> <inputs> <outputs> <model>` with `IC1=`, `IC2=` and `IC=`: the
type and N give the exact node count, so every name is classified by its place. The designator is
Xyce's name, `U<type>!<name>[!<N>]`. Each refused form is a ParseError at its first offending
character that says whether Xyce runs it, ignores it or stops.
"""

from __future__ import annotations

from typing import Any

import pytest

from netlistmod import (
    DiagnosticCode,
    Dialect,
    DigitalDevice,
    EditError,
    Formula,
    Identifier,
    Netlist,
    NumericValue,
    ParseError,
    RcLine,
    SourceText,
    UnsupportedConstruct,
    ValueList,
    parse,
)
from netlistmod.dialects import _XYCE
from netlistmod.model.nodes import (
    DIGITAL_GATES,
    ELEMENT_NAMES,
    DcDirective,
    ModelStatement,
    OptionsDirective,
    StepDirective,
)
from netlistmod.model.xyce_values import device_values


def _parse(text: str, dialect: Dialect = _XYCE) -> Any:
    return parse(SourceText(text), dialect)


def _device(line: str) -> DigitalDevice:
    text = f"t\n{line}\n.END\n"
    items = _parse(text).items
    position = 0
    for item in items:
        assert item.span.start == position
        position = item.span.end
    assert position == len(text)
    assert type(items[1]) is DigitalDevice
    return items[1]


def _error(line: str) -> ParseError:
    with pytest.raises(ParseError) as captured:
        _parse(f"t\n{line}\n.END\n")
    return captured.value


def _names(nodes: tuple[Any, ...]) -> list[str]:
    return [node.name for node in nodes]


# --- the type, (N) and the names (decision 0034 items 2, 3 and 6) -----------------------------


@pytest.mark.parametrize(
    ("line", "designator", "inputs", "outputs"),
    [
        ("U1 INV dp 0 a o dm", "UINV!1", "a", "o"),
        ("U1 BUF dp 0 a o dm", "UBUF!1", "a", "o"),
        ("U1 NOT dp 0 a o dm", "UNOT!1", "a", "o"),
        ("U1 XOR dp 0 a b o dm", "UXOR!1", "a b", "o"),
        ("U1 NXOR dp 0 a b o dm", "UNXOR!1", "a b", "o"),
        ("U1 ADD dp 0 a b c s k dm", "UADD!1", "a b c", "s k"),
        ("U1 DFF dp 0 p c k d q qb dm", "UDFF!1", "p c k d", "q qb"),
        ("U1 DLTCH dp 0 p c e d q qb dm", "UDLTCH!1", "p c e d", "q qb"),
        ("U1 TFF dp 0 t k q qb dm", "UTFF!1", "t k", "q qb"),
        ("U1 JKFF dp 0 p c k j l q qb dm", "UJKFF!1", "p c k j l", "q qb"),
        ("U1 AND(2) dp 0 a b o dm", "UAND!1!2", "a b", "o"),
        ("U1 NAND(3) dp 0 a b c o dm", "UNAND!1!3", "a b c", "o"),
        ("U1 OR(4) dp 0 a b c d o dm", "UOR!1!4", "a b c d", "o"),
        ("U1 NOR(2) dp 0 a b o dm", "UNOR!1!2", "a b", "o"),
        # (N) on a fixed type, its true input count (point 6).
        ("U1 INV(1) dp 0 a o dm", "UINV!1!1", "a", "o"),
        ("U1 JKFF(5) dp 0 p c k j l q qb dm", "UJKFF!1!5", "p c k j l", "q qb"),
        # As written, and a bare `U` (points 22 and 26).
        ("u1 inv dp 0 a o dm", "uinv!1", "a", "o"),
        ("U_a.b#c Inv dp 0 a o dm", "UInv!_a.b#c", "a", "o"),
        ("U INV dp 0 a o dm", "UINV!", "a", "o"),
        # Node words of every kind (point 8).
        ("U1 INV 5 0 X1:m [a] dm.1", "UINV!1", "X1:m", "[a]"),
        ("U1 INV $G_v gnd IC o dm", "UINV!1", "IC", "o"),
    ],
)
def test_each_type_reads_its_nodes_by_place(
    line: str, designator: str, inputs: str, outputs: str
) -> None:
    device = _device(line)
    fields = line.replace("(", " (").split()
    nodes = [field for field in fields[2:-1] if not field.startswith("(")]
    assert device.designator == designator
    assert _names(device.nodes) == nodes
    assert [device.power.name, device.ground.name] == nodes[:2]
    assert _names(device.inputs) == inputs.split()
    assert _names(device.outputs) == outputs.split()
    assert device.model.model_name == fields[-1]
    assert device.params == ()
    assert ELEMENT_NAMES[DigitalDevice] == "digital device"


def test_the_designator_and_its_parts_have_spans() -> None:
    line = "U1 AND ( 2 ) dp 0 a b o dm"
    text = f"t\n{line}\n.END\n"
    device = _device(line)
    assert device.designator == "UAND!1!2"
    assert text[device.designator_span.start : device.designator_span.end] == "U1 AND ( 2 )"
    assert device.gate.name == "AND"
    assert text[device.gate.span.start : device.gate.span.end] == "AND"
    assert device.input_count is not None
    assert device.input_count.text == "2"
    assert text[device.input_count.span.start : device.input_count.span.end] == "2"
    fixed = _device("U1 INV dp 0 a o dm")
    assert fixed.input_count is None
    assert fixed.designator_span.end == fixed.gate.span.end


@pytest.mark.parametrize(
    ("line", "comments"),
    [
        ("U1 AND (2) dp 0 a b o dm", 0),
        ("U1\tAND(\t2\t)\tdp 0 a b o dm", 0),
        ("U1 ; a\n+ AND ; b\n+ ( ; c\n+ 2 ; d\n+ ) ; e\n+ dp 0 a b o dm ; f", 6),
        ("U1\n+ AND\n* a\n+ (\n\n+ 2\n+ )\n+ dp 0 a b o\n+ dm", 1),
    ],
)
def test_gaps_stand_around_and_inside_the_parentheses(line: str, comments: int) -> None:
    device = _device(line)
    assert device.designator == "UAND!1!2"
    assert len(device.trailing_comments) == comments
    assert [node.name for node in device.nodes] == ["dp", "0", "a", "b", "o"]


# --- instance parameters (decision 0034 item 4) -----------------------------------------------

_DFF = "U1 DFF dp 0 p c k d q qb dm"


@pytest.mark.parametrize(
    ("params", "kinds"),
    [
        ("IC1=TRUE", {"IC1": (Identifier, "TRUE")}),
        ("ic2=false", {"ic2": (Identifier, "false")}),
        ("IC1 = 1 IC2 = 0", {"IC1": (NumericValue, "1"), "IC2": (NumericValue, "0")}),
        ("IC1=1V", {"IC1": (NumericValue, "1V")}),
        ("IC1={p} IC2='TRUE'", {"IC1": (Formula, "p"), "IC2": (Formula, "TRUE")}),
        # A bare expression (decision X-D5) in IC1 and IC2, not in IC.
        ("IC1=1+0 IC2=-p", {"IC1": (Formula, "1+0"), "IC2": (Formula, "-p")}),
        ("IC=TRUE", {"IC": (Identifier, "TRUE")}),
        ("IC={p}", {"IC": (Formula, "p")}),
        ("IC=1", {"IC": (NumericValue, "1")}),
        ("IC2=1\n+ IC1=TRUE", {"IC2": (NumericValue, "1"), "IC1": (Identifier, "TRUE")}),
        # IC beside IC1 and IC2 (point 16).
        ("IC1=1 IC=TRUE", {"IC1": (NumericValue, "1"), "IC": (Identifier, "TRUE")}),
        ("IC=TRUE,FALSE", {"IC": (ValueList, "TRUE,FALSE")}),
        ("IC=TRUE , '1'", {"IC": (ValueList, "TRUE , '1'")}),
        ("IC={p},0", {"IC": (ValueList, "{p},0")}),
        ("IC=1,\n+ FALSE", {"IC": (ValueList, "1,\n+ FALSE")}),
        ("IC=1,\n\n+FALSE", {"IC": (ValueList, "1,\n\n+FALSE")}),
    ],
)
def test_the_parameters_are_read(params: str, kinds: dict[str, tuple[type, str]]) -> None:
    device = _device(f"{_DFF} {params}")
    assert {p.name: (type(p.value), p.value.text) for p in device.params} == kinds


def test_an_ic_list_holds_names_and_values() -> None:
    (param,) = _device(f"{_DFF} IC=TRUE,0").params
    assert isinstance(param.value, ValueList)
    first, second = param.value.values
    assert isinstance(first, Identifier) and first.name == "TRUE"
    assert isinstance(second, NumericValue) and second.text == "0"
    assert param.value.span.start == first.span.start
    assert param.value.span.end == second.span.end == param.span.end


def test_one_value_on_one_and_two_outputs() -> None:
    assert len(_device("U1 INV dp 0 a o dm IC=TRUE").params) == 1
    assert len(_device("U1 INV dp 0 a o dm IC1=TRUE").params) == 1
    assert len(_device(f"{_DFF} IC=TRUE").params) == 1


def test_the_logical_parameters_of_u() -> None:
    table = device_values("U")
    assert table is not None
    assert table.kinds == {"ic": "logical", "ic1": "logical", "ic2": "logical"}
    assert table.reference.startswith("Table 2-157 p776")


# --- refused forms (decision 0034 items 2 and 4) ----------------------------------------------

_RUNS_INTEGER = "but the manual takes an integer literal"


@pytest.mark.parametrize(
    ("line", "column", "start", "end"),
    [
        # The type (point 2).
        ("U1 FOO dp 0 a o dm", 4, "`FOO` is not an Xyce digital device type", "Xyce stops on it"),
        ("U1 XNOR dp 0 a b o dm", 4, "`XNOR` is not an Xyce digital", "Xyce stops on it"),
        ("U1 AND3 dp 0 a b c o dm", 4, "`AND3` is not an Xyce digital", "Xyce stops on it"),
        ('U1 "INV" dp 0 a o dm', 4, '`"INV"` is not an Xyce digital', "Xyce stops on it"),
        ("U1 {INV} dp 0 a o dm", 4, "`{INV}` is not an Xyce digital", "Xyce stops on it"),
        ("U1 INV! dp 0 a o dm", 4, "`INV!` is not an Xyce digital", "Xyce stops on it"),
        ("U1 INVX dp 0 a o dm", 4, "`INVX` is not an Xyce digital", "Xyce stops on it"),
        ("U1 a b 0 dm l=1u", 4, "`a` is not an Xyce digital device type", "Xyce stops on it"),
        ("U1 ; c\n+ SRFF dp 0 a o dm", 3, "`SRFF` is not an Xyce digital", "Xyce stops on it"),
        ("U1", 3, "`U1` has no type", "Xyce stops on it"),
        ("U1 ; c", 3, "`U1` has no type", "Xyce stops on it"),
        # The name (points 22 and 26).
        ("U1!a INV dp 0 a o dm", 3, "`!a` in a U line's name", "Xyce stops on it"),
        ("U1:a INV dp 0 a o dm", 3, "`:a` in a U line's name", "Xyce stops on it"),
        ("U1(2) INV dp 0 a o dm", 3, "`(2)` in a U line's name", "Xyce stops on it"),
        (
            'U1"a" INV dp 0 a o dm',
            3,
            '`"a"` in a U line\'s name',
            "Xyce runs it, with the quotes in the name",
        ),
        ("U1é INV dp 0 a o dm", 3, "`é` in a U line's name", "printable ASCII"),
        # (N) on AND, NAND, OR and NOR (points 3 and 4).
        ("U1 AND dp 0 a b o dm", 7, "`AND` without `(N)`", "Xyce stops on it"),
        ("U1 AND() dp 0 a b o dm", 7, "`AND()`", "Xyce stops on an empty `()`"),
        ("U1 AND(1) dp 0 a o dm", 8, "`AND(1)`", "Xyce stops on it"),
        ("U1 AND(-2) dp 0 a b o dm", 8, "`AND(-2)`", "Xyce stops on it"),
        ("U1 AND(2e0) dp 0 a b o dm", 8, "`AND(2e0)`", "Xyce stops on it"),
        ("U1 AND(2.5) dp 0 a b o dm", 8, "`AND(2.5)`", "Xyce stops on it"),
        ("U1 AND(2k) dp 0 a b o dm", 8, "`AND(2k)`", "Xyce stops on it"),
        ("U1 AND({n}) dp 0 a b o dm", 8, "`AND({n})`", "Xyce stops on it"),
        ("U1 AND('2') dp 0 a b o dm", 8, "`AND('2')`", "Xyce stops on it"),
        ("U1 AND(2,1) dp 0 a b o dm", 8, "`AND(2,1)`", "Xyce stops on it"),
        ("U1 AND(2.0) dp 0 a b o dm", 8, "`AND(2.0)`", f"Xyce runs it as `2`, {_RUNS_INTEGER}"),
        ("U1 AND(2.) dp 0 a b o dm", 8, "`AND(2.)`", _RUNS_INTEGER),
        ("U1 AND(02) dp 0 a b o dm", 8, "`AND(02)`", _RUNS_INTEGER),
        ("U1 AND(+2) dp 0 a b o dm", 8, "`AND(+2)`", _RUNS_INTEGER),
        ("U1 AND(0) dp 0 o dm", 8, "`AND(0)`", "and stops where inputs follow"),
        # (N) on a fixed type (point 6).
        ("U1 INV(2) dp 0 a o dm", 8, "`INV(2)`", "Xyce ignores it and takes 1 input"),
        ("U1 XOR(7) dp 0 a b o dm", 8, "`XOR(7)`", "Xyce ignores it and takes 2 inputs"),
        ("U1 INV(-1) dp 0 a o dm", 8, "`INV(-1)`", "Xyce ignores it and takes 1 input"),
        ("U1 INV(01) dp 0 a o dm", 8, "`INV(01)`", f"Xyce runs it as `1`, {_RUNS_INTEGER}"),
        ("U1 INV(x) dp 0 a o dm", 8, "`INV(x)`", "Xyce stops on it"),
        ("U1 INV() dp 0 a o dm", 7, "`INV()`", "Xyce stops on an empty `()`"),
        # No blank after `)` (point 5).
        ("U1 AND(2)dp 0 a b o dm", 10, "`dp` right after `)`", "the node count is then wrong"),
        ("U1 AND(2){dp} 0 a b o dm", 10, "`{dp}` right after `)`", "the node count is then wrong"),
        ("U1 AND(2)(2) dp 0 a b o dm", 10, "`(2)` right after `)`", "Xyce stops on it"),
        ("U1 AND(2)=dp 0 a b o dm", 10, "`=dp` right after `)`", "Xyce stops on it"),
        # The names by place (points 7 and 10).
        ("U1 INV", 7, "0 names after `INV`", "Xyce stops on any other count"),
        ("U1 AND(2)", 10, "0 names after `AND(2)`", "Xyce stops on any other count"),
        ("U1 INV dp 0 a o", 16, "4 names after `INV`: it takes", "stops on any other count"),
        ("U1 INV dp 0 a M=2", 14, "3 names after `INV`", "stops on any other count"),
        ("U1 INV dp 0 a o x dm", 19, "`dm` after the model `x`", "Xyce stops on it"),
        ("U1 INV dp 0 a o dm 1", 20, "`1` after the model `dm`", "Xyce stops on it"),
        ("U1 INV dp 0 a o dm OFF", 20, "`OFF` after the model `dm`", "Xyce stops on it"),
        ("U1 INV dp 0 a o dm {1}", 20, "`{1}` after the model `dm`", "stops on a positional value"),
        ("U1 INV dp 0 {a} o dm", 13, "`{a}` in a node's place", "that no other line names"),
        ("U1 INV dp 0 a 'o' dm", 15, "`'o'` in a node's place", "that no other line names"),
        ("U1 INV dp 0 a o {dm}", 17, "`{dm}` in the model's place", "Xyce stops on it"),
        ("U1 INV dp 0 a o 5", 17, "`5` is in the model's place", "cannot be a number"),
        ("U1 INV dp 0 a o d:m", 17, "`d:m` is in the model's place", "cannot hold `:`"),
        # Commas (points 5 and 12).
        ("U1 INV dp, 0 a o dm", 10, "a comma on a U line", "stops on a comma anywhere else"),
        ("U1 INV dp 0 a o dm, IC1=1", 19, "a comma on a U line", "anywhere else"),
        (f"{_DFF} IC1=TRUE,FALSE", 37, "a comma on a U line", "anywhere else"),
        (f"{_DFF} IC1=TRUE\n+ ,IC2=TRUE", 3, "a comma on a U line", "anywhere else"),
        # Parameters (points 11 to 17).
        ("U1 INV dp 0 a o dm M=2", 20, "`M=`: a U line takes only", "any other parameter"),
        (f"{_DFF} IC3=1", 29, "`IC3=`: a U line takes only", "any other parameter"),
        ("U1 INV dp 0 a o IC1=1 dm", 23, "`dm` after `IC1=`", "any other field there"),
        (f"{_DFF} IC=TRUE FALSE", 37, "`FALSE` after `IC=`", "any other field there"),
        (f"{_DFF} IC1=1 {{2}}", 35, "`{2}` after `IC1=`", "stops on a positional value"),
        (f"{_DFF} IC1=1 ic1=0", 35, "`ic1=` is written twice on this line", "write it once"),
        (f"{_DFF} IC1=T", 33, "`T` for `IC1=`: Xyce stops on `T` and `F`", "or `1` or `0`"),
        (f"{_DFF} IC2=f", 33, "`f` for `IC2=`: Xyce stops on `T` and `F`", "or `1` or `0`"),
        (f"{_DFF} IC1=p", 33, "`p` for `IC1=`: a logical value", "or `1` or `0`"),
        (f"{_DFF} IC=p", 32, "`p` for `IC=`: a logical value", "or `1` or `0`"),
        (f"{_DFF} IC=TRUE,T", 37, "`T` for `IC=`", "(Xyce reference manual Table 2-157 p776)"),
        (f'{_DFF} IC1="TRUE"', 33, '`"TRUE"` for `IC1=`', "any other quoted word"),
        (f'{_DFF} IC=0,"FALSE"', 34, '`"FALSE"` for `IC=`', "any other quoted word"),
        (f"{_DFF} IC=1+0", 32, "`1+0` for `IC=`: write an expression in braces", "in `IC=`"),
        (f"{_DFF} IC=1,(0)", 34, "`(0)` for `IC=`", "stops on a bare one in `IC=`"),
        (f"{_DFF} IC=1,0,1", 36, "`IC=` takes one value or two", "Xyce stops on a third"),
        ("U1 INV dp 0 a o dm IC=1,0,1", 27, "`IC=` takes one value", "stops on a third"),
        (f"{_DFF} IC=TRUE,", 36, "a comma after the last value of `IC=`", "Xyce stops on it"),
        (f"{_DFF} IC=TRUE, ; c", 36, "a comma after the last value", "Xyce stops on it"),
        # The comma first on a `+` line, and a comment after the comma (point 14).
        (f"{_DFF} IC=TRUE\n+ ,FALSE", 3, "a comma first on a `+` line", "when a value follows"),
        (f"{_DFF} IC=TRUE, ; c\n+ FALSE", 36, "a comment or an indented line", "line after it"),
        (f"{_DFF} IC=TRUE,\n* c\n+ FALSE", 36, "a comment or an indented line", "line after it"),
        (f"{_DFF} IC=TRUE,\n c\n+ FALSE", 36, "a comment or an indented line", "line after it"),
        # The same after a comment's gap.
        (f"{_DFF} IC=TRUE ; c\n+ ,FALSE", 3, "a comma first on a `+` line", "a value follows"),
        (f"{_DFF} ; c\n+ IC=TRUE,", 10, "a comma after the last value", "Xyce stops on it"),
        (f"{_DFF} ; c\n+ M=2", 3, "`M=`: a U line takes only", "any other parameter"),
        (f"{_DFF} IC1=1 foo,bar", 35, "`foo` after `IC1=`", "any other field there"),
        # A parameter without `=` (point 17).
        (f"{_DFF} IC1 TRUE", 29, "`IC1` without `=`", "Table 2-157 p776)"),
        (f"{_DFF} IC1", 29, "`IC1` without `=`", "Table 2-157 p776)"),
        (f"{_DFF} IC FALSE,TRUE", 29, "`IC` without `=`", "Table 2-157 p776)"),
        (f"{_DFF} IC1=1 IC2 TRUE", 35, "`IC2` without `=`", "Table 2-157 p776)"),
        # IC2, or a second value, on a one-output gate (point 15).
        ("U1 INV dp 0 a o dm IC2=1", 20, "`IC2=` on `INV`, which has one output", "ignores it"),
        ("U1 INV dp 0 a o dm IC=1,0", 25, "a second value of `IC=` on `INV`", "ignores it"),
        ("U1 INV dp 0 a o dm IC2=foo", 24, "`foo` for `IC2=`", "or `1` or `0`"),
    ],
)
def test_a_refused_form_names_the_rule(line: str, column: int, start: str, end: str) -> None:
    error = _error(line)
    # A column that the last line reaches is on it; otherwise the first line is meant.
    last = line.split("\n")[-1]
    on_last = "\n" in line and column <= len(last)
    assert (error.line, error.column) == (2 + line.count("\n") if on_last else 2, column)
    assert error.reason.startswith(start)
    assert error.reason.endswith(end)


@pytest.mark.parametrize(
    ("line", "hint"),
    [
        ("U1 XNOR dp 0 a b o dm", "Xyce's name is `NXOR`"),
        ("U1 AND3 dp 0 a b c o dm", "write `AND(3)`"),
        ("U1 nand2 dp 0 a b o dm", "write `NAND(2)`"),
        # A suffix that `(N)` would refuse suggests no count (R1).
        ("U1 AND1 dp 0 a o dm", "write `AND(N)`, where N is the number of its inputs"),
        ("U1 OR0 dp 0 o dm", "write `OR(N)`, where N is the number of its inputs"),
        ("U1 NOR02 dp 0 a b o dm", "write `NOR(N)`, where N is the number of its inputs"),
        ("U1 AND01 dp 0 a o dm", "write `AND(N)`, where N is the number of its inputs"),
        ("U1 a b 0 dm l=1u", "not ngspice's RC line (URC) or a PSpice digital primitive"),
        ("U1 DLYLINE dp 0 a o dm", "not ngspice's RC line (URC) or a PSpice digital primitive"),
    ],
)
def test_a_type_xyce_does_not_have_gets_a_hint(line: str, hint: str) -> None:
    assert hint in _error(line).reason


@pytest.mark.parametrize("word", ["AND1", "AND0", "AND01", "AND02"])
def test_a_count_suffix_that_n_refuses_is_not_suggested(word: str) -> None:
    # R1: `AND(1)`, `AND(0)` and `AND(02)` are refused, so the hint does not write them.
    reason = _error(f"U1 {word} dp 0 a b o dm").reason
    assert f"`AND({word[3:]})`" not in reason
    assert "write `AND(N)`" in reason


def test_t_for_ic1_names_the_table_and_its_text() -> None:
    # R1: Table 2-157 writes T/F, while the text above it asks for TRUE and FALSE.
    assert _error(f"{_DFF} IC1=T").reason == (
        "`T` for `IC1=`: Xyce stops on `T` and `F`, which Xyce reference manual Table 2-157 p776 "
        "lists, though the text above it asks for TRUE and FALSE; write `TRUE` or `FALSE`, or "
        "`1` or `0`"
    )


@pytest.mark.parametrize(
    ("params", "runs"),
    [("IC1 TRUE", True), ("IC2 {1}", True), ("IC TRUE, FALSE", True)]
    + [("IC1", False), ("IC1 IC2=TRUE", False), ("IC1 , TRUE", False)]
    + [("IC1=1 IC2 TRUE", True), ("IC1=1 IC2", False), ("IC1=1 IC2 {1}", True)],
)
def test_a_parameter_without_equals_says_whether_xyce_runs_it(params: str, runs: bool) -> None:
    reason = _error(f"{_DFF} {params}").reason
    assert ("Xyce runs it, reading the next field as the value" in reason) is runs
    assert ("Xyce stops on a parameter name that no value follows" in reason) is not runs


@pytest.mark.parametrize(
    "line",
    [
        "U1 AND(2 dp 0 a b o dm",
        "U1 AND(2 3) dp 0 a b o dm",
        "U1 AN\n+ D(2) dp 0 a b o dm",
        f"{_DFF} IC1=",
        f"{_DFF} IC=,TRUE",
    ],
)
def test_malformed_u_lines_are_refused(line: str) -> None:
    assert _error(line).line == 2


def test_a_huge_input_count_is_refused() -> None:
    assert _error(f"U1 AND({'9' * 5000}) dp 0 a b o dm").column == 8


# --- the document layer (decision 0034 items 3, 5 and 8) --------------------------------------

_CIRCUIT = "V1 dp 0 3\nVa a 0 3\nR1 o 0 1meg\n.model dm DIG\n"


def _netlist(body: str) -> Netlist:
    return Netlist.from_text(f"t\n{_CIRCUIT}{body}.end\n", dialect=_XYCE)


def _findings(netlist: Netlist) -> list[tuple[DiagnosticCode, str, str]]:
    return [(d.code, d.severity, d.message) for d in netlist.diagnostics]


def _codes(netlist: Netlist) -> list[DiagnosticCode]:
    return [d.code for d in netlist.diagnostics]


def test_a_netlist_with_a_u_reads_without_findings() -> None:
    netlist = _netlist("U1 AND(2) dp 0 a a o dm IC=TRUE\nU2 INV dp 0 a o dm IC1={1}\n")
    assert _findings(netlist) == []
    reference = next(r for r in netlist.references if r.name == "dm")
    assert isinstance(reference.owner, DigitalDevice)
    assert isinstance(reference.target, ModelStatement)


@pytest.mark.parametrize("model", [".model dz DIG RLOAD=0", ".model dz DIG(S0RLO=0 RLOAD=0)"])
def test_a_dig_value_out_of_xyces_range_is_read_without_findings(model: str) -> None:
    # The range row (`reads/stops`, `library-limit`; decision 0034 item 5): not range-checked.
    assert _findings(_netlist(f"U1 INV dp 0 a o dz\n{model}\n")) == []


def test_a_true_on_a_u_is_no_parameter_reference() -> None:
    netlist = _netlist("U1 DFF dp 0 a a a a o q dm IC=TRUE,{zz}\nR2 q 0 1\n")
    assert _codes(netlist) == [DiagnosticCode.UNRESOLVED_PARAM]
    assert "zz" in _findings(netlist)[0][2]


def test_another_model_type_is_a_mismatch_that_stops_xyce() -> None:
    netlist = _netlist("U1 INV dp 0 a o rm\n.model rm r\n")
    (finding,) = _findings(netlist)
    assert finding[:2] == (DiagnosticCode.MODEL_TYPE_MISMATCH, "warning")
    assert finding[2].startswith("`UINV!1` refers to model `rm` of type")
    assert "but a digital device takes a model of type `DIG`" in finding[2]
    assert finding[2].endswith("; Xyce 7.10 stops on the line (it finds no valid model card)")


def test_an_undefined_model_is_unresolved() -> None:
    assert _codes(_netlist("U1 INV dp 0 a o nope\n")) == [DiagnosticCode.UNRESOLVED_MODEL]


def test_a_local_dig_model_shadows() -> None:
    netlist = _netlist(
        ".subckt s d a o\nU1 INV d 0 a o dm\n.model dm DIG RLOAD=1k\n.ends\nX1 dp a o s\n"
    )
    assert _codes(netlist) == []
    (reference,) = [r for r in netlist.references if isinstance(r.owner, DigitalDevice)]
    assert isinstance(reference.target, ModelStatement)
    assert reference.target.params[0].name == "RLOAD"


@pytest.mark.parametrize(
    "lines",
    [
        "U1 INV dp 0 a o dm\nU1 BUF dp 0 a o dm\n",
        "U1 AND(2) dp 0 a a o dm\nU1 AND(3) dp 0 a a a o dm\n",
        "U1 INV dp 0 a o dm\nU1 INV(1) dp 0 a o dm\n",
    ],
)
def test_names_under_two_types_or_counts_are_distinct(lines: str) -> None:
    # Point 23: Xyce keys a U by its type, its name and a written N.
    assert DiagnosticCode.DUPLICATE_ELEMENT not in _codes(_netlist(lines))


def test_the_same_type_name_and_count_twice_is_a_duplicate() -> None:
    netlist = _netlist("U1 AND(2) dp 0 a a o dm\nu1 and ( 2 ) dp 0 a a o dm\n")
    assert DiagnosticCode.DUPLICATE_ELEMENT in _codes(netlist)


@pytest.mark.parametrize("designator", ["UAND!1!2", "uand!1!2", "UAnd!1!2"])
def test_a_u_is_found_by_xyces_name_in_any_case(designator: str) -> None:
    netlist = _netlist("U1 AND(2) dp 0 a a o dm\n")
    element = netlist.element(designator)
    assert type(element) is DigitalDevice
    assert element.designator == "UAND!1!2"
    nodes = [c.node.name for c in netlist.topology.connections(designator)]
    assert nodes == ["dp", "0", "a", "a", "o"]


def test_the_name_on_the_line_gets_xyces_name_in_its_error() -> None:
    netlist = _netlist("U1 INV dp 0 a o dm\nU1 AND(2) dp 0 a a o dm\nU2 BUF dp 0 a o dm\n")
    hint = (
        "; a U's designator is its type and its name as Xyce writes them, not the name on its "
        "line: "
    )
    for designator, forms in (
        ("U1", "`UINV!1` or `UAND!1!2`"),
        ("u1", "`UINV!1` or `UAND!1!2`"),
        ("U2", "`UBUF!2`"),
    ):
        with pytest.raises(KeyError) as missing:
            netlist.element(designator)
        assert str(missing.value.args[0]).endswith(hint + forms)
        with pytest.raises(EditError) as refused:
            netlist.set_param(designator, "IC1", "TRUE")
        assert str(refused.value).endswith(hint + forms)
    # A name no U line writes, and a wrong form, keep their message.
    for designator in ("U9", "UINV!9", "UAND!1"):
        with pytest.raises(KeyError) as missing:
            netlist.element(designator)
        assert "digital" not in str(missing.value.args[0])
        assert "U's designator" not in str(missing.value.args[0])


_SUB = ".subckt sub d a o\nU1 AND(2) d 0 a a o dm\n.ends\nX1 dp a o sub\n"


@pytest.mark.parametrize(
    ("directive", "name"),
    [
        (".step UINV!1:IC1 0 1 1", "UINV!1"),
        (".step uinv!1:ic1 LIST 0 1", "uinv!1"),
        (".step X1:UAND!1!2:IC1 0 1 1", "X1:UAND!1!2"),
        (".dc UINV!1:IC1 0 1 1", "UINV!1"),
    ],
)
def test_a_sweep_of_a_u_parameter_resolves(directive: str, name: str) -> None:
    netlist = _netlist(f"{_SUB}U1 INV dp 0 a o dm\n{directive}\n.tran 1n 2n\n")
    (reference,) = [
        r for r in netlist.references if isinstance(r.owner, StepDirective | DcDirective)
    ]
    assert (reference.kind, reference.name) == ("element", name)
    assert isinstance(reference.target, DigitalDevice)
    assert not [c for c in _codes(netlist) if c.name.startswith("UNRESOLVED")]


@pytest.mark.parametrize("target", ["U1:IC1", "UAND!1:IC1", "X1:U1:IC1"])
def test_a_sweep_by_the_name_on_the_line_is_unresolved(target: str) -> None:
    # Points 22 and 25: Xyce stops on it too.
    netlist = _netlist(f"{_SUB}U1 AND(2) dp 0 a a o dm\n.step {target} 0 1 1\n.tran 1n 2n\n")
    assert DiagnosticCode.UNRESOLVED_ELEMENT in _codes(netlist)


def test_a_step_of_a_u_alone_has_no_default_parameter() -> None:
    netlist = _netlist("U1 INV dp 0 a o dm\n.step UINV!1 0 1 1\n.tran 1n 2n\n")
    (step,) = [item for item in netlist.parse_result.items if isinstance(item, StepDirective)]
    assert step.name == "UINV!1"
    assert not [c for c in _codes(netlist) if c.name.startswith("UNRESOLVED")]


@pytest.mark.parametrize("device", ["UINV!1", "X1:UAND!1!2"])
def test_the_current_of_a_u_stops_xyce(device: str) -> None:
    for reader in (
        f"B1 7 0 V={{I({device})}}",
        f"H1 7 0 {device} 2",
        f"F1 7 0 {device} 2",
        f"W1 7 0 {device} sw\n.model sw iswitch",
    ):
        netlist = _netlist(f"{_SUB}U1 INV dp 0 a o dm\nR7 7 0 1\n{reader}\n")
        found = [f for f in _findings(netlist) if f[0] is DiagnosticCode.CONTROL_SOURCE_MISMATCH]
        assert len(found) == 1, reader
        assert "Xyce" in found[0][2] and "stops on it" in found[0][2]


def test_a_u_accessor_is_an_unresolved_parameter() -> None:
    # Decision 0034 item 8 (row 183), also on a name Xyce does not know.
    for accessor in ("UINV!1:IC1", "U1:IC1"):
        netlist = _netlist(f"U1 INV dp 0 a o dm\nB1 7 0 V={{{accessor}}}\nR7 7 0 1\n")
        (finding,) = _findings(netlist)
        assert finding[:2] == (DiagnosticCode.UNRESOLVED_PARAM, "warning")
        assert finding[2].startswith(f"`{accessor}` reads a device parameter")
        assert "it stops on it here" in finding[2]


@pytest.mark.parametrize("reader", ["B1 7 0 V={I(U1)}", "F1 7 0 U1 2", "H1 7 0 U1 2"])
def test_the_name_on_the_line_is_no_device(reader: str) -> None:
    netlist = _netlist(f"U1 INV dp 0 a o dm\n{reader}\nR7 7 0 1\n")
    (finding,) = _findings(netlist)
    assert finding[0] is DiagnosticCode.UNRESOLVED_ELEMENT
    assert finding[2].startswith("element `U1` is not defined")


def test_a_u_is_unique_in_its_scope() -> None:
    # Item 3: uniqueness per scope, in a body as at the top level.
    body = ".subckt s d a o\nU1 INV d 0 a o dm\n{more}.ends\nX1 dp a o s\nU1 INV dp 0 a o dm\n"
    assert _codes(_netlist(body.format(more=""))) == []
    (finding,) = _findings(_netlist(body.format(more="u1 inv d 0 a o dm\n")))
    assert finding[0] is DiagnosticCode.DUPLICATE_ELEMENT
    assert "`uinv!1`" in finding[2]


@pytest.mark.parametrize(
    "directive", [".dc X1:X2:UAND!1!2:IC1 0 1 1", ".step x1:x2:uand!1!2:ic 0 1 1"]
)
def test_a_path_to_a_u_passes_through_nested_calls(directive: str) -> None:
    netlist = _netlist(
        ".subckt s d a o\nU1 AND(2) d 0 a a o dm\n.ends\n.subckt t d a o\nX2 d a o s\n.ends\n"
        f"X1 dp a o t\n{directive}\n.tran 1n 2n\n"
    )
    (reference,) = [
        r for r in netlist.references if isinstance(r.owner, StepDirective | DcDirective)
    ]
    assert isinstance(reference.target, DigitalDevice)
    assert reference.target.designator == "UAND!1!2"
    assert not [c for c in _codes(netlist) if c.name.startswith("UNRESOLVED")]


def test_the_topology_of_a_u() -> None:
    netlist = _netlist("U1 DFF dp 0 a b c d q r dm IC1={V(x)} IC=1,{I(V9)}\nV9 x 0 1\n")
    topology = netlist.topology
    device = netlist.element("UDFF!1")
    for net in ("dp", "0", "a", "r"):
        assert device in topology.elements_on_net(net)
    reads = topology.expression_reads("udff!1")
    assert [(read.kind, read.name) for read in reads] == [("node", "x"), ("source", "V9")]
    nodes = ("dp", "0", "a", "b", "c", "d", "q", "r")
    entry = ("element", (), "UDFF!1", "DigitalDevice", nodes)
    assert entry in topology.signature().entries
    hint = "not the name on its line: `UDFF!1`"
    for ask in (topology.connections, topology.expression_reads):
        with pytest.raises(KeyError) as missing:
            ask("U1")
        assert str(missing.value.args[0]).endswith(hint)


@pytest.mark.parametrize("value", ["0", "3", "7"])
def test_diginitstate_loads(value: str) -> None:
    # Decision 0034 item 5: it loads as any device option, and its range is not checked.
    netlist = _netlist(f"U1 INV dp 0 a o dm\n.OPTIONS DEVICE DIGINITSTATE={value}\n.tran 1n 2n\n")
    assert _codes(netlist) == []
    (options,) = [i for i in netlist.parse_result.items if isinstance(i, OptionsDirective)]
    text = netlist.source.text[options.span.start : options.span.end]
    assert text == f".OPTIONS DEVICE DIGINITSTATE={value}\n"


# --- other dialects ---------------------------------------------------------------------------


def test_ngspice_and_ltspice_keep_their_u_line() -> None:
    line = "U1 a b 0 um l=1\n.model um urc\n"
    for dialect in (Dialect.NGSPICE, Dialect.LTSPICE):
        assert type(_parse(f"t\n{line}.end\n", dialect).items[1]) is RcLine
    with pytest.raises(UnsupportedConstruct):
        _parse("t\nU1 INV dp 0 a o dm\n.end\n", Dialect.NGSPICE)


def test_the_gate_table_is_the_manuals() -> None:
    assert {name for name, (inputs, _) in DIGITAL_GATES.items() if inputs is None} == {
        "and",
        "nand",
        "or",
        "nor",
    }
    assert len(DIGITAL_GATES) == 14
