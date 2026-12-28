"""The sections of a `Library` in the document layer (decision 0044): what belongs to the library
and what to a section, the findings, and the queries of a section.

Each test names its dialect, all three, so the module runs once: under the ngspice run of this
folder's fixture.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from netlistmod import (
    DiagnosticCode,
    Dialect,
    Library,
    LibSection,
    Netlist,
    ParseError,
    Section,
    SourceText,
)
from netlistmod.grammar.mode import ReadMode
from netlistmod.model.transform import parse_as
from tests.support.corpus import accept_files, non_strict_files
from tests.support.dialect_runs import ALL_DIALECTS
from tests.support.dialects import ngspice_only

pytestmark = ngspice_only

C = DiagnosticCode
CORPUS = Path(__file__).parents[1] / "corpus"
_XYCE = Dialect("xyce")
_dialects = pytest.mark.parametrize("dialect", ALL_DIALECTS, ids=lambda dialect: dialect.value)


def _library(text: str, dialect: Dialect, **options: bool) -> Library:
    return Library.from_text(text, dialect=dialect, **options)


def _end(dialect: Dialect, name: str) -> str:
    """The `.endl` line of section ``name``: xyce must name it."""
    return f".endl {name}" if dialect is _XYCE else ".endl"


def _section(dialect: Dialect, name: str, body: str) -> str:
    return f".lib {name}\n{body}{_end(dialect, name)}\n"


def _findings(document: Library | Section) -> list[tuple[DiagnosticCode, str, str]]:
    return [(d.code, d.severity, document.slice(d.span)) for d in document.diagnostics]


_BODY = (
    ".param rr=1k\n.model dm D(is=1e-14)\n.subckt load a b\nR1 a b {rr}\nD1 a b dm\n.ends\n"
    "R2 in out {rr}\nX1 in 0 load\n"
)


def _two(dialect: Dialect) -> Library:
    text = (
        "* top\n.param top=1\nR9 x y {top}\n"
        + _section(dialect, "ss", _BODY)
        + _section(dialect, "tt", ".param rr=2k\n")
    )
    return _library(text, dialect)


@_dialects
def test_the_library_covers_the_lines_outside_the_sections(dialect: Dialect) -> None:
    library = _two(dialect)
    assert [type(line.item).__name__ for line in library.lines] == [
        "CommentLine",
        "ParamStatement",
        "Resistor",
        "LibSection",
        "LibSection",
    ]
    assert all(line.body is None for line in library.lines)
    assert list(library.params) == ["top"]
    assert library.models == {} and library.subckts == {}
    assert [e.designator for e in library.elements(recursive=True)] == ["R9"]
    assert [scope.path for scope in library.scopes] == [()]
    assert sorted(net.name for net in library.nets()) == ["x", "y"]
    assert [r.name for r in library.references] == ["top"]
    assert library.signature() == _library("R9 x y 1k\n", dialect).signature()
    assert library.scope().describe() == "top level (outside the sections)"
    with pytest.raises(KeyError):
        library.element("R2")


@_dialects
def test_a_file_without_sections_has_the_name_top_level(dialect: Dialect) -> None:
    assert _library(".param a=1\n", dialect).scope().describe() == "top level"


@_dialects
def test_the_view_of_a_section(dialect: Dialect) -> None:
    library = _two(dialect)
    section = library.section("ss")
    assert section is library.section("SS")
    assert isinstance(section, Section)
    assert list(library.sections) == ["ss", "tt"]
    assert library.sections["tt"] == (library.section("tt"),)
    assert section.name == "ss"
    assert isinstance(section.item, LibSection)
    assert section.text == library.slice(section.item.span)
    assert section.text.startswith(".lib ss\n")
    assert section.source is library.source
    assert list(section.params) == ["rr"]
    assert list(section.models) == ["dm"] and list(section.subckts) == ["load"]
    assert [e.designator for e in section.elements()] == ["R2", "X1"]
    assert section.element("r1", scope=("load",)).designator == "R1"
    assert [s.path for s in section.scopes] == [(), ("load",)]
    assert section.scope().describe() == "section `ss`"
    assert section.scope(("load",)).describe() == "subcircuit `load` of section `ss`"
    assert {r.name for r in section.references} == {"rr", "dm", "load"}
    assert "R2" not in [e.designator for e in library.elements(recursive=True)]
    assert repr(section) == f"Section('ss', {dialect.value}, 5 lines)"
    for name in ("load", "from_text", "save", "to_bytes", "apply", "batch", "to_strict", "verify"):
        assert not hasattr(section, name)


@_dialects
def test_the_names_of_a_section_are_looked_up_in_it_alone(dialect: Dialect) -> None:
    text = (
        ".param p=1\n.model dm D(is=1e-14)\n"
        + _section(dialect, "a", ".param q=1\n")
        + _section(dialect, "tt", "R1 n 0 {p}\nR2 n 0 {q}\nD1 n 0 dm\n")
    )
    library = _library(text, dialect)
    found = _findings(library)
    assert found == [
        (C.UNRESOLVED_PARAM, "info", "p"),
        (C.UNRESOLVED_PARAM, "info", "q"),
        (C.UNRESOLVED_MODEL, "info", "dm"),
    ]
    assert _findings(library.section("tt")) == found
    assert library.section("a").diagnostics == ()
    assert library.references == ()
    assert [r.target for r in library.section("tt").references] == [None, None, None]


@_dialects
def test_an_unresolved_name_is_reported_once(dialect: Dialect) -> None:
    library = _library(_section(dialect, "tt", "R1 n 0 {nope}\n"), dialect)
    assert _findings(library) == [(C.UNRESOLVED_PARAM, "info", "nope")]


@_dialects
def test_the_end_of_an_unresolved_message(dialect: Dialect) -> None:
    text = "D1 a 0 dm\n" + _section(dialect, "tt", "D2 a 0 dn\n")
    outside, inside = _library(text, dialect).diagnostics
    assert outside.message.endswith(
        "; it may be defined in the netlist that includes this library, or in a section, "
        "another file or an opaque block, which is not read with it"
    )
    assert inside.message.endswith(
        "; it may be defined in the netlist that calls this section, or in another section, "
        "file or opaque block, which is not read with it"
    )
    assert (outside.line, outside.column, inside.line, inside.column) == (1, 8, 3, 8)


@_dialects
def test_two_sections_may_define_the_same_names(dialect: Dialect) -> None:
    text = _section(dialect, "ss", _BODY) + _section(dialect, "tt", _BODY)
    library = _library(text, dialect)
    assert [d.code for d in library.diagnostics if d.code is C.DUPLICATE_DEFINITION] == []
    assert library.section("ss").diagnostics == ()


@_dialects
def test_a_name_defined_twice_in_a_section_is_reported(dialect: Dialect) -> None:
    text = _section(dialect, "tt", ".model dm D(is=1)\n.model dm D(is=2)\n")
    library = _library(text, dialect)
    assert [d.code for d in library.section("tt").diagnostics] == [C.DUPLICATE_DEFINITION]


_REPEATS = {
    Dialect.NGSPICE: "ngspice reads only the first when a netlist calls it",
    Dialect.LTSPICE: (
        "LTspice reads every one when a netlist calls it, and stops on a name that two of them "
        "define"
    ),
    _XYCE: (
        "Xyce reads every one when a netlist calls it, and stops on a subcircuit that two of "
        "them define"
    ),
}


@_dialects
def test_a_section_name_used_twice(dialect: Dialect) -> None:
    library = _library(
        _section(dialect, "tt", ".param a=1\n") + _section(dialect, "TT", ".param a=2\n"),
        dialect,
    )
    (finding,) = library.diagnostics
    assert (finding.code, finding.severity) == (C.DUPLICATE_DEFINITION, "warning")
    assert finding.message == (
        f"section `TT` is defined again (line 1 has it); {_REPEATS[dialect]}, and an edit in "
        "either is refused"
    )
    assert (finding.line, finding.column) == (4, 6)
    assert library.section("tt").name == "tt"
    assert [part.name for part in library.sections["tt"]] == ["tt", "TT"]


@pytest.mark.parametrize("dialect", [Dialect.NGSPICE, Dialect.LTSPICE], ids=lambda d: d.value)
def test_endl_with_another_name(dialect: Dialect) -> None:
    library = _library(".lib tt\n.endl ff\n", dialect)
    (finding,) = library.diagnostics
    solver = "ngspice" if dialect is Dialect.NGSPICE else "LTspice"
    assert (finding.code, finding.severity) == (C.ENDL_NAME_MISMATCH, "info")
    assert finding.message == f"`.endl ff` closes section `tt`; {solver} does not check the name"
    assert (finding.line, finding.column) == (2, 7)
    assert library.section("tt").diagnostics == (finding,)


def test_xyce_refuses_another_name_on_endl() -> None:
    with pytest.raises(ParseError):
        _library(".lib tt\n.endl ff\n", _XYCE)


@_dialects
def test_no_section_is_a_key_error(dialect: Dialect) -> None:
    with pytest.raises(KeyError, match=r"no section 'zz' in this library; its sections are"):
        _two(dialect).section("zz")
    with pytest.raises(KeyError, match="it has none"):
        _library("", dialect).section("tt")


_GND = ".PREPROCESS REPLACEGROUND TRUE\nR1 a gnd 1k\n"


def test_replaceground_in_a_library_makes_gnd_no_ground_on_xyce() -> None:
    netlist = Netlist.from_text(f"t\n{_GND}.end\n", dialect=_XYCE)
    assert [net.name for net in netlist.nets()] == ["a", "0"]
    for library in (
        _library(_GND, _XYCE).nets(),
        _library(_section(_XYCE, "tt", _GND), _XYCE).section("tt").nets(),
    ):
        assert [net.name for net in library] == ["a", "gnd"]


@pytest.mark.parametrize("dialect", [Dialect.NGSPICE, Dialect.LTSPICE], ids=lambda d: d.value)
def test_non_strict_syntax_in_a_section(dialect: Dialect) -> None:
    library = _library(_section(dialect, "tt", "V1 a 0 SIN 0 1 1k\n"), dialect, strict=False)
    assert [d.code for d in library.diagnostics] == [C.NON_STRICT_SYNTAX]
    assert library.section("tt").diagnostics == library.diagnostics


def _shift(value: object, shift: int) -> str:
    return re.sub(r"(start|end)=(\d+)", lambda m: f"{m[1]}={int(m[2]) - shift}", repr(value))


def _plain(message: str) -> str:
    message = message.split("; it may be")[0].replace(" of section `tt`", "")
    message = re.sub(r"line \d+", "line N", message)
    message = message.replace("section `tt`", "top level")
    return message.replace("top level (outside the sections)", "top level")


def _compare(library: Library, section: Section, offset: int) -> None:
    """The queries of ``section`` are those of ``library``, whose text stands at ``offset``."""
    assert _shift([line.item for line in section.lines.walk()], offset) == _shift(
        [line.item for line in library.lines.walk()], 0
    )
    assert section.signature() == library.signature()
    assert [
        (r.kind, r.name, _shift(r.span, offset), r.scope, _shift(r.target, offset))
        for r in section.references
    ] == [
        (r.kind, r.name, _shift(r.span, 0), r.scope, _shift(r.target, 0))
        for r in library.references
    ]
    assert [
        (d.code, d.severity, _plain(d.message), _shift(d.span, offset)) for d in section.diagnostics
    ] == [(d.code, d.severity, _plain(d.message), _shift(d.span, 0)) for d in library.diagnostics]


def _corpus_netlists() -> list[tuple[Path, Dialect, bool]]:
    found: list[tuple[Path, Dialect, bool]] = []
    for dialect in ALL_DIALECTS:
        root = CORPUS / dialect.value
        found += [(path, dialect, True) for path in accept_files(root)]
        found += [(path, dialect, False) for path in non_strict_files(root)]
    return found


@pytest.mark.parametrize(
    ("path", "dialect", "strict"),
    [
        pytest.param(p, d, s, id=f"{d.value}-{p.parent.name}-{p.name}")
        for p, d, s in _corpus_netlists()
    ],
)
def test_a_section_reads_the_corpus_as_a_library_of_its_lines_does(
    path: Path, dialect: Dialect, strict: bool
) -> None:
    source = SourceText.read(path)
    rkm = dialect is Dialect.NGSPICE
    netlist = parse_as(source, ReadMode(dialect, rkm, strict))
    head = netlist.items[0].span.end
    end = next((i.span.start for i in netlist.items if type(i).__name__ == "End"), len(source.text))
    body = source.text[head:end]
    if body and not body.endswith("\n"):
        body += "\n"
    try:
        library = Library.from_text(body, dialect=dialect, rkm=rkm, strict=strict)
    except ParseError:
        pytest.skip("a library refuses these lines (test_library_files.py names them)")
    if library.sections:
        pytest.skip("the file has a section of its own")
    opening = ".lib tt\n"
    text = f"{_section(dialect, 'aa', '')}{opening}{body}{_end(dialect, 'tt')}\n"
    try:
        wrapped = Library.from_text(text, dialect=dialect, rkm=rkm, strict=strict)
    except ParseError:
        assert dialect is Dialect.LTSPICE  # an unquoted `.lib file` (test_library_sections.py)
        return
    offset = text.index(opening) + len(opening)
    _compare(library, wrapped.section("tt"), offset)
    assert wrapped.references == ()
    assert [d for d in wrapped.diagnostics if d not in wrapped.section("tt").diagnostics] == []
