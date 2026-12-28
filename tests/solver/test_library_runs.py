"""Library files on each solver (M25; decision 0043).

Every netlist is a divider: ``V1`` puts 1 V on ``a``, ``R0`` is 1k to ``b``, and the library
gives a 3k load from ``b``, by itself or through the line written after it, so ``v(b)`` is 0.75.
A library that stops a solver is checked by the cause named in the log, never by the exit code
alone. The rows are those of sections 3.1 to 3.3 of ``docs/design/archive/v1.3/m25-tasks.md``;
the edited libraries are written by the library's own operations.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pytest

from netlistmod import Dialect, Library, ParseError, Placement
from tests.support import ltspice, ngspice, xyce
from tests.support.solvers import Solver

SOLVERS = ("ngspice", "ltspice", "xyce")
DIALECTS = {
    "ngspice": Dialect.NGSPICE,
    "ltspice": Dialect.LTSPICE,
    "xyce": Dialect("xyce"),
}
CORPUS = Path(__file__).parents[1] / "corpus"
INCLUDE = '.include "m.lib"'
CALL = '.lib "m.lib" tt'
LOAD = "R1 b 0 {p}"  # needs ``p`` = 3k from the library


def _on(*names: str) -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        "name", [pytest.param(name, marks=pytest.mark.solver(name)) for name in names]
    )


_every_solver = _on(*SOLVERS)


@dataclass(frozen=True)
class Outcome:
    """``v(b)`` if the netlist ran without an error, and the log."""

    voltage: float | None
    log: str


def _run(
    name: str,
    solver: Solver,
    folder: Path,
    library: str | bytes,
    after: str = "R1 b 0 3k",
    *,
    call: str = INCLUDE,
    before: str = "",
    analysis: str = ".op",
    others: dict[str, str] | None = None,
) -> Outcome:
    """Run the divider that reads ``library`` as ``m.lib``."""
    data = library if isinstance(library, bytes) else library.encode()
    (folder / "m.lib").write_bytes(data)
    for file, text in (others or {}).items():
        (folder / file).write_bytes(text.encode())
    lines = ["title", "V1 a 0 1", "R0 a b 1k", before, call, after, analysis, ".end"]
    text = "".join(f"{line}\n" for line in lines if line)
    result: ngspice.Run | ltspice.Run | xyce.Run
    if name == "ngspice":
        result = ngspice.run(solver, folder, text)
        log = result.log
    elif name == "ltspice":
        result = ltspice.run(solver, folder, text)
        log = result.log
    else:
        result = xyce.run(solver, folder, text)
        log = f"{result.log}\n{result.stderr}"
    if not result.ok:
        return Outcome(None, log)
    plot = result.plots[-1]
    node = next(v for v in plot.variables if v.lower() in ("v(b)", "b"))
    return Outcome(float(plot.real(node)[-1]), log)


def _runs(outcome: Outcome, voltage: float = 0.75) -> None:
    assert outcome.voltage == pytest.approx(voltage, rel=1e-6), outcome.log


def _stops(outcome: Outcome, cause: str) -> None:
    assert outcome.voltage is None, outcome.log
    assert cause.lower() in outcome.log.lower(), outcome.log


def _expect(name: str, outcome: Outcome, causes: dict[str, str]) -> None:
    """The netlist stops on the solvers that ``causes`` names, and runs on the others."""
    if name in causes:
        _stops(outcome, causes[name])
    else:
        _runs(outcome)


# The causes as each solver writes them.
NGSPICE_NO_P = "Undefined parameter [p]"
LTSPICE_NO_P = "No such parameter defined"
XYCE_NO_P = "unrecognized symbol: P"
XYCE_UNRECOGNIZED = "Unrecognized line"

_SUBCKT = ".subckt s x y\nR1 x y 3k\n.ends\n"
_PARAM = ".param p=3k\n"


# --- 3.1: a file read by .include ----------------------------------------------------------------


# Read by all three: the library, and the line that uses it.
_READ = {
    "subckt-first": (_SUBCKT, "X1 b 0 s"),
    "param-first": (_PARAM, LOAD),
    "model-first": (".model dm D(is=1e-14)\n", "R1 b 0 3k\nD1 0 b dm"),
    "element-first": ("R1 b 0 3k\n", "R9 b 0 1e12"),
    "comment-first": ("* c\n" + _PARAM, LOAD),
    "semicolon-first": ("; c\n" + _PARAM, LOAD),
    "blank-first": ("\n" + _PARAM, LOAD),
    "crlf": (".param p=3k\r\n.subckt s x y\r\nR1 x y {p}\r\n.ends\r\n", "X1 b 0 s"),
    "open-ends": (_SUBCKT.rstrip("\n"), "X1 b 0 s"),
    "open-ends-name": (_SUBCKT.rstrip("\n") + " s", "X1 b 0 s"),
    "open-param": (".param p=3k", LOAD),
    "open-model": (".model dm D(is=1e-14)", "R1 b 0 3k\nD1 0 b dm"),
    "open-op": (".param p=3k\n.op", LOAD),
    "open-element": ("R1 b 0 3k", "R9 b 0 1e12"),
    "open-comment": (".param p=3k\n* c", LOAD),
    "open-title": (".param p=3k\n.title x", LOAD),
    "open-lone-plus": (".param p=3k\n+", LOAD),
    "empty": ("", "R1 b 0 3k"),
    "only-comments": ("* c\n* d\n", "R1 b 0 3k"),
    "only-blank-lines": ("\n\n", "R1 b 0 3k"),
    "only-blanks-open": ("  ", "R1 b 0 3k"),
    "end-last": (".param p=3k\n.end\n\n\n", LOAD),
    "comment-after-end": (".param p=3k\n.end\n* c\n", LOAD),
}


@pytest.mark.parametrize("case", _READ)
@_every_solver
def test_a_library_is_read(name: str, case: str, solver: Solver, tmp_path: Path) -> None:
    library, after = _READ[case]
    _runs(_run(name, solver, tmp_path, library, after))


@_every_solver
def test_free_text_on_line_1_stops(name: str, solver: Solver, tmp_path: Path) -> None:
    outcome = _run(name, solver, tmp_path, "My library of parts\n" + _PARAM, LOAD)
    causes = {
        "ngspice": "can't find model 'parts'",
        "ltspice": "m.lib(1)",
        "xyce": "Model is required for device MY",
    }
    _stops(outcome, causes[name])


@_every_solver
def test_an_indented_line_1_is_a_comment_on_xyce(name: str, solver: Solver, tmp_path: Path) -> None:
    outcome = _run(name, solver, tmp_path, "  " + _PARAM, LOAD)
    _expect(name, outcome, {"xyce": XYCE_NO_P})


@_every_solver
def test_a_plus_line_first_joins_the_netlist_on_ngspice_alone(
    name: str, solver: Solver, tmp_path: Path
) -> None:
    outcome = _run(name, solver, tmp_path, "+ 3k\n", "", before="R1 b 0")
    causes = {"ltspice": "m.lib(1)", "xyce": XYCE_UNRECOGNIZED}
    _expect(name, outcome, causes)


@_every_solver
def test_a_bom_stops_xyce(name: str, solver: Solver, tmp_path: Path) -> None:
    outcome = _run(name, solver, tmp_path, "\ufeff* c\n" + _PARAM, LOAD)
    _expect(name, outcome, {"xyce": XYCE_UNRECOGNIZED})


@_every_solver
def test_tran_without_a_line_end_stops_ltspice(name: str, solver: Solver, tmp_path: Path) -> None:
    outcome = _run(name, solver, tmp_path, ".tran 1u 10u", analysis="")
    _expect(name, outcome, {"ltspice": "Expected end of line"})


@_every_solver
def test_a_title_line_is_read(name: str, solver: Solver, tmp_path: Path) -> None:
    for library in (".title x\n" + _PARAM, _PARAM + ".title x\n" + ".param q=1\n"):
        outcome = _run(name, solver, tmp_path, library, LOAD)
        _runs(outcome)
        # xyce ignores it with a warning; the others say nothing (TITLE_IGNORED).
        assert ("Unrecognized dot line" in outcome.log) == (name == "xyce"), outcome.log


@_every_solver
def test_a_plus_line_after_a_title_stops_ngspice(name: str, solver: Solver, tmp_path: Path) -> None:
    outcome = _run(name, solver, tmp_path, ".title\n+ x\n")
    _expect(name, outcome, {"ngspice": "can't find model 'x'"})


@_every_solver
def test_statements_after_end_are_read_by_ngspice_alone(
    name: str, solver: Solver, tmp_path: Path
) -> None:
    outcome = _run(name, solver, tmp_path, ".end\n" + _PARAM, LOAD)
    _expect(name, outcome, {"ltspice": LTSPICE_NO_P, "xyce": XYCE_NO_P})


@_every_solver
def test_a_control_block_runs_on_ngspice_alone(name: str, solver: Solver, tmp_path: Path) -> None:
    library = ".control\necho from-the-library\n.endc\n"
    outcome = _run(name, solver, tmp_path, library)
    _expect(name, outcome, {"ltspice": "m.lib(1)", "xyce": "device ECHO"})
    if name == "ngspice":
        assert "from-the-library" in outcome.log, outcome.log


@_every_solver
def test_an_analysis_in_the_library_runs(name: str, solver: Solver, tmp_path: Path) -> None:
    _runs(_run(name, solver, tmp_path, ".op\n", analysis=""))


@_every_solver
def test_a_nested_include_is_read(name: str, solver: Solver, tmp_path: Path) -> None:
    for inner in (_PARAM, _PARAM + ".end\n"):
        outcome = _run(name, solver, tmp_path, '.include "n.lib"\n', LOAD, others={"n.lib": inner})
        _runs(outcome)


@_every_solver
def test_lib_without_a_section_runs_on_ltspice_alone(
    name: str, solver: Solver, tmp_path: Path
) -> None:
    outcome = _run(name, solver, tmp_path, _SUBCKT, "X1 b 0 s", call='.lib "m.lib"')
    causes = {"ngspice": "unknown subckt", "xyce": "Could not find .ENDL"}
    _expect(name, outcome, causes)


@pytest.mark.parametrize("line", ["; c", "$ c", "// c"], ids=["semicolon", "dollar", "slashes"])
@pytest.mark.solver("ngspice")
def test_ngspice_runs_a_foreign_comment_line(line: str, solver: Solver, tmp_path: Path) -> None:
    for library in (f"{line}\n{_PARAM}", f"{_PARAM}{line}\n"):
        _runs(_run("ngspice", solver, tmp_path, library, LOAD))


# --- 3.2: a section, called ----------------------------------------------------------------------


_SECTION = f".lib tt\n{_PARAM}.endl tt\n"
# A section that needs ``p`` from somewhere else in the file.
_NEEDS_P = ".lib tt\n.subckt s x y\nR1 x y {p}\n.ends\n.endl tt\n"

_SECTIONS_READ = {
    "comments-and-blanks-around": "* a\n\n" + _SECTION + "\n* z",
    "title-before": ".title x\n" + _SECTION,
    "title-inside": _SECTION.replace(".param", ".title y\n.param"),
    "end-after": _SECTION + ".end\n",
    "end-inside": _SECTION.replace(".endl", ".end\n.endl"),
    "unused-statement-outside": ".param q=1\n" + _SECTION + ".param r=1\n",
}


@pytest.mark.parametrize("case", _SECTIONS_READ)
@_every_solver
def test_a_section_is_read(name: str, case: str, solver: Solver, tmp_path: Path) -> None:
    outcome = _run(name, solver, tmp_path, _SECTIONS_READ[case], LOAD, call=CALL)
    _runs(outcome)
    if case == "end-inside":
        # All three run it, and the library refuses it (decision 0044 item 9).
        with pytest.raises(ParseError):
            _from(_SECTIONS_READ[case], DIALECTS[name])


@_every_solver
def test_end_before_the_section_stops_ltspice_and_xyce(
    name: str, solver: Solver, tmp_path: Path
) -> None:
    outcome = _run(name, solver, tmp_path, ".end\n" + _SECTION, LOAD, call=CALL)
    _expect(name, outcome, {"ltspice": LTSPICE_NO_P, "xyce": XYCE_NO_P})


@_every_solver
def test_free_text_before_the_section_stops_ltspice_and_xyce(
    name: str, solver: Solver, tmp_path: Path
) -> None:
    outcome = _run(name, solver, tmp_path, "My library\n" + _SECTION, LOAD, call=CALL)
    _expect(name, outcome, {"ltspice": "m.lib(1)", "xyce": "Model is required for device MY"})


@pytest.mark.parametrize("library", [_PARAM + _NEEDS_P, _NEEDS_P + _PARAM], ids=["before", "after"])
@_every_solver
def test_a_call_reads_outside_the_sections_on_xyce_alone(
    name: str, library: str, solver: Solver, tmp_path: Path
) -> None:
    outcome = _run(name, solver, tmp_path, library, "X1 b 0 s", call=CALL)
    _expect(name, outcome, {"ngspice": NGSPICE_NO_P, "ltspice": LTSPICE_NO_P})


@dataclass(frozen=True)
class Stray:
    """Lines outside the sections, the lines of the netlist that need them, and what stops."""

    lines: str
    after: str
    ngspice: str
    ltspice: str


_STRAYS = {
    "model": Stray(
        ".model dm D(is=1e-14)\n",
        "R1 b 0 3k\nD1 0 b dm",
        "can't find model 'dm'",
        'Undefined model "dm"',
    ),
    "subckt": Stray(_SUBCKT, "X1 b 0 s", "unknown subckt", "This sub-circuit name is not defined"),
}


def _around(lines: str, where: str) -> str:
    return lines + _SECTION if where == "before" else _SECTION + lines


@pytest.mark.parametrize("where", ["before", "after"])
@_every_solver
def test_an_element_outside_the_sections_is_read_by_xyce_alone(
    name: str, where: str, solver: Solver, tmp_path: Path
) -> None:
    library = _around("R9 b 0 3k\n", where)
    outcome = _run(name, solver, tmp_path, library, "R1 b 0 1e12", call=CALL)
    _runs(outcome, 0.75 if name == "xyce" else 1.0)


@pytest.mark.parametrize("where", ["before", "after"])
@pytest.mark.parametrize("case", _STRAYS)
@_every_solver
def test_a_definition_outside_the_sections_is_found_by_xyce_alone(
    name: str, case: str, where: str, solver: Solver, tmp_path: Path
) -> None:
    stray = _STRAYS[case]
    outcome = _run(name, solver, tmp_path, _around(stray.lines, where), stray.after, call=CALL)
    _expect(name, outcome, {"ngspice": stray.ngspice, "ltspice": stray.ltspice})


# --- 3.3: edited libraries -----------------------------------------------------------------------


@dataclass(frozen=True)
class Edited:
    """An edit of a library, and the line of the netlist that uses the result."""

    make: Callable[[Dialect], Library]
    after: str


def _from(text: str, dialect: Dialect, *, strict: bool = True) -> Library:
    return Library.from_text(text, dialect=dialect, strict=strict)


def _using(value: str) -> str:
    return f".subckt s x y\nR1 x y {value}\n.ends\n"


_IN_S = ("s",)
_NODESET = ".nodeset V(b)=0.5"


def _batch(dialect: Dialect) -> Library:
    text = "* c\n.param rr=1\n" + _using("{rr}") + ".model dm D(is=1)"
    with _from(text, dialect).batch() as batch:
        batch.params.set("rr", "3k")
        batch.set_model_param("dm", "is", "1e-14")
        batch.directives.add(_NODESET)
        batch.params.set("w", "1")
    result = batch.result
    assert result is not None
    return result


_EDITS = {
    "params-set-empty": Edited(lambda d: _from("", d).params.set("p", "3k"), LOAD),
    "add-after-title-empty": Edited(
        lambda d: (
            _from("", d)
            .directives.add(_NODESET, placement=Placement.AFTER_TITLE)
            .params.set("p", "3k")
        ),
        LOAD,
    ),
    "params-set-comments": Edited(lambda d: _from("* a\n* b", d).params.set("p", "3k"), LOAD),
    "add-comments": Edited(
        lambda d: _from("* a\n* b", d).directives.add(_NODESET).params.set("p", "3k"), LOAD
    ),
    "params-set-blanks": Edited(lambda d: _from("  ", d).params.set("p", "3k"), LOAD),
    "add-open-last-line": Edited(
        lambda d: (
            _from(_using("{p}").rstrip("\n"), d).directives.add(_NODESET).params.set("p", "3k")
        ),
        "X1 b 0 s",
    ),
    "add-open-end": Edited(
        lambda d: _from(_using("{p}") + ".end", d).directives.add(_NODESET).params.set("p", "3k"),
        "X1 b 0 s",
    ),
    "set-value-crlf": Edited(
        lambda d: _from(_using("9k").replace("\n", "\r\n"), d).set_value(
            "R1", "3k", scope=_IN_S, in_definition=True
        ),
        "X1 b 0 s",
    ),
    "add-include": Edited(lambda d: _from("* c\n", d).add_include("i.inc"), "X1 b 0 s"),
    "add-model-empty": Edited(
        lambda d: _from("", d).add_model_statement("dm", "D", {"is": "1e-14"}),
        "R1 b 0 3k\nD1 0 b dm",
    ),
    "add-model-open-last-line": Edited(
        lambda d: _from(".param q=1", d).add_model_statement("dm", "D", {"is": "1e-14"}),
        "R1 b 0 3k\nD1 0 b dm",
    ),
    "set-model-param": Edited(
        lambda d: _from(".model dm D(is=1e-9)\n", d).set_model_param("dm", "is", "1e-14"),
        "R1 b 0 3k\nD1 0 b dm",
    ),
    "remove-model": Edited(
        lambda d: _from("R1 b 0 3k\n.model dm D(is=1)", d).remove_model_statement("dm"),
        "R9 b 0 1e12",
    ),
    "body-param": Edited(
        lambda d: _from(_using("{rr}"), d).params.set("rr", "3k", scope=_IN_S, in_definition=True),
        "X1 b 0 s",
    ),
    "batch": Edited(_batch, "X1 b 0 s"),
    "to-strict": Edited(
        lambda d: _from(".param p=3k\nVq q 0 SIN 0 1 1k\nRq q 0 1", d, strict=False).to_strict(),
        LOAD,
    ),
}


@pytest.mark.parametrize("case", _EDITS)
@_every_solver
def test_an_edited_library_is_read(name: str, case: str, solver: Solver, tmp_path: Path) -> None:
    edit = _EDITS[case]
    library = edit.make(DIALECTS[name])
    assert type(library) is Library
    library.verify()
    others = {"i.inc": _using("3k")}
    _runs(_run(name, solver, tmp_path, library.to_bytes(), edit.after, others=others))


@pytest.mark.parametrize(
    ("file", "subckt", "voltage"),
    [
        ("parts.lib", "load", 0.75),
        ("parts.lib", "pair", 0.75),
        ("edited_parts.lib", "load", 0.5),
        ("edited_parts.lib", "pair", 5 / 6),
        ("titled.lib", "load", 0.75),
    ],
)
@_every_solver
def test_the_corpus_libraries_are_read(
    name: str, file: str, subckt: str, voltage: float, solver: Solver, tmp_path: Path
) -> None:
    library = (CORPUS / name / "library_files" / file).read_bytes()
    _runs(_run(name, solver, tmp_path, library, f"X1 b 0 {subckt}"), voltage)


@_every_solver
def test_each_section_of_an_edited_file_is_read(name: str, solver: Solver, tmp_path: Path) -> None:
    library = Library.load(CORPUS / name / "library_files" / "corners.lib", dialect=DIALECTS[name])
    # The two comments and the two sections: the last line is section ``ff``, kept as text.
    section = library.lines[3]
    ff = library.text[library.text.index(".lib ff") :].splitlines()
    edited = library.directives.replace(
        section, [line.replace("rload=1k", "rload=2k") for line in ff]
    )
    for corner, voltage in (("tt", 0.75), ("ff", 2 / 3)):
        outcome = _run(
            name, solver, tmp_path, edited.to_bytes(), "X1 b 0 load", call=f'.lib "m.lib" {corner}'
        )
        _runs(outcome, voltage)


# --- What the spec entries cite, by dialect ------------------------------------------------------


def _check_a_library_file(name: str, solver: Solver, folder: Path) -> None:
    """A file with no title and no ``.end``, its last line open, is read from line 1."""
    _runs(_run(name, solver, folder, ".param p=3k", LOAD))


def _check_a_command_on_line_1(name: str, solver: Solver, folder: Path) -> None:
    """Line 1 of a netlist is the title even when it is a dot-command: it defines nothing."""
    netlist = ".param p=3k\nV1 a 0 1\nR0 a b 1k\nR1 b 0 {p}\n.op\n.end\n"
    result: ngspice.Run | ltspice.Run | xyce.Run
    if name == "ngspice":
        result = ngspice.run(solver, folder, netlist)
        log, cause = result.log, NGSPICE_NO_P
    elif name == "ltspice":
        result = ltspice.run(solver, folder, netlist)
        log, cause = result.log, LTSPICE_NO_P
    else:
        result = xyce.run(solver, folder, netlist)
        log, cause = f"{result.log}\n{result.stderr}", XYCE_NO_P
    _stops(Outcome(None if not result.ok else 0.0, log), cause)


@pytest.mark.solver("ngspice")
def test_ngspice_reads_a_file_without_title_or_end(solver: Solver, tmp_path: Path) -> None:
    _check_a_library_file("ngspice", solver, tmp_path)


@pytest.mark.solver("ngspice")
def test_ngspice_takes_a_command_on_line_1_as_the_title(solver: Solver, tmp_path: Path) -> None:
    _check_a_command_on_line_1("ngspice", solver, tmp_path)


@pytest.mark.solver("ltspice")
def test_ltspice_reads_a_file_without_title_or_end(solver: Solver, tmp_path: Path) -> None:
    _check_a_library_file("ltspice", solver, tmp_path)


@pytest.mark.solver("ltspice")
def test_ltspice_takes_a_command_on_line_1_as_the_title(solver: Solver, tmp_path: Path) -> None:
    _check_a_command_on_line_1("ltspice", solver, tmp_path)


@pytest.mark.solver("xyce")
def test_xyce_reads_a_file_without_title_or_end(solver: Solver, tmp_path: Path) -> None:
    _check_a_library_file("xyce", solver, tmp_path)


@pytest.mark.solver("xyce")
def test_xyce_takes_a_command_on_line_1_as_the_title(solver: Solver, tmp_path: Path) -> None:
    _check_a_command_on_line_1("xyce", solver, tmp_path)


@pytest.mark.solver("xyce")
def test_xyce_warns_on_a_title_in_a_library(solver: Solver, tmp_path: Path) -> None:
    outcome = _run("xyce", solver, tmp_path, ".title x\n" + _PARAM, LOAD)
    _runs(outcome)
    assert "Unrecognized dot line" in outcome.log, outcome.log
