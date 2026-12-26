"""LTspice refuses a comma right after ``.param``, right after the subcircuit's name and right
after a ``.model``'s type (LT-PRM-001, LT-SUB-001, LT-MOD-001; issue #69)."""

from __future__ import annotations

import pytest

from netlistmod import Dialect, ParseError, SourceText, parse

_AFTER_PARAM = (
    "a comma right after `.param`: LTspice stops on it; write the first parameter after a "
    "blank, `.param r=1k`"
)
_AFTER_SUBCKT = (
    "a comma after a node or the subcircuit's name on an X line: LTspice stops on it; write a "
    "blank instead"
)


def _parse(statement: str, *, strict: bool = True) -> None:
    parse(SourceText(f"title\n{statement}\n.end\n"), Dialect.LTSPICE, strict=strict)


_AFTER_TYPE = (
    "a comma right after the type of a `.model`: LTspice stops on it, or after `ako:` logs an "
    "error and ignores the parameters; write the first parameter after a blank, "
    "`.model dm D is=1`"
)

# (statement, line and column of the comma)
_MODELS = [
    (".model dm D, is=1", 2, 12),
    (".model dm D , is=1", 2, 13),
    (".model dm D,is=1 n=2", 2, 12),
    (".model m NMOS, vto=1", 2, 14),
    (".model dm D\n+ , is=1", 3, 3),
    (".model dm D,\n+ is=1", 2, 12),
    (".model dm D,\n* c\n+ is=1", 2, 12),
    (".model dm D\n* c\n+ , is=1", 4, 3),
    (".model dm D\n\n; c\n+ , is=1", 5, 3),
    (".model dm D ; c\n+ , is=1", 3, 3),
    (".model dm D,", 2, 12),
    (".model dm D, (is=1)", 2, 12),
    (".model dm D, noiseless", 2, 12),
    (".model d2 ako:dm D, is=1", 2, 19),
    (".model d2 ako:dm D , is=1", 2, 20),
    (".model d2 ako:dm D,\n+ is=1", 2, 19),
    (".model d2 ako:dm D\n+ , is=1", 3, 3),
    (".model d2 ako:dm D,\n* c\n+ is=1", 2, 19),
    (".model d2 ako:dm D\n* c\n+ , is=1", 4, 3),
    (".model d2 ako:dm D, noiseless", 2, 19),
    (".model d2 ako:dm D,", 2, 19),
    (".model d2 ako:dm D, (is=1)", 2, 19),
]
_X_LINES = [
    ("X1 b 0 s, q=1", 2, 9),
    ("X1 b 0 s ,q=1", 2, 10),
    ("X1 b 0 s,\n+ q=1", 2, 9),
    ("X1 b 0 s\n+ , q=1", 3, 3),
    ("X1 b 0 s\n* c\n+ , q=1", 4, 3),
    ("X1 b 0 s\n\n+ , q=1", 4, 3),
    ("X1 b, 0 s", 2, 5),
    ("X1 b 0, s", 2, 7),
    ("X1 b 0 s,", 2, 9),
]
_PARAM_LINES = [
    (".param, r=1", 2, 7),
    (".param ,r=1", 2, 8),
    (".param,\n+ r=1", 2, 7),
    (".param\n+ , r=1", 3, 3),
    (".param\n* c\n+ , r=1", 4, 3),
]


@pytest.mark.parametrize(
    ("statement", "line", "column", "message"),
    [(*case, _AFTER_SUBCKT) for case in _X_LINES]
    + [(*case, _AFTER_PARAM) for case in _PARAM_LINES]
    + [(*case, _AFTER_TYPE) for case in _MODELS],
)
@pytest.mark.parametrize("strict", [True, False], ids=["strict", "non-strict"])
def test_the_comma_is_refused_where_it_stands(
    statement: str, line: int, column: int, message: str, strict: bool
) -> None:
    with pytest.raises(ParseError) as captured:
        _parse(statement, strict=strict)
    error = captured.value
    assert (error.line, error.column) == (line, column)
    assert str(error).splitlines()[0].endswith(message)


@pytest.mark.parametrize(
    "statement",
    [
        "X1 a b s q=1, r=2",
        "X1 a b s params: q=1, r=2",
        ".param r=1, q=2",
        ".param r 1, q=2",
        ".subckt s p n, q=1k\n.ends",
        ".model dm D is=1, n=2",
        ".model dm D(is=1, n=2)",
        ".model dm D\n* c\n+ is=1, n=2",
        ".model dm D\n* c\n+ (is=1)",
        ".model d2 ako:dm D is=1, n=2",
    ],
)
def test_the_other_commas_still_load(statement: str) -> None:
    _parse(statement)


@pytest.mark.parametrize("statement", [".param r=1, q 2", ".param r=1,,q=2", ".model dm D(, is=1)"])
def test_the_other_refusals_stay(statement: str) -> None:
    with pytest.raises(ParseError):
        _parse(statement)
