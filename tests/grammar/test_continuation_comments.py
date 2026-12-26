"""Comment and blank lines between a statement and its ``+`` lines (NG-CNT-001, LT-CNT-001).

A netlist with such lines reads as the clean one does: the same items, with each comment among
the statement's ``trailing_comments``.
"""

from __future__ import annotations

from dataclasses import dataclass, fields, is_dataclass
from typing import Any

import pytest

from netlistmod import (
    CommentLine,
    Dialect,
    Netlist,
    ParseError,
    Resistor,
    SourceText,
    Span,
    parse,
)

_NGSPICE = (Dialect.NGSPICE,)
_LTSPICE = (Dialect.LTSPICE,)
_BOTH = (Dialect.NGSPICE, Dialect.LTSPICE)
_BODY = ".subckt s a b r=1\nR1 a b {r}\n.ends"


@dataclass(frozen=True)
class _Case:
    """A statement as the pieces of its physical lines, joined by ``+``; ``after`` follows it."""

    pieces: tuple[str, ...]
    dialects: tuple[Dialect, ...] = _BOTH
    after: str = ""


_CASES: dict[str, _Case] = {
    "nodes": _Case(("R1 a", "b 1k")),
    "value": _Case(("R1 a b", "1k")),
    "parameter": _Case(("R1 a b 1k", "m=2")),
    "stimulus": _Case(("V1 a 0", "PULSE(0 1 1u)")),
    "stimulus-args": _Case(("V1 a 0 PULSE(0", "1 1u)")),
    "stimulus-comma": _Case(("V1 a 0 PULSE(0,", "1 1u)")),
    "model-parens": _Case((".model dm D(is=1", "n=2)")),
    "model-plain": _Case((".model dm D is=1", "n=2")),
    "model-comma": _Case((".model dm D is=1,", "n=2")),
    "model-comma-parens": _Case((".model dm D(is=1,", "n=2)")),
    "model-flag": _Case((".model vm VDMOS(vto=1", "pchan)")),
    "model-flag-comma": _Case((".model vm VDMOS(vto=1,", "pchan)")),
    "model-text": _Case((".model b NMOS(level=8,", "version=3.3.0)")),
    "model-matrix": _Case((".model m cpl(r=0.2 0,", "0.2)"), _NGSPICE),
    "model-code": _Case((".model sum summer(in_gain=[1 1],", "out_gain=2)"), _NGSPICE),
    "save-vector": _Case((".save V(a),", "@r1[resistance]"), _NGSPICE),
    "param": _Case((".param r=1", "q=2")),
    "param-no-equals": _Case((".param r", "1k"), _LTSPICE),
    "param-no-equals-later": _Case((".param a=1 r", "a*2"), _LTSPICE),
    "param-comma": _Case((".param r=1,", "q=2"), _LTSPICE),
    "subckt-header": _Case((".subckt s a b", "params: r=1"), _LTSPICE, "\n.ends"),
    "subckt-header-ngspice": _Case((".subckt s a b", "r=1"), _NGSPICE, "\n.ends"),
    "x-line": _Case(("X1 a b s", "r=1"), after="\n" + _BODY),
    "x-comma": _Case(("X1 a b s r=1,", "r=2"), _LTSPICE, "\n" + _BODY),
    "options": _Case((".options reltol=1e-3", "abstol=1e-9")),
    "options-comma": _Case((".options reltol=1e-3,", "abstol=1e-9")),
    "ic": _Case((".ic V(a)=1", "V(b)=2")),
    "ic-comma": _Case((".ic V(a)=1,", "V(b)=2"), _NGSPICE),
    "save": _Case((".save V(a)", "V(b)")),
    "save-comma": _Case((".save V(a),", "V(b)")),
    "tran": _Case((".tran 1u", "1m")),
    "untyped": _Case((".four 1k", "V(a)")),
    "b-expression": _Case(("B1 a 0 V=v(b)*", "v(c)")),
    "b-expression-brace": _Case(("B1 a 0 V=v(b)*", "{r}*1")),
    "e-value": _Case(("E1 a 0 value=V(b)*", "2"), _LTSPICE),
    "e-laplace": _Case(("E1 a 0 c 0 Laplace=1/(1+", "s*1m)"), _LTSPICE),
    "c-charge": _Case(("C1 a 0 Q=x*", "1n"), _LTSPICE),
}

# The lines of a gap, without their line ends.
_GAPS: dict[str, tuple[str, ...]] = {
    "comment": ("* c",),
    "comments": ("* c", "* d"),
    "indented": ("  * c",),
    "tab": ("\t* c",),
    "punctuation": ("* , \" ' + ( }",),
    "blank": ("",),
    "blanks": ("   ",),
    "tab-blank": ("\t",),
    "mixed": ("", "* c", "  ", "* d", ""),
}
_LT_GAPS: dict[str, tuple[str, ...]] = {
    "semicolon": ("; c",),
    "indented-semicolon": ("  ; c",),
}


def _parse(text: str, dialect: Dialect) -> Any:
    return parse(SourceText(text), dialect)


def _shape(value: object, gap: tuple[tuple[str, str], ...]) -> object:
    """``value`` without its offsets and comments; in the strings each (text, replacement) pair
    of ``gap`` is replaced."""
    if isinstance(value, Span):
        return None
    if is_dataclass(value) and not isinstance(value, type):
        return (
            type(value).__name__,
            *(
                _shape(getattr(value, field.name), gap)
                for field in fields(value)
                if field.name != "trailing_comments"
            ),
        )
    if isinstance(value, tuple):
        return tuple(_shape(item, gap) for item in value)
    if isinstance(value, str):
        for text, replacement in gap:
            value = value.replace(text, replacement)
        return value
    return value


def _comments(value: object) -> list[Span]:
    """Every trailing comment under ``value``, in the order the nodes hold them."""
    found: list[Span] = []
    if isinstance(value, tuple):
        for item in value:
            found += _comments(item)
    elif is_dataclass(value) and not isinstance(value, type):
        for field in fields(value):
            child = getattr(value, field.name)
            if field.name == "trailing_comments":
                found += child
            elif not isinstance(child, Span):
                found += _comments(child)
    return found


def _check(
    pieces: tuple[str, ...],
    lines: tuple[str, ...],
    dialect: Dialect,
    after: str,
    *,
    eol: str = "\n",
    plus: str = "+ ",
    gap_after: int | None = None,
    first_comment: str = "",
) -> None:
    """The netlist with ``lines`` before its ``+`` lines (only before the one that follows
    piece ``gap_after``, when given) reads as the clean one."""
    gap = "".join(line + eol for line in lines)
    head = "title" + eol
    tail = after.replace("\n", eol) + eol + ".end" + eol
    clean = head + (eol + plus).join(pieces) + tail
    body = pieces[0] + first_comment
    for index, piece in enumerate(pieces[1:]):
        body += eol + (gap if gap_after in (None, index) else "") + plus + piece
    text = head + body + tail
    result, expected = _parse(text, dialect), _parse(clean, dialect)
    # A comment leaves the strings, whatever it holds; what is left of its line goes too.
    removed = ((eol + gap, eol), (first_comment, "")) if first_comment else ((eol + gap, eol),)
    assert _shape(result.items, removed) == _shape(expected.items, ())
    spans = _comments(result.items)
    written = [first_comment.strip()] if first_comment else []
    for index in range(len(pieces) - 1):
        if gap_after in (None, index):
            written += [line for line in lines if line.strip()]
    assert [text[s.start : s.end] for s in spans] == written
    assert [s.start for s in spans] == sorted(s.start for s in spans)
    assert "".join(text[i.span.start : i.span.end] for i in result.items) == text


@pytest.mark.parametrize("name", _CASES)
@pytest.mark.parametrize("gap", _GAPS)
def test_a_statement_with_a_gap_reads_as_the_clean_one(name: str, gap: str) -> None:
    case = _CASES[name]
    for dialect in case.dialects:
        _check(case.pieces, _GAPS[gap], dialect, case.after)


@pytest.mark.parametrize("name", _CASES)
@pytest.mark.parametrize("gap", _LT_GAPS)
def test_ltspice_reads_semicolon_lines(name: str, gap: str) -> None:
    case = _CASES[name]
    if Dialect.LTSPICE in case.dialects:
        _check(case.pieces, _LT_GAPS[gap], Dialect.LTSPICE, case.after)


@pytest.mark.parametrize("name", _CASES)
@pytest.mark.parametrize(
    ("eol", "plus"), [("\r\n", "+ "), ("\n", "  + "), ("\n", "+"), ("\r\n", "\t+")]
)
def test_line_ends_and_plus_layouts(name: str, eol: str, plus: str) -> None:
    case = _CASES[name]
    for dialect in case.dialects:
        _check(case.pieces, ("* c", "", "  * d"), dialect, case.after, eol=eol, plus=plus)


@pytest.mark.parametrize("name", _CASES)
def test_a_trailing_comment_then_comment_lines(name: str) -> None:
    case = _CASES[name]
    for dialect in case.dialects:
        _check(case.pieces, ("* c",), dialect, case.after, first_comment=" ; t")


@pytest.mark.parametrize("dialect", _BOTH)
def test_an_empty_plus_line_before_the_gap(dialect: Dialect) -> None:
    _check(("R1 a b", "", "1k"), ("* c",), dialect, "", gap_after=1)


@pytest.mark.parametrize(
    ("text", "dialect"),
    [("R1 a b\n* c\n+ 1k", Dialect.NGSPICE), ("R1 a b\n; c\n+ 1k", Dialect.LTSPICE)],
)
def test_the_comment_is_a_trailing_comment_of_the_element(text: str, dialect: Dialect) -> None:
    netlist = f"title\n{text}\n.end\n"
    element = _parse(netlist, dialect).items[1]
    assert isinstance(element, Resistor)
    assert [netlist[s.start : s.end] for s in element.trailing_comments] == [text.split("\n")[1]]


@pytest.mark.parametrize("dialect", _BOTH)
def test_an_indented_comment_keeps_its_blanks(dialect: Dialect) -> None:
    netlist = "title\nR1 a b\n  * c\n+ 1k\n.end\n"
    (span,) = _parse(netlist, dialect).items[1].trailing_comments
    assert netlist[span.start : span.end] == "  * c"


@pytest.mark.parametrize("dialect", _BOTH)
def test_a_comment_that_no_plus_line_follows_is_its_own_item(dialect: Dialect) -> None:
    result = _parse("title\nR1 a b 1k\n* c\n\nR2 a b 1k\n.end\n", dialect)
    assert [type(item).__name__ for item in result.items][1:4] == [
        "Resistor",
        "CommentLine",
        "BlankLine",
    ]
    assert isinstance(result.items[2], CommentLine) and not result.items[1].trailing_comments


@pytest.mark.parametrize("dialect", _BOTH)
def test_references_after_a_comment_inside_an_expression(dialect: Dialect) -> None:
    text = "title\n.param r=1 q=2\nB1 a 0 V=v(b)*\n* {q}\n+ {r}*1\n.end\n"
    netlist = Netlist.from_text(text, dialect=dialect)
    assert _parse(text, dialect).items[2].expression.text == "v(b)*\n* {q}\n+ {r}*1"
    assert [netlist.slice(reference.span) for reference in netlist.references] == ["b", "r"]


@pytest.mark.parametrize("dialect", _BOTH)
def test_many_comment_lines_in_one_gap_load(dialect: Dialect) -> None:
    netlist = "title\nR1 a b\n" + "* c\n" * 200 + "+ 1k\n.end\n"
    assert len(_parse(netlist, dialect).items[1].trailing_comments) == 200


# (statement, line, column). The rows that stay refused are as they were.
_REFUSED: list[tuple[str, tuple[Dialect, ...], int, int]] = [
    # ngspice loses the "+" line after a ";" line; "#", "$" and "//" lines are not comment lines.
    ("R1 a b\n; c\n+ 1k", _NGSPICE, 2, 7),
    ("R1 a b\n  ; c\n+ 1k", _NGSPICE, 2, 7),
    ("R1 a b\n# c\n+ 1k", _BOTH, 2, 7),
    ("R1 a b\n$ c\n+ 1k", _BOTH, 2, 7),
    ("R1 a b\n// c\n+ 1k", _BOTH, 2, 7),
    # What cannot be continued.
    (".include x.lib\n* c\n+ y", _BOTH, 4, 1),
    (".lib x.lib\n* c\n+ y", _BOTH, 4, 1),
    (".title x\n* c\n+ y", _BOTH, 4, 1),
    (".end\n* c\n+ y", _BOTH, 3, 1),
    (".if (1)\n.endif\n* c\n+ y", _NGSPICE, 5, 1),
    ("R1 a b \\\\\n* c\n1k", _NGSPICE, 2, 8),
    # A "+" line that follows a comment line after no statement.
    ("* c\n+ ; c", _BOTH, 3, 1),
    # A comma before a gap between nodes.
    ("R1 a,\n* c\n+ b 1k", _NGSPICE, 2, 6),
    ("R1 a,\n* c\n+ b 1k", _LTSPICE, 2, 5),
]


@pytest.mark.parametrize(("statement", "dialects", "line", "column"), _REFUSED)
def test_what_stays_refused(
    statement: str, dialects: tuple[Dialect, ...], line: int, column: int
) -> None:
    for dialect in dialects:
        with pytest.raises(ParseError) as captured:
            _parse(f"title\n{statement}\n.end\n", dialect)
        assert (captured.value.line, captured.value.column) == (line, column), dialect


_DIMENSIONED = {
    Dialect.NGSPICE: (
        "E1 a 0 POLY(2|) b 0 c 0 1 2",
        "F1 a 0 POLY(2|) v1 v2 1 2",
        "G1 a 0 POLY(2|) b 0 c 0 1 2",
        "H1 a 0 POLY(2|) v1 v2 1 2",
        "E1 a 0 or(2|) b 0 c 0 (0.5,0) (2.8,3.3)",
        "E1 a 0 and(2|) b 0 c 0 (0.5,0) (2.8,3.3)",
        "E1 a 0 nor(2|) b 0 c 0 (0.5,0) (2.8,3.3)",
        "E1 a 0 nand(2|) b 0 c 0 (0.5,0) (2.8,3.3)",
    ),
    Dialect.LTSPICE: (
        "E1 a 0 POLY(2|) b 0 c 0 1 2",
        "F1 a 0 POLY(2|) v1 v2 1 2",
        "G1 a 0 POLY(2|) b 0 c 0 1 2",
        "H1 a 0 POLY(2|) v1 v2 1 2",
    ),
}


@pytest.mark.parametrize(
    ("dialect", "statement"),
    [(dialect, line) for dialect, lines in _DIMENSIONED.items() for line in lines],
)
def test_a_comment_line_before_the_parenthesis_of_a_dimension_is_collected(
    dialect: Dialect, statement: str
) -> None:
    text = f"t\n{statement.replace('|', chr(10) + '* c' + chr(10) + '+ ')}\n.end\n"
    (element,) = parse(SourceText(text), dialect).items[1:-1]
    assert [text[span.start : span.end] for span in element.trailing_comments] == ["* c"]


@pytest.mark.parametrize("dialect", [Dialect.NGSPICE, Dialect.LTSPICE, Dialect.XYCE])
def test_a_gap_too_long_to_read_is_a_parse_error_at_its_statement(dialect: Dialect) -> None:
    end = ".END" if dialect is Dialect.XYCE else ".end"
    text = "t\nR1 a 0 1k\nR2 a b\n" + "* c\n" * 600 + "+ 1k\n" + end + "\n"
    with pytest.raises(ParseError, match="nests too deeply") as caught:
        parse(SourceText(text), dialect)
    assert (caught.value.line, caught.value.column) == (3, 1)


@pytest.mark.parametrize(
    ("dialect", "body", "line"),
    [
        (Dialect.NGSPICE, ".if (1)\n" * 250 + "R1 a 0 1\n" + ".endif\n" * 250, 2),
        (Dialect.NGSPICE, "R2 c 0 1\nX1\n" + "+ a\n" * 1500 + "+ s\n", 3),
        (Dialect.LTSPICE, "R2 c 0 1\nR1 a b\n" + "+ ; c\n" * 600 + "+ 1k\n", 3),
    ],
    ids=["if blocks", "plus lines", "plus comment lines"],
)
def test_other_deep_nesting_is_a_parse_error_too(dialect: Dialect, body: str, line: int) -> None:
    with pytest.raises(ParseError, match=r"nests too deeply to read \(hundreds of `\+`") as caught:
        parse(SourceText(f"t\n{body}.end\n"), dialect)
    assert caught.value.line == line


@pytest.mark.parametrize("dialect", [Dialect.NGSPICE, Dialect.LTSPICE])
def test_an_expression_over_many_lines_is_read(dialect: Dialect) -> None:
    text = "t\nB1 a 0 V=v(b)" + "\n+ +1" * 1500 + "\n+ +v(c)\n.end\n"
    netlist = Netlist.from_text(text, dialect=dialect)
    assert [r.name for r in netlist.references] == ["b", "c"]
