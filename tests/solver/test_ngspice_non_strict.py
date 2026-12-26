"""ngspice 47 runs of the non-strict forms (M23 T8; NG-NST-001, NG-NST-002).

Each netlist is run as written and as ``to_strict()`` writes it, and the two give one result.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from netlistmod import Dialect, Netlist
from tests.grammar.test_non_strict_functions import _ACCEPTED
from tests.support.ngspice import Run, run
from tests.support.solvers import Solver

pytestmark = pytest.mark.solver("ngspice")

_HEAD = "t\nV1 a 0 SIN(0 1 1k)\nR1 a b 1k\nR2 b 0 1k\n"
_TRAN = ".tran 10u 1m\n"
# The last lines of a netlist without `.end`: (id, the whole text).
_LAST_LINES = [
    ("element", "t\nV1 a 0 SIN(0 1 1k)\n.tran 10u 1m\nR1 a b 1k\nR2 b 0 1k"),
    ("op", "t\nV1 a 0 2\nR1 a b 1k\nR2 b 0 1k\n.op"),
    ("model", _HEAD + _TRAN + "D1 b 0 dm\n.model dm D(is=1e-14)"),
    ("param", "t\nV1 a 0 SIN(0 1 1k)\nR1 a b {r}\nR2 b 0 1k\n.tran 10u 1m\n.param r=1k"),
    ("ends", _HEAD + _TRAN + "X1 b 0 s\n.subckt s p q\nR9 p q 1k\n.ends"),
    ("ends with a name", _HEAD + _TRAN + "X1 b 0 s\n.subckt s p q\nR9 p q 1k\n.ends s"),
    ("trailing comment", _HEAD + _TRAN + "R9 b 0 1k ; c"),
    ("comment line", _HEAD + _TRAN + "* last"),
    ("only blanks", _HEAD + _TRAN + "  "),
    ("open plus", _HEAD + _TRAN + "R9 b 0 1k\n+"),
    ("plus line", _HEAD + _TRAN + "R9 b 0\n+ 1k"),
    ("control block", _HEAD + _TRAN + ".control\nrun\n.endc"),
    ("tran", _HEAD + ".tran 10u 1m"),
    ("crlf", (_HEAD + ".tran 10u 1m").replace("\n", "\r\n")),
]


def _netlist(text: str) -> Netlist:
    return Netlist.from_text(text, dialect=Dialect.NGSPICE, strict=False)


def _plots(result: Run) -> list[tuple[str, tuple[str, ...], object]]:
    assert result.ok, result.log
    assert result.plots, result.log
    return [(plot.name, tuple(plot.variables), plot.rows) for plot in result.plots]


def _both(solver: Solver, tmp_path: Path, netlist: Netlist) -> None:
    written = run(solver, tmp_path / "written", netlist.text)
    strict = run(solver, tmp_path / "strict", netlist.to_strict().text)
    assert _plots(written) == _plots(strict)


@pytest.mark.parametrize("ending", ["", "\n"], ids=["eof", "lf"])
@pytest.mark.parametrize("text", [c[1] for c in _LAST_LINES], ids=[c[0] for c in _LAST_LINES])
def test_a_netlist_without_end_runs_as_with_it(
    solver: Solver, tmp_path: Path, text: str, ending: str
) -> None:
    _both(solver, tmp_path, _netlist(text + ending))


def test_a_title_alone_is_no_circuit_with_or_without_end(solver: Solver, tmp_path: Path) -> None:
    netlist = _netlist("t")
    assert not run(solver, tmp_path / "written", netlist.text).plots
    assert not run(solver, tmp_path / "strict", netlist.to_strict().text).plots


def _source(letter: str, line: str) -> str:
    return f"t\n.param x=2\n{letter}1 a 0 {line}\nR1 a 0 1k\n.tran 10u 2m\n.end\n"


_FUNCTIONS = [
    pytest.param(letter, bare, id=f"{letter}-{name}")
    for name, bare, _, dialects, letters in _ACCEPTED
    if Dialect.NGSPICE in dialects
    for letter in letters
    # ngspice stops on these in both forms (test_what_stops_stops_in_both_forms).
    if name not in ("one argument", "one-value pwl")
]
_RANDOM = ("TRNOISE", "TRRANDOM")


@pytest.mark.parametrize(("letter", "line"), _FUNCTIONS)
def test_a_function_without_parentheses_runs_as_with_them(
    solver: Solver, tmp_path: Path, letter: str, line: str
) -> None:
    netlist = _netlist(_source(letter, line))
    strict = netlist.to_strict()
    assert strict.text != netlist.text
    if line.startswith(_RANDOM):
        for folder, text in (("written", netlist.text), ("strict", strict.text)):
            assert run(solver, tmp_path / folder, text).ok
        return
    _both(solver, tmp_path, netlist)
    # The source does something: the two runs do not agree on nothing.
    result = run(solver, tmp_path / "again", strict.text)
    values = set(result.plot("Transient").real("v(a)"))
    # Two values of a PWL are one point, a constant.
    assert values != {0.0} if line == "PWL 0 1" else len(values) > 1


@pytest.mark.parametrize("line", ["SIN 1", "PWL 0"])
@pytest.mark.parametrize("letter", ["V", "I"])
def test_what_stops_stops_in_both_forms(
    solver: Solver, tmp_path: Path, letter: str, line: str
) -> None:
    netlist = _netlist(_source(letter, line))
    assert not run(solver, tmp_path / "written", netlist.text).ok
    assert not run(solver, tmp_path / "strict", netlist.to_strict().text).ok


def test_an_edited_netlist_without_end_runs(solver: Solver, tmp_path: Path) -> None:
    netlist = _netlist(_HEAD + ".tran 10u 1m")
    with netlist.batch() as batch:
        batch.set_value("R2", "3k")
        batch.directives.add(".options reltol=1e-4")
    edited = batch.result
    assert edited.text.endswith(".tran 10u 1m\n.options reltol=1e-4\n")
    _both(solver, tmp_path, edited)
    values = run(solver, tmp_path / "again", edited.text).plot("Transient")
    assert max(values.real("v(b)")) == pytest.approx(0.75, abs=1e-3)
