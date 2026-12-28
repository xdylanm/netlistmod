"""The types of `Library`, `Netlist` and `Batch` (decision 0043 item 1), and of a `Section` and
its batch (decision 0044).

``mypy --strict`` checks this file: each ``assert_type`` is a check there. The tests run the same
calls, so that the types are those of what is built.
"""

from __future__ import annotations

from typing import assert_type

from netlistmod import Batch, Dialect, Library, LibraryBatch, Netlist, SectionBatch

_TEXT = ".param a=1\n.model dm D(is=1e-14)\n.subckt s p\nR1 p 0 1k\n.ends\n"


def test_every_edit_of_a_library_is_a_library() -> None:
    library = Library.from_text(_TEXT, dialect=Dialect.NGSPICE)
    assert_type(library, Library)
    assert_type(library.params.set("a", "2"), Library)
    assert_type(library.directives.add(".op"), Library)
    assert_type(library.set_value("R1", "2k", scope=("s",), in_definition=True), Library)
    assert_type(library.to_strict(), Library)
    with library.batch() as batch:
        batch.params.set("a", "3")
    assert_type(batch.result, Library)
    assert type(batch.result) is Library


_SECTIONS = ".lib tt\n.param a=1\nR1 p 0 1k\n.endl tt\n"


def test_every_edit_of_a_section_is_a_library() -> None:
    library = Library.from_text(_SECTIONS, dialect=Dialect.NGSPICE)
    section = library.section("tt")
    assert_type(section.params.set("a", "2"), Library)
    assert_type(section.directives.add(".op"), Library)
    assert_type(section.set_value("R1", "2k"), Library)
    batched = library.batch()
    assert_type(batched, LibraryBatch)
    with library.batch() as batch:
        assert_type(batch, LibraryBatch)
        part = batch.section("tt")
        assert_type(part, SectionBatch)
        assert_type(part.set_value("R1", "3k"), None)
        assert_type(part.params.set("a", "3"), None)
    assert_type(batch.result, Library)
    assert type(batch.result) is Library


def _result(batch: Batch) -> Netlist:
    # A `Batch` without a type argument is one on a netlist.
    return batch.result


def test_every_edit_of_a_netlist_is_still_a_netlist() -> None:
    netlist = Netlist.from_text("t\nR1 a 0 1k\n.end\n", dialect=Dialect.NGSPICE)
    assert_type(netlist.params.set("a", "2"), Netlist)
    assert_type(netlist.directives.add(".op"), Netlist)
    with netlist.batch() as batch:
        batch.set_value("R1", "2k")
    assert_type(batch.result, Netlist)
    assert type(_result(batch)) is Netlist
