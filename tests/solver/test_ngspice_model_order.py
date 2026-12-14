"""Where a model stands beside a value on ngspice R, C and L (decision 0036; issue #47)."""

from __future__ import annotations

from pathlib import Path

import pytest

from netlistmod import DiagnosticCode, Dialect, Netlist, ParseError, SourceText, parse
from tests.support.ngspice import ac, run
from tests.support.solvers import Solver

pytestmark = pytest.mark.solver("ngspice")

# The models' temperature coefficient doubles the value at 127 C, so the impedance at 1e6 rad/s
# shows whether ngspice used the model.
_BASE = (
    "model order\nI1 0 a AC 1\nR9 a 0 1e12\n{line}\n"
    ".model rmod R (tc1=0.01)\n.model cmod C (tc1=0.01)\n.model lmod L (tc1=0.01)\n"
    ".model 2N2 {letter} (tc1=0.01)\n.param rx=1k\n.options temp=127\n"
    ".ac lin 1 159154.9431 159154.9431\n.end\n"
)


def _text(line: str) -> str:
    return _BASE.format(line=line, letter=line[0])


def _value(solver: Solver, tmp_path: Path, text: str, letter: str) -> float:
    """The resistance, capacitance or inductance ngspice gives the element under test."""
    impedance = abs(ac(solver, tmp_path, text)["v(a)"][0])
    return {"R": impedance, "C": 1e-6 / impedance, "L": impedance * 1e-6}[letter]


def _loads(line: str) -> bool:
    try:
        parse(SourceText(_text(line)), Dialect.NGSPICE)
    except ParseError:
        return False
    return True


@pytest.mark.parametrize(
    ("line", "value"),
    [
        ("R1 a 0 1k rmod", 2e3),
        ("R1 a 0 rmod 1k", 2e3),
        ("R1 a 0 rmod {rx}", 2e3),
        ("R1 a 0 rmod '2*rx'", 4e3),
        ("R1 a, 0, 1k, rmod", 2e3),
        ("R1 a,0 1k rmod", 2e3),
        ("R1 a 0 1k 2N2", 2e3),
        ("C1 a, 0, cmod 1n, m=1", 2e-9),
        ("C1 a ,0 cmod 1n", 2e-9),
        ("R1 a 0 rmod r=1k", 2e3),
        ("R1 a 0 rmod m=1 resistance={1k}", 2e3),
        ("C1 a 0 cmod 1n", 2e-9),
        ("C1 a 0 cmod {1n}", 2e-9),
        ("C1 a 0 cmod '1n' m=1", 2e-9),
        ("C1 a 0 cmod c=1n", 2e-9),
        ("C1 a 0 cmod m=1 capacitance=1n", 2e-9),
        ("C1 a 0 cmod ; note\n+ 1n", 2e-9),
        ("L1 a 0 lmod 1u", 2e-6),
        ("L1 a 0 lmod {1u}", 2e-6),
        ("L1 a 0 lmod inductance=1u", 2e-6),
    ],
)
def test_the_accepted_orders_run_and_use_the_model(
    solver: Solver, tmp_path: Path, line: str, value: float
) -> None:
    assert _value(solver, tmp_path, _text(line), line[0]) == pytest.approx(value)
    assert _loads(line)


@pytest.mark.parametrize(
    "line",
    [
        "C1 a 0 1n cmod",
        "C1 a 0 {1n} cmod",
        "C1 a 0 1n cmod m=2",  # the manual's order (3.3.6), which ngspice 47 stops on
        "L1 a 0 1u lmod",
        "C1 a 0 cmod, 1n",
        "C1 a 0 cmod m=2 1n",
        "L1 a 0 lmod l=1u",
        "R1 a 0 r=1k rmod",
        "R1 a 0 {rx} rmod",
        "R1 a 0 '2*rx' rmod",
        "R1 a,0 rmod 1k",
        "R1 a 0 1k rmod, m=1",
        "C1 a,0 cmod 1n",
        "C1 a 0,cmod 1n",
        "C1 a , 0 cmod 1n",
        "C1 a 0 cmod, m=1",
        "L1 a,0 lmod 1u",
        "R1 a 0 rmod 1k 2k",
    ],
)
def test_the_refused_orders_stop_ngspice(solver: Solver, tmp_path: Path, line: str) -> None:
    assert not run(solver, tmp_path, _text(line)).ok
    assert not _loads(line)


@pytest.mark.parametrize(
    "line",
    [
        "C1 a 0 cmod 1n c=2n",
        "C1 a 0 cmod c=1n c=2n",
        "C1 a 0 cmod cap=1n",
        "L1 a 0 lmod 1u inductance=2u",
        "R1 a 0 rmod 1k r=2k",
    ],
)
def test_a_second_value_runs_and_is_refused(solver: Solver, tmp_path: Path, line: str) -> None:
    # ngspice uses one value and drops the other without a word.
    assert run(solver, tmp_path, _text(line)).ok
    assert not _loads(line)


@pytest.mark.parametrize(
    ("line", "value"),
    [
        ("C1 a 0 2N2 1n", 1e-9),
        ("C1 a 0 1n 2N2", 2e-9),  # 2n, read from the name
        ("C1 a 0 2N2", 2e-9),
        ("L1 a 0 2N2 1u", 1e-6),
        ("L1 a 0 1u 2N2", 2e-9),
        ("R1 a 0 2N2 1k", 1e3),
    ],
)
def test_a_digit_leading_model_is_read_as_a_number(
    solver: Solver, tmp_path: Path, line: str, value: float
) -> None:
    # None is doubled, so ngspice does not use the model: the library refuses the line. The one
    # line that uses it, `R1 a 0 1k 2N2`, loads with a warning (DIGIT_LEADING_MODEL).
    assert _value(solver, tmp_path, _text(line), line[0]) == pytest.approx(value)
    assert not _loads(line)


def test_a_comma_can_make_ngspice_run_the_other_order(solver: Solver, tmp_path: Path) -> None:
    # The library refuses it all the same (decision 0036 item 7).
    assert _value(solver, tmp_path, _text("C1 a,0 1n cmod"), "C") == pytest.approx(2e-9)
    assert not _loads("C1 a,0 1n cmod")


@pytest.mark.parametrize(
    ("line", "model", "value"),
    [
        ("R1 a 0 1k", "rmod", 2e3),
        ("R1 a 0 r=1k", "rmod", 2e3),
        ("R1 a 0 {rx}", "rmod", 2e3),
        ("R1 a 0 1k, m=1", "rmod", 2e3),
        ("C1 a 0 1n m=1", "cmod", 2e-9),
        ("C1 a 0 c={1n}", "cmod", 2e-9),
        ("C1 a 0\n+ 1n", "cmod", 2e-9),
        ("L1 a 0 1u", "lmod", 2e-6),
        ("L1 a 0 inductance=1u", "lmod", 2e-6),
    ],
)
def test_set_model_and_set_value_write_lines_that_run(
    solver: Solver, tmp_path: Path, line: str, model: str, value: float
) -> None:
    name = line.split()[0]
    netlist = Netlist.from_text(_text(line), dialect=Dialect.NGSPICE).set_model(name, model)
    assert _value(solver, tmp_path, netlist.text, name[0]) == pytest.approx(value)
    if "," in line:
        return  # `rmod, m=1` would stop ngspice, so remove_value is refused
    # Without its value the line takes one again, where ngspice reads it.
    again = netlist.remove_value(name).set_value(name, str(value))
    assert _value(solver, tmp_path, again.text, name[0]) == pytest.approx(2 * value)


def test_set_model_writes_a_digit_leading_name_where_ngspice_uses_it(
    solver: Solver, tmp_path: Path
) -> None:
    netlist = Netlist.from_text(_text("R1 a 0 1k"), dialect=Dialect.NGSPICE).set_model("R1", "2N2")
    assert "R1 a 0 1k 2N2\n" in netlist.text
    assert _value(solver, tmp_path, netlist.text, "R") == pytest.approx(2e3)
    assert DiagnosticCode.DIGIT_LEADING_MODEL in {found.code for found in netlist.diagnostics}


def test_set_formula_after_a_resistor_model_runs(solver: Solver, tmp_path: Path) -> None:
    netlist = Netlist.from_text(_text("R1 a 0 rmod"), dialect=Dialect.NGSPICE)
    edited = netlist.set_formula("R1", "2*rx")
    assert _value(solver, tmp_path, edited.text, "R") == pytest.approx(4e3)
