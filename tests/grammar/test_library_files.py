"""A library file, read by the parsers of its own start rule (NG-LBF-001, LT-LBF-001, XY-LBF-001;
decision 0043).

The rows are those of the probes (m25-tasks.md section 3.1), in every dialect, strict and not.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from netlistmod import Dialect, ParseError, SourceText, UnsupportedConstruct
from netlistmod.grammar.loader import parse_tree
from netlistmod.grammar.mode import ReadMode
from netlistmod.model.nodes import LibSection, OpaqueBlock, ParseResult
from netlistmod.model.transform import parse_as
from tests.support.corpus import accept_files, non_strict_files

CORPUS = Path(__file__).parents[1] / "corpus"
_HINT = "a library file has no title line: load a netlist with Netlist"
_AFTER_END = "the library ends at `.end`: only blank lines may follow it"
_DIALECTS = list(Dialect)


def _library(text: str, dialect: Dialect, strict: bool = True, rkm: bool = False) -> ParseResult:
    return parse_as(SourceText(text), ReadMode(dialect, rkm, strict, library=True))


def _types(result: ParseResult) -> list[str]:
    return [type(item).__name__ for item in result.items]


def _assert_tiled(result: ParseResult, text: str) -> None:
    ends = [0, *(item.span.end for item in result.items)]
    assert [item.span.start for item in result.items] == ends[:-1]
    assert ends[-1] == len(text)


# (id, text, the item types). Line ends are LF.
_READ: list[tuple[str, str, list[str]]] = [
    ("subckt first", ".subckt s a b\nR1 a b 1k\n.ends\n", ["SubcktDefinition"]),
    ("param first", ".param p=1\n", ["ParamStatement"]),
    ("model first", ".model d1 D(is=1e-14)\n", ["ModelStatement"]),
    ("element first", "R1 a 0 1k\n", ["Resistor"]),
    ("comment first", "* c\n.param p=1\n", ["CommentLine", "ParamStatement"]),
    ("blank first", "\n.param p=1\n", ["BlankLine", "ParamStatement"]),
    ("ends with a name", ".subckt s a b\nR1 a b 1k\n.ends s\n", ["SubcktDefinition"]),
    ("op", ".op\n", ["OpDirective"]),
    ("comment last", ".param p=1\n* c\n", ["ParamStatement", "CommentLine"]),
    ("title", ".title my parts\n.param p=1\n", ["TitleDirective", "ParamStatement"]),
    ("title later", ".param p=1\n.title my parts\n", ["ParamStatement", "TitleDirective"]),
    ("open plus", ".param p=1\n+\n", ["ParamStatement"]),
    ("tran", ".tran 1u 10u\n", ["TranDirective"]),
    ("end last", ".param p=1\n.end\n\n\n", ["ParamStatement", "End", "BlankLine", "BlankLine"]),
    ("end alone", ".end\n", ["End"]),
    ("include", '.include "other.lib"\n', ["OpaqueStatement"]),
    ("comments only", "* a\n* b\n", ["CommentLine", "CommentLine"]),
    ("blank lines only", "\n\n", ["BlankLine", "BlankLine"]),
    ("blanks only", "  ", ["BlankLine"]),
    ("blanks after a line", ".param p=1\n  ", ["ParamStatement", "BlankLine"]),
]


@pytest.mark.parametrize("newline", ["\n", "\r\n"], ids=["lf", "crlf"])
@pytest.mark.parametrize("strict", [True, False], ids=["strict", "relaxed"])
@pytest.mark.parametrize("dialect", _DIALECTS, ids=lambda dialect: dialect.value)
@pytest.mark.parametrize(("text", "types"), [c[1:] for c in _READ], ids=[c[0] for c in _READ])
def test_a_library_is_read(
    text: str, types: list[str], dialect: Dialect, strict: bool, newline: str
) -> None:
    text = text.replace("\n", newline)
    result = _library(text, dialect, strict)
    assert _types(result) == types
    _assert_tiled(result, text)


@pytest.mark.parametrize("strict", [True, False], ids=["strict", "relaxed"])
@pytest.mark.parametrize("dialect", _DIALECTS, ids=lambda dialect: dialect.value)
def test_an_empty_file_is_a_library(dialect: Dialect, strict: bool) -> None:
    assert _library("", dialect, strict).items == ()


@pytest.mark.parametrize("dialect", _DIALECTS, ids=lambda dialect: dialect.value)
def test_a_semicolon_line_1_is_read_as_in_a_netlist(dialect: Dialect) -> None:
    # A netlist of the ngspice grammar has no `;` lines, so its library has none either.
    text = "; c\n.param p=1\n"
    if dialect is Dialect.NGSPICE:
        with pytest.raises(ParseError):
            parse_as(SourceText(f"t\n{text}.end\n"), ReadMode(dialect))
        with pytest.raises(ParseError) as caught:
            _library(text, dialect)
        assert (caught.value.line, caught.value.column) == (1, 1)
        assert "no title line" not in str(caught.value)
    else:
        assert _types(_library(text, dialect)) == ["CommentLine", "ParamStatement"]


# The comment forms of other dialects, which each of these refuses in a netlist too.
_FOREIGN_COMMENTS = [
    (Dialect.NGSPICE, "; c"),
    (Dialect.NGSPICE, "  ; c"),
    (Dialect.NGSPICE, "$ c"),
    (Dialect.NGSPICE, "// c"),
    (Dialect.LTSPICE, "$ c"),
    (Dialect.LTSPICE, "// c"),
    (Dialect("xyce"), "$ c"),
    (Dialect("xyce"), "// c"),
]


@pytest.mark.parametrize("strict", [True, False], ids=["strict", "relaxed"])
@pytest.mark.parametrize(
    ("dialect", "line"),
    _FOREIGN_COMMENTS,
    ids=[f"{d.value}-{line.strip()}" for d, line in _FOREIGN_COMMENTS],
)
def test_a_comment_of_another_dialect_on_line_1_gets_no_title_hint(
    dialect: Dialect, line: str, strict: bool
) -> None:
    with pytest.raises(ParseError) as caught:
        _library(f"{line}\n.param p=1\n", dialect, strict)
    error = caught.value
    assert error.line == 1
    assert "no title line" not in str(error)
    if dialect is Dialect("xyce"):
        assert error.reason is not None and error.reason.endswith("on Xyce; use `;`")
    else:
        assert error.reason == "a whole-line comment starts with `*`"


@pytest.mark.parametrize("dialect", _DIALECTS, ids=lambda dialect: dialect.value)
def test_an_indented_line_1_is_read_as_in_a_netlist(dialect: Dialect) -> None:
    text = "  .param p=1\n"
    netlist = parse_as(SourceText(f"t\n{text}.end\n"), ReadMode(dialect))
    assert _types(_library(text, dialect)) == _types(netlist)[1:2]


@pytest.mark.parametrize("strict", [True, False], ids=["strict", "relaxed"])
@pytest.mark.parametrize("dialect", _DIALECTS, ids=lambda dialect: dialect.value)
# Without the cases that end in a blank line: dropping its line end would drop the line.
@pytest.mark.parametrize(
    "body",
    [c[1] for c in _READ if not c[1].endswith("\n\n")],
    ids=[c[0] for c in _READ if not c[1].endswith("\n\n")],
)
def test_a_library_without_its_last_line_end_has_the_same_items(
    body: str, dialect: Dialect, strict: bool
) -> None:
    open_text = body.removesuffix("\n")
    open_items = _library(open_text, dialect, strict)
    whole = _library(body, dialect, strict)
    assert _types(open_items) == _types(whole)
    _assert_tiled(open_items, open_text)


def _ended(items: ParseResult, length: int) -> str:
    return re.sub(r"end=(\d+)", lambda m: f"end={min(int(m[1]), length)}", repr(items.items))


@pytest.mark.parametrize("dialect", _DIALECTS, ids=lambda dialect: dialect.value)
def test_the_spans_of_a_library_without_its_last_line_end(dialect: Dialect) -> None:
    body = ".param p=1\n.model d D(is=1e-14)\n"
    open_text = body[:-1]
    assert _ended(_library(open_text, dialect), len(open_text)) == _ended(
        _library(body, dialect), len(open_text)
    )


# (id, text, line, column, reason). A column of 0 is not checked.
_REFUSED: list[tuple[str, str, int, int, str]] = [
    ("free text", "My library of parts\n.param a=1\n", 1, 20, "this line ends too early. A"),
    ("punctuation", "(c) 2026 me\n", 1, 1, _HINT),
    ("plus first", "+ x\n", 1, 1, ""),
    ("title then plus", ".title\n+ x\n", 2, 1, ""),
    ("comment after end", ".end\n* c\n", 2, 1, _AFTER_END),
    ("statement after end", ".end\n.param a=1\n", 2, 1, _AFTER_END),
]


@pytest.mark.parametrize("strict", [True, False], ids=["strict", "relaxed"])
@pytest.mark.parametrize("dialect", _DIALECTS, ids=lambda dialect: dialect.value)
@pytest.mark.parametrize(
    ("text", "line", "column", "reason"),
    [c[1:] for c in _REFUSED],
    ids=[c[0] for c in _REFUSED],
)
def test_what_a_library_refuses(
    text: str, line: int, column: int, reason: str, dialect: Dialect, strict: bool
) -> None:
    with pytest.raises(ParseError) as caught:
        _library(text, dialect, strict)
    error = caught.value
    assert (error.line, error.column) == (line, column)
    if reason == _AFTER_END:
        assert error.reason == reason
    elif reason == _HINT:
        assert error.reason == reason  # alone, it starts with a small letter
    elif reason:
        assert error.reason is not None and error.reason.startswith(reason)
        assert error.reason.endswith(f". A{_HINT[1:]}")
    else:
        assert "no title line" not in str(error)


@pytest.mark.parametrize("dialect", _DIALECTS, ids=lambda dialect: dialect.value)
def test_a_line_that_starts_with_a_dot_gets_no_hint(dialect: Dialect) -> None:
    with pytest.raises(ParseError) as caught:
        _library(".model\n", dialect)
    assert caught.value.line == 1
    assert "no title line" not in str(caught.value)


def test_an_unsupported_construct_on_line_1_gets_no_hint() -> None:
    with pytest.raises(UnsupportedConstruct) as caught:
        _library("U1 lib of parts\n", Dialect.NGSPICE)
    assert "no title line" not in str(caught.value)


@pytest.mark.parametrize("dialect", _DIALECTS, ids=lambda dialect: dialect.value)
def test_a_title_that_reads_as_a_statement_loads(dialect: Dialect) -> None:
    assert _types(_library("Demo of a thing\n", dialect)) == ["Diode"]


@pytest.mark.parametrize("dialect", _DIALECTS, ids=lambda dialect: dialect.value)
def test_parse_tree_refuses_a_dialect_that_is_a_str(dialect: Dialect) -> None:
    # The cache of build_parser would take the equal string.
    parse_tree(SourceText(".op\n"), dialect, library=True)
    with pytest.raises(ValueError, match="Unknown dialect"):
        parse_tree(SourceText(".op\n"), dialect.value, library=True)  # type: ignore[arg-type]


def _shifted(items: tuple[object, ...], shift: int) -> str:
    return re.sub(r"(start|end)=(\d+)", lambda m: f"{m[1]}={int(m[2]) - shift}", repr(tuple(items)))


def _assert_same_items(found: tuple[object, ...], expected: tuple[object, ...], head: int) -> None:
    """The items of a netlist, but for a `.lib` block, which a library reads as a section
    (decision 0044) with the same span."""
    assert len(found) == len(expected)
    for item, netlist_item in zip(found, expected, strict=True):
        if isinstance(netlist_item, OpaqueBlock) and netlist_item.kind == "lib":
            assert isinstance(item, LibSection)
            assert _shifted((item.span,), 0) == _shifted((netlist_item.span,), head)
        else:
            assert _shifted((item,), 0) == _shifted((netlist_item,), head)


def _corpus_netlists() -> list[tuple[Path, Dialect, bool]]:
    found: list[tuple[Path, Dialect, bool]] = []
    for dialect in _DIALECTS:
        root = CORPUS / dialect.value
        found += [(path, dialect, True) for path in accept_files(root)]
        found += [(path, dialect, False) for path in non_strict_files(root)]
    return found


# Netlists with `.lib` lines that a library refuses (decision 0044 item 9): a section in a
# subcircuit, and on LTspice an unclosed `.lib` with an unquoted field before a section.
_NOT_A_LIBRARY = {
    (Dialect.NGSPICE, "structure_basic/lib_block.cir"): "cannot stand in a subcircuit",
    (Dialect.LTSPICE, "statements_basic/lib_block.cir"): "no `.endl` closes it",
}


@pytest.mark.parametrize(
    ("path", "dialect", "strict"),
    [
        pytest.param(p, d, s, id=f"{d.value}-{p.parent.name}-{p.name}")
        for p, d, s in _corpus_netlists()
    ],
)
def test_a_netlist_less_its_title_is_a_library_with_the_same_items(
    path: Path, dialect: Dialect, strict: bool
) -> None:
    source = SourceText.read(path)
    rkm = dialect is Dialect.NGSPICE  # the KiCad exports use RKM values
    netlist = parse_as(source, ReadMode(dialect, rkm, strict))
    head = netlist.items[0].span.end
    body = source.text[head:]
    reason = _NOT_A_LIBRARY.get((dialect, f"{path.parent.name}/{path.name}"))
    if reason is not None:
        with pytest.raises(ParseError, match=reason):
            _library(body, dialect, strict, rkm)
        return
    library = _library(body, dialect, strict, rkm)
    _assert_same_items(library.items, netlist.items[1:], head)
    _assert_tiled(library, body)
    if body.endswith("\n"):
        open_body = body.rstrip("\r\n")
        _assert_tiled(_library(open_body, dialect, strict, rkm), open_body)
