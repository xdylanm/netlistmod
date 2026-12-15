"""A value given twice on ngspice R, C and L (issue #48).

ngspice 47 uses the last value, and stops on `l=` after an L's keyword value. The library read
the first, so it refuses these lines. The circuit is the one of `test_ngspice_model_order.py`,
whose models double the value, so the result also shows whether the model was used.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.solver.test_ngspice_model_order import _loads, _text, _value
from tests.support.ngspice import run
from tests.support.solvers import Solver

pytestmark = pytest.mark.solver("ngspice")


@pytest.mark.parametrize(
    ("line", "value"),
    [
        ("R1 a 0 1k r=2k", 2e3),
        ("R1 a 0 1k R={2k}", 2e3),
        ("R1 a 0 1k resistance=2k", 2e3),
        ("R1 a 0 1k tc1=0 r=2k", 2e3),
        ("R1 a 0 r=1k r=2k", 2e3),
        ("R1 a 0 resistance=1k r=2k", 2e3),
        ("R1 a 0 r=1k resistance=2k", 2e3),
        ("R1 a 0 1k rmod r=2k", 4e3),
        ("R1 a 0 1k 2k", 2e3),
        ("R1 a 0 1k 2", 2.0),
        ("R1 a 0 1k {2k}", 2e3),
        ("R1 a 0 '1k' '2k'", 2e3),
        ("R1 a 0 r=1k 2k", 2e3),
        ("R1 a 0 1k rmod 2k", 4e3),
        ("C1 a 0 1n c=2n", 2e-9),
        ("C1 a 0 1n cap=2n", 2e-9),
        ("C1 a 0 1n capacitance=2n", 2e-9),
        ("C1 a 0 c=1n c=2n", 2e-9),
        ("C1 a 0 c=1n cap=2n", 2e-9),
        ("C1 a 0 1n 2n", 2e-9),
        ("L1 a 0 1u l=2u", 2e-6),
        ("L1 a 0 1u inductance=2u", 2e-6),
        ("L1 a 0 l=1u inductance=2u", 2e-6),
        ("L1 a 0 1u 2u", 2e-6),
    ],
)
def test_ngspice_uses_the_last_value_and_the_line_is_refused(
    solver: Solver, tmp_path: Path, line: str, value: float
) -> None:
    assert _value(solver, tmp_path, _text(line), line[0]) == pytest.approx(value)
    assert not _loads(line)


@pytest.mark.parametrize(
    "line",
    [
        "L1 a 0 l=1u l=2u",
        "L1 a 0 inductance=1u l=2u",
        "R1 a 0 1k m=1 2k",
        "R1 a 0 1k tc1=0 2k",
        "C1 a 0 1n m=1 2n",
        "L1 a 0 1u m=1 {2u}",
        "R1 a 0 1k rmod m=1 2k",
        "R1 a 0 r=1k m=1 2k",
        "R1 a 0 resistance=1k 2k",
        "C1 a 0 capacitance=1n 2n",
        "L1 a 0 inductance=1u 2u",
    ],
)
def test_ngspice_stops_on_these_and_the_line_is_refused(
    solver: Solver, tmp_path: Path, line: str
) -> None:
    # `l=` after an L's keyword value, and a positional value after a parameter or a long keyword.
    assert not run(solver, tmp_path, _text(line)).ok
    assert not _loads(line)


def test_a_value_after_tc_is_its_second_coefficient(solver: Solver, tmp_path: Path) -> None:
    # ngspice reads `tc=0.01 0` as tc1 and tc2; the library does not read the list.
    line = "R1 a 0 1k tc=0.01 0"
    assert _value(solver, tmp_path, _text(line), "R") == pytest.approx(2e3)
    assert not _loads(line)


@pytest.mark.parametrize(
    ("line", "value"),
    [("R1 a 0 1k l=2u w=1u", 1e3), ("C1 a 0 1n l=2u", 1e-9), ("R1 a 0 1k", 1e3)],
)
def test_a_length_is_not_a_second_value(
    solver: Solver, tmp_path: Path, line: str, value: float
) -> None:
    assert _value(solver, tmp_path, _text(line), line[0]) == pytest.approx(value)
    assert _loads(line)
