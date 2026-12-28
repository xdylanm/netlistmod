"""Editing a library file (M25; decision 0043).

Each test names its dialect, all three, so the module runs once: under the ngspice run of this
folder's fixture.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from netlistmod import (
    Dialect,
    EditError,
    Library,
    Netlist,
    Placement,
    TopologyError,
    TopologyViolation,
)
from netlistmod.edit.plan import Edit, EditPlan
from netlistmod.source import Span
from tests.support.dialect_runs import ALL_DIALECTS
from tests.support.dialects import ngspice_only

pytestmark = ngspice_only

CORPUS = Path(__file__).parents[1] / "corpus"
_dialects = pytest.mark.parametrize("dialect", ALL_DIALECTS, ids=lambda dialect: dialect.value)
_newlines = pytest.mark.parametrize("newline", ["\n", "\r\n"], ids=["lf", "crlf"])


def _library(text: str, dialect: Dialect, **options: bool) -> Library:
    return Library.from_text(text, dialect=dialect, **options)


def _end(dialect: Dialect, name: str) -> str:
    """The `.endl` line of section ``name``: xyce must name it."""
    return f".endl {name}" if dialect is Dialect.XYCE else ".endl"


# The table of m25-tasks.md 4.7: (id, the library, after `.include "f"` and `.op` are added).
_ADDITIONS = [
    ("empty", "", '.include "f"\n.op\n'),
    ("blanks", "  ", '.include "f"\n  \n.op\n'),
    ("comment", "* c", '.include "f"\n* c\n.op\n'),
    ("comment and end", "* c\n.end\n", '.include "f"\n* c\n.op\n.end\n'),
    ("end alone", ".end", '.include "f"\n.op\n.end'),
]


@_newlines
@_dialects
@pytest.mark.parametrize(
    ("text", "expected"), [c[1:] for c in _ADDITIONS], ids=[c[0] for c in _ADDITIONS]
)
def test_an_include_and_a_directive_are_added(
    text: str, expected: str, dialect: Dialect, newline: str
) -> None:
    if "\n" not in text:
        # Nothing shows the line end of such a file, so the new lines end with LF.
        newline = "\n"
    library = _library(text.replace("\n", newline), dialect)
    for edited in (
        library.add_include("f").directives.add(".op"),
        library.directives.add(".op").add_include("f"),
    ):
        assert edited.text == expected.replace("\n", newline)
        assert isinstance(edited, Library)


@_newlines
@_dialects
def test_a_parameter_goes_after_the_last_one(dialect: Dialect, newline: str) -> None:
    library = _library(f".param p=1{newline}.param q=2", dialect)
    edited = library.params.set("r", "3")
    assert edited.text == f".param p=1{newline}.param q=2{newline}.param r=3{newline}"


@_dialects
def test_the_first_parameter_goes_to_the_start_of_the_file(dialect: Dialect) -> None:
    text = ".model D1 D(Is=1e-14)\r\n.subckt s a\r\nR1 a 0 1k\r\n.ends\r\n"
    edited = _library(text, dialect).params.set("p", "1")
    assert edited.text == ".param p=1\r\n" + text


_PLACED = "* head\n.param a=1\n.model dm D(is=1e-14)\n.param b=2\n.subckt s p\nR1 p 0 1k\n.ends"


@_dialects
def test_every_placement(dialect: Dialect) -> None:
    library = _library(_PLACED, dialect)
    add = library.directives.add
    lines = library.lines
    assert add(".op", placement=Placement.AFTER_TITLE).text == ".op\n" + _PLACED
    after_param = add(".op", placement=Placement.AFTER_LAST_PARAM).text
    assert after_param == _PLACED.replace(".param b=2\n", ".param b=2\n.op\n")
    assert add(".op").text == _PLACED + "\n.op\n"  # BEFORE_END: the end of the file
    assert add(".op", placement=Placement.before(lines[0])).text == ".op\n" + _PLACED
    assert add(".op", placement=Placement.after(lines[0])).text == _PLACED.replace(
        "* head\n", "* head\n.op\n"
    )
    last = list(lines)[-1]
    assert add(".op", placement=Placement.after(last)).text == _PLACED + "\n.op\n"
    assert library.add_include("f").text == '.include "f"\n' + _PLACED


@_dialects
def test_after_last_param_without_a_param_is_the_start(dialect: Dialect) -> None:
    library = _library("* c\n.model dm D\n", dialect)
    edited = library.directives.add(".op", placement=Placement.AFTER_LAST_PARAM)
    assert edited.text == ".op\n* c\n.model dm D\n"


@_dialects
def test_before_end_is_before_the_end_line(dialect: Dialect) -> None:
    edited = _library(".param a=1\n.end\n", dialect).directives.add(".op")
    assert edited.text == ".param a=1\n.op\n.end\n"


@_dialects
def test_nothing_goes_after_end(dialect: Dialect) -> None:
    library = _library(".param a=1\n.end\n", dialect)
    with pytest.raises(EditError, match=r"cannot insert after `\.end`: the library ends there"):
        library.directives.add(".op", placement=Placement.after(library.lines[-1]))


@_dialects
def test_every_operation_returns_a_library(dialect: Dialect) -> None:
    library = _library(
        ".param a=1\n.model dm D(is=1e-14)\n.subckt s p\nR1 p 0 1k\n.ends\n", dialect
    )
    results = [
        library.set_value("R1", "2k", scope=("s",), in_definition=True),
        library.set_param("R1", "m", "2", scope=("s",), in_definition=True),
        library.params.set("a", "2"),
        library.set_model_param("dm", "is", "2e-14"),
        library.add_model_statement("dn", "D", {"is": "1e-15"}),
        library.remove_model_statement("dm"),
        library.remove_param_statement("a"),
        library.add_include("f"),
        library.directives.add(".op"),
        library.directives.set(".tran 1u 1m"),
        library.apply(EditPlan()),
        library.apply([Edit(Span(9, 10), "3", "a")]),
        library.to_strict(),
    ]
    for edited in results:
        assert type(edited) is Library
        assert edited.baseline == library.baseline
        assert not isinstance(edited, Netlist)


@_dialects
def test_a_batch_applies_to_a_library(dialect: Dialect) -> None:
    """parts.lib to edited_parts.lib, the golden result written by hand."""
    folder = CORPUS / dialect.value / "library_files"
    library = Library.load(folder / "parts.lib", dialect=dialect)
    with library.batch() as batch:
        batch.params.set("rload", "1k")
        batch.params.set("extra", "5")
        batch.set_model_param("dsmall", "n", "2")
        batch.set_value("R2", "4k", scope=("pair",), in_definition=True)
        batch.directives.add(".op")
    assert type(batch.result) is Library
    assert batch.result.to_bytes() == (folder / "edited_parts.lib").read_bytes()


@_dialects
def test_to_strict_adds_no_end(dialect: Dialect) -> None:
    library = _library(".param a=1", dialect, strict=False)
    strict = library.to_strict()
    assert type(strict) is Library and strict.strict
    assert strict.text == ".param a=1"


@pytest.mark.parametrize("dialect", [Dialect.NGSPICE, Dialect.LTSPICE], ids=["ngspice", "ltspice"])
def test_to_strict_adds_parentheses_and_no_end(dialect: Dialect) -> None:
    library = _library("V1 a 0 SIN 0 1 1k", dialect, strict=False)
    strict = library.to_strict()
    assert type(strict) is Library and strict.strict
    assert strict.text == "V1 a 0 SIN(0 1 1k)"


@_dialects
def test_load_edit_and_save_keep_the_other_bytes(dialect: Dialect, tmp_path: Path) -> None:
    path = tmp_path / "parts.lib"
    path.write_bytes(b"\xef\xbb\xbf* c\r\n.param a=1\r\n\r\n.model dm D(is=1e-14)")
    library = Library.load(path, dialect=dialect)
    library.params.set("a", "2").save()
    assert path.read_bytes() == b"\xef\xbb\xbf* c\r\n.param a=2\r\n\r\n.model dm D(is=1e-14)"


@_dialects
def test_save_without_a_path(dialect: Dialect) -> None:
    with pytest.raises(EditError, match="this library was not loaded from a file"):
        _library(".param a=1\n", dialect).save()


@_dialects
def test_an_edit_that_does_not_parse_names_the_library(dialect: Dialect) -> None:
    library = _library(".param a=1\n", dialect)
    with pytest.raises(EditError, match="does not parse as a library line"):
        library.directives.add(".model")
    with pytest.raises(EditError, match="the edited library does not parse"):
        library.apply([Edit(Span(0, 0), ".model\n", "junk")])


@_dialects
def test_topology_is_read_only(dialect: Dialect) -> None:
    with pytest.raises(TopologyError):
        _library("* c\n", dialect).directives.add("R1 a 0 1k")


@_dialects
def test_a_section_is_replaced_or_removed_whole(dialect: Dialect) -> None:
    head = "* two corners\n"
    tt = f".lib tt\n.param r=1k\n{_end(dialect, 'tt')}\n"
    ff = f".lib ff\n.param r=2k\n{_end(dialect, 'ff')}\n"
    library = _library(head + tt + ff, dialect)
    assert [type(item).__name__ for item in library.parse_result.items] == [
        "CommentLine",
        "LibSection",
        "LibSection",
    ]
    new = [".lib tt", ".param r=3k", _end(dialect, "tt")]
    replaced = library.directives.replace(library.lines[1], new)
    assert replaced.text == head + "".join(line + "\n" for line in new) + ff
    assert library.directives.remove(library.lines[1]).text == head + ff
    assert library.directives.remove(library.lines[2]).text == head + tt
    cut = library.text.index(".lib tt")
    with pytest.raises(TopologyViolation):
        library.apply([Edit(Span(cut + 5, cut + 7), "xx", "into a section")])


@_dialects
def test_removing_the_only_line_leaves_a_library_to_edit(dialect: Dialect) -> None:
    library = _library(".op\n", dialect)
    empty = library.directives.remove(library.lines[0])
    assert type(empty) is Library and empty.text == ""
    assert empty.params.set("a", "1").text == ".param a=1\n"


@_dialects
def test_a_netlist_is_not_a_library(dialect: Dialect) -> None:
    netlist = Netlist.from_text("t\n.param a=1\n.end\n", dialect=dialect)
    assert not isinstance(netlist, Library)
    assert type(netlist.params.set("a", "2")) is Netlist
