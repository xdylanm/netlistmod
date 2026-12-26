"""A "$" with a space on both sides starts a comment and is never a value or a name (#72)."""

from __future__ import annotations

import pytest

from netlistmod import Dialect, ParamStatement, ParseError, SourceText, parse


def _statement(text: str, *, strict: bool = True) -> ParamStatement:
    source = f"t\n{text}\n.end\n"
    item = parse(SourceText(source), Dialect.LTSPICE, strict=strict).items[1]
    assert isinstance(item, ParamStatement)
    return item


@pytest.mark.parametrize("strict", [True, False])
@pytest.mark.parametrize(
    ("text", "values", "comment"),
    [
        (".param k= $ c\n+ 2", [("k", "2")], "$ c"),
        (".param k= ; c\n+ 2", [("k", "2")], "; c"),
        (".param k=; c\n+ 2", [("k", "2")], "; c"),
        (".param k= $ \n+ 2", [("k", "2")], "$ "),
        (".param k $ c\n+ 2", [("k", "2")], "$ c"),
        (".param j=1 k= $ c\n+ 2", [("j", "1"), ("k", "2")], "$ c"),
        (".param j=1, k= $ c\n+ 2", [("j", "1"), ("k", "2")], "$ c"),
        (".param $ c\n+ k=2", [("k", "2")], "$ c"),
        (".param k=2 $ c", [("k", "2")], "$ c"),
    ],
)
def test_the_value_is_read_from_the_plus_line(
    text: str, values: list[tuple[str, str]], comment: str, strict: bool
) -> None:
    statement = _statement(text, strict=strict)
    assert [(a.name, a.value.text) for a in statement.assignments] == values
    source = f"t\n{text}\n.end\n"
    assert [source[s.start : s.end] for s in statement.trailing_comments] == [comment]


@pytest.mark.parametrize("strict", [True, False])
@pytest.mark.parametrize(
    "text",
    [
        ".param k= $ c\n* x\n+ 2",
        ".param k= $\n+ 2",
        ".param k= 2 $",
        ".param k= $ ",
        ".param k=1 + $ c\n+ 1",
        ".param i = a + $ c\n+ b",
        ".options reltol= $ x",
        ".options reltol= $ c\n+ 1m",
        ".subckt s a p= $ c\n+ 2\n.ends",
        "X1 a b s p= $ c\n+ 2",
        ".model dm D(is= $ c\n+ 1n)",
    ],
)
def test_elsewhere_the_line_is_refused(text: str, strict: bool) -> None:
    with pytest.raises(ParseError):
        parse(SourceText(f"t\n{text}\n.end\n"), Dialect.LTSPICE, strict=strict)


@pytest.mark.parametrize("strict", [True, False])
@pytest.mark.parametrize(
    ("text", "values"),
    [
        (".param k= $", [("k", "$")]),
        (".param k $", [("k", "$")]),
        (".param k= 1 * $", [("k", "1 * $")]),
        (".param k= 1 + $\n+ j=1", [("k", "1 + $"), ("j", "1")]),
    ],
)
def test_a_dollar_that_ends_a_line_is_still_a_name(
    text: str, values: list[tuple[str, str]], strict: bool
) -> None:
    # No space follows it, so it is no comment: LTspice reads it where `.param $=2` is included.
    statement = _statement(text, strict=strict)
    assert [(a.name, a.value.text) for a in statement.assignments] == values
    assert not statement.trailing_comments


@pytest.mark.parametrize(
    ("text", "value"),
    [
        (".param a=$G_x*2", "$G_x*2"),
        (".param a= $G_x", "$G_x"),
        (".param a= a$b + 1", "a$b + 1"),
        (".param a= $ c\n+ $G_x", "$G_x"),
    ],
)
def test_a_name_with_a_dollar_is_still_read(text: str, value: str) -> None:
    (assignment,) = _statement(text).assignments
    assert assignment.value.text == value


@pytest.mark.parametrize("line", ["R1 $G_x a$b 1k", "V1 a $G_x 1", "B1 a 0 V=V($G_x)"])
def test_a_node_with_a_dollar_is_still_read(line: str) -> None:
    parse(SourceText(f"t\n{line}\n.end\n"), Dialect.LTSPICE)


# Statements of the kinds that take names, values and flags.
_STATEMENTS = (
    ".param a=1 b=2",
    ".param a 1, b=2",
    ".subckt s a b p=1 q=2\n.ends",
    "X1 a b s p=1 q=2",
    ".model m D is=1 n=2",
    ".model m D(is=1 mfg=abc)",
    ".options reltol=1 noopiter",
    ".ic v(a)=1 i(L1)=2",
    ".save v(a) i(V1)",
    ".func f(x) {x+1}",
    ".step param x 1 2 1",
    ".tran 1n 1u uic startup",
    ".ac dec 10 1 1k",
    ".dc V1 0 1 0.1",
    ".meas tran r max v(a) from=0 to=1",
    ".global a b",
    "R1 a b 1k tol=1 pwr=2 m=2",
    "C1 a b 1u ic=0 Rser=1",
    "L1 a b Hc=1 Bs=2 Br=1 A=1 Lm=1 Lg=0 N=1",
    "M1 d g s b nm L=1u W=2u ic=1,2,3 off",
    "V1 a b PULSE(0 1 0 1n) AC 1 Rser=1",
    "V1 a b PWL file=x.txt",
    "I1 a b tbl=(0 0, 1 1) load",
    "B1 a b V=v(c) tripdv=1 laplace=1/(1+s) window=1m",
    "E1 a b c d table=(0 0, 1 1)",
    "E1 a b POLY(2) c 0 d 0 1 2",
    "F1 a b V1 2 m=2",
    "T1 a 0 b 0 Td=1n Z0=50",
    "A1 a b c d e f g h AND Vhigh=5",
    "@1 a b delay=1 fstart=1k",
)


@pytest.mark.parametrize("strict", [True, False])
@pytest.mark.parametrize("statement", _STATEMENTS)
def test_a_dollar_comment_is_read_as_a_comment_or_the_line_is_refused(
    statement: str, strict: bool
) -> None:
    first, newline, rest = statement.partition("\n")
    places = [i for i in range(1, len(first)) if first[i] == " " or first[i - 1] in " =(,"]
    for index in places:
        head, tail = first[:index].rstrip(), first[index:].lstrip()
        text = f"t\n{head} $ c\n+ {tail}{newline}{rest}\n.end\n"
        try:
            items = parse(SourceText(text), Dialect.LTSPICE, strict=strict).items
        except ParseError:
            continue
        at = text.index("$ c")
        assert any(
            span.start <= at < span.end
            for item in items
            for span in getattr(item, "trailing_comments", ())
        ), text
