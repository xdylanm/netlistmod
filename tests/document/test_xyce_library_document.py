"""The document of a xyce library file (decision 0043)."""

from __future__ import annotations

import pytest

from netlistmod import DiagnosticCode, Library, Netlist
from netlistmod.dialects import _XYCE

C = DiagnosticCode
_ELSEWHERE = (
    "it may be {done} in the netlist that includes this library, or in another file or an opaque "
    "block, which is not read"
)


def _found(document: Library | Netlist) -> list[tuple[DiagnosticCode, str, str]]:
    return [(d.code, d.severity, document.slice(d.span)) for d in document.diagnostics]


def _library(text: str, **options: bool) -> Library:
    return Library.from_text(text, dialect=_XYCE, **options)


def _netlist(body: str) -> Netlist:
    return Netlist.from_text(f"title\n{body}.END\n", dialect=_XYCE)


@pytest.mark.parametrize(
    ("text", "code", "word", "done"),
    [
        ("D1 a 0 dm\n", C.UNRESOLVED_MODEL, "dm", "defined"),
        (".subckt s a\nD1 a 0 dm\n.ends\n", C.UNRESOLVED_MODEL, "dm", "defined"),
        ("X1 a b nope\n", C.UNRESOLVED_SUBCKT, "nope", "defined"),
        ("R1 a 0 {r}\n", C.UNRESOLVED_PARAM, "r", "defined"),
        ("F1 a 0 V1 1\n", C.UNRESOLVED_ELEMENT, "V1", "defined"),
        ("B1 a 0 V={V(zz)}\n", C.UNRESOLVED_NODE, "zz", "defined"),
        (".ic V(zz)=1\n", C.UNRESOLVED_NODE, "zz", "connected"),
    ],
    ids=["model", "model in a body", "subckt", "param", "element", "node", "condition"],
)
def test_a_name_the_including_netlist_may_define_is_information(
    text: str, code: DiagnosticCode, word: str, done: str
) -> None:
    library = _library(text)
    assert _found(library) == [(code, "info", word)]
    assert library.diagnostics[0].message.endswith(_ELSEWHERE.format(done=done))
    assert _found(_netlist(text)) == [(code, "warning", word)]


@pytest.mark.parametrize(
    ("text", "code", "word"),
    [
        (".subckt s a\nF1 a 0 V1 1\n.ends\n", C.UNRESOLVED_ELEMENT, "V1"),
        (".subckt s a\nB1 a 0 V={V(zz)}\n.ends\n", C.UNRESOLVED_NODE, "zz"),
        (".subckt s a\n.ic V(zz)=1\n.ends\n", C.UNRESOLVED_NODE, "zz"),
    ],
    ids=["element", "node", "condition"],
)
def test_a_name_looked_up_only_in_a_body_stays_a_warning(
    text: str, code: DiagnosticCode, word: str
) -> None:
    library = _library(text)
    assert _found(library) == [(code, "warning", word)]
    assert _found(library) == _found(_netlist(text))


def test_a_missing_instance_parameter_at_the_top_level_is_information() -> None:
    text = ".subckt s p q\nR1 p q {r}\n.ends\nX1 a 0 s\n"
    severities = {d.code: d.severity for d in _library(text).diagnostics}
    assert severities[C.MISSING_INSTANCE_PARAM] == "info"
    assert {d.code: d.severity for d in _netlist(text).diagnostics}[
        C.MISSING_INSTANCE_PARAM
    ] == "warning"


def test_a_measure_without_an_analysis_is_no_finding() -> None:
    text = ".measure tran x max v(a)\n"
    assert _library(text).diagnostics == ()
    assert [d.code for d in _netlist(text).diagnostics] == [C.MEASURE_MODE_MISMATCH]


def test_a_measure_that_disagrees_with_the_librarys_analysis_is_reported() -> None:
    library = _library(".ac dec 5 1 1k\n.measure tran x max v(a)\n")
    assert C.MEASURE_MODE_MISMATCH in [d.code for d in library.diagnostics]


@pytest.mark.parametrize("strict", [True, False], ids=["strict", "relaxed"])
def test_a_missing_end_is_not_a_non_strict_form(strict: bool) -> None:
    assert _library(".param r=1k\n", strict=strict).diagnostics == ()


@pytest.mark.parametrize(
    "text",
    [".title parts\n.param a=1\n", ".param a=1\n.title parts\n", ".title\n"],
    ids=["first", "later", "no text"],
)
def test_title_is_ignored_with_a_warning(text: str) -> None:
    library = _library(text)
    (finding,) = library.diagnostics
    assert (finding.code, finding.severity) == (C.TITLE_IGNORED, "warning")
    assert finding.message == (
        "Xyce 7.10 does not know `.title`: it ignores this line, with a warning"
    )
    assert library.slice(finding.span) == ".title"


@pytest.mark.parametrize("command", [".model dm D", ".subckt s a", ".param a=1"])
def test_a_command_on_line_1_of_a_netlist_is_reported(command: str) -> None:
    netlist = Netlist.from_text(f"{command}\n.END\n", dialect=_XYCE)
    name = command.split()[0]
    assert _found(netlist) == [(C.TITLE_LOOKS_LIKE_STATEMENT, "warning", name)]
