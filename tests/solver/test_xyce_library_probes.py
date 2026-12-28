"""What xyce does with a library file where the library differs from it (M25, M26; issue #54).

The rows of ``docs/grammars/xyce/discrepancies.md``; ``test_library_runs.py`` has the rest.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from netlistmod import Dialect, Library, ParseError
from tests.support import xyce
from tests.support.solvers import Solver

_NETLIST = 'title\nV1 a 0 1\nR0 a b 1k\n.include "m.lib"\nR1 b 0 {p}\n.op\n.end\n'


@pytest.mark.solver("xyce")
def test_a_library_with_a_bom_stops_xyce(solver: Solver, tmp_path: Path) -> None:
    (tmp_path / "m.lib").write_bytes("\ufeff* c\n.param p=3k\n".encode())
    result = xyce.run(solver, tmp_path, _NETLIST)
    assert not result.ok
    assert "Unrecognized line" in f"{result.log}\n{result.stderr}"


@pytest.mark.solver("xyce")
def test_text_after_end_in_a_library_is_not_read(solver: Solver, tmp_path: Path) -> None:
    (tmp_path / "m.lib").write_bytes(b".param p=3k\n.end\n.param p=1k\n* c\n")
    assert xyce.op(solver, tmp_path, _NETLIST)["b"] == pytest.approx(0.75)


_CALL = 'title\nV1 a 0 1\nR0 a b 1k\n.lib "m.lib" tt\nR1 b 0 {p}\n.op\n.end\n'
_SECTION = ".lib tt\n.param p=3k\n.endl tt\n"
_PREPROCESS = ".PREPROCESS REPLACEGROUND TRUE\n"

# Files that xyce runs and the library refuses (decision 0044).
_REFUSED = {
    "nested": ".lib tt\n.param p=3k\n.lib ss\n.param p=1k\n.endl ss\n.endl tt\n",
    "no-endl": ".lib tt\n.param p=3k\n",
    "end-inside": ".lib tt\n.param p=3k\n.end\n.endl tt\n",
    "endl-two-names": ".lib tt\n.param p=3k\n.endl tt foo\n",
    "subckt-across": ".lib tt\n.param p=3k\n.subckt s x y\nR1 x y 1\n.endl tt\n.ends\n",
}


@pytest.mark.parametrize("case", _REFUSED)
@pytest.mark.solver("xyce")
def test_xyce_runs_a_structure_that_the_library_refuses(
    case: str, solver: Solver, tmp_path: Path
) -> None:
    (tmp_path / "m.lib").write_bytes(_REFUSED[case].encode())
    assert xyce.op(solver, tmp_path, _CALL)["b"] == pytest.approx(0.75)
    with pytest.raises(ParseError):
        Library.from_text(_REFUSED[case], dialect=Dialect("xyce"))


@pytest.mark.solver("xyce")
def test_xyce_finds_a_name_outside_the_sections(solver: Solver, tmp_path: Path) -> None:
    text = ".param p=3k\n.lib tt\n.subckt s x y\nR1 x y {p}\n.ends\n.endl tt\n"
    (tmp_path / "m.lib").write_bytes(text.encode())
    netlist = _CALL.replace("R1 b 0 {p}", "X1 b 0 s")
    assert xyce.op(solver, tmp_path, netlist)["b"] == pytest.approx(0.75)
    section = Library.from_text(text, dialect=Dialect("xyce")).section("tt")
    assert [(d.code.value, d.severity) for d in section.diagnostics] == [
        ("UNRESOLVED_PARAM", "info")
    ]


@pytest.mark.parametrize("call", ['.include "m.lib"', '.lib "m.lib" tt'], ids=["include", "lib"])
@pytest.mark.solver("xyce")
def test_replaceground_in_an_included_file_is_ignored(
    call: str, solver: Solver, tmp_path: Path
) -> None:
    text = _PREPROCESS if call.startswith(".include") else f".lib tt\n{_PREPROCESS}.endl tt\n"
    (tmp_path / "m.lib").write_bytes(text.encode())
    netlist = f"title\nV1 a 0 1\nR0 a b 1k\n{call}\nR1 b gnd 3k\n.op\n.end\n"
    # `gnd` is a node of its own, so no current flows.
    assert xyce.op(solver, tmp_path, netlist)["b"] == pytest.approx(1.0)
    # The control: the directive in the netlist makes `gnd` the ground net.
    control = f"title\n{_PREPROCESS}V1 a 0 1\nR0 a b 1k\nR1 b gnd 3k\n.op\n.end\n"
    assert xyce.op(solver, tmp_path, control)["b"] == pytest.approx(0.75)
