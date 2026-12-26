"""Removals beside a comma and across comment and blank lines, run on the solvers (decision 0042).

Twenty results of the removal matrix of ``tests/edits/test_line_edits.py`` for each solver: the
edited netlist runs with the result of the model written on one line without the parameter.
"""

from __future__ import annotations

import itertools
from pathlib import Path

import pytest

from netlistmod import Dialect, Netlist
from tests.edits.test_line_edits import _GAP_LINES, _SEPARATORS, _three
from tests.support import ltspice, ngspice
from tests.support.solvers import Solver

_VALUES = {"is": "1", "n": "2", "rs": "3"}
_PARAMS = {"is": "is=1", "n": "n=2", "rs": "rs=3"}
_CASES = list(itertools.product(_VALUES, _SEPARATORS, _GAP_LINES, (False, True)))[::5][:20]
_IDS = ["-".join(map(str, case)) for case in _CASES]


def _circuit(model: str) -> str:
    return f"gap removal\nV1 in 0 3\nR1 in a 100\nD1 a 0 dm\n{model}\n.op\n.end\n"


def _edited(
    dialect: Dialect, name: str, separator: str, gap: str, parenthesized: bool
) -> tuple[str, str]:
    """The netlist after the removal, and the netlist whose result it must give."""
    statement = _three(_SEPARATORS[separator], _GAP_LINES[gap], parenthesized)
    netlist = Netlist.from_text(_circuit(statement), dialect=dialect)
    edited = netlist.remove_model_param("dm", name).text
    remaining = " ".join(text for other, text in _PARAMS.items() if other != name)
    return edited, _circuit(f".model dm D({remaining})")


def test_there_are_twenty_cases_with_every_separator_and_gap() -> None:
    assert len(_CASES) == 20
    assert {case[1] for case in _CASES} == set(_SEPARATORS)
    assert {case[2] for case in _CASES} == set(_GAP_LINES)
    assert {case[0] for case in _CASES} == set(_VALUES)
    assert {case[3] for case in _CASES} == {False, True}


@pytest.mark.solver("ngspice")
@pytest.mark.parametrize("case", _CASES, ids=_IDS)
def test_ngspice_runs_the_edited_model(
    solver: Solver, tmp_path: Path, case: tuple[str, str, str, bool]
) -> None:
    edited, clean = _edited(Dialect.NGSPICE, *case)
    result = ngspice.op(solver, tmp_path / "edited", edited)["v(a)"]
    assert result == pytest.approx(ngspice.op(solver, tmp_path / "clean", clean)["v(a)"], rel=1e-6)


@pytest.mark.solver("ltspice")
@pytest.mark.parametrize("case", _CASES, ids=_IDS)
def test_ltspice_runs_the_edited_model(
    solver: Solver, tmp_path: Path, case: tuple[str, str, str, bool]
) -> None:
    edited, clean = _edited(Dialect.LTSPICE, *case)
    result = ltspice.run(solver, tmp_path / "edited", edited)
    # LTspice can exit 0 and ignore parameters, logging a syntax error.
    assert result.ok, result.log
    expected = ltspice.run(solver, tmp_path / "clean", clean).voltage("a")
    assert result.voltage("a") == pytest.approx(expected, rel=1e-6)
