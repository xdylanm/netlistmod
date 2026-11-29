"""xyce behavioural source B and the formula atoms of the scan (X-M5 B3; decision 0032 items 2, 6
and 7; xm5-tasks 5.1 points 21 to 30).

B takes exactly two nodes, `V=` or `I=` and an expression (braced with one level of nested braces,
quoted, or bare without blanks, a `"..."` allowed inside parentheses), then the closed list M,
RCCONST, SMOOTHBSRC and TEMP, each of its own quantity. A refused form is a ParseError at its
first offending character, with an xyce message.
"""

from __future__ import annotations

from typing import Any

import pytest

from netlistmod import BehavioralSource, Formula, ParseError, SourceText, parse
from netlistmod.dialects import _XYCE, Dialect
from netlistmod.grammar.formula import parse_formula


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


# --- accepted forms --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("line", "quantity", "text", "delimiter"),
    [
        ("B1 out 0 V={V(in)*2}", "v", "V(in)*2", "{"),
        ("b1 out 0 i='2*V(in)'", "i", "2*V(in)", "'"),
        ("B1 out 0 V=V(in)*2", "v", "V(in)*2", ""),
        ("B1 out 0 I = {k}", "i", "k", "{"),
        ("B1 out 0 V=5", "v", "5", ""),
        # The manual's bare `V=tablefile("file.dat")` (p238; 5.1 point 27).
        ('B1 out 0 V=tablefile("f.dat")', "v", 'tablefile("f.dat")', ""),
        ('B1 out 0 V=table("f")*2', "v", 'table("f")*2', ""),
        # The manual's inline table, with one level of nested braces (5.1 point 29).
        (
            "B1 out 0 V={Table {V(in)}=(0,0) (1,2) (2,3)}",
            "v",
            "Table {V(in)}=(0,0) (1,2) (2,3)",
            "{",
        ),
        ("B1 out 0 V={POLY(1) V(in) 0 2}", "v", "POLY(1) V(in) 0 2", "{"),
    ],
)
def test_the_b_forms(line: str, quantity: str, text: str, delimiter: str) -> None:
    element = _element(line)
    assert isinstance(element, BehavioralSource)
    assert element.quantity == quantity
    assert element.nodes[0].name == "out"
    expression = element.expression
    assert isinstance(expression, Formula)
    assert (expression.text, expression.delimiter) == (text, delimiter)
    written = f"{{{text}}}" if delimiter == "{" else f"{delimiter}{text}{delimiter}"
    assert line[expression.span.start - 2 : expression.span.end - 2] == written


@pytest.mark.parametrize(
    ("line", "names"),
    [
        ("B1 out 0 I={V(in)} M=2", ["M"]),
        ("B1 out 0 V={V(in)} SMOOTHBSRC=1 rcconst=1e-9 TEMP=27", ["SMOOTHBSRC", "rcconst", "TEMP"]),
        ("B1 out 0 I=V(in) temp={t}", ["temp"]),
        ("B1 out 0\n+ V={V(in)}\n+ smoothbsrc=1 ; note", ["smoothbsrc"]),
    ],
)
def test_the_listed_parameters_are_read(line: str, names: list[str]) -> None:
    element = _element(line)
    assert [param.name for param in element.params] == names


# --- refusals --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("line", "column", "reason"),
    [
        ("B1 out 0 R={V(in)}", 10, "`R=` is an LTspice form: a Xyce B source takes"),
        ("B1 out 0 P={V(in)}", 10, "`P=` is an LTspice form"),
        ("B1 out 0 VALUE={V(in)}", 10, "is E's and G's form, not B's"),
        ("B1 out 0", 9, "a B source takes `V=` or `I=` and an expression"),
        ("B1 out 0 V=", 11, "`V=` has no expression, and Xyce stops on it"),
        ("B1 out 0 V={a} I={b}", 16, "Xyce stops on a second quantity"),
        ("B1 out 0 V={a} v={b}", 16, "silently uses the last"),
        ("B1 out 0 M=2 I={a}", 10, "is a parameter before the quantity"),
        ("B1 out 0 V={a} M=2", 16, "`M=` is a parameter of a B source with `I=`, not of `V=`"),
        ("B1 out 0 I={a} SMOOTHBSRC=1", 16, "with `V=`, not of `I=`"),
        ("B1 out 0 I={a} rcconst=1", 16, "with `V=`, not of `I=`"),
        ("B1 out 0 V=V(in) * 2", 18, "a bare expression ends at a blank, so write it in braces"),
        ("B1 out 0 V={a} ic=1", 16, "is not a parameter of a Xyce B source"),
        ("B1 out 0 V={a} laplace={s}", 16, "M, RCCONST, SMOOTHBSRC and TEMP"),
        ("B1 out 0 x V={a}", 10, "Xyce takes exactly two nodes"),
        ("B1 out 0 V {a}", 10, "with its `=`"),
        ("B1 out 0 I={a} M=1 m=2", 20, "`m=` is written twice"),
        ("B1 out 0 V={a}, M=2", 15, "a comma"),
    ],
)
def test_b_forms_are_refused(line: str, column: int, reason: str) -> None:
    error = _error(line)
    assert (error.line, error.column) == (2, column)
    assert reason in error.reason


@pytest.mark.parametrize(
    "line",
    [
        "B1 out 0 V={{a}}}",  # two levels of nesting
        "B1 out 0 V={a\n+ +b}",  # a brace over a `+` line
        'B1 out 0 V=tablefile("f g")',  # a blank inside the string
        "B1 out 0 V=tablefile('f')",
    ],
)
def test_other_b_texts_are_refused(line: str) -> None:
    _error(line)


@pytest.mark.parametrize("dialect", [Dialect.NGSPICE, Dialect.LTSPICE])
def test_the_other_dialects_keep_their_b_lines(dialect: Dialect) -> None:
    lines = {
        Dialect.NGSPICE: ["B1 out 0 v=V(in) * 2 tc1=1", "B1 out 0 i={V(in)} dtemp=1"],
        Dialect.LTSPICE: ["B1 out 0 R={V(in)}", "B1 out 0 I=V(in) Rpar=1k"],
    }[dialect]
    for line in lines:
        parse(SourceText(f"t\n{line}\n.end\n"), dialect)
    with pytest.raises(ParseError, match="an ngspice B source takes"):
        parse(SourceText("t\nB1 out 0 r={1}\n.end\n"), Dialect.NGSPICE)


# --- the formula atoms (XY-FML-002) ----------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "names"),
    [
        ("POLY(1) V(in) 0 2", [("node", "in")]),
        (
            "poly( 2 ) V(a) V(b,c) -1 +2.5 k",
            [("node", "a"), ("node", "b"), ("node", "c"), ("parameter", "k")],
        ),
        ("POLY(1) I(V1) 0 2", [("source", "V1")]),
        ("Table {V(in)}=(0,0) (1,2) (2,3)", [("node", "in")]),
        ("TABLE {V(a)+k} = (0,p) (1,-2)", [("node", "a"), ("parameter", "k"), ("parameter", "p")]),
        # A call of the built-ins keeps its form; `poly(x)` is a call, not the atom.
        ("table(V(in),0,0,1,2)", [("function", "table"), ("node", "in")]),
        ("poly(x)+1", [("function", "poly"), ("parameter", "x")]),
        ("a-2", [("parameter", "a")]),
    ],
)
def test_the_formula_grammar_reads_the_poly_and_table_atoms(
    text: str, names: list[tuple[str, str]]
) -> None:
    tokens = parse_formula(text, _XYCE)
    assert tokens is not None
    assert [(token.kind, token.text) for token in tokens] == names


@pytest.mark.parametrize("text", ["POLY(1)", "Table {V(in)}=", "POLY(k) V(a) 0 1"])
def test_the_formula_grammar_refuses_an_incomplete_atom(text: str) -> None:
    assert parse_formula(text, _XYCE) is None
