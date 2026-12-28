"""The sections of a library file on each solver (M26; decision 0044).

Every netlist is a divider: ``V1`` puts 1 V on ``a``, ``R0`` is 1k to ``b``, the netlist calls a
section of ``m.lib``, and the section gives a 3k load from ``b``, so ``v(b)`` is 0.75. A file that
stops a solver is checked by the cause named in the log, never by the exit code alone. The rows
are those of sections 3.1 to 3.5 of ``docs/design/archive/v1.3/m26-tasks.md``; the edited
libraries are written by the library's own operations.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from netlistmod import Dialect, Library, ParseError
from tests.support import ltspice, ngspice, xyce
from tests.support.solvers import Solver

SOLVERS = ("ngspice", "ltspice", "xyce")
DIALECTS = {
    "ngspice": Dialect.NGSPICE,
    "ltspice": Dialect.LTSPICE,
    "xyce": Dialect("xyce"),
}
CORPUS = Path(__file__).parents[1] / "corpus"
CALL = '.lib "m.lib" tt'
LOAD = "R1 b 0 {p}"  # needs ``p`` = 3k from the section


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
    after: str = LOAD,
    *,
    call: str = CALL,
    before: str = "",
    file: str = "m.lib",
    others: dict[str, str] | None = None,
) -> Outcome:
    """Run the divider that calls a section of ``library``, written as ``file``."""
    data = library if isinstance(library, bytes) else library.encode()
    (folder / file).write_bytes(data)
    for other, text in (others or {}).items():
        (folder / other).write_bytes(text.encode())
    lines = ["title", "V1 a 0 1", "R0 a b 1k", before, call, after, ".op", ".end"]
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


@dataclass(frozen=True)
class Case:
    """A library, what the netlist adds, and the cause that each solver stops with, if it does."""

    library: str
    stops: dict[str, str] = field(default_factory=dict)
    after: str = LOAD
    call: str = CALL
    before: str = ""
    others: dict[str, str] = field(default_factory=dict)
    voltages: dict[str, float] = field(default_factory=dict)


def _check(name: str, case: Case, solver: Solver, folder: Path) -> Outcome:
    outcome = _run(
        name,
        solver,
        folder,
        case.library,
        case.after,
        call=case.call,
        before=case.before,
        others=case.others,
    )
    if name in case.stops:
        _stops(outcome, case.stops[name])
    else:
        _runs(outcome, case.voltages.get(name, 0.75))
    return outcome


_P = ".param p=3k\n"


def _tt(lines: str = _P) -> str:
    return f".lib tt\n{lines}.endl tt\n"


# The causes as each solver writes them.
NG_NO_P = "Undefined parameter [p]"
LT_NO_P = "No such parameter defined"
NG_NO_SECTION = "section definition tt not found"
XY_NO_P = "unrecognized symbol: P"
XY_UNRECOGNIZED = "Unrecognized line"
XY_ENDL = ".ENDL encountered"
LT_NO_LIB = 'requires a preceding ".lib"'
LT_NESTED = "Nesting of library entries is not allowed"
LT_DEVICE = "Expected device instantiation or directive here"


# --- 3.1: the opening and closing lines ----------------------------------------------------------


_LINES = {
    "case": Case(".LIB TT\n.param p=3k\n.ENDL tt\n"),
    "name": Case(
        ".lib   1.8v-tt_a  \n.param p=3k\n.endl   1.8v-tt_a  \n",
        call='.lib "m.lib" 1.8v-tt_a',
    ),
    "indented": Case(f"  .lib tt\n  {_P}  .endl tt\n", {"xyce": XY_NO_P}),
    "endl-bare": Case(f".lib tt\n{_P}.endl\n", {"xyce": XY_ENDL}),
    "endl-other": Case(f".lib tt\n{_P}.endl ff\n", {"xyce": XY_ENDL}),
    "endl-two-names": Case(f".lib tt\n{_P}.endl tt foo\n", {"ltspice": "m.lib("}),
    "quoted-open": Case(f'.lib "tt"\n{_P}.endl tt\n', {"ltspice": LT_NO_LIB, "xyce": XY_ENDL}),
    "quoted-both": Case(
        f'.lib "tt"\n{_P}.endl "tt"\n', {"ltspice": LT_NO_LIB}, call='.lib "m.lib" "tt"'
    ),
    "quoted-close": Case(f'.lib tt\n{_P}.endl "tt"\n', {"xyce": XY_ENDL}),
    "semicolon-after-open": Case(
        f".lib tt ; c\n{_P}.endl tt\n", {"ngspice": NG_NO_SECTION, "ltspice": LT_NO_LIB}
    ),
    "dollar-after-open": Case(
        f".lib tt $ c\n{_P}.endl tt\n",
        {"ngspice": NG_NO_SECTION, "ltspice": LT_NO_LIB, "xyce": XY_ENDL},
    ),
    "semicolon-after-endl": Case(f".lib tt\n{_P}.endl tt ; c\n"),
    "dollar-after-endl": Case(f".lib tt\n{_P}.endl tt $ c\n"),
    "name-on-plus": Case(f".lib\n+ tt\n{_P}.endl tt\n", {"ngspice": NG_NO_SECTION}),
    "lone-plus": Case(f".lib tt\n+\n{_P}.endl tt\n"),
    "comment-then-plus": Case(f".lib tt\n* c\n+\n{_P}.endl tt\n"),
    "plus-first": Case(
        f".lib tt\n+ {_P}.endl tt\n",
        {"ngspice": NG_NO_P, "ltspice": "m.lib(1)", "xyce": XY_ENDL},
    ),
    "empty": Case(".lib tt\n.endl tt\n", after="R1 b 0 3k"),
    "only-comments": Case(".lib tt\n* c\n\n.endl tt\n", after="R1 b 0 3k"),
    "crlf": Case(".lib tt\r\n.param p=3k\r\n.endl tt\r\n"),
    "open-last-line": Case(f".lib tt\n{_P}.endl tt"),
}


@pytest.mark.parametrize("case", _LINES)
@_every_solver
def test_the_lines_of_a_section(name: str, case: str, solver: Solver, tmp_path: Path) -> None:
    _check(name, _LINES[case], solver, tmp_path)


# --- 3.2: the structure of the file --------------------------------------------------------------


_SUBCKT_TT = ".lib tt\n.subckt s x y\nR1 x y 3k\n.ends\n.endl tt\n"
_X = "X1 b 0 s"
_F = {"f.lib": ".param q=1\n"}

_STRUCTURE = {
    "last-unclosed": Case(f".lib tt\n{_P}", {"ngspice": ".endl not found"}),
    "first-unclosed": Case(
        f".lib tt\n{_P}.lib ss\n.param p=1k\n.endl ss\n",
        {"ngspice": "unimplemented dot command '.lib'", "ltspice": LT_NESTED},
    ),
    "second-after-unclosed": Case(
        f".lib ss\n.param p=1k\n{_tt()}", {"ltspice": LT_NESTED, "xyce": XY_ENDL}
    ),
    "nested-outer": Case(
        f".lib tt\n{_P}.lib ss\n.param p=1k\n.endl ss\n.endl tt\n",
        {"ngspice": "unimplemented dot command '.lib'", "ltspice": LT_NESTED},
    ),
    "nested-inner": Case(
        f".lib ss\n.lib tt\n{_P}.endl tt\n.endl ss\n", {"ltspice": LT_NESTED, "xyce": XY_ENDL}
    ),
    "stray-before": Case(f".endl x\n{_tt()}", {"ltspice": LT_NO_LIB, "xyce": XY_ENDL}),
    "subckt-across": Case(
        ".lib tt\n.subckt s x y\nR1 x y 3k\n.endl tt\n.ends\n",
        {"ngspice": "Mismatch of .subckt", "ltspice": "m.lib("},
        after=_X,
    ),
    "section-in-subckt": Case(
        f".subckt w a\n{_tt()}.ends\n", {"ltspice": LT_DEVICE, "xyce": XY_NO_P}
    ),
    "file-before": Case(f".lib f.lib\n{_tt()}", {"ltspice": LT_NESTED, "xyce": XY_ENDL}, others=_F),
    "quoted-file-before": Case(f'.lib "f.lib"\n{_tt()}', {"xyce": XY_ENDL}, others=_F),
    # LTspice reads it as a section `f.lib`, which the library refuses.
    "file-after": Case(f"{_tt()}.lib f.lib\n", others=_F),
    # A name used twice. ngspice reads the first; the others read both.
    "twice": Case(
        f"{_tt()}.lib TT\n.param r=6k\n.endl TT\n",
        {"ngspice": "Undefined parameter [r]"},
        after=f"{LOAD}\nR2 b 0 {{r}}",
        voltages={"ltspice": 2 / 3, "xyce": 2 / 3},
    ),
    "twice-one-parameter": Case(
        f"{_tt()}{_tt('.param p=1k' + chr(10))}", {"ltspice": "already defined elsewhere"}
    ),
    "twice-one-subckt": Case(
        _SUBCKT_TT + _SUBCKT_TT,
        {"ltspice": "m.lib(", "xyce": "Duplicate subcircuit definition"},
        after=_X,
    ),
    "twice-not-called": Case(f"{_tt()}.lib ss\n.endl ss\n.lib ss\n.endl ss\n"),
}


@pytest.mark.parametrize("case", _STRUCTURE)
@_every_solver
def test_the_structure_of_a_file(name: str, case: str, solver: Solver, tmp_path: Path) -> None:
    _check(name, _STRUCTURE[case], solver, tmp_path)


# --- 3.3: what a section holds -------------------------------------------------------------------


_HOLDS = {
    "statements": Case(
        _tt(
            "* c\n\n.param p=3k\n.model dm D(is=1e-14\n* c\n\n+ n=1)\n.subckt s x y\nR1 x y 3k\n"
            '.ends\n.include "i.lib"\n.func f(x) {x}\n.options gmin=1e-12\n.global g\n.op\n'
        ),
        others={"i.lib": ".param q=1\n"},
    ),
    "element": Case(_tt("R1 b 0 3k\n"), after="R9 b 0 1e12", voltages={"ltspice": 1.0}),
    "title": Case(_tt(f".title x\n{_P}")),
    "end-last": Case(_tt(f"{_P}.end\n")),
    "control": Case(_tt(f"{_P}.control\necho hi\n.endc\n"), {"ltspice": "m.lib(", "xyce": "ECHO"}),
    "if": Case(_tt(f".if (1)\n{_P}.endif\n"), {"ltspice": "m.lib("}),
    "call": Case(_tt('.lib "c.lib" cc\n'), others={"c.lib": f".lib cc\n{_P}.endl cc\n"}),
    "one-quoted-field": Case(
        _tt(f'{_P}.lib "i.lib"\n'),
        {"ngspice": "i.lib", "xyce": XY_ENDL},
        others={"i.lib": ".param q=1\n"},
    ),
    "semicolon-line": Case(_tt(f"; c\n{_P}")),
    "dollar-line": Case(_tt(f"$ c\n{_P}"), {"ltspice": "m.lib(", "xyce": XY_UNRECOGNIZED}),
    "hash-line": Case(_tt(f"# c\n{_P}"), {"xyce": XY_UNRECOGNIZED}),
    "protect": Case(_tt(f".protect\n{_P}"), {"ngspice": "protect", "ltspice": "m.lib("}),
    "prot": Case(_tt(f".prot\n{_P}"), {"ltspice": "m.lib("}),
    "alter": Case(_tt(f".alter\n{_P}"), {"ngspice": "alter", "ltspice": "m.lib("}),
    "data": Case(_tt(f".data d x\n+ 1\n.enddata\n{_P}"), {"ngspice": "data", "ltspice": "m.lib("}),
    "unknown": Case(_tt(f".foo\n{_P}"), {"ngspice": "foo", "ltspice": "m.lib("}),
}


@pytest.mark.parametrize("case", _HOLDS)
@_every_solver
def test_what_a_section_holds(name: str, case: str, solver: Solver, tmp_path: Path) -> None:
    _check(name, _HOLDS[case], solver, tmp_path)


_NOT_CALLED = {
    "unreadable-line": Case(
        f"{_tt()}.lib ss\nnot a line at all (\n.endl ss\n", {"ltspice": "m.lib("}
    ),
    "unclosed-subckt": Case(f"{_tt()}.lib ss\n.subckt s x y\nR1 x y 1\n.endl ss\n"),
    "missing-include": Case(
        f'{_tt()}.lib ss\n.include "missing.lib"\n.endl ss\n', {"ngspice": "missing.lib"}
    ),
}


@pytest.mark.parametrize("case", _NOT_CALLED)
@_every_solver
def test_a_section_that_is_not_called(name: str, case: str, solver: Solver, tmp_path: Path) -> None:
    _check(name, _NOT_CALLED[case], solver, tmp_path)


# --- 3.4: what a section sees --------------------------------------------------------------------


@_every_solver
def test_a_section_finds_the_names_of_the_netlist_and_of_other_sections(
    name: str, solver: Solver, tmp_path: Path
) -> None:
    uses = ".lib tt\n.subckt s x y\nR1 x y {p}\n.ends\n.endl tt\n"
    _runs(_run(name, solver, tmp_path, uses, _X, before=".param p=3k"))
    for library in (
        uses + ".lib ss\n.param p=3k\n.endl ss\n",
        ".lib ss\n.param p=3k\n.endl ss\n" + uses,
    ):
        outcome = _run(name, solver, tmp_path, library, f'.lib "m.lib" ss\n{_X}')
        _runs(outcome)


@_on("xyce")
def test_a_parameter_outside_and_before_a_section_wins_on_xyce(
    name: str, solver: Solver, tmp_path: Path
) -> None:
    _runs(_run(name, solver, tmp_path, f".param p=3k\n{_tt('.param p=1k' + chr(10))}"))


@pytest.mark.parametrize("subckt", [False, True], ids=["param", "subckt"])
@_every_solver
def test_common_called_from_two_called_sections(
    name: str, subckt: bool, solver: Solver, tmp_path: Path
) -> None:
    shared = ".subckt u a\nR1 a 0 1\n.ends\n" if subckt else ""
    call = '.lib "m.lib" common\n'
    library = (
        f".lib ss\n{call}.endl ss\n.lib tt\n{_P}{call}.endl tt\n"
        f".lib common\n.param c=1\n{shared}.endl common\n"
    )
    outcome = _run(name, solver, tmp_path, library, f'.lib "m.lib" ss\n{LOAD}')
    if subckt and name == "xyce":
        _stops(outcome, "Duplicate subcircuit definition")
    else:
        _runs(outcome)


# --- 3.5: the corpus files and edited libraries --------------------------------------------------


_CORNERS = {"ss": 0.8, "tt": 0.75, "ff": 2 / 3}


@pytest.mark.parametrize(
    ("file", "voltages"),
    [("sections.lib", _CORNERS), ("edited_sections.lib", _CORNERS | {"tt": 5 / 6})],
)
@_every_solver
def test_every_corner_of_the_corpus_file(
    name: str, file: str, voltages: dict[str, float], solver: Solver, tmp_path: Path
) -> None:
    library = (CORPUS / name / "library_files" / file).read_bytes()
    for corner, voltage in voltages.items():
        outcome = _run(
            name,
            solver,
            tmp_path,
            library,
            "X1 b 0 load",
            call=f'.lib "sections.lib" {corner}',
            file="sections.lib",
        )
        _runs(outcome, voltage)


def _corners(dialect: Dialect, newline: str) -> Library:
    def section(name: str, body: str) -> str:
        return f".lib {name}\n{body}.endl {name}\n"

    def corner(name: str, value: str) -> str:
        return section(
            name,
            f".param rload={value}\n.model dm D(is=1e-14 n=1.5)\n.subckt load a b\n"
            'R1 a m {rload-rtap}\nR2 m b {rtap}\nD1 b a dm\n.ends\n.lib "m.lib" common\n',
        )

    text = (
        corner("ss", "3k")
        + corner("tt", "3k")
        + corner("ff", "3k")
        + section("common", ".param rtap=500\n")
    )
    return Library.from_text(text.replace("\n", newline), dialect=dialect)


def _copied(library: Library) -> Library:
    lines = library.section("tt").text.replace(".lib tt", ".lib cp").replace(".endl tt", ".endl cp")
    copied = library.directives.add(lines.splitlines())
    return copied.section("cp").params.set("rload", "1k")


def _replaced(library: Library) -> Library:
    lines = library.section("tt").text.replace("rload=3k", "rload=1k").splitlines()
    return library.directives.replace(library.section("tt").item, lines)


def _removed(library: Library) -> Library:
    return library.directives.remove(library.section("ff").item)


def _batch(library: Library) -> Library:
    with library.batch() as batch:
        for corner in ("ss", "tt", "ff"):
            batch.section(corner).params.set("rload", "1k")
    result = batch.result
    assert result is not None
    return result


@dataclass(frozen=True)
class Edit:
    """An edit of the three corners, the corner it is read through, and the voltage there.

    ``other`` is a corner that the edit left alone, or ``None`` where it changed all three.
    """

    make: Callable[[Library], Library]
    voltage: float = 0.75
    corner: str = "tt"
    other: str | None = "ss"
    others: dict[str, str] = field(default_factory=dict)


_IN_LOAD = ("load",)

_EDITS = {
    "none": Edit(lambda lib: lib),
    "params-set-old": Edit(lambda lib: lib.section("tt").params.set("rload", "1k"), 0.5),
    "params-set-new": Edit(lambda lib: lib.section("tt").params.set("extra", "1")),
    "set-value": Edit(
        lambda lib: lib.section("tt").set_value("R2", "1.5k", scope=_IN_LOAD, in_definition=True),
        4 / 5,
    ),
    "set-model-param": Edit(lambda lib: lib.section("tt").set_model_param("dm", "is", "2e-14")),
    "model-replaced": Edit(
        lambda lib: (
            lib.section("tt")
            .remove_model_statement("dm")
            .section("tt")
            .add_model_statement("dm", "D", {"is": "1e-15"})
        )
    ),
    "remove-model-param": Edit(lambda lib: lib.section("tt").remove_model_param("dm", "n")),
    "edit-common": Edit(
        lambda lib: lib.section("common").params.set("rtap", "1k"), 0.75, other=None
    ),
    "add-include": Edit(
        lambda lib: lib.section("tt").add_include("i.inc"), others={"i.inc": ".param q=1\n"}
    ),
    "copied": Edit(_copied, 0.5, corner="cp", other="tt"),
    "replaced": Edit(_replaced, 0.5),
    "removed": Edit(_removed),
    "batch": Edit(_batch, 0.5, other=None),
}


@pytest.mark.parametrize("newline", ["\n", "\r\n"], ids=["lf", "crlf"])
@pytest.mark.parametrize("case", _EDITS)
@_every_solver
def test_an_edited_library_is_read(
    name: str, case: str, newline: str, solver: Solver, tmp_path: Path
) -> None:
    edit = _EDITS[case]
    library = edit.make(_corners(DIALECTS[name], newline))
    assert type(library) is Library
    library.verify()
    called = [(edit.corner, edit.voltage)]
    if edit.other is not None:
        called.append((edit.other, 0.75))
    for corner, voltage in called:
        outcome = _run(
            name,
            solver,
            tmp_path,
            library.to_bytes(),
            "X1 b 0 load",
            call=f'.lib "m.lib" {corner}',
            others=edit.others,
        )
        _runs(outcome, voltage)


# --- What the spec entries cite, by dialect ------------------------------------------------------


def _check_a_section(name: str, solver: Solver, folder: Path) -> None:
    """A netlist that calls a section of two reads that one, and no other."""
    library = f".lib ss\n.param p=1k\n.endl ss\n{_tt()}"
    _runs(_run(name, solver, folder, library))


@pytest.mark.solver("ngspice")
def test_ngspice_reads_the_section_that_is_called(solver: Solver, tmp_path: Path) -> None:
    _check_a_section("ngspice", solver, tmp_path)


@pytest.mark.solver("ltspice")
def test_ltspice_reads_the_section_that_is_called(solver: Solver, tmp_path: Path) -> None:
    _check_a_section("ltspice", solver, tmp_path)


@pytest.mark.solver("xyce")
def test_xyce_reads_the_section_that_is_called(solver: Solver, tmp_path: Path) -> None:
    _check_a_section("xyce", solver, tmp_path)


# --- Where the library was wrong, or would have been, without a solver's word --------------------


_SS = ".lib ss\n.param p=1k\n.endl ss\n"


@pytest.mark.parametrize(
    "last",
    [".lib tt\n.param p=3k\n", ".lib f.lib\n.param p=3k\n"],
    ids=["a name", "a file name"],
)
@pytest.mark.solver("ltspice")
def test_ltspice_reads_an_unclosed_lib_after_a_section_as_a_section(
    last: str, solver: Solver, tmp_path: Path
) -> None:
    called = last.split()[1]
    _runs(_run("ltspice", solver, tmp_path, _SS + last, call=f'.lib "m.lib" {called}'))
    with pytest.raises(ParseError, match="no `.endl` closes it"):
        Library.from_text(_SS + last, dialect=Dialect.LTSPICE)


@pytest.mark.parametrize(
    "library",
    [".lib f.lib\n" + _tt(), _SS + ".lib f.lib\n" + _tt()],
    ids=["before", "between"],
)
@pytest.mark.solver("ltspice")
def test_ltspice_stops_on_an_unquoted_lib_before_a_section(
    library: str, solver: Solver, tmp_path: Path
) -> None:
    _stops(_run("ltspice", solver, tmp_path, library, others=_F), LT_NESTED)
    with pytest.raises(ParseError, match="no `.endl` closes it"):
        Library.from_text(library, dialect=Dialect.LTSPICE)


@pytest.mark.parametrize("field", ['"f.lib"', "'f.lib'", '"tt"'])
@pytest.mark.solver("ltspice")
def test_ltspice_reads_a_quoted_lib_after_a_section_as_a_file(
    field: str, solver: Solver, tmp_path: Path
) -> None:
    library = f"{_tt()}.lib {field}\n.param q=3k\n"
    others = {**_F, "tt": ".param q=1\n"}
    _runs(_run("ltspice", solver, tmp_path, library, others=others))
    # No section: its name finds nothing.
    call = f'.lib "m.lib" {field.strip(chr(34) + chr(39))}'
    _stops(
        _run("ltspice", solver, tmp_path, library, "R1 b 0 {q}", call=call, others=others),
        "No such",
    )
    assert list(Library.from_text(library, dialect=Dialect.LTSPICE).sections) == ["tt"]


@pytest.mark.parametrize("sign", [";c", "$c", ";", "$"])
@_on("ngspice", "ltspice")
def test_a_comment_sign_glued_to_a_name_is_part_of_it(
    name: str, sign: str, solver: Solver, tmp_path: Path
) -> None:
    library = f".lib tt{sign}\n{_P}.endl\n"
    _runs(_run(name, solver, tmp_path, library, call=f'.lib "m.lib" tt{sign}'))
    cause = NG_NO_SECTION if name == "ngspice" else LT_NO_P
    _stops(_run(name, solver, tmp_path, library), cause)
    with pytest.raises(ParseError):
        Library.from_text(library, dialect=DIALECTS[name])


@pytest.mark.parametrize("close", [".endl;c", ".endl ss;c", ".endl ss$c", ".endl$c"])
@_on("ngspice", "ltspice")
def test_a_comment_sign_glued_on_the_closing_line_is_harmless(
    name: str, close: str, solver: Solver, tmp_path: Path
) -> None:
    _runs(_run(name, solver, tmp_path, f".lib ss\n.param p=1k\n{close}\n{_tt()}"))
