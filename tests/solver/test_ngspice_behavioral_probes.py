"""ngspice 47 probes for B and the expression forms of E, G and C (M15 T3 to T5, decision 0016).

Each probe pairs what ngspice does with what the library reads, as the probes of the M15 task
list (section 3.1) found. Every circuit drives ``vx`` to 1 V with ``.op``, and has a 1 V source
through a 1k resistor with a 0 V sense source, a 1k load on ``out``, and ``.param k=2``.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from netlistmod import (
    BehavioralSource,
    Capacitor,
    ControlledSource,
    Dialect,
    EditError,
    Netlist,
    ParseError,
    UnsupportedConstruct,
)
from tests.support.ngspice import ac, run
from tests.support.solvers import Solver

pytestmark = pytest.mark.solver("ngspice")

_BASE = (
    "probe\nV1 in 0 2\nR1 in vx 1k\nR2 vx 0 2k\nVs vx2 0 1\nRs vx2 vs 1k\nVsense vs 0 0\n"
    "R3 out 0 1k\n.param k=2\n{line}\n.op\n.end\n"
)


def _reading(text: str) -> str:
    """The library's reading of the line under test, ``refused`` or ``unsupported``."""
    try:
        netlist = Netlist.from_text(text, dialect=Dialect.NGSPICE)
    except UnsupportedConstruct:
        return "unsupported"
    except ParseError:
        return "refused"
    item = netlist.lines.find_all((BehavioralSource, ControlledSource), recursive=True)[-1].item
    if isinstance(item, BehavioralSource):
        return f"B {item.quantity} {item.expression.text}"
    assert isinstance(item, ControlledSource)
    if item.expression is None:
        return "linear"
    return f"{type(item).__name__} {item.form} {item.expression.text}"


# (line, ngspice runs it, the library's reading)
_PROBES = {
    "b-bare": ("B1 out 0 V=2*v(vx)", True, "B v 2*v(vx)"),
    "b-blanks": ("B1 out 0 V = 2 * v(vx)", True, "B v 2 * v(vx)"),
    "b-braces": ("B1 out 0 v={2*v(vx)}", True, "B v 2*v(vx)"),
    "b-quotes": ("B1 out 0 v='2*v(vx)'", True, "B v 2*v(vx)"),
    "b-brace-param": ("B1 out 0 V={k}*v(vx)", True, "B v {k}*v(vx)"),
    "b-bare-param": ("B1 out 0 V=k*v(vx)", True, "B v k*v(vx)"),
    "b-tc1": ("B1 out 0 V = 2 * v(vx) tc1=0", True, "B v 2 * v(vx)"),
    "b-continued": ("B1 out 0 V = 2 *\n+ v(vx)", True, "B v 2 *\n+ v(vx)"),
    "b-current": ("B1 0 out I=2*i(Vsense)", True, "B i 2*i(Vsense)"),
    "b-v-and-i": ("B1 out 0 V=2 I=1m", False, "refused"),
    "b-none": ("B1 out 0", False, "refused"),
    "b-r": ("B1 out 0 R=1k", False, "refused"),
    "b-p": ("B1 out 0 P=4m", False, "refused"),
    # Review R5: a $ right after a bare expression is part of it to ngspice, which stops.
    "b-dollar": ("B1 out 0 V=2*v(vx)$c", False, "B v 2*v(vx)"),
    "b-time": ("B1 out 0 V=2+time", True, "B v 2+time"),
    "b-ternary": ("B1 out 0 V = v(vx) > 0.5 ? 2 : 0", True, "B v v(vx) > 0.5 ? 2 : 0"),
    "b-pwl": ("B1 out 0 V = pwl(v(vx), 0,0, 1,2, 2,4)", True, "B v pwl(v(vx), 0,0, 1,2, 2,4)"),
    # Review R1: reads into an instance of sub (Vq, then a divider to n).
    "b-into-node": (
        ".subckt sub a\nVq a b 0\nR1 b n 1k\nR2 n 0 1k\n.ends\nX1 vx sub\n" + "B1 out 0 V=v(x1.n)",
        True,
        "B v v(x1.n)",
    ),
    "b-into-source": (
        ".subckt sub a\nVq a b 0\nR1 b n 1k\nR2 n 0 1k\n.ends\nX1 vx sub\n"
        + "B1 out 0 V=1k*i(v.x1.vq)",
        True,
        "B v 1k*i(v.x1.vq)",
    ),
    "b-into-source-short": (
        ".subckt sub a\nVq a b 0\nR1 b n 1k\nR2 n 0 1k\n.ends\nX1 vx sub\n"
        + "B1 out 0 V=1k*i(x1.vq)",
        False,
        "B v 1k*i(x1.vq)",
    ),
    # Review R2: `value` after the output nodes is the keyword, to ngspice too.
    "e-value-node": ("Rv value 0 1k\nE1 out 0 value 0 2", False, "refused"),
    "g-value-node": ("Rv value 0 1k\nG1 0 out value 0 1m", False, "refused"),
    # Review R6: ngspice reads `value` as the keyword in every node position of E and G.
    "e-value-out": ("Rv value 0 1k\nE1 value 0 vx 0 2", False, "refused"),
    "e-value-out-minus": ("Rv value 0 1k\nE1 out value vx 0 2", False, "refused"),
    "e-value-control-minus": ("Rv value 0 1k\nE1 out 0 vx value 2", False, "refused"),
    "h-value-out": ("Rv value 0 1k\nH1 value 0 Vsense 1k", True, "linear"),
    "f-value-source": ("value vx vq 0\nRq vq 0 1k\nF1 0 out value 2", True, "linear"),
    "h-value-source": ("value vx vq 0\nRq vq 0 1k\nH1 out 0 value 1k", True, "linear"),
    # Review R4: ngspice joins a braced or quoted expression over a + line; the library refuses.
    "e-value-continued": ("E1 out 0 value={2*\n+ v(vx)}", True, "refused"),
    "e-vol-continued": ("E1 out 0 vol='2*\n+ v(vx)'", True, "refused"),
    "b-quoted-continued": ("B1 out 0 V='2*\n+ v(vx)'", True, "refused"),
    "e-vol-quotes": ("E1 out 0 vol='2*v(vx)'", True, "Vcvs vol 2*v(vx)"),
    "e-vol-braces": ("E1 out 0 vol={2*v(vx)}", True, "Vcvs vol 2*v(vx)"),
    "e-vol-bare": ("E1 out 0 vol=2*v(vx)", False, "refused"),
    "e-value": ("E1 out 0 value={2*v(vx)}", True, "Vcvs value 2*v(vx)"),
    "e-value-no-equals": ("E1 out 0 value {2*v(vx)}", True, "Vcvs value 2*v(vx)"),
    "g-cur-m": ("G1 0 out cur='1m*v(vx)' m=2", True, "Vccs cur 1m*v(vx)"),
    "g-value": ("G1 0 out value={2m*v(vx)}", True, "Vccs value 2m*v(vx)"),
    "e-laplace": ("E1 out 0 LAPLACE {v(vx)} {2}", False, "refused"),
}


@pytest.mark.parametrize("case", sorted(_PROBES))
def test_behavioral_probes(solver: Solver, tmp_path: Path, case: str) -> None:
    line, ngspice_runs, reading = _PROBES[case]
    text = _BASE.format(line=line)
    assert run(solver, tmp_path, text).ok is ngspice_runs
    assert _reading(text) == reading


def test_the_charge_form_runs_and_loads(solver: Solver, tmp_path: Path) -> None:
    text = _BASE.format(line="C9 out 0 q='1u*v(out)'")
    assert run(solver, tmp_path, text).ok
    capacitor = Netlist.from_text(text, dialect=Dialect.NGSPICE).element("C9")
    assert getattr(capacitor, "charge").text == "1u*v(out)"


_CHARGE_AC = (
    "probe\nV1 in 0 AC 1\nR1 in out 1k\n{line}\n.model cmod C (cap=1u)\n"
    ".ac lin 1 159.155k 159.155k\n.end\n"
)


@pytest.mark.parametrize(
    ("line", "magnitude"),
    [
        ("C9 out 0 q='1n*v(out)'", 2**-0.5),
        ("C9 out 0 cmod q='1n*v(out)'", 2**-0.5),
        ("C9 out 0 q='1n*v(out)' cmod", 2**-0.5),
        ("C9 out 0 cmod", 1e-3),
    ],
)
def test_ngspice_ignores_a_model_on_the_charge_form(
    solver: Solver, tmp_path: Path, line: str, magnitude: float
) -> None:
    # Issue #28: the charge form is 1n (the corner of 1k and 1n is 159.155 kHz) whether a model
    # is written before `q=`, after it or not at all; the same model makes a plain C 1u. So
    # set_model refuses the charge form rather than add a model ngspice ignores.
    out = ac(solver, tmp_path, _CHARGE_AC.format(line=line))["v(out)"][0]
    assert abs(out) == pytest.approx(magnitude, rel=1e-4)


@pytest.mark.parametrize(
    ("line", "magnitude"),
    [
        ("C9 out 0 cmod q='1n*v(out)' m=2", 5**-0.5),
        ("C9 out 0 q='1n*v(out)' cmod m=2", 5**-0.5),
        ("C9 out 0 q='1n*v(out)' m=2 cmod", 5**-0.5),
        ("C9 out 0 nomod q='1n*v(out)'", 2**-0.5),
        ("C9 out 0 dmod q='1n*v(out)'\n.model dmod D", 2**-0.5),
        ("C9 out 0\n+ cmod q='1n*v(out)'", 2**-0.5),
        ("C9 out 0 q='1n*v(out)' l=10u w=10u", 2**-0.5),
    ],
)
def test_a_model_beside_the_charge_form_loads_with_it_and_a_warning(
    solver: Solver, tmp_path: Path, line: str, magnitude: float
) -> None:
    # Issue #43 (decision 0038 item 1): ngspice runs the charge (m=2 makes it 2n) and ignores the
    # model, undefined or not, and the geometry; the library reads the charge form, keeps the
    # model and warns. Without the model the line runs the same.
    text = _CHARGE_AC.format(line=line)
    out = ac(solver, tmp_path / "with", text)["v(out)"][0]
    assert abs(out) == pytest.approx(magnitude, rel=1e-4)
    netlist = Netlist.from_text(text, dialect=Dialect.NGSPICE)
    capacitor = netlist.element("C9")
    assert isinstance(capacitor, Capacitor) and capacitor.charge is not None
    if capacitor.model is None:
        return
    assert [d.code.value for d in netlist.diagnostics] == ["MODEL_IGNORED"]
    without = netlist.remove_model("C9")
    assert abs(ac(solver, tmp_path / "without", without.text)["v(out)"][0]) == pytest.approx(
        magnitude, rel=1e-4
    )


@pytest.mark.parametrize(
    ("line", "magnitude"),
    [
        ("C9 out 0 1u q='1n*v(out)'", 2**-0.5),
        ("C9 out 0 {1u} q='1n*v(out)'", 1.0),
        ("C9 out 0 1u cmod q='1n*v(out)'", 2**-0.5),
        ("C9 out 0 cmod 1u q='1n*v(out)'", 2**-0.5),
        ("C9 out 0 c=1u q='1n*v(out)'", 2**-0.5),
        ("C9 out 0 q='1n*v(out)' 1u", 2**-0.5),
        ("C9 out 0 q='1n*v(out)' c=1u", 2**-0.5),
        ("C9 out 0 q='1n*v(out)' cmod 1u", 2**-0.5),
    ],
)
def test_a_value_beside_the_charge_form_runs_one_of_them_and_is_refused(
    solver: Solver, tmp_path: Path, line: str, magnitude: float
) -> None:
    # Issue #43 (decision 0038 item 2): ngspice ignores a plain value beside `q=` and runs a
    # braced one as a constant charge (|v(out)| is 1), without a word; the line is refused.
    text = _CHARGE_AC.format(line=line)
    assert abs(ac(solver, tmp_path, text)["v(out)"][0]) == pytest.approx(magnitude, rel=1e-4)
    assert _reading(text) == "refused"


def test_a_parameter_before_the_charge_counts_only_after_a_model(
    solver: Solver, tmp_path: Path
) -> None:
    # Decision 0038 item 3: `m=2` before `q=` makes the charge 2n after a model, and is ignored
    # without one, so remove_model refuses such a line, and the library refuses the line without
    # its model.
    text = _CHARGE_AC.format(line="C9 out 0 cmod m=2 q='1n*v(out)'")
    assert abs(ac(solver, tmp_path / "model", text)["v(out)"][0]) == pytest.approx(
        5**-0.5, rel=1e-4
    )
    alone = _CHARGE_AC.format(line="C9 out 0 m=2 q='1n*v(out)'")
    assert abs(ac(solver, tmp_path / "alone", alone)["v(out)"][0]) == pytest.approx(
        2**-0.5, rel=1e-4
    )
    assert _reading(alone) == "refused"
    with pytest.raises(EditError, match="parameters between its model and its charge"):
        Netlist.from_text(text, dialect=Dialect.NGSPICE).remove_model("C9")


@pytest.mark.parametrize("line", ["C9 out 0 q=1n", "C9 out 0 cmod q=1n"])
def test_a_number_as_the_charge_stops_ngspice_and_is_refused(
    solver: Solver, tmp_path: Path, line: str
) -> None:
    text = _CHARGE_AC.format(line=line)
    assert not run(solver, tmp_path, text).ok
    assert _reading(text) == "refused"


@pytest.mark.parametrize(
    ("line", "magnitude"),
    [
        ("C9 out 0 q='1n*v(out)'", 2**-0.5),
        ("C9 out 0 1u", 1e-3),
        ("C9 out 0 1u q='1n*v(out)'", 2**-0.5),
        ("C9 out 0 c=1u q={1n*v(out)}", 2**-0.5),
        ("C9 out 0 {1u} q='1n*v(out)'", 1.0),
        ("C9 out 0 '1u' q='1n*v(out)'", 1.0),
        ("C9 out 0 q='1n*v(out)' q=1", 2**-0.5),
        ("C9 out 0 q='1n*v(out)' Q={2n*v(out)}", 2**-0.5),
    ],
)
def test_ngspice_runs_one_charge_whatever_stands_beside_it(
    solver: Solver, tmp_path: Path, line: str, magnitude: float
) -> None:
    # Issue #45: beside `q=` a plain value is ignored, a braced or quoted value is the charge
    # itself (a constant, so no current flows and |v(out)| is 1), and a second `q=` is ignored, so
    # set_value, set_formula and set_param refuse to write any of them.
    out = ac(solver, tmp_path, _CHARGE_AC.format(line=line))["v(out)"][0]
    assert abs(out) == pytest.approx(magnitude, rel=1e-4)


def _out(solver: Solver, folder: Path, netlist: Netlist) -> float:
    result = run(solver, folder, netlist.text)
    assert result.ok, result.log
    return result.voltage("out")


@pytest.mark.parametrize(
    "line", ["B1 out 0 V=2*v(vx)", "E1 out 0 vol='2*v(vx)'", "G1 0 out cur='2m*v(vx)'"]
)
def test_an_edited_expression_moves_the_result(solver: Solver, tmp_path: Path, line: str) -> None:
    # V(vx) = 4/3 V: 2 V over 1k and 2k.
    netlist = Netlist.from_text(_BASE.format(line=line), dialect=Dialect.NGSPICE)
    before = _out(solver, tmp_path / "before", netlist)
    designator = line.split()[0]
    edited = netlist.set_expression(designator, "3*v(vx)" if designator != "G1" else "3m*v(vx)")
    after = _out(solver, tmp_path / "after", edited)
    assert before == pytest.approx(2 * 4 / 3, rel=1e-6)
    assert after == pytest.approx(3 * 4 / 3, rel=1e-6)
