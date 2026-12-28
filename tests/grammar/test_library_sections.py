"""The sections of a library file, ``.lib name`` ... ``.endl`` (NG-LBS-001, LT-LBS-001,
XY-LBS-001; decision 0044).

The rows are those of the "Library" column of m26-tasks.md sections 3.1 to 3.3, in every dialect,
strict and not.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from netlistmod import Dialect, ParseError, SourceText, UnsupportedConstruct
from netlistmod.grammar.mode import ReadMode
from netlistmod.model.nodes import (
    LibCall,
    LibSection,
    OpaqueBlock,
    OpaqueStatement,
    ParseResult,
)
from netlistmod.model.transform import parse_as
from tests.support.corpus import accept_files, non_strict_files

CORPUS = Path(__file__).parents[1] / "corpus"
_DIALECTS = list(Dialect)
_XYCE = Dialect("xyce")
_ALL = tuple(_DIALECTS)
_NG, _LT = Dialect.NGSPICE, Dialect.LTSPICE


def _library(text: str, dialect: Dialect, strict: bool = True, rkm: bool = False) -> ParseResult:
    return parse_as(SourceText(text), ReadMode(dialect, rkm, strict, library=True))


def _sections(result: ParseResult) -> list[LibSection]:
    return [item for item in result.items if isinstance(item, LibSection)]


def _shape(item: object) -> str:
    """The type of an item; a section with its names and the types of its body."""
    if isinstance(item, LibSection):
        closing = "" if item.end_name is None else item.end_name.name
        body = " ".join(_shape(inner) for inner in item.body)
        return f"[{item.name}/{closing}: {body}]"
    if isinstance(item, OpaqueBlock | OpaqueStatement):
        return f"{type(item).__name__}<{item.kind}>"
    return type(item).__name__


def _shapes(result: ParseResult) -> str:
    return " ".join(_shape(item) for item in result.items)


def _assert_tiled(result: ParseResult, text: str) -> None:
    """The items tile the text, and the lines of each section its own."""
    ends = [0, *(item.span.end for item in result.items)]
    assert [item.span.start for item in result.items] == ends[:-1]
    assert ends[-1] == len(text)
    for section in _sections(result):
        assert section.header_span.start == section.span.start
        assert section.end_span.end == section.span.end
        inner = [section.header_span.end, *(item.span.end for item in section.body)]
        assert [item.span.start for item in section.body] == inner[:-1]
        assert inner[-1] == section.end_span.start
        assert text[section.name_span.start : section.name_span.end] == section.name


_P = ".param a=1\n"
_TT = "[tt/tt: ParamStatement]"
_BARE = "[tt/: ParamStatement]"


def _around(lines: str) -> str:
    return f".lib tt\n{lines}.endl tt\n"


# (id, text, the dialects that read it, the items). LF line ends.
_READ: list[tuple[str, str, tuple[Dialect, ...], str]] = [
    ("case", f".LIB TT\n{_P}.ENDL tt\n", _ALL, "[TT/tt: ParamStatement]"),
    (
        "blanks and a name",
        f".lib   1.8v-tt_a  \n{_P}.endl   1.8v-tt_a  \n",
        _ALL,
        "[1.8v-tt_a/1.8v-tt_a: ParamStatement]",
    ),
    ("indented", f"  .lib tt\n  {_P}  .endl tt\n", (_NG, _LT), _TT),
    (
        "indented on xyce",
        f"  .lib tt\n  {_P}  .endl tt\n",
        (_XYCE,),
        "IndentedLine IndentedLine IndentedLine",
    ),
    ("endl without a name", f".lib tt\n{_P}.endl\n", (_NG, _LT), _BARE),
    ("endl with another name", f".lib tt\n{_P}.endl ff\n", (_NG, _LT), "[tt/ff: ParamStatement]"),
    ("quoted opening name", f'.lib "tt"\n{_P}.endl tt\n', (_NG,), _TT),
    ("quoted names on ngspice", f'.lib "tt"\n{_P}.endl "tt"\n', (_NG,), _TT),
    (
        "quoted names on xyce",
        f'.lib "tt"\n{_P}.endl "tt"\n',
        (_XYCE,),
        '["tt"/"tt": ParamStatement]',
    ),
    ("quoted closing name", f'.lib tt\n{_P}.endl "tt"\n', (_NG,), _TT),
    ("quoted closing name", f'.lib tt\n{_P}.endl "tt"\n', (_LT,), '[tt/"tt": ParamStatement]'),
    ("comment after the opening name", f".lib tt ; c\n{_P}.endl tt\n", _ALL, _TT),
    ("$ comment after the opening name", f".lib tt $ c\n{_P}.endl tt\n", (_NG, _LT), _TT),
    ("; comment after endl", f".lib tt\n{_P}.endl tt ; c\n", _ALL, _TT),
    ("$ comment after endl", f".lib tt\n{_P}.endl tt $ c\n", (_NG, _LT), _TT),
    ("name on a + line", f".lib\n+ tt\n{_P}.endl tt\n", (_XYCE,), _TT),
    ("a lone + first", _around(f"+\n{_P}"), _ALL, _TT),
    ("a comment then a lone +", _around(f"* c\n+\n{_P}"), (_XYCE,), _TT),
    ("empty", ".lib tt\n.endl tt\n", _ALL, "[tt/tt: ]"),
    ("comments only", _around("* c\n\n"), _ALL, "[tt/tt: CommentLine BlankLine]"),
    ("no last line end", f".lib tt\n{_P}.endl tt", _ALL, _TT),
    ("two", ".lib ss\n.endl ss\n.lib tt\n.endl tt\n", _ALL, "[ss/ss: ] [tt/tt: ]"),
    ("used twice", ".lib tt\n.endl tt\n.lib TT\n.endl TT\n", _ALL, "[tt/tt: ] [TT/TT: ]"),
    (
        "outside",
        f"* c\n{_P}{_around(_P)}{_P}",
        _ALL,
        f"CommentLine ParamStatement {_TT} ParamStatement",
    ),
    # A quoted file, on LTspice only (on xyce and ngspice the line is a section without `.endl`).
    (
        "quoted file before",
        f'.lib "m.lib"\n{_around(_P)}',
        (_LT,),
        f"OpaqueStatement<lib> {_TT}",
    ),
    ("quoted file after", f'{_around(_P)}.lib "m.lib"\n', (_LT,), f"{_TT} OpaqueStatement<lib>"),
    # On LTspice an unclosed one-field `.lib` with no `.endl` after it names a file.
    ("unclosed on LTspice", f".lib tt\n{_P}", (_LT,), "OpaqueStatement<lib> ParamStatement"),
    # 3.3: what a section holds.
    ("element", _around("R1 a 0 1k\n"), _ALL, "[tt/tt: Resistor]"),
    ("title", _around(f".title x\n{_P}"), _ALL, "[tt/tt: TitleDirective ParamStatement]"),
    ("control", _around(".control\nrun\n.endc\n"), (_NG,), "[tt/tt: OpaqueBlock<control>]"),
    ("if", _around(f".if (1)\n{_P}.endif\n"), (_NG,), "[tt/tt: OpaqueBlock<if>]"),
    ("call", _around('.lib "f.lib" ff\n'), (_NG, _LT), "[tt/tt: OpaqueStatement<lib>]"),
    ("call on xyce", _around('.lib "f.lib" ff\n'), (_XYCE,), "[tt/tt: LibCall<lib>]"),
    ("one quoted field", _around('.lib "f.lib"\n'), (_LT,), "[tt/tt: OpaqueStatement<lib>]"),
    ("; line", _around("; c\n"), (_LT, _XYCE), "[tt/tt: CommentLine]"),
    ("protect", _around(".protect\n"), (_NG,), "[tt/tt: UnknownDirective]"),
    ("prot", _around(".prot\n"), (_NG,), "[tt/tt: UnknownDirective]"),
    ("alter", _around(".alter\n"), (_NG,), "[tt/tt: UnknownDirective]"),
    ("data", _around(".data d x\n+ 1\n.enddata\n"), (_XYCE,), "[tt/tt: DataTable<data>]"),
    ("unknown", _around(".foo\n"), (_NG,), "[tt/tt: UnknownDirective]"),
    (
        "statements",
        _around(
            "* c\n\n.param a=1\n.model dm D(is=1)\n.subckt s x\nR1 x 0 1\n.ends\n"
            '.include "f"\n.func f(x) {x}\n.options temp=1\n.global g\n.op\n.tran 1u 1m\n'
        ),
        (_NG, _LT),
        "[tt/tt: CommentLine BlankLine ParamStatement ModelStatement SubcktDefinition "
        "OpaqueStatement<include> UnknownDirective OptionsDirective GlobalDirective OpDirective "
        "TranDirective]",
    ),
    ("temp", _around(".temp 20\n"), (_NG, _LT), "[tt/tt: TempDirective]"),
    (
        "between + lines",
        _around(".model dm D(\n* c\n\n+ is=1)\n"),
        _ALL,
        "[tt/tt: ModelStatement]",
    ),
]


def _cases(rows: list[tuple[str, str, tuple[Dialect, ...], str]]) -> list[object]:
    return [
        pytest.param(text, dialect, expected, id=f"{name}-{dialect.value}")
        for name, text, dialects, expected in rows
        for dialect in dialects
    ]


@pytest.mark.parametrize("newline", ["\n", "\r\n"], ids=["lf", "crlf"])
@pytest.mark.parametrize("strict", [True, False], ids=["strict", "relaxed"])
@pytest.mark.parametrize(("text", "dialect", "expected"), _cases(_READ))
def test_a_section_is_read(
    text: str, dialect: Dialect, expected: str, strict: bool, newline: str
) -> None:
    text = text.replace("\n", newline)
    result = _library(text, dialect, strict)
    assert _shapes(result) == expected
    _assert_tiled(result, text)


@pytest.mark.parametrize("dialect", _DIALECTS, ids=lambda dialect: dialect.value)
def test_the_spans_of_a_section(dialect: Dialect) -> None:
    text = f"* a\n.lib tt ; c\n{_P}.endl tt ; c\n"
    (section,) = _sections(_library(text, dialect))
    assert section.name == "tt"
    assert text[section.header_span.start : section.header_span.end] == ".lib tt ; c\n"
    assert text[section.name_span.start : section.name_span.end] == "tt"
    assert section.end_name is not None
    assert text[section.end_name.span.start : section.end_name.span.end] == "tt"
    assert text[section.end_span.start : section.end_span.end].startswith(".endl tt")
    assert section.span.start == section.header_span.start
    assert section.span.end == len(text)


def test_a_quoted_name_has_the_span_inside_its_quotes() -> None:
    text = f'.lib "tt"\n{_P}.endl "tt"\n'
    (section,) = _sections(_library(text, _NG))
    assert section.name == "tt"
    assert section.name_span.start == text.index('"tt"') + 1
    assert section.end_name is not None
    assert section.end_name.name == "tt"


_STRAY = "this `.endl` closes no section"
_UNCLOSED = "this line opens a section, and no `.endl` closes it before the next section"
_UNTERMINATED_SUBCKT = "unterminated"
_IN_SUBCKT = "a section cannot stand in a subcircuit definition"

# (id, text, the dialects, line, column, the start of the reason). A column of 0 is not checked.
_REFUSED: list[tuple[str, str, tuple[Dialect, ...], int, int, str]] = [
    ("two names after endl", f".lib tt\n{_P}.endl tt foo\n", _ALL, 3, 10, ""),
    ("quoted name", f'.lib "tt"\n{_P}.endl tt\n', (_LT,), 3, 1, _STRAY),
    ("quoted name", f'.lib "tt"\n{_P}.endl tt\n', (_XYCE,), 3, 7, "`.endl tt` closes"),
    ("quoted names", f'.lib "tt"\n{_P}.endl "tt"\n', (_LT,), 3, 1, _STRAY),
    ("quoted close", f'.lib tt\n{_P}.endl "tt"\n', (_XYCE,), 3, 7, '`.endl "tt"` closes'),
    ("endl without a name", f".lib tt\n{_P}.endl\n", (_XYCE,), 3, 1, "`.endl` without a name"),
    ("endl with another name", f".lib tt\n{_P}.endl ff\n", (_XYCE,), 3, 7, "`.endl ff` closes"),
    ("$ after the opening name", f".lib tt $ c\n{_P}.endl tt\n", (_XYCE,), 3, 1, _STRAY),
    ("$ after endl", f".lib tt\n{_P}.endl tt $ c\n", (_XYCE,), 3, 10, "`$` does not begin"),
    ("name on a + line", f".lib\n+ tt\n{_P}.endl tt\n", (_NG, _LT), 2, 1, ""),
    ("a comment then a lone +", _around(f"* c\n+\n{_P}"), (_NG, _LT), 3, 1, ""),
    ("+ first", _around(f"+ {_P}"), (_NG, _LT), 2, 3, ""),
    ("+ first", _around(f"+ {_P}"), (_XYCE,), 3, 1, _STRAY),
    ("unclosed", f".lib tt\n{_P}", (_NG,), 1, 1, _UNCLOSED),
    ("unclosed", f".lib tt\n{_P}", (_XYCE,), 1, 1, "unterminated `.LIB` block"),
    ("unclosed, then another", f".lib ss\n{_P}{_around(_P)}", (_NG, _LT), 1, 1, _UNCLOSED),
    (
        "unclosed, then another",
        f".lib ss\n{_P}{_around(_P)}",
        (_XYCE,),
        1,
        1,
        "unterminated `.LIB` block",
    ),
    ("nested", f".lib ss\n{_around(_P)}.endl ss\n", (_NG, _LT), 1, 1, _UNCLOSED),
    (
        "nested",
        f".lib ss\n{_around(_P)}.endl ss\n",
        (_XYCE,),
        2,
        6,
        "a section cannot stand in another section",
    ),
    ("stray before", f".endl x\n{_around(_P)}", (_NG, _LT), 1, 1, _STRAY),
    ("stray before", f".endl x\n{_around(_P)}", (_XYCE,), 1, 1, _STRAY),
    ("stray after", f"{_around(_P)}.endl\n", (_NG, _LT), 4, 1, _STRAY),
    ("stray after", f"{_around(_P)}.endl\n", (_XYCE,), 4, 1, _STRAY),
    (
        "subckt across",
        ".lib tt\n.subckt s a\nR1 a 0 1k\n.endl tt\n.ends\n",
        _ALL,
        2,
        1,
        _UNTERMINATED_SUBCKT,
    ),
    ("in a subckt", f".subckt s a\n{_around(_P)}.ends\n", _ALL, 2, 6, _IN_SUBCKT),
    ("file before", f".lib m.lib\n{_around(_P)}", (_NG, _LT), 1, 1, _UNCLOSED),
    ("file before", f".lib m.lib\n{_around(_P)}", (_XYCE,), 1, 1, "unterminated `.LIB` block"),
    ("quoted file before", f'.lib "m.lib"\n{_around(_P)}', (_NG,), 1, 1, _UNCLOSED),
    ("file after", f"{_around(_P)}.lib m.lib\n", (_NG, _LT), 4, 1, _UNCLOSED),
    ("section without endl after one", f"{_around(_P)}.lib ff\n{_P}", (_LT,), 4, 1, _UNCLOSED),
    (
        "lib in a subcircuit after a section",
        f"{_around(_P)}.subckt w a\n.lib ff\n.ends\n",
        (_LT,),
        5,
        1,
        _UNCLOSED,
    ),
    ("sign glued to the name", f".lib tt;c\n{_P}.endl\n", (_NG,), 1, 8, "ngspice reads `tt;c`"),
    ("sign glued to the name", f".lib tt;c\n{_P}.endl\n", (_LT,), 1, 8, "LTspice reads `tt;c`"),
    ("$ glued to the name", f".lib tt$c\n{_P}.endl\n", (_NG,), 1, 8, "ngspice reads `tt$c`"),
    ("$ glued to the closing name", f".lib tt\n{_P}.endl tt$c\n", (_LT,), 3, 9, ""),
    ("$ glued to .endl", f".lib tt\n{_P}.endl$c\n", (_LT,), 3, 6, ""),
    ("file after", f"{_around(_P)}.lib m.lib\n", (_XYCE,), 4, 12, ""),
    ("end in a section", _around(f"{_P}.end\n"), _ALL, 3, 1, "`.end` cannot stand in a section"),
    ("control", _around(".control\nrun\n.endc\n"), (_LT, _XYCE), 2, 1, "`.control` is not"),
    ("if", _around(f".if (1)\n{_P}.endif\n"), (_LT, _XYCE), 2, 1, "`.if` is not"),
    ("one quoted field", _around('.lib "f.lib"\n'), (_NG,), 1, 1, _UNCLOSED),
    ("one quoted field", _around('.lib "f.lib"\n'), (_XYCE,), 1, 1, "unterminated `.LIB` block"),
    ("; line", _around("; c\n"), (_NG,), 2, 1, ""),
    ("$ line", _around("$ c\n"), (_NG, _LT), 2, 1, ""),
    ("$ line", _around("$ c\n"), (_XYCE,), 2, 1, "`$` does not begin a comment"),
    ("# line", _around("# c\n"), _ALL, 2, 1, ""),
    ("protect", _around(".protect\n"), (_LT, _XYCE), 2, 1, "`.protect` is not"),
    ("prot", _around(".prot\n"), (_LT, _XYCE), 2, 1, "`.prot` is not"),
    ("alter", _around(".alter\n"), (_LT, _XYCE), 2, 1, "`.alter` is not"),
    ("data", _around(".data d x\n+ 1\n.enddata\n"), (_LT,), 2, 1, "`.data` is not"),
    ("unknown", _around(".foo\n"), (_LT, _XYCE), 2, 1, "`.foo` is not"),
]


@pytest.mark.parametrize("strict", [True, False], ids=["strict", "relaxed"])
@pytest.mark.parametrize(
    ("text", "dialect", "line", "column", "reason"),
    [
        pytest.param(t, d, line, column, reason, id=f"{name}-{d.value}")
        for name, t, dialects, line, column, reason in _REFUSED
        for d in dialects
    ],
)
def test_what_a_section_refuses(
    text: str, dialect: Dialect, line: int, column: int, reason: str, strict: bool
) -> None:
    with pytest.raises((ParseError, UnsupportedConstruct)) as caught:
        _library(text, dialect, strict)
    error = caught.value
    assert error.line == line, str(error)
    if column:
        assert error.column == column, str(error)
    if reason:
        assert error.reason is not None and error.reason.startswith(reason), str(error)
    assert "UNCLOSED_LIB_KW" not in str(error)
    assert "LIB_BLOCK_KW" not in str(error)


@pytest.mark.parametrize("dialect", _DIALECTS, ids=lambda dialect: dialect.value)
def test_a_netlist_keeps_a_section_opaque(dialect: Dialect) -> None:
    text = f"t\n{_around(_P)}.op\n.end\n"
    result = parse_as(SourceText(text), ReadMode(dialect))
    assert "OpaqueBlock<lib>" in _shapes(result)


def _shifted(items: tuple[object, ...], shift: int) -> str:
    return re.sub(r"(start|end)=(\d+)", lambda m: f"{m[1]}={int(m[2]) - shift}", repr(tuple(items)))


def _corpus_netlists() -> list[tuple[Path, Dialect, bool]]:
    found: list[tuple[Path, Dialect, bool]] = []
    for dialect in _DIALECTS:
        root = CORPUS / dialect.value
        found += [(path, dialect, True) for path in accept_files(root)]
        found += [(path, dialect, False) for path in non_strict_files(root)]
    return found


# A `.lib` with one unquoted field, which LTspice stops on before a section.
_LT_FILE = re.compile(
    r"^[ \t]*\.lib[ \t]+(?![\"'])[^ \t\r\n;$]+[ \t]*(?:[;$][^\r\n]*)?\r?$", re.I | re.M
)


@pytest.mark.parametrize(
    ("path", "dialect", "strict"),
    [
        pytest.param(p, d, s, id=f"{d.value}-{p.parent.name}-{p.name}")
        for p, d, s in _corpus_netlists()
    ],
)
def test_a_netlist_wrapped_in_a_section_has_the_items_of_the_library(
    path: Path, dialect: Dialect, strict: bool
) -> None:
    source = SourceText.read(path)
    rkm = dialect is _NG
    netlist = parse_as(source, ReadMode(dialect, rkm, strict))
    head = netlist.items[0].span.end
    end = next((i.span.start for i in netlist.items if type(i).__name__ == "End"), len(source.text))
    body = source.text[head:end]
    if body and not body.endswith("\n"):
        body += "\n"
    if "OpaqueBlock(kind='lib'" in repr(netlist.items):
        pytest.skip("the file has a section of its own")
    library = _library(body, dialect, strict, rkm)
    opening = ".lib aa\n.endl aa\n.lib tt\n"
    wrapped = f"{opening}{body}.endl tt\n.lib zz\n.endl zz\n"
    if dialect is _LT and _LT_FILE.search(body):
        with pytest.raises(ParseError, match="no `.endl` closes it before the next section"):
            _library(wrapped, dialect, strict, rkm)
        return
    result = _library(wrapped, dialect, strict, rkm)
    _assert_tiled(result, wrapped)
    first, middle, last = _sections(result)
    assert (first.name, middle.name, last.name) == ("aa", "tt", "zz")
    assert first.body == last.body == ()
    assert _shifted(middle.body, len(opening)) == _shifted(library.items, 0)


def test_library_call_is_not_a_section() -> None:
    (section,) = _sections(_library(_around('.lib "f.lib" ff\n'), _XYCE))
    assert isinstance(section.body[0], LibCall)
