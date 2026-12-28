"""Editing the sections of a library file (decision 0044).

Each test names its dialect, all three, so the module runs once: under the ngspice run of this
folder's fixture.
"""

from __future__ import annotations

import pickle
from collections.abc import Callable
from pathlib import Path
from typing import cast

import pytest

from netlistmod import (
    Dialect,
    DirectiveEditor,
    EditError,
    Library,
    Placement,
    Section,
    TopologyViolation,
)
from netlistmod.document.document import Document
from netlistmod.edit.plan import Edit, EditPlan
from netlistmod.source import Span
from tests.support.dialect_runs import ALL_DIALECTS
from tests.support.dialects import ngspice_only

pytestmark = ngspice_only

_XYCE = Dialect("xyce")
_dialects = pytest.mark.parametrize("dialect", ALL_DIALECTS, ids=lambda dialect: dialect.value)
_newlines = pytest.mark.parametrize("newline", ["\n", "\r\n"], ids=["lf", "crlf"])


def _library(text: str, dialect: Dialect, **options: bool) -> Library:
    return Library.from_text(text, dialect=dialect, **options)


def _section(dialect: Dialect, name: str, body: str) -> str:
    closing = f".endl {name}" if dialect is _XYCE else ".endl"
    return f".lib {name}\n{body}{closing}\n"


def _body(dialect: Dialect) -> str:
    """A section with a line for every edit operation, in the forms the dialect reads."""
    lines = [
        ".param rr=1k",
        ".model dm D(is=1e-14 n=1)",
        ".model dn D",
        ".model rm R",
        ".model sm SW(vt=1)",
        "R1 a b 1k",
        "C1 a b cm 1n",
        ".model cm C",
        "D1 a 0 dm",
        "B1 o 0 V=V(a)",
        "E1 o1 0 TABLE {V(a)} = (0,0) (1,1)",
        "E2 o2 0 POLY(1) a 0 0 1",
        "S1 a b c 0 sm ON",
        "V1 a 0 DC 1 AC 1 PULSE(0 1 1n)",
        "L1 a b 1u",
        "L2 c d 1u",
        "K1 L1 L2 0.9",
        ".subckt s p w=1",
        "R9 p 0 {w}",
        ".ends",
        "X1 a s w=2",
        "R2 a b rm 1k",
        ".model mm D",
        ".nodeset V(a)=0",
    ]
    if dialect is Dialect.LTSPICE:
        # No R or C model, and another table form.
        replaced = {
            "C1 a b cm 1n": "C1 a b 1n",
            "R2 a b rm 1k": "R2 a b 1k",
            "E1 o1 0 TABLE {V(a)} = (0,0) (1,1)": "E1 o1 0 a 0 table=(0 0, 1 1)",
        }
        lines = [
            replaced.get(line, line) for line in lines if line not in (".model rm R", ".model cm C")
        ]
    if dialect is _XYCE:
        replaced = {
            ".subckt s p w=1": ".subckt s p PARAMS: w=1",
            "X1 a s w=2": "X1 a s PARAMS: w=2",
        }
        lines = [replaced.get(line, line) for line in lines]
    return "".join(f"{line}\n" for line in lines)


Change = tuple[str, ...]


def _expected(body: str, change: Change) -> str:
    """``body`` after ``change``: ("line", old, new), ("drop", old), ("after", line, new),
    ("start", new) or ("end", new)."""
    lines = body.splitlines()
    kind = change[0]
    if kind == "start":
        lines.insert(0, change[1])
    elif kind == "end":
        lines.append(change[1])
    else:
        at = lines.index(change[1])
        if kind == "line":
            lines[at] = change[2]
        elif kind == "drop":
            del lines[at]
        else:
            lines.insert(at + 1, change[2])
    return "".join(f"{line}\n" for line in lines)


def _replace(section: Section) -> Library:
    return section.directives.replace(section.lines[-1], ".nodeset V(a)=1")


def _remove(section: Section) -> Library:
    return section.directives.remove(section.lines[-1])


# Operation name -> (the call, the change it makes). A ``None`` change is a refusal on LTspice.
_OPERATIONS: dict[str, tuple[Callable[[Section], Library], Change]] = {
    "set_value": (lambda s: s.set_value("R1", "2k"), ("line", "R1 a b 1k", "R1 a b 2k")),
    "set_formula": (lambda s: s.set_formula("R1", "rr"), ("line", "R1 a b 1k", "R1 a b {rr}")),
    "set_param": (
        lambda s: s.set_param("R1", "tc1", "1"),
        ("line", "R1 a b 1k", "R1 a b 1k tc1=1"),
    ),
    "set_model": (lambda s: s.set_model("D1", "dn"), ("line", "D1 a 0 dm", "D1 a 0 dn")),
    "set_expression": (
        lambda s: s.set_expression("B1", "V(a)*2"),
        ("line", "B1 o 0 V=V(a)", "B1 o 0 V=V(a)*2"),
    ),
    "set_table": (
        lambda s: s.set_table("E1", [("0", "0"), ("2", "2")]),
        ("line", "E1 o1 0 TABLE {V(a)} = (0,0) (1,1)", "E1 o1 0 TABLE {V(a)} = (0,0) (2,2)"),
    ),
    "set_poly_coefficients": (
        lambda s: s.set_poly_coefficients("E2", ["0", "2"]),
        ("line", "E2 o2 0 POLY(1) a 0 0 1", "E2 o2 0 POLY(1) a 0 0 2"),
    ),
    "set_switch_state": (
        lambda s: s.set_switch_state("S1", "off"),
        ("line", "S1 a b c 0 sm ON", "S1 a b c 0 sm off"),
    ),
    "remove_value": (lambda s: s.remove_value("R2"), ("line", "R2 a b rm 1k", "R2 a b rm")),
    "remove_model": (lambda s: s.remove_model("C1"), ("line", "C1 a b cm 1n", "C1 a b 1n")),
    "remove_param": (lambda s: s.remove_param("X1", "w"), ("line", "X1 a s w=2", "X1 a s")),
    "remove_model_param": (
        lambda s: s.remove_model_param("dm", "n"),
        ("line", ".model dm D(is=1e-14 n=1)", ".model dm D(is=1e-14)"),
    ),
    "set_dc": (
        lambda s: s.set_dc("V1", "2"),
        ("line", "V1 a 0 DC 1 AC 1 PULSE(0 1 1n)", "V1 a 0 DC 2 AC 1 PULSE(0 1 1n)"),
    ),
    "set_ac": (
        lambda s: s.set_ac("V1", "2"),
        ("line", "V1 a 0 DC 1 AC 1 PULSE(0 1 1n)", "V1 a 0 DC 1 AC 2 PULSE(0 1 1n)"),
    ),
    "set_stimulus": (
        lambda s: s.set_stimulus("V1", "PULSE(0 2 1n)"),
        ("line", "V1 a 0 DC 1 AC 1 PULSE(0 1 1n)", "V1 a 0 DC 1 AC 1 PULSE(0 2 1n)"),
    ),
    "set_stimulus_arg": (
        lambda s: s.set_stimulus_arg("V1", 1, "3"),
        ("line", "V1 a 0 DC 1 AC 1 PULSE(0 1 1n)", "V1 a 0 DC 1 AC 1 PULSE(0 3 1n)"),
    ),
    "remove_stimulus": (
        lambda s: s.remove_stimulus("V1"),
        ("line", "V1 a 0 DC 1 AC 1 PULSE(0 1 1n)", "V1 a 0 DC 1 AC 1"),
    ),
    "set_coupling": (
        lambda s: s.set_coupling("K1", "0.5"),
        ("line", "K1 L1 L2 0.9", "K1 L1 L2 0.5"),
    ),
    "set_instance_param": (
        lambda s: s.set_instance_param("X1", "w", "3"),
        ("line", "X1 a s w=2", "X1 a s w=3"),
    ),
    "set_model_param": (
        lambda s: s.set_model_param("dm", "is", "2e-14"),
        ("line", ".model dm D(is=1e-14 n=1)", ".model dm D(is=2e-14 n=1)"),
    ),
    "remove_param_statement": (
        lambda s: s.remove_param_statement("rr"),
        ("drop", ".param rr=1k"),
    ),
    "add_model_statement": (
        lambda s: s.add_model_statement("new", "D", {"is": "1e-15"}),
        ("after", ".model mm D", ".model new D(is=1e-15)"),
    ),
    "remove_model_statement": (
        lambda s: s.remove_model_statement("mm"),
        ("drop", ".model mm D"),
    ),
    "add_include": (lambda s: s.add_include("f"), ("start", '.include "f"')),
    "params.set": (
        lambda s: s.params.set("z", "1"),
        ("after", ".param rr=1k", ".param z=1"),
    ),
    "directives.add": (lambda s: s.directives.add(".op"), ("end", ".op")),
    "directives.set": (lambda s: s.directives.set(".tran 1u 1m"), ("end", ".tran 1u 1m")),
    "directives.replace": (_replace, ("line", ".nodeset V(a)=0", ".nodeset V(a)=1")),
    "directives.remove": (_remove, ("drop", ".nodeset V(a)=0")),
}

# LTspice has no R, C or L model, so these two are refused there.
_LTSPICE_REFUSED = {"remove_value", "remove_model"}
# xyce computes a resistance from the model only with `L=`, so it refuses to take the value away.
_XYCE_REFUSED = {"remove_value"}


def test_every_operation_of_a_section_is_listed() -> None:
    queries = set(dir(Document)) | {"item", "name", "text", "directives"}
    found = {name for name in dir(Section) if not name.startswith("_")} - queries
    found |= {"params.set"}
    found |= {f"directives.{name}" for name in dir(DirectiveEditor) if not name.startswith("_")}
    assert found == set(_OPERATIONS)


def _change(dialect: Dialect, change: Change) -> Change:
    if dialect is Dialect.LTSPICE:
        table = {
            "E1 o1 0 TABLE {V(a)} = (0,0) (1,1)": "E1 o1 0 a 0 table=(0 0, 1 1)",
            "E1 o1 0 TABLE {V(a)} = (0,0) (2,2)": "E1 o1 0 a 0 table=(0 0, 2 2)",
        }
        return tuple(table.get(part, part) for part in change)
    if dialect is _XYCE:
        table = {
            "X1 a s w=2": "X1 a s PARAMS: w=2",
            "X1 a s w=3": "X1 a s PARAMS: w=3",
            "X1 a s": "X1 a s PARAMS:",
        }
        return tuple(table.get(part, part) for part in change)
    return change


@_newlines
@_dialects
@pytest.mark.parametrize("operation", _OPERATIONS)
def test_every_operation_edits_the_middle_section_alone(
    operation: str, dialect: Dialect, newline: str
) -> None:
    body = _body(dialect)
    before = "* head\n.param top=1\n" + _section(dialect, "ss", ".param rr=1\n")
    after = _section(dialect, "ff", ".param rr=3\n")
    text = (before + _section(dialect, "tt", body) + after).replace("\n", newline)
    library = _library(text, dialect)
    call, change = _OPERATIONS[operation]
    if (dialect is Dialect.LTSPICE and operation in _LTSPICE_REFUSED) or (
        dialect is _XYCE and operation in _XYCE_REFUSED
    ):
        with pytest.raises(EditError):
            call(library.section("tt"))
        return
    edited = call(library.section("tt"))
    assert type(edited) is Library
    expected = before + _section(dialect, "tt", _expected(body, _change(dialect, change))) + after
    assert edited.text == expected.replace("\n", newline)
    assert edited.section("ss").text == library.section("ss").text
    assert library.text == text
    edited.verify()


@_newlines
@_dialects
def test_every_placement_in_a_section(dialect: Dialect, newline: str) -> None:
    body = "* head\n.param a=1\n.model dm D(is=1e-14)\n"
    text = _section(dialect, "tt", body).replace("\n", newline)
    library = _library(text, dialect)
    section = library.section("tt")
    add = section.directives.add

    def expect(new: str) -> str:
        return _section(dialect, "tt", new).replace("\n", newline)

    assert add(".op", placement=Placement.AFTER_TITLE).text == expect(".op\n" + body)
    assert add(".op", placement=Placement.AFTER_LAST_PARAM).text == expect(
        body.replace("a=1\n", "a=1\n.op\n")
    )
    assert add(".op", placement=Placement.BEFORE_END).text == expect(body + ".op\n")
    assert add(".op", placement=Placement.before(section.lines[1])).text == expect(
        body.replace(".param", ".op\n.param")
    )
    assert add(".op", placement=Placement.after(section.lines[0])).text == expect(
        body.replace("* head\n", "* head\n.op\n")
    )
    assert section.add_include("f").text == expect('.include "f"\n' + body)


@_newlines
@_dialects
def test_an_empty_section_is_edited(dialect: Dialect, newline: str) -> None:
    text = _section(dialect, "tt", "").replace("\n", newline)
    section = _library(text, dialect).section("tt")
    edited = section.params.set("a", "1")
    assert edited.text == _section(dialect, "tt", ".param a=1\n").replace("\n", newline)
    assert section.add_include("f").text == _section(dialect, "tt", '.include "f"\n').replace(
        "\n", newline
    )


@_dialects
def test_endl_without_a_line_end_after_it(dialect: Dialect) -> None:
    text = _section(dialect, "tt", ".param a=1\n").removesuffix("\n")
    edited = _library(text, dialect).section("tt").params.set("b", "2")
    assert edited.text == _section(dialect, "tt", ".param a=1\n.param b=2\n").removesuffix("\n")


def _corners(dialect: Dialect) -> Library:
    text = ".param top=1\n" + "".join(
        _section(dialect, name, ".param rr=1k\n.model dm D(is=1e-14)\n")
        for name in ("ss", "tt", "ff")
    )
    return _library(text, dialect)


@_dialects
def test_a_batch_edits_several_sections_and_the_lines_outside(dialect: Dialect) -> None:
    library = _corners(dialect)
    with library.batch() as batch:
        batch.params.set("top", "2")
        for name in ("ss", "tt", "ff"):
            batch.section(name).set_model_param("dm", "is", "2e-14")
        batch.section("tt").params.set("rr", "3k")
        batch.section("tt").directives.add(".op")
    edited = batch.result
    assert type(edited) is Library
    assert edited.params["top"][0].value.text == "2"
    for name, rr in (("ss", "1k"), ("tt", "3k"), ("ff", "1k")):
        section = edited.section(name)
        assert section.params["rr"][0].value.text == rr
        assert "is=2e-14" in section.text
    assert ".op" in edited.section("tt").text and ".op" not in edited.section("ss").text


@_dialects
def test_an_upsert_twice_in_a_section_is_refused_and_in_two_is_not(dialect: Dialect) -> None:
    library = _corners(dialect)
    with pytest.raises(EditError, match="rr"):
        with library.batch() as batch:
            batch.section("tt").params.set("rr", "2k")
            batch.section("tt").params.set("rr", "3k")
    with library.batch() as batch:
        batch.section("ss").params.set("rr", "2k")
        batch.section("tt").params.set("rr", "3k")
    assert batch.result.section("tt").params["rr"][0].value.text == "3k"


@_dialects
def test_the_first_section_of_a_repeated_name_cannot_be_edited(dialect: Dialect) -> None:
    text = _section(dialect, "tt", ".param a=1\n") + _section(dialect, "tt", ".param a=2\n")
    library = _library(text, dialect)
    message = (
        r"section `tt` is defined 2 times in this library \(lines 1 and 4\), so the section to "
        r"edit is ambiguous; library.directives.remove\(item\) removes one of them whole"
    )
    with pytest.raises(EditError, match=message):
        library.section("tt").params.set("a", "3")
    # The call the message names works.
    removed = library.directives.remove(library.sections["tt"][1].item)
    assert removed.section("tt").params.set("a", "3").section("tt").params["a"]


@_dialects
def test_params_set_of_a_name_of_a_section_outside_is_refused(dialect: Dialect) -> None:
    library = _corners(dialect)
    with pytest.raises(EditError) as caught:
        library.params.set("rr", "2")
    assert str(caught.value) == (
        "params.set: `rr` is not defined at the top level (outside the sections), but in "
        "section `ss`, section `tt`, section `ff`; library.section() edits it there"
    )
    assert library.section("ss").params.set("rr", "2").section("ss").params["rr"]


@_dialects
def test_a_library_operation_on_something_of_a_section(dialect: Dialect) -> None:
    library = _library(_section(dialect, "tt", "R1 a 0 1k\n.model dm D\n"), dialect)
    for call in (
        lambda: library.set_value("R1", "2k"),
        lambda: library.set_model_param("dm", "is", "1"),
    ):
        with pytest.raises(
            EditError, match=r"in top level \(outside the sections\); it is in section `tt`"
        ):
            call()
    library.section("tt").set_value("R1", "2k")


@_dialects
def test_a_line_of_a_section_given_to_the_library(dialect: Dialect) -> None:
    library = _library(_section(dialect, "tt", ".op\n"), dialect)
    line = library.section("tt").lines[0]
    hint = "; it is in section `tt`, which library.section\\(\\) edits"
    with pytest.raises(EditError, match=hint):
        library.directives.remove(line)
    with pytest.raises(EditError, match=hint):
        library.directives.add(".op", placement=Placement.after(line))
    assert library.section("tt").directives.remove(line).text == _section(dialect, "tt", "")


@_dialects
def test_a_section_in_a_section_is_refused(dialect: Dialect) -> None:
    library = _corners(dialect)
    new = _section(dialect, "xx", ".param a=1\n").splitlines()
    with pytest.raises(EditError) as caught:
        library.section("tt").directives.add(new)
    assert str(caught.value) == (
        "directives.add: a section cannot stand in section `tt`; add it to the library, outside "
        "the sections"
    )
    assert list(library.directives.add(new).sections) == ["ss", "tt", "ff", "xx"]


@_dialects
def test_a_section_is_added_copied_replaced_and_removed_whole(dialect: Dialect) -> None:
    library = _corners(dialect)
    element = _section(dialect, "el", "R1 a 0 1k\nX1 a 0 s\n").splitlines()
    added = library.directives.add(element)
    assert list(added.sections) == ["ss", "tt", "ff", "el"]
    assert [e.designator for e in added.section("el").elements()] == ["R1", "X1"]
    copy = added.section("el").text.replace("el", "cp").splitlines()
    copied = added.directives.add(copy)
    assert copied.section("cp").set_value("R1", "2k").section("cp").elements()
    other = _section(dialect, "cp", "R7 b 0 1k\n").splitlines()
    replaced = copied.directives.replace(copied.section("cp").item, other)
    assert [e.designator for e in replaced.section("cp").elements()] == ["R7"]
    removed = replaced.directives.remove(replaced.section("el").item)
    assert list(removed.sections) == ["ss", "tt", "ff", "cp"]
    assert removed.directives.remove(removed.section("cp").item).text == library.text


def _refused(library: Library, plan: list[Edit], message: str | None = None) -> None:
    with pytest.raises(TopologyViolation, match=message):
        library.apply(plan)


@_dialects
def test_apply_that_breaks_up_a_section_is_refused(dialect: Dialect) -> None:
    library = _corners(dialect)
    text = library.text
    tt = library.section("tt").item
    ss = library.section("ss").item
    closing = ".endl tt\n" if dialect is _XYCE else ".endl\n"
    # Split: a closing and an opening line inside.
    at = tt.body[1].span.start
    split = closing + ".lib tt\n"
    _refused(library, [Edit(Span(at, at), split, "split")], "section")
    # Join: the closing line of the first and the opening line of the second.
    join = Span(ss.end_span.start, tt.header_span.end)
    _refused(
        library,
        [Edit(join, "", "join")],
        r"changes the line .* of section `ss`; a section is added, replaced or removed whole; "
        "nothing was written",
    )
    # Rename.
    name = tt.name_span
    _refused(library, [Edit(name, "uu", "rename")], r"changes the line '.lib tt' of section `tt`")
    # An element added inside.
    _refused(library, [Edit(Span(at, at), "R5 a 0 1\n", "element")])
    # The reason of the edit is used.
    _refused(library, [Edit(name, "uu", "rename it")], "rename it changes the line")
    assert library.text == text


@_dialects
def test_a_stale_view_edits_the_library_it_came_from(dialect: Dialect) -> None:
    library = _corners(dialect)
    old = library.section("tt")
    new = old.params.set("rr", "5k")
    again = old.params.set("rr", "6k")
    assert new.section("tt").params["rr"][0].value.text == "5k"
    assert again.section("tt").params["rr"][0].value.text == "6k"
    assert library.section("tt") is old
    assert library.section("TT") is library.section("tt")
    assert new.section("tt") is not old
    assert old != library.section("ss")
    with pytest.raises(TypeError):
        pickle.dumps(old)


@pytest.mark.parametrize("dialect", [Dialect.NGSPICE, Dialect.LTSPICE], ids=lambda d: d.value)
def test_to_strict_fixes_forms_in_two_sections(dialect: Dialect) -> None:
    text = _section(dialect, "ss", "V1 a 0 SIN 0 1 1k\n") + _section(
        dialect, "tt", "V2 b 0 SIN 0 1 1k\n"
    )
    strict = _library(text, dialect, strict=False).to_strict()
    assert strict.text == text.replace("SIN 0 1 1k", "SIN(0 1 1k)")
    assert strict.strict


@_dialects
def test_an_edited_section_is_saved_with_its_bom(dialect: Dialect, tmp_path: Path) -> None:
    path = tmp_path / "parts.lib"
    body = _section(dialect, "tt", ".param a=1\n").replace("\n", "\r\n")
    path.write_bytes(b"\xef\xbb\xbf" + body.encode())
    Library.load(path, dialect=dialect).section("tt").params.set("a", "2").save()
    assert path.read_bytes() == b"\xef\xbb\xbf" + body.replace("a=1", "a=2").encode()
    assert Library.load(path, dialect=dialect).section("tt").params["a"][0].value.text == "2"


def test_an_empty_plan_in_a_section_changes_nothing() -> None:
    library = _corners(Dialect.NGSPICE)
    assert library.apply(EditPlan()).text == library.text


@_dialects
def test_the_batch_that_the_corpus_keeps_the_result_of(dialect: Dialect) -> None:
    folder = Path(__file__).parents[1] / "corpus" / dialect.value / "library_files"
    with Library.load(folder / "sections.lib", dialect=dialect).batch() as batch:
        batch.section("tt").params.set("rload", "5k")
        for name in ("ss", "tt", "ff"):
            batch.section(name).set_model_param("dm", "is", "2e-14")
    assert batch.result is not None
    assert batch.result.to_bytes() == (folder / "edited_sections.lib").read_bytes()


# The operations that name nothing of a section: on the library they edit outside the sections.
_OF_THE_LIBRARY = {"add_model_statement", "add_include", "params.set"} | {
    f"directives.{name}" for name in ("add", "set")
}


@_dialects
# `directives.replace` and `remove` take a line: see the test of a line of a section.
@pytest.mark.parametrize(
    "operation",
    [name for name in _OPERATIONS if name not in ("directives.replace", "directives.remove")],
)
def test_a_library_operation_names_section_when_only_a_section_holds_the_target(
    operation: str, dialect: Dialect
) -> None:
    library = _library("* head\n" + _section(dialect, "tt", _body(dialect)), dialect)
    call = cast(Callable[[Library], Library], _OPERATIONS[operation][0])
    if operation in _OF_THE_LIBRARY:
        assert call(library).section("tt").text == library.section("tt").text
        return
    with pytest.raises(EditError, match=r"library\.section\(\)"):
        call(library)


_SHADOWED = [
    (".param p=3k\n", ".param p=1k\n", "", 1),
    (".param p=3k\n", "", "", 1),
    (".global_param p=3k\n", ".global_param p=1k\n", "", 1),
    (".param p=3k\n", ".global_param p=1k\n", "", 1),
    ("", ".global_param p=1k\n", ".param p=3k\n", 4),
]


@pytest.mark.parametrize(("before", "body", "after", "line"), _SHADOWED)
def test_a_parameter_that_xyce_would_not_read_is_refused(
    before: str, body: str, after: str, line: int
) -> None:
    library = _library(before + _section(_XYCE, "tt", body) + after, _XYCE)
    with pytest.raises(EditError, match=rf"`p` would have no effect.*on line {line},"):
        library.section("tt").params.set("p", "2k")
    with pytest.raises(EditError, match="would have no effect"):
        with library.batch() as batch:
            batch.section("tt").params.set("p", "2k")
    # The call that the message names works.
    assert library.params.set("p", "2k").params["p"][0].value.text == "2k"


@pytest.mark.parametrize(
    ("before", "body", "after"),
    [
        ("", ".param p=1k\n", ".param p=3k\n"),
        (".global_param p=3k\n", ".param p=1k\n", ""),
        ("", ".global_param p=1k\n", ".global_param p=3k\n"),
        (".param q=3k\n", ".param p=1k\n", ""),
    ],
    ids=["param after", "global_param before a param", "global_param after", "another name"],
)
def test_a_parameter_that_xyce_reads_is_set(before: str, body: str, after: str) -> None:
    library = _library(before + _section(_XYCE, "tt", body) + after, _XYCE)
    edited = library.section("tt").params.set("p", "2k")
    assert edited.section("tt").params["p"][0].value.text == "2k"


def test_what_xyce_would_not_read_is_judged_on_the_result() -> None:
    text = ".param p=3k\n" + _section(_XYCE, "tt", ".param p=1k\n")
    library = _library(text, _XYCE)
    with library.batch() as batch:
        batch.remove_param_statement("p")
        batch.section("tt").params.set("p", "2k")
    assert batch.result is not None
    assert batch.result.section("tt").params["p"][0].value.text == "2k"
    # A value that stays, and a removal, write no definition that Xyce would not read.
    assert library.section("tt").params.set("p", "1k").text == text
    assert not library.section("tt").remove_param_statement("p").section("tt").params


@pytest.mark.parametrize("dialect", [Dialect.NGSPICE, Dialect.LTSPICE], ids=str)
def test_the_others_set_a_parameter_that_stands_outside_too(dialect: Dialect) -> None:
    library = _library(".param p=3k\n" + _section(dialect, "tt", ".param p=1k\n"), dialect)
    edited = library.section("tt").params.set("p", "2k")
    assert edited.section("tt").params["p"][0].value.text == "2k"
