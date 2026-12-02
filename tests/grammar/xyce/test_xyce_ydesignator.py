"""The xyce Y designator (X-M6 B3; decision 0033 items 2, 3 and 11, decision X-D4; xm6-tasks 5.1
points 25 to 45).

A Y line writes its type and its name as two fields, and the designator joins them as written,
`Y<type>!<name>`, Xyce's own name for the device everywhere but its line. The type is one of the
closed list YTRANSLINE, YDELAY, YLIN, YACC and YMEMRISTOR, whose bodies X-M6 B4 reads
(test_xyce_ydevices.py). The types X-M7 decides are UnsupportedConstruct by their own entries in
the device matrix; any other first field is a ParseError. References and lookups use the `!` form.
"""

from __future__ import annotations

from typing import Any

import pytest

from netlistmod import (
    DiagnosticCode,
    Dialect,
    EditError,
    Netlist,
    ParseError,
    SourceText,
    TxlLine,
    UnsupportedConstruct,
    parse,
)
from netlistmod.dialects import _XYCE
from netlistmod.grammar.formula import parse_formula
from netlistmod.grammar.loader import device_matrix

_READ = ("YTRANSLINE", "YDELAY", "YLIN", "YACC", "YMEMRISTOR")
_TYPES_READ = "the types read are YTRANSLINE, YDELAY, YLIN, YACC and YMEMRISTOR"


def _parse(text: str, dialect: Dialect = _XYCE) -> Any:
    return parse(SourceText(text), dialect)


def _unsupported(line: str) -> UnsupportedConstruct:
    with pytest.raises(UnsupportedConstruct) as captured:
        _parse(f"t\n{line}\n.END\n")
    return captured.value


def _error(line: str) -> ParseError:
    with pytest.raises(ParseError) as captured:
        _parse(f"t\n{line}\n.END\n")
    return captured.value


# --- the line: type, gap, name (points 25 to 27) ---------------------------------------------


@pytest.mark.parametrize(
    ("line", "designator"),
    [
        ("YDELAY d1 2 0 1 0 TD=1n", "YDELAY!d1"),
        # Both fields fold, and the designator keeps them as written.
        ("ydelay D1 2 0 1 0 TD=1n", "ydelay!D1"),
        ("YDelay\td1 2 0 1 0 TD=1n", "YDelay!d1"),
        # Blanks, tabs, `+` lines and comments may stand between them (point 25).
        ("YDELAY   \t d1 2 0 1 0 TD=1n", "YDELAY!d1"),
        ("YDELAY\n+ d1 2 0 1 0 TD=1n", "YDELAY!d1"),
        ("YDELAY ; c\n* a comment\n+ d1\n+ 2 0 1 0 TD=1n", "YDELAY!d1"),
        ("YDELAY\n  indented\n+ d1 2 0 1 0 TD=1n", "YDELAY!d1"),
        ("YACC a1;c\n+ 1 2 3", "YACC!a1"),
        # The name is any WORD (point 26), `!` among its characters.
        ("YMEMRISTOR a.b[1]! 1 2 m", "YMEMRISTOR!a.b[1]!"),
        ("YTRANSLINE 5 1 2 tm LEN=1", "YTRANSLINE!5"),
        ("YLIN yl 1 0 2 0 lm", "YLIN!yl"),
        ("yacc a1 1 2 3", "yacc!a1"),
    ],
)
def test_a_y_line_joins_its_type_and_its_name(line: str, designator: str) -> None:
    text = f"t\n{line}\n.END\n"
    item = _parse(text).items[1]
    assert item.designator == designator
    span = item.designator_span
    assert span.start == 2
    written = text[span.start : span.end]
    assert written.split()[0] + "!" + written.split()[-1] == designator


@pytest.mark.parametrize(
    ("line", "column"),
    [
        # Agreeing with Xyce (point 26): a name is no node path and takes no parentheses.
        ("YDELAY d:1 2 0 1 0", 9),
        ("YDELAY d(1) 2 0 1 0", 9),
        ("YDELAY TD=1n 2 0", 10),
        ("YDELAY {d} 2 0", 8),
    ],
)
def test_a_name_that_is_no_word_is_refused(line: str, column: int) -> None:
    error = _error(line)
    assert (error.line, error.column) == (2, column)


def test_a_y_line_without_a_name_ends_too_early() -> None:
    error = _error("YDELAY")
    assert (error.line, error.column) == (2, 7)
    assert "this line ends too early" in error.reason


# --- one field, unknown types and the excluded types (points 28, 39, 76) ---------------------


@pytest.mark.parametrize(
    ("field", "two_fields", "bang"),
    [
        ("YDELAY!d1", "YDELAY d1", True),
        ("ydelay!D1", "ydelay D1", True),
        ("YDELAY_d1", "YDELAY d1", False),
        ("YMEMRISTOR!mr1", "YMEMRISTOR mr1", True),
        ("YLIN_a", "YLIN a", False),
        # A type X-M7 decides gets the same hint.
        ("YPGBR!pg1", "YPGBR pg1", True),
    ],
)
def test_the_type_and_the_name_in_one_field_are_refused(
    field: str, two_fields: str, bang: bool
) -> None:
    # Xyce stops on both (point 28).
    error = _error(f"{field} 2 0 1 0 TD=1n")
    assert (error.line, error.column) == (2, 1)
    expected = (
        f"`{field}` is not an Xyce Y device type: a Y line writes the type and the name as two "
        f"fields (`{two_fields}`); {_TYPES_READ}"
    )
    if bang:
        expected += f"; `{field}` names the device everywhere but on its own line"
    assert error.reason == expected


@pytest.mark.parametrize(
    "field",
    ["YFOO", "YDELAY2", "Y", "ytranslines", "YDLATCH", "YPGTG"],
)
def test_any_other_type_is_refused(field: str) -> None:
    # Xyce stops on an unknown type (point 39).
    error = _error(f"{field} d1 2 0 1 0")
    assert (error.line, error.column) == (2, 1)
    assert error.reason == (
        f"`{field}` is not an Xyce Y device type: a Y line writes the type and the name as two "
        f"fields (`YDELAY d1`); {_TYPES_READ}"
    )


@pytest.mark.parametrize("line", ["Y1 2 0 1 0 txl", "y_1 a 0 b 0 ymod len=1"])
def test_an_ngspice_txl_line_gets_its_hint(line: str) -> None:
    field = line.split()[0]
    error = _error(line)
    assert error.reason.startswith(f"`{field}` is not an Xyce Y device type")
    assert error.reason.endswith(
        f"; `{field} ...` reads like ngspice's TXL line: on Xyce write T or YTRANSLINE"
    )


_EXCLUDED = sorted(
    key
    for key, entry in device_matrix(_XYCE).items()
    if len(key) > 1 and entry["milestone"] == "X-M7"
)


@pytest.mark.parametrize("kind", _EXCLUDED)
def test_the_types_x_m7_decides_are_unsupported(kind: str) -> None:
    # Xyce reads each (probed in X-M6 B3), and decision 0033 item 3 leaves them to X-M7.
    for written in (kind, kind.lower()):
        error = _unsupported(f"{written} a1 1 2 3 4")
        assert (error.line, error.column) == (2, 1)
        assert error.construct == f"{kind} device, not yet supported on Xyce (planned for X-M7)"


def test_the_matrix_lists_each_y_type() -> None:
    matrix = device_matrix(_XYCE)
    types = {key: entry for key, entry in matrix.items() if len(key) > 1}
    assert {key for key, entry in types.items() if entry["milestone"] == "X-M6"} == set(_READ)
    # X-M6 B4 reads the five; the rest are planned for X-M7.
    assert all(key.startswith("Y") for key in types)
    assert {key for key, entry in types.items() if entry["status"] == "supported"} == set(_READ)
    assert {
        "YPGBR",
        "YPOWERGRIDBRANCH",
        "YAND",
        "YNOT",
        "YPDE",
        "YNEURONPOP",
        "YMIL",
        "YMIN",
    } <= set(_EXCLUDED)
    assert set(types) == set(_READ) | set(_EXCLUDED)


def test_a_syntax_error_later_is_reported_before_a_y_line() -> None:
    with pytest.raises(ParseError) as captured:
        _parse("t\nYDELAY d1 2 0 1 0 TD=1n\nR1 a\n.END\n")
    assert captured.value.line == 3


def test_ngspice_keeps_its_txl_line() -> None:
    # Point 40: ngspice's Y is its TXL line, unchanged.
    item = _parse("t\nY1 a 0 b 0 ymod len=1\n.model ymod txl\n.end\n", Dialect.NGSPICE).items[1]
    assert type(item) is TxlLine
    assert item.designator == "Y1"


# --- references: formulas, lookups and edits (points 32, 36, 43) -----------------------------


@pytest.mark.parametrize(
    ("text", "names"),
    [
        ("YDELAY!d1:TD*2", [("parameter", "YDELAY!d1:TD")]),
        ("X1:YDELAY!d1:TD", [("parameter", "X1:YDELAY!d1:TD")]),
        ("I(YDELAY!d1)+1", [("source", "YDELAY!d1")]),
        ("I(X1:YMEMRISTOR!mr1)", [("source", "X1:YMEMRISTOR!mr1")]),
        # `!` before `=` stays the comparison (point 36).
        ("a!=b", [("parameter", "a"), ("parameter", "b")]),
        ("a != b ? 1 : 0", [("parameter", "a"), ("parameter", "b")]),
    ],
)
def test_the_formula_scan_reads_a_y_name(text: str, names: list[tuple[str, str]]) -> None:
    tokens = parse_formula(text, _XYCE)
    assert tokens is not None
    assert [(token.kind, token.text) for token in tokens] == names


def _netlist(body: str) -> Netlist:
    return Netlist.from_text(f"t\nV1 a 0 1\nR1 a 0 1k\n{body}.END\n", dialect=_XYCE)


@pytest.mark.parametrize("line", [".param p={YDELAY!d1:TD*2}", "B1 b 0 V={X1:YDELAY!d1:TD}"])
def test_a_y_accessor_is_read_and_stops_xyce(line: str) -> None:
    # Decision 0033 item 11: the scan no longer drops the accessor, which gets decision 0032 item
    # 7's warning.
    netlist = _netlist(f".include 'x.lib'\n{line}\n")
    found = [d for d in netlist.diagnostics if d.code is DiagnosticCode.UNRESOLVED_PARAM]
    name = line.split("{")[1].split("*")[0].rstrip("}")
    assert [(d.severity, d.message) for d in found] == [
        (
            "warning",
            f"`{name}` reads a device parameter, which Xyce reads only on `.PRINT` and `.MEASURE` "
            "lines; it stops on it here (Xyce reference manual §2.2.2 p172)",
        )
    ]


def test_an_i_read_of_a_y_name_is_an_element_reference() -> None:
    netlist = _netlist("B1 b 0 V={I(YDELAY!d1)}\n")
    (reference,) = [r for r in netlist.references if r.kind == "element"]
    assert reference.name == "YDELAY!d1"
    assert reference.target is None


@pytest.mark.parametrize(
    ("designator", "joined"),
    [
        ("YDELAY d1", "YDELAY!d1"),
        ("YDELAY\td1", "YDELAY!d1"),
        (" YDELAY  d1 ", "YDELAY!d1"),
        ("ytransline l1", "ytransline!l1"),
        ("YMemristor m", "YMemristor!m"),
    ],
)
def test_a_designator_with_a_blank_names_the_bang_form(designator: str, joined: str) -> None:
    # A caller passes only the `!` form (decision 0033 item 2, G1 point 43).
    netlist = _netlist("")
    hint = (
        f"; a Y device's designator is its type and its name joined by `!`, `{joined}`, not the "
        "two fields of its line"
    )
    with pytest.raises(KeyError) as missing:
        netlist.element(designator)
    assert str(missing.value.args[0]).endswith(hint)
    with pytest.raises(KeyError) as missing:
        netlist.topology.connections(designator)
    assert str(missing.value.args[0]).endswith(hint)
    with pytest.raises(KeyError) as missing:
        netlist.topology.expression_reads(designator)
    assert str(missing.value.args[0]).endswith(hint)
    with pytest.raises(EditError) as refused:
        netlist.set_param(designator, "TD", "2n")
    assert str(refused.value) == f"no element `{designator}` in top level{hint}"


def test_other_missing_designators_keep_their_message() -> None:
    netlist = _netlist("")
    with pytest.raises(KeyError) as missing:
        netlist.element("YDELAY!d1")
    assert missing.value.args[0] == "no element 'YDELAY!d1' in top level"
    # A blank gets the hint only before a Y type xyce reads (X-M6 R1).
    for designator in ("R 1", "YFOO d1", "Y d1", "YPGBR p1"):
        with pytest.raises(KeyError) as missing:
            netlist.element(designator)
        assert missing.value.args[0] == f"no element {designator!r} in top level"
        with pytest.raises(EditError) as refused:
            netlist.set_param(designator, "R", "2")
        assert str(refused.value) == f"no element `{designator}` in top level"
    ngspice = Netlist.from_text("t\nR1 a 0 1\n.end\n", dialect=Dialect.NGSPICE)
    with pytest.raises(KeyError) as missing:
        ngspice.element("R 1")
    assert missing.value.args[0] == "no element 'R 1' in top level"
