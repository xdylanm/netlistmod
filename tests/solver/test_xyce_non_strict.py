"""XyceNF 7.10 runs of a netlist without `.END` (M23 T8; XY-NST-001).

Each netlist is run as written and as ``to_strict()`` writes it, and the two give one result.
Xyce reads source functions without parentheses in strict mode, so they are not probed here.
Nothing Xyce writes is committed.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from netlistmod import Netlist
from netlistmod.dialects import _XYCE
from tests.support.solvers import Solver
from tests.support.xyce import Run, run

pytestmark = pytest.mark.solver("xyce")

_HEAD = "t\nV1 a 0 SIN(0 1 1k)\nR1 a b 1k\nR2 b 0 1k\n"
_TRAN = ".tran 10u 1m\n"
_LAST_LINES = [
    ("element", "t\nV1 a 0 SIN(0 1 1k)\n.tran 10u 1m\nR1 a b 1k\nR2 b 0 1k"),
    ("model", _HEAD + _TRAN + "D1 b 0 dm\n.model dm D(is=1e-14)"),
    ("param", "t\nV1 a 0 SIN(0 1 1k)\nR1 a b {r}\nR2 b 0 1k\n.tran 10u 1m\n.param r=1k"),
    ("ends", _HEAD + _TRAN + "X1 b 0 s\n.subckt s p q\nR9 p q 1k\n.ends"),
    ("ends with a name", _HEAD + _TRAN + "X1 b 0 s\n.subckt s p q\nR9 p q 1k\n.ends s"),
    ("trailing comment", _HEAD + _TRAN + "R9 b 0 1k ; c"),
    ("comment line", _HEAD + _TRAN + "* last"),
    ("only blanks", _HEAD + _TRAN + "  "),
    ("open plus", _HEAD + _TRAN + "R9 b 0 1k\n+"),
    ("plus line", _HEAD + _TRAN + "R9 b 0\n+ 1k"),
    ("tran", _HEAD + ".tran 10u 1m"),
    ("crlf", (_HEAD + ".tran 10u 1m").replace("\n", "\r\n")),
]


def _netlist(text: str) -> Netlist:
    return Netlist.from_text(text, dialect=_XYCE, strict=False)


def _plots(result: Run) -> list[tuple[str, tuple[str, ...], object]]:
    assert result.ok, f"{result.log}\n{result.stderr}"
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
    assert not run(solver, tmp_path / "written", netlist.text).ok
    assert not run(solver, tmp_path / "strict", netlist.to_strict().text).ok


def test_an_edited_netlist_without_end_runs(solver: Solver, tmp_path: Path) -> None:
    netlist = _netlist(_HEAD + ".tran 10u 1m")
    with netlist.batch() as batch:
        batch.set_value("R2", "3k")
        batch.directives.add(".options device temp=27")
    edited = batch.result
    assert edited.text.endswith(".tran 10u 1m\n.options device temp=27\n")
    _both(solver, tmp_path, edited)
    values = run(solver, tmp_path / "again", edited.text).plot("Transient")
    assert max(values.real("B")) == pytest.approx(0.75, abs=1e-2)
