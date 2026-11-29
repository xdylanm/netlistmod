"""xyce dependent sources: E, F, G and H (X-M5 B2; decision 0032 items 1 to 5; xm5-tasks 5.1
points 1 to 20).

E and G take a gain, `VALUE=` (`VOL=` on E, `CUR=` on G), TABLE or POLY(n); F and H a controlling
source and a gain, or POLY(n). Each form's instance parameters are a closed list. A refused form
is a ParseError at its first offending character, with an xyce message.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest

from netlistmod import (
    BehavioralSource,
    Cccs,
    Ccvs,
    Formula,
    Netlist,
    NumericValue,
    ParseError,
    SourceText,
    Span,
    Vccs,
    Vcvs,
    parse,
)
from netlistmod.dialects import _XYCE, Dialect
from netlistmod.document.diagnostics import _CONTROL_RUNS
from netlistmod.model._rules_controlled import _XY_LISTS

GRAMMAR = Path(__file__).parents[3] / "src" / "netlistmod" / "grammar" / "xyce.lark"


def _parse(text: str) -> Any:
    return parse(SourceText(text), _XYCE)


def _element(line: str) -> Any:
    text = f"t\n{line}\n.END\n"
    items = _parse(text).items
    position = 0
    for item in items:
        assert item.span.start == position
        position = item.span.end
    assert position == len(text)
    return items[1]


def _error(line: str) -> ParseError:
    with pytest.raises(ParseError) as captured:
        _parse(f"t\n{line}\n.END\n")
    return captured.value


def _texts(values: tuple[Any, ...]) -> list[str]:
    return [value.text for value in values]


# --- accepted forms --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("line", "kind", "gain"),
    [
        ("E1 out 0 in 0 2", Vcvs, "2"),
        ("e1 out 0 in 0 -2.5k", Vcvs, "-2.5k"),
        ("G1 out 0 in 0 {2*k}", Vccs, "2*k"),
        ("F1 out 0 Vq '2*k'", Cccs, "2*k"),
        ("H1 out 0 Vq 1meg", Ccvs, "1meg"),
        # F's and H's gain may read the circuit (5.1 point 3).
        ("F1 out 0 Vq {2*V(in)}", Cccs, "2*V(in)"),
        ("H1 out 0 Vq {I(V2)*2}", Ccvs, "I(V2)*2"),
    ],
)
def test_the_gain_forms(line: str, kind: type, gain: str) -> None:
    element = _element(line)
    assert type(element) is kind
    assert element.value.text == gain
    assert element.form is None and element.expression is None


def test_the_nodes_and_the_controlling_source() -> None:
    e = _element("E1 out 0 in ref 2")
    assert [node.name for node in e.nodes] == ["out", "0", "in", "ref"]
    assert [node.name for node in e.control_nodes] == ["in", "ref"]
    f = _element("F1 out 0 X1:Vq 2")
    assert [source.designator for source in f.control] == ["X1:Vq"]
    assert f.control[0].span == Span(11, 16)
    # `poly` is F's controlling source, and `value`, `vol`, `cur` and `table` are nets of E and G
    # when no expression follows them (5.1 point 16), except `value` and `vol` as E's and `value`
    # and `cur` as G's third field (refused below, X-M5 B6); `cur` on E and `vol` on G are nets.
    assert _element("F1 out 0 poly 2").control[0].designator == "poly"
    assert [n.name for n in _element("E1 out 0 in value 2").nodes] == ["out", "0", "in", "value"]
    assert [n.name for n in _element("E1 value vol cur 0 2").nodes] == ["value", "vol", "cur", "0"]
    assert [n.name for n in _element("G1 out 0 vol 0 2").nodes][2:] == ["vol", "0"]
    assert [n.name for n in _element("E1 out 0 values 0 2").nodes][2:] == ["values", "0"]
    assert [n.name for n in _element("G1 cur table in 0 2").nodes] == ["cur", "table", "in", "0"]
    assert [n.name for n in _element("E1 out 0 tablex poly 2").nodes][2:] == ["tablex", "poly"]


@pytest.mark.parametrize(
    ("line", "form", "text", "delimiter"),
    [
        ("E1 out 0 VALUE={V(in)*2}", "value", "V(in)*2", "{"),
        ("E1 out 0 value = 'V(in)*2'", "value", "V(in)*2", "'"),
        ("E1 out 0 Vol=V(in)*2", "vol", "V(in)*2", ""),
        ("E1 out 0 VALUE=3", "value", "3", ""),
        ("G1 out 0 CUR={V(in)/1k}", "cur", "V(in)/1k", "{"),
        ("G1 out 0 value=-2m", "value", "-2m", ""),
    ],
)
def test_the_expression_forms(line: str, form: str, text: str, delimiter: str) -> None:
    element = _element(line)
    assert element.form == form
    assert element.value is None
    assert element.expression.text == text
    assert element.expression.delimiter == delimiter
    assert [node.name for node in element.nodes] == ["out", "0"]


def test_the_listed_parameters_are_read() -> None:
    e = _element("E1 out 0 VALUE={V(in)} RCCONST=1n smoothbsrc={k}")
    assert [(p.name, p.value.text) for p in e.params] == [("RCCONST", "1n"), ("smoothbsrc", "k")]
    g = _element("G1 out 0 in 0 2 m=3")
    assert [(p.name, p.value.text) for p in g.params] == [("m", "3")]
    g = _element("G1 out 0 CUR={V(in)} M=2")
    assert [p.name for p in g.params] == ["M"]


@pytest.mark.parametrize(
    ("line", "expression", "delimiter"),
    [
        ("E1 out 0 TABLE {V(in)} = (0,0) (2,10)", "V(in)", "{"),
        ("E1 out 0 table{V(in)}=(0,0)(2,10)", "V(in)", "{"),
        ("E1 out 0 TABLE 'V(in)' = (0, 0) ( 2 , 10 )", "V(in)", "'"),
        ("G1 out 0 TABLE V(in)=(0,0) (2,10)", "V(in)", ""),
        ("E1 out 0 TABLE 3 = (0,0) (2,10)", "3", ""),
    ],
)
def test_the_table_forms(line: str, expression: str, delimiter: str) -> None:
    element = _element(line)
    assert element.form == "table"
    assert (element.expression.text, element.expression.delimiter) == (expression, delimiter)
    assert [_texts(point.values) for point in element.table.points] == [["0", "0"], ["2", "10"]]
    assert element.table.layout == "pairs"


def test_table_points_hold_numbers_or_expressions() -> None:
    element = _element("E1 out 0 TABLE {V(in)} = (0,{k}) ('2*k',10)")
    first, second = element.table.points
    assert isinstance(first.values[0], NumericValue)
    assert isinstance(first.values[1], Formula) and first.values[1].text == "k"
    assert isinstance(second.values[0], Formula) and second.values[0].delimiter == "'"
    # One pair is a table (5.1 point 12).
    assert len(_element("E1 out 0 TABLE {V(in)} = (0,1)").table.points) == 1


def test_the_poly_forms() -> None:
    e = _element("E1 out 0 POLY(2) a 0 b X1:n 0 1 1")
    assert (e.form, e.dimension) == ("poly", 2)
    assert [node.name for node in e.nodes] == ["out", "0", "a", "0", "b", "X1:n"]
    assert _texts(e.coefficients) == ["0", "1", "1"]
    g = _element("G1 out 0 poly( 1 ) in 0 2")
    assert (g.dimension, _texts(g.coefficients)) == (1, ["2"])
    f = _element("F1 out 0 POLY(2) Vq X1:Vr 0 1 2")
    assert [source.designator for source in f.control] == ["Vq", "X1:Vr"]
    assert _texts(f.coefficients) == ["0", "1", "2"]
    h = _element("H1 out 0 POLY(1) Vq 1k")
    assert [source.designator for source in h.control] == ["Vq"]
    assert _texts(h.coefficients) == ["1k"]


def test_continued_lines_join() -> None:
    element = _element("E1 out 0\n+ in 0 ; c\n* between\n+ 2")
    assert element.value.text == "2"
    element = _element("E1 out 0 TABLE {V(in)} =\n+ (0,0)\n+ (2,10)")
    assert len(element.table.points) == 2
    element = _element("F1 out 0 POLY(1)\n+ Vq 0 2")
    assert _texts(element.coefficients) == ["0", "2"]
    element = _element("E1 out 0 VALUE={V(in)}\n+ RCCONST=1n")
    assert [p.name for p in element.params] == ["RCCONST"]


# --- refused forms ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("line", "column", "message"),
    [
        # A bare parameter name or expression as the gain (decision 0032 item 1; G1 point 2).
        ("E1 out 0 in 0 k", 15, "bare parameter name in the gain's place"),
        ("G1 out 0 in 0 2*k", 15, "bare expression in the gain's place"),
        ("F1 out 0 Vq k", 13, "write `{k}`"),
        ("H1 out 0 Vq -k", 13, "bare expression"),
        # `V()` and `I()` in E's and G's gain (G1 point 3).
        ("E1 out 0 in 0 {2*V(in)}", 18, "write the expression form, `VALUE={...}`"),
        ("G1 out 0 in 0 'I(V1)'", 16, "`I(` in the gain of a Xyce G"),
        # gain=, VALUE= after four nodes, another name=.
        ("E1 out 0 in 0 gain=2", 15, "`gain=` in the gain's place"),
        ("H1 out 0 Vq GAIN=2", 13, "write the gain positionally"),
        ("G1 out 0 in 0 VALUE={V(in)}", 15, "follows the two output nodes"),
        ("E1 out 0 in 0 x=2", 15, "is not a gain"),
        # A second value on E and G.
        ("E1 out 0 in 0 2 3", 17, "a second value"),
        ("G1 out 0 in 0 2 {3}", 17, "a second value"),
    ],
)
def test_gain_forms_are_refused(line: str, column: int, message: str) -> None:
    error = _error(line)
    assert (error.line, error.column) == (2, column)
    assert message in error.reason


@pytest.mark.parametrize(
    "line",
    [
        "E1 out 0 in 2",  # three nodes, then a gain
        "E1 out 0 in 0",  # no gain
        "F1 out 0 Vq",
    ],
)
def test_a_missing_gain_is_refused(line: str) -> None:
    _error(line)


@pytest.mark.parametrize(
    ("line", "column", "message"),
    [
        ("E1 out 0 VALUE {V(in)}", 10, "`VALUE` without `=`"),
        ("G1 out 0 cur'V(in)'", 10, "`cur` without `=`"),
        ("E1 out 0 VALUE=V(in) * 2", 22, "a bare expression ends at a blank"),
        ("G1 out 0 VALUE=3 *V(in)", 18, "write it in braces"),
        ("E1 out 0 CUR={V(in)}", 10, "`CUR=` is G's"),
        ("G1 out 0 VOL={V(in)}", 10, "`VOL=` is E's"),
        ("E1 out 0 V={V(in)}", 10, "`V=` is B's"),
        ("G1 out 0 I={V(in)}", 10, "`I=` is B's"),
        ("E1 out 0 table=(0,0) (1,1)", 10, "`table=` is LTspice's"),
        ("E1 out 0 VALUE={V(in)} VALUE={2}", 24, "Xyce silently uses the first"),
        ("G1 out 0 CUR={V(in)} cur={2}", 22, "takes one expression"),
        ("F1 out 0 VALUE={I(Vq)}", 10, "no expression form"),
        ("H1 out 0 cur={I(Vq)}", 10, "a Xyce F or H takes a controlling source"),
    ],
)
def test_expression_forms_are_refused(line: str, column: int, message: str) -> None:
    error = _error(line)
    assert (error.line, error.column) == (2, column)
    assert message in error.reason


@pytest.mark.parametrize(
    ("line", "column", "listed", "outcome"),
    [
        ("E1 out 0 in 0 2 M=2", 17, "lists none", "stops"),
        ("E1 out 0 in 0 2 smoothbsrc=1", 17, "an E with a gain", "stops"),
        ("E1 out 0 VALUE={V(in)} M=2", 24, "RCCONST and SMOOTHBSRC", "silently ignores"),
        ("E1 out 0 VOL={V(in)} temp=50", 22, "RCCONST and SMOOTHBSRC", "stops"),
        ("G1 out 0 in 0 2 smoothbsrc=1", 17, "lists M", "silently ignores"),
        ("G1 out 0 VALUE={V(in)} rcconst=1n", 24, "lists M", "silently ignores"),
        ("G1 out 0 in 0 2 temp=50", 17, "lists M", "stops"),
        ("E1 out 0 TABLE {V(in)} = (0,0) M=2", 32, "TABLE or POLY form", "stops"),
        ("G1 out 0 POLY(1) in 0 0 3 M=2", 27, "TABLE or POLY form", "stops"),
        ("F1 out 0 POLY(1) Vq 0 3 M=2", 25, "TABLE or POLY form", "stops"),
    ],
)
def test_a_name_outside_the_list_is_refused_at_the_name(
    line: str, column: int, listed: str, outcome: str
) -> None:
    error = _error(line)
    assert (error.line, error.column) == (2, column)
    assert listed in error.reason
    assert outcome in error.reason


def test_the_grammar_and_the_message_hold_the_same_lists() -> None:
    grammar = GRAMMAR.read_text(encoding="utf-8")

    def names(terminal: str) -> set[str]:
        found = re.search(rf"^{terminal}\.\d+: /\(\?:([a-z_|]+)\)", grammar, re.MULTILINE)
        assert found is not None
        return set(found.group(1).split("|"))

    def listed(form: str) -> set[str]:
        text = _XY_LISTS[form][2].lower()
        return set() if text == "none" else set(re.split(r", | and ", text))

    assert names("EV_PARAM_KW") == listed("ev")
    assert re.search(r"^G_PARAM_KW\.\d+: /m\(", grammar, re.MULTILINE)
    assert listed("g") == {"m"}
    assert listed("e") == listed("nl") == set()


@pytest.mark.parametrize(
    ("line", "second"),
    [
        ("G1 out 0 in 0 2 M=5 m=2", 21),
        ("E1 out 0 VALUE={V(in)} smoothbsrc=1 SMOOTHBSRC=0", 37),
        ("G1 out 0 CUR={V(in)} M=2 M=3", 26),
    ],
)
def test_a_parameter_written_twice_is_refused(line: str, second: int) -> None:
    error = _error(line)
    assert (error.line, error.column) == (2, second)
    assert "written twice" in error.reason


@pytest.mark.parametrize(
    ("line", "column", "message"),
    [
        ("E1 out 0 TABLE V(in) * 2 = (0,0)", 22, "a bare expression ends at a blank"),
        ("E1 out 0 table 0 2", 18, "if `table` is a net, give it another name"),
        ("E1 out 0 TABLE {V(in)} =", 25, "at least one `(x,y)` pair"),
        ("G1 out 0 TABLE {V(in)} = ; c", 26, "Xyce stops on none"),
    ],
)
def test_table_forms_are_refused(line: str, column: int, message: str) -> None:
    error = _error(line)
    assert (error.line, error.column) == (2, column)
    assert message in error.reason


@pytest.mark.parametrize(
    "line",
    [
        "E1 out 0 TABLE {V(in)} (0,0) (1,1)",  # no `=`
        "E1 out 0 TABLE {V(in)} = (0,0),(1,1)",  # a comma between pairs
        "E1 out 0 TABLE {V(in)} = (0,0,1,1)",  # a flat list
        "E1 out 0 TABLE {V(in)} = (0 0) (1 1)",  # no comma in a pair
        "E1 out 0 TABLE {V(in)} = (0,0) (1)",  # an odd point
        "E1 out 0 TABLE {V(in)} = (0,k)",  # a bare point value
        "E1 out 0 TABLE {V(in)+{0}} = (0,0)",  # nested braces
        "E1 out 0 in 0 TABLE {V(in)} = (0,0)",  # ngspice's four-node TABLE
    ],
)
def test_other_table_forms_are_refused(line: str) -> None:
    _error(line)


@pytest.mark.parametrize(
    ("line", "column", "message"),
    [
        ("E1 out 0 POLY(0) in 0 1", 15, "an integer literal of at least 1"),
        ("G1 out 0 POLY(1.0) in 0 1", 15, "is not a dimension"),
        ("F1 out 0 POLY(k) Vq 1", 15, "is not a dimension"),
        ("E1 out 0 POLY(1) in 0 {2}", 23, "Xyce stops on an expression there"),
        ("H1 out 0 POLY(1) Vq 0 '2'", 23, "a coefficient is a number"),
        ("E1 out 0 POLY(1) in 0 k", 23, "Xyce reads a name there"),
        ("E1 out 0 POLY(1) in 0", 22, "at least 1 coefficient"),
        ("E1 out 0 POLY(2) in 0 1", 24, "takes 4 control nodes"),
        ("F1 out 0 POLY(2) Vq", 20, "takes 2 controlling sources"),
    ],
)
def test_poly_forms_are_refused(line: str, column: int, message: str) -> None:
    error = _error(line)
    assert (error.line, error.column) == (2, column)
    assert message in error.reason


@pytest.mark.parametrize(
    "line",
    [
        "E1 out 0 POLY(1) (in,0) 1",  # LTspice's control pair
        "E1 out 0 POLY(1) in,0 1",  # a comma
        "E1 out 0 POLY({1}) in 0 1",
    ],
)
def test_other_poly_forms_are_refused(line: str) -> None:
    _error(line)


@pytest.mark.parametrize(
    ("line", "column", "message"),
    [
        ("F1 out 0 2 3", 10, "a source name cannot be a number"),
        ("H1 out 0 POLY(1) 2 0 1", 18, "a source name cannot be a number"),
        ("E1 out 0 poly 0 2", 10, "the POLY keyword to Xyce"),
        ("G1 out 0 POLY in 0 2", 10, "give the net another name"),
        # `value`/`vol` as E's and `value`/`cur` as G's third field (X-M5 B6).
        ("E1 out 0 value 0 3", 10, "is the `VALUE` keyword to Xyce"),
        ("e1 out 0 Vol 0 3", 10, "`VOL` keyword to Xyce, which reads it without its `=`"),
        ("G1 out 0 VALUE 0 3m", 10, "joins the fields after it into the expression"),
        ("G1 out 0 cur in 3m", 10, "as the third field of a G"),
        ("E1 out 0 value; c\n+ 0 3", 10, "give the net another name"),
        # F and H ignore anything after the gain (5.1 point 5).
        ("F1 out 0 Vq 2 M=3", 15, "`M=` after the gain"),
        ("H1 out 0 Vq 2 3", 15, "Xyce silently ignores it"),
        ("F1 out 0 Vq 2 {3}", 15, "takes nothing after its gain"),
        ("H1 out 0 Vq 2 word", 15, "remove it"),
    ],
)
def test_control_forms_are_refused(line: str, column: int, message: str) -> None:
    error = _error(line)
    assert (error.line, error.column) == (2, column)
    assert message in error.reason


@pytest.mark.parametrize(
    "line",
    [
        "E1 out 0 in 0 Laplace={1/(1+s)}",
        "E1 out 0 FREQ {V(in)} = DB (0,0,0)",
        "E1 out 0 AND(2) a 0 b 0 (0.5,0) (0.6,1)",
        "F1 out 0 Vq 2 m=2",
    ],
)
def test_the_other_dialects_forms_are_refused(line: str) -> None:
    _error(line)


@pytest.mark.parametrize("dialect", [Dialect.NGSPICE, Dialect.LTSPICE])
def test_the_other_dialects_keep_their_controlled_lines(dialect: Dialect) -> None:
    # Forms the xyce grammar refuses still read on ngspice and LTspice.
    lines = {
        Dialect.NGSPICE: ["F1 out 0 Vq 2 m=2", "E1 out 0 POLY(1) in 0 0 2", "G1 o 0 in 0 2 m=2"],
        Dialect.LTSPICE: ["E1 out 0 value={V(in)}", "E1 out 0 POLY(1) (in,0) 0 2"],
    }[dialect]
    for line in lines:
        parse(SourceText(f"t\n{line}\n.end\n"), dialect)
    with pytest.raises(ParseError, match="POLY needs at least 2 coefficients"):
        parse(SourceText("t\nE1 out 0 POLY(1) in 0 2\n.end\n"), Dialect.NGSPICE)


# --- what Xyce reads as a controlling source (decision 0032 item 5) ----------------------------


def test_the_xyce_table_of_controlling_sources() -> None:
    netlist = Netlist.from_text(
        "t\nV1 in 0 1\nR1 in 0 1\nL1 in 0 1u\nE1 e 0 in 0 2\nH0 h 0 V1 1\n"
        "F1 a 0 L1 2\nF2 b 0 E1 2\nH1 c 0 H0 2\nF3 d 0 R1 2\nH2 f 0 POLY(2) V1 R1 0 1 1\n.END\n",
        dialect=_XYCE,
    )
    outcomes = {
        finding.message.split("`")[1]: finding.message.rpartition("; ")[2]
        for finding in netlist.diagnostics
        if finding.code == "CONTROL_SOURCE_MISMATCH"
    }
    assert outcomes == {
        "F1": "Xyce 7.10 runs it, with the current through `L1`",
        "F2": "Xyce 7.10 runs it, with the current through `E1`",
        "H1": "Xyce 7.10 runs it, with the current through `H0`",
        "F3": "Xyce 7.10 stops on it",
        "H2": "Xyce 7.10 stops on it",
    }
    reads = _CONTROL_RUNS[_XYCE]
    span = Span(0, 1)
    common: dict[str, Any] = {
        "designator_span": span,
        "nodes": (),
        "params": (),
        "span": span,
        "trailing_comments": (),
    }
    formula = Formula("1", "{", span)
    assert reads(BehavioralSource(designator="B1", quantity="v", expression=formula, **common))
    assert not reads(BehavioralSource(designator="B2", quantity="i", expression=formula, **common))
