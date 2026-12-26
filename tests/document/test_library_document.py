"""The document of a library file (decision 0043): diagnostics, and what a `Library` is.

The top level of a library is completed by the netlist that includes it. These run on ngspice and
LTspice; test_xyce_library_document.py runs them on xyce, with xyce's own findings.
"""

from __future__ import annotations

import pytest

from netlistmod import Diagnostic, DiagnosticCode, Dialect, Library, Netlist
from tests.support.dialects import current_dialect

C = DiagnosticCode
_ELSEWHERE = (
    "; it may be defined in the netlist that includes this library, or in another file or an "
    "opaque block, which is not read"
)


def _found(document: Library | Netlist) -> list[tuple[DiagnosticCode, str, str]]:
    return [(d.code, d.severity, document.slice(d.span)) for d in document.diagnostics]


def _library(text: str, **options: bool) -> Library:
    return Library.from_text(text, dialect=current_dialect(), **options)


def _netlist(body: str) -> Netlist:
    return Netlist.from_text(f"title\n{body}.end\n", dialect=current_dialect())


# (id, text, code, the word under the finding): names looked up through the top level.
_TOP = [
    ("model", "D1 a 0 dm\n", C.UNRESOLVED_MODEL, "dm"),
    ("model in a body", ".subckt s a\nD1 a 0 dm\n.ends\n", C.UNRESOLVED_MODEL, "dm"),
    ("subckt", "X1 a b nope\n", C.UNRESOLVED_SUBCKT, "nope"),
    ("param", "R1 a 0 {r}\n", C.UNRESOLVED_PARAM, "r"),
    ("param in a body", ".subckt s a\nR1 a 0 {r}\n.ends\n", C.UNRESOLVED_PARAM, "r"),
    ("element", "F1 a 0 V1 1\n", C.UNRESOLVED_ELEMENT, "V1"),
]


@pytest.mark.parametrize(("text", "code", "word"), [c[1:] for c in _TOP], ids=[c[0] for c in _TOP])
def test_a_name_the_including_netlist_may_define_is_information(
    text: str, code: DiagnosticCode, word: str
) -> None:
    library = _library(text)
    assert _found(library) == [(code, "info", word)]
    (finding,) = library.diagnostics
    assert finding.message.endswith(_ELSEWHERE)
    # In a netlist the same is a warning.
    assert _found(_netlist(text)) == [(code, "warning", word)]


def test_an_element_looked_up_only_in_a_body_stays_a_warning() -> None:
    text = ".subckt s a\nF1 a 0 V1 1\n.ends\n"
    library = _library(text)
    assert _found(library) == [(C.UNRESOLVED_ELEMENT, "warning", "V1")]
    assert _found(library) == _found(_netlist(text))


def test_a_complete_library_has_no_findings() -> None:
    text = ".param r=1k\n.model dm D(is=1e-14)\n.subckt s a\nR1 a 0 {r}\nD1 a 0 dm\n.ends\n"
    assert _library(text).diagnostics == ()


@pytest.mark.parametrize("strict", [True, False], ids=["strict", "relaxed"])
def test_a_missing_end_is_not_a_non_strict_form(strict: bool) -> None:
    assert _library(".param r=1k\n", strict=strict).diagnostics == ()


def test_each_function_without_parentheses_is_a_non_strict_form() -> None:
    library = _library("V1 a 0 SIN 0 1 1k\nV2 b 0 PULSE 0 1\n", strict=False)
    assert [(d.code, d.severity) for d in library.diagnostics] == [
        (C.NON_STRICT_SYNTAX, "warning"),
        (C.NON_STRICT_SYNTAX, "warning"),
    ]


@pytest.mark.parametrize("text", [".title x\n", ".param a=1\n.title x\n", ".title\n"])
def test_title_is_read_in_a_library(text: str) -> None:
    assert not [d for d in _library(text).diagnostics if d.code is C.TITLE_IGNORED]


def test_the_title_warning_is_a_netlists() -> None:
    library = _library(".model dm D(is=1e-14)\n")
    assert library.diagnostics == ()
    assert [type(item).__name__ for item in library.parse_result.items] == ["ModelStatement"]


def test_a_library_is_not_a_netlist() -> None:
    library = _library(".param r=1k\n")
    netlist = _netlist("R1 a 0 1k\n")
    assert not isinstance(library, Netlist)
    assert not isinstance(netlist, Library)
    assert repr(library) == f"Library({current_dialect().value}, 1 lines)"
    assert repr(netlist).startswith("Netlist(")
    assert library != _library(".param r=1k\n")
    assert library == library  # equality is identity


def test_an_empty_library() -> None:
    library = _library("")
    assert library.diagnostics == ()
    assert library.lines.find_all(Diagnostic) == ()
    assert library.text == ""


@pytest.mark.parametrize("strict", [True, False])
def test_a_library_carries_how_it_was_read(strict: bool) -> None:
    library = _library(".param r=1k\n", strict=strict)
    assert (library.dialect, library.strict, library.rkm) == (current_dialect(), strict, False)
    if current_dialect() is Dialect.NGSPICE:
        assert _library("R1 a 0 1k0\n", rkm=True).rkm
