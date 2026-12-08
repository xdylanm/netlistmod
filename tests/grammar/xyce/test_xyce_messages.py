"""What an xyce refusal names and hints (X-M8 B2; decision 0035 item 7).

The "Expected:" list of a parse error names xyce constructs: every terminal of the xyce parser
that may stand in it has a name in the loader's tables, and the designators and keywords that mean
something else on ngspice get their xyce meaning. ngspice habits that an xyce load refuses, a `$`
or `//` comment and the micro sign, get a hint on xyce only.
"""

from __future__ import annotations

import re

import pytest

from netlistmod import Dialect, ParseError, SourceText, parse
from netlistmod.dialects import _XYCE
from netlistmod.grammar.loader import (
    _DIALECT_TERMINAL_NAMES,
    _TERMINAL_NAMES,
    build_parser,
    with_dialect_hint,
)

_BOTH = [Dialect.NGSPICE, Dialect.LTSPICE]
# Never in an "Expected:" list: the ignored terminals, and the `.lib` lookahead the loader drops.
_NEVER_EXPECTED = frozenset({"LIB_BLOCK_KW"})


def _reject(text: str, dialect: Dialect = _XYCE) -> ParseError:
    with pytest.raises(ParseError) as captured:
        parse(SourceText(text), dialect)
    return captured.value


def test_no_xyce_terminal_prints_raw() -> None:
    parser = build_parser(_XYCE)
    ignored = set(parser.lexer_conf.ignore)
    assert ignored == {"WS", "CONT"}
    table = {**_TERMINAL_NAMES, **_DIALECT_TERMINAL_NAMES[_XYCE]}
    raw = sorted(
        terminal.name
        for terminal in parser.terminals
        if terminal.name not in ignored | _NEVER_EXPECTED and terminal.name not in table
    )
    assert raw == []


@pytest.mark.parametrize(
    ("text", "named", "not_named"),
    [
        (
            "t\nA1 n 0 m\n.end\n",
            ["port (`P`)", "digital device (`U`)", "switch (`S`)", "ideal delay (`YDELAY`)"],
            ["coupled transmission line (`P`)", "uniform RC line (`U`)", "Y_DELAY", "Y_ACC"],
        ),
        ("t\nS1 n 0 sm (\n.end\n", ["`CONTROL=`"], ["`.control`"]),
        ("t\nYDELAY d1 a 0 c 0 td=1n (\n.end\n", ["`YDELAY` parameter"], ["YDL_PARAM_KW"]),
    ],
)
def test_expected_lists_name_xyce_constructs(
    text: str, named: list[str], not_named: list[str]
) -> None:
    error = _reject(text)
    for name in named:
        assert name in error.expected
    for name in not_named:
        assert name not in error.expected
    assert not [name for name in error.expected if re.fullmatch(r"[A-Z0-9_]+", name)]


def test_the_ngspice_names_stand_on_ngspice_and_ltspice() -> None:
    error = _reject("t\n%x\n.end\n", Dialect.NGSPICE)
    assert "coupled transmission line (`P`)" in error.expected
    assert "port (`P`)" not in error.expected


_DOLLAR = "`$` does not begin a comment on Xyce; use `;`"
_SLASHES = "`//` does not begin a comment on Xyce; use `;`"
_MICRO = "Xyce does not read `µ` as a scale factor; write `u`"


@pytest.mark.parametrize(
    ("line", "column", "hint"),
    [
        ("$ comment", 1, _DOLLAR),
        ("// comment", 1, _SLASHES),
        (".op $ comment", 5, _DOLLAR),
        (".op // comment", 5, _SLASHES),
        ("V1 n 0 1 $ comment", 10, _DOLLAR),
        ("R1 n 0 1k $ comment", 11, _DOLLAR),
        ("R1 n 0 1k // comment", 11, _SLASHES),
        (".param a=1 $ comment", 11, _DOLLAR),
        (".model dm D $ comment", 13, _DOLLAR),
        ("R1 n 0 1µ", 9, _MICRO),
        ("C1 n 0 1µF", 9, _MICRO),
        ("R1 n 0 1μ", 9, _MICRO),
        (".param a=1µ", 11, _MICRO),
        (".tran 1µ 1u", 8, _MICRO),
        ("V1 n 0 PULSE(0 1µ 0 1n 1n 5n 10n)", 17, _MICRO),
    ],
)
def test_an_ngspice_habit_gets_a_hint_on_xyce(line: str, column: int, hint: str) -> None:
    # Xyce reads only `;` as an in-line comment, and refuses `µ` (discrepancies.md,
    # `manual-error`): the hint goes before any reason the refusal already gives.
    error = _reject(f"t\nR9 n 0 1k\n{line}\n.end\n")
    assert (error.line, error.column) == (3, column)
    assert error.reason.startswith(hint)
    assert error.reason.count(hint) == 1


@pytest.mark.parametrize(
    "line",
    [
        "R1 n 0 1k//c",
        "R1 n 0 $c",
        "R1 n 0 1k foo",
        "R1 nµ 0 1k",
        ".param a=1 + 2",
        # A `µ` inside a name, not after a number (X-M8 R1.4).
        "R1 n1µ 0 1k",
        ".param p1µ=1",
        "X1 a b sub1µ",
    ],
)
def test_other_xyce_refusals_get_no_hint(line: str) -> None:
    error = _reject(f"t\n{line}\n.end\n")
    assert "on Xyce; use `;`" not in error.reason
    assert "write `u`" not in error.reason


@pytest.mark.parametrize(
    ("line", "column", "hint"),
    [
        ("R1 n 0 1k $ c", 11, _DOLLAR),
        ("R1 n 0 1k // c", 11, _SLASHES),
        (".model dm D $ comment", 13, _DOLLAR),
        (".param a=1 $ comment", 11, _DOLLAR),
    ],
)
def test_a_comment_marker_hint_replaces_the_reason(line: str, column: int, hint: str) -> None:
    # The refusal's own reason reads the marker as a field of the line (a model after the value,
    # a bare word, a blank in a value), which contradicts the hint, so only the hint is given
    # (X-M8 R1.5).
    error = _reject(f"t\n{line}\n.end\n")
    assert (error.line, error.column) == (2, column)
    assert error.reason == hint
    caret = " " * (column - 1) + "^"
    assert str(error) == f"Parse error at line 2, column {column}: {hint}\n{line}\n{caret}"


@pytest.mark.parametrize("line", ["R1 n 0 1k $ c", "R1 n 0 1µ"])
def test_a_hinted_error_is_not_hinted_twice(line: str) -> None:
    text = SourceText(f"t\n{line}\n.end\n")
    error = _reject(text.text)
    assert with_dialect_hint(text, _XYCE, error) is error


@pytest.mark.parametrize("dialect", _BOTH)
@pytest.mark.parametrize("line", ["// comment", "R1 n 0 1µ", "R1 n 0 1k // c d", "$$ x"])
def test_ngspice_and_ltspice_get_no_xyce_hint(dialect: Dialect, line: str) -> None:
    text = f"t\n{line}\n.end\n"
    try:
        parse(SourceText(text), dialect)
    except ParseError as error:
        assert "Xyce" not in error.reason
        assert with_dialect_hint(SourceText(text), dialect, error) is error
