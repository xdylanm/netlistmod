"""The names a formula reads when its statement runs over lines (decision 0042).

The formula's text holds the ``+`` lines and their comments. What a comment is depends on the
dialect, so the tree alone does not show that the references are right.
"""

from __future__ import annotations

import pytest

from netlistmod import Dialect, Netlist

_END = {Dialect.NGSPICE: ".end", Dialect.LTSPICE: ".end", Dialect.XYCE: ".END"}
# What may stand between the two parts of a statement, per dialect: a plain "+" line, a comment
# line and trailing comments. The comments hold names that must not be found.
_BREAKS = {
    Dialect.NGSPICE: (
        "\n+ ",
        "\n* v(zz) {m}\n+ ",
        "\n\n+ ",
        " ; v(zz)\n+ ",
        " $ v(zz)\n+ ",
        " // v(zz)\n+ ",
    ),
    Dialect.LTSPICE: (
        "\n+ ",
        "\n* v(zz) {m}\n+ ",
        "\n\n; v(zz)\n+ ",
        " ; v(zz)\n+ ",
        " $ v(zz)\n+ ",
    ),
}
# A statement, "|" where it breaks. "$" starts a comment on LTspice only with a space on both
# sides, and "//" is none there; on ngspice both start one anywhere.
_STATEMENTS = {
    Dialect.NGSPICE: (
        "B1 a 0 V=V(b)*2|+{q}",
        "B1 a 0 V=V(b)-V(c)+{p}|+{q}",
        "B1 a 0 V=V(b,c)*V(d)|+{q}",
        "B1 a 0 V=V(b)|*q",
    ),
    Dialect.LTSPICE: (
        "B1 a 0 V=V($G_x)*2|+{q}",
        "B1 a 0 V=V(b)-V($G_x)+{p}|+{q}",
        "B1 a 0 V=V(b,$c)*V(d)|+{q}",
        "B1 a 0 V=V(b$)+V(c)|+q",
        "E1 a 0 value={V($G_x)*2|+q}",
    ),
}
_CASES = [
    (dialect, statement, between)
    for dialect, statements in _STATEMENTS.items()
    for statement in statements
    for between in _BREAKS[dialect]
]


def _netlist(dialect: Dialect, statement: str) -> Netlist:
    text = f"t\n.param p=1 q=2\n{statement}\nR2 $G_x 0 1\n{_END[dialect]}\n"
    if dialect is Dialect.NGSPICE:
        text = text.replace("R2 $G_x", "R2 b")
    return Netlist.from_text(text, dialect=dialect)


def _names(netlist: Netlist) -> list[tuple[str, str]]:
    for reference in netlist.references:
        assert netlist.text[reference.span.start : reference.span.end] == reference.name
    return [(reference.kind, reference.name) for reference in netlist.references]


def _reads(netlist: Netlist) -> list[tuple[str, str]]:
    for read in netlist.expression_reads("B1" if "\nB1" in netlist.text else "E1"):
        assert netlist.text[read.span.start : read.span.end] == read.name
    return [
        (read.kind, read.name)
        for read in netlist.expression_reads("B1" if "\nB1" in netlist.text else "E1")
    ]


@pytest.mark.parametrize(("dialect", "statement", "between"), _CASES)
def test_the_references_are_those_of_the_statement_on_one_line(
    dialect: Dialect, statement: str, between: str
) -> None:
    whole = _netlist(dialect, statement.replace("|", " " if "value=" in statement else ""))
    broken = _netlist(dialect, statement.replace("|", between))
    assert _names(broken) == _names(whole)
    assert _reads(broken) == _reads(whole)
    assert _reads(whole) and any(kind == "param" for kind, _ in _names(whole))


@pytest.mark.parametrize(
    "body",
    [
        "B1 a 0 V={V($G_x)*2+q}\n+ TEMP=27",
        "B1 a 0 V={V($G_x)*2+q} ; v(zz)\n+ TEMP=27",
        "B1 a 0 V={V($G_x)*2+q}\n* v(zz) {m}\n+ TEMP=27",
    ],
)
def test_xyce_reads_a_dollar_name_before_a_further_line(body: str) -> None:
    netlist = _netlist(Dialect.XYCE, body)
    assert _names(netlist) == [("node", "$G_x"), ("param", "q")]
    assert _reads(netlist) == [("node", "$G_x")]
