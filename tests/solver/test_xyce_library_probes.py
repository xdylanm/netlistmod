"""What xyce does with a library file where the library differs from it (M25; issue #54).

The rows of ``docs/grammars/xyce/discrepancies.md``; ``test_library_runs.py`` has the rest.
"""

from __future__ import annotations

from pathlib import Path

import pytest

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
