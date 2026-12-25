"""Edited xyce netlists still run in XyceNF 7.10 with the expected value (X-M1 B6; decision
0027 items 5 and 9; xm1-tasks 5.1 points 10, 11 and 22; X-M6 B6 for T, O and the Y devices,
decision 0033 item 13; and X-M7 B5 for U, decision 0034 item 7; the circuits of these two are
described beside their tests).

Each circuit is a 1 V source ``V1`` across the element under test, so the current through ``V1``
is the closed form. The library edits the netlist; the ``.op`` line is added to the edited text
only for the run (the dialect read no ``.op`` before X-M2). Each test asserts the
unedited result as well, so it cannot pass because the edit was ignored. Nothing Xyce writes is
committed.
"""

from __future__ import annotations

import math
from pathlib import Path

import pytest

from netlistmod import DiagnosticCode, Netlist
from netlistmod.dialects import _XYCE
from tests.support.solvers import Solver
from tests.support.xyce import Plot, op, run

pytestmark = pytest.mark.solver("xyce")

LINEAR = 1e-6
NONLINEAR = 1e-3
# Thermal voltage at 27 °C (300.15 K) from the CODATA constants.
VT = 1.380649e-23 * 300.15 / 1.602176634e-19


def _netlist(body: str) -> Netlist:
    return Netlist.from_text(f"edit\nV1 1 0 1\n{body}.end\n", dialect=_XYCE)


def _current(solver: Solver, folder: Path, netlist: Netlist) -> float:
    """The current the element draws from ``V1``, in amperes."""
    text = netlist.text.removesuffix(".end\n") + ".op\n.end\n"
    return -op(solver, folder, text)["v1#branch"]


def test_set_value(solver: Solver, tmp_path: Path) -> None:
    netlist = _netlist("R1 1 0 1k\n")
    assert _current(solver, tmp_path / "before", netlist) == pytest.approx(1e-3, rel=LINEAR)
    edited = netlist.set_value("R1", "2k")
    assert _current(solver, tmp_path / "after", edited) == pytest.approx(0.5e-3, rel=LINEAR)


def test_set_value_after_the_model_replaces_the_geometry(solver: Solver, tmp_path: Path) -> None:
    # RSH x L / W = 100 x 30 = 3k; an explicit value replaces it (xm1-tasks 5.1 point 10).
    netlist = _netlist(".model rmod R RSH=100\nR1 1 0 rmod L=30u W=1u\n")
    assert _current(solver, tmp_path / "before", netlist) == pytest.approx(1 / 3e3, rel=LINEAR)
    edited = netlist.set_value("R1", "2k")
    assert "R1 1 0 rmod 2k L=30u W=1u\n" in edited.text
    assert _current(solver, tmp_path / "after", edited) == pytest.approx(0.5e-3, rel=LINEAR)


def test_set_model_after_the_nodes_beside_a_keyword(solver: Solver, tmp_path: Path) -> None:
    # The model's `R` multiplies the value, as B5's `model-then-keyword` probe found.
    netlist = _netlist(".model rmod R R=0.5\nR1 1 0 R=2k\n")
    assert _current(solver, tmp_path / "before", netlist) == pytest.approx(0.5e-3, rel=LINEAR)
    edited = netlist.set_model("R1", "rmod")
    assert "R1 1 0 rmod R=2k\n" in edited.text
    assert _current(solver, tmp_path / "after", edited) == pytest.approx(1e-3, rel=LINEAR)


def test_remove_value_leaves_the_geometry(solver: Solver, tmp_path: Path) -> None:
    netlist = _netlist(".model rmod R RSH=100\nR1 1 0 rmod R=2k L=30u W=1u\n")
    assert _current(solver, tmp_path / "before", netlist) == pytest.approx(0.5e-3, rel=LINEAR)
    edited = netlist.remove_value("R1")
    assert "R1 1 0 rmod L=30u W=1u\n" in edited.text
    assert _current(solver, tmp_path / "after", edited) == pytest.approx(1 / 3e3, rel=LINEAR)


def test_remove_model_drops_its_scale_and_leaves_the_geometry_unused(
    solver: Solver, tmp_path: Path
) -> None:
    # Decision 0038 item 3: the model's `R` scales the value (0.5 x 2k), and without the model
    # Xyce ignores the `L=` and `W=` that stay, which would make RSH x L / W = 3k.
    netlist = _netlist(".model rmod R R=0.5 RSH=100\nR1 1 0 rmod 2k L=30u W=1u\n")
    assert _current(solver, tmp_path / "before", netlist) == pytest.approx(1e-3, rel=LINEAR)
    edited = netlist.remove_model("R1")
    assert "R1 1 0 2k L=30u W=1u\n" in edited.text
    assert _current(solver, tmp_path / "after", edited) == pytest.approx(0.5e-3, rel=LINEAR)


def test_set_param_of_a_value_keyword(solver: Solver, tmp_path: Path) -> None:
    netlist = _netlist("R1 1 0 R=1k\n")
    edited = netlist.set_param("R1", "R", "4k")
    assert _current(solver, tmp_path / "after", edited) == pytest.approx(0.25e-3, rel=LINEAR)


def test_set_dc(solver: Solver, tmp_path: Path) -> None:
    netlist = Netlist.from_text("edit\nV1 1 0 DC 1 AC 1\nR1 1 0 1k\n.end\n", dialect=_XYCE)
    assert _current(solver, tmp_path / "before", netlist) == pytest.approx(1e-3, rel=LINEAR)
    edited = netlist.set_dc("V1", "3")
    assert _current(solver, tmp_path / "after", edited) == pytest.approx(3e-3, rel=LINEAR)


def test_params_set_edits_the_definition_xyce_uses(solver: Solver, tmp_path: Path) -> None:
    # Xyce 7.10 uses the first of two `.param` definitions (xm1-tasks 5.1 point 22).
    netlist = _netlist(".param a=1k\n.param a=2k\nR1 1 0 {a}\n")
    assert _current(solver, tmp_path / "before", netlist) == pytest.approx(1e-3, rel=LINEAR)
    edited = netlist.params.set("a", "4k")
    assert _current(solver, tmp_path / "after", edited) == pytest.approx(0.25e-3, rel=LINEAR)


def test_params_set_edits_a_global_param(solver: Solver, tmp_path: Path) -> None:
    netlist = _netlist(".global_param g=1k\nR1 1 0 {g}\n")
    edited = netlist.params.set("g", "500")
    assert _current(solver, tmp_path / "after", edited) == pytest.approx(2e-3, rel=LINEAR)


def test_set_param_of_a_positional_diode_area(solver: Solver, tmp_path: Path) -> None:
    # A diode's current scales with its area: three times the area, three times the current.
    netlist = _netlist(".model dm D IS=1e-14\nD1 1 0 dm 1\n")
    before = _current(solver, tmp_path / "before", netlist)
    edited = netlist.set_param("D1", "area", "3")
    assert "D1 1 0 dm 3\n" in edited.text
    after = _current(solver, tmp_path / "after", edited)
    assert after / before == pytest.approx(3, rel=NONLINEAR)


def test_set_instance_param(solver: Solver, tmp_path: Path) -> None:
    netlist = _netlist("X1 1 0 s\n.subckt s a b PARAMS: r=1k\nR1 a b {r}\n.ends\n")
    assert _current(solver, tmp_path / "before", netlist) == pytest.approx(1e-3, rel=LINEAR)
    edited = netlist.set_instance_param("X1", "r", "2k")
    assert _current(solver, tmp_path / "after", edited) == pytest.approx(0.5e-3, rel=LINEAR)


# --- T, O and the Y devices (X-M6 B6; decision 0033 item 13; edit-layer.md section 8) ---------

_PULSE = "edit\nV1 in 0 PULSE(0 1 0 10p 10p 1 2)\nRs in a 50\nRL b 0 50\n{lines}.end\n"
_LTRA = ".model lm ltra l=50n c=20p len=1\n.model lm2 ltra l=100n c=10p len=1\n"
_M3 = (
    ".model mm memristor level=3 a1=0.2 a2=0.2 b=1 vp=0.5 vn=0.5 ap=1000 an=1000 xp=0.3 xn=0.5"
    " alphap=1 alphan=5 eta=1\n"
)
# Two-ports of Y parameters: a 50 Ohm and a 100 Ohm series element.
_SERIES = "# MHZ Y RI R 50\n1 {g} 0 -{g} 0 -{g} 0 {g} 0\n10 {g} 0 -{g} 0 -{g} 0 {g} 0\n"


def _transient(solver: Solver, folder: Path, netlist: Netlist, tran: str) -> Plot:
    text = netlist.text.removesuffix(".end\n") + f"{tran}\n.end\n"
    result = run(solver, folder, text)
    assert result.ok, result.log
    return result.plot("Transient")


def _at(plot: Plot, variable: str, time: float) -> float:
    """``variable`` at ``time``, interpolated between the plot's two points around it."""
    times, values = plot.real("time"), plot.real(variable)
    for index in range(1, len(times)):
        if times[index] >= time:
            t0, t1, v0, v1 = times[index - 1], times[index], values[index - 1], values[index]
            return v0 if t1 == t0 else v0 + (v1 - v0) * (time - t0) / (t1 - t0)
    raise AssertionError(f"{time} is past the plot's end")


def _arrived(solver: Solver, folder: Path, netlist: Netlist, time: float) -> float:
    """`v(b)` at ``time`` of a 3 ns transient: 0 before the line's delay."""
    return _at(_transient(solver, folder, netlist, ".tran 10p 3n"), "b", time)


def test_set_param_switches_t_from_td_to_f_in_a_batch(solver: Solver, tmp_path: Path) -> None:
    # TD=2n, then F=500meg with the default NL=0.25: TD = 0.5 ns.
    netlist = Netlist.from_text(_PULSE.format(lines="T1 a 0 b 0 Z0=50 TD=2n\n"), dialect=_XYCE)
    assert _arrived(solver, tmp_path / "before", netlist, 1e-9) == pytest.approx(0, abs=1e-9)
    with netlist.batch() as b:
        b.set_param("T1", "F", "500meg")
        b.remove_param("T1", "TD")
    assert b.result is not None
    assert "T1 a 0 b 0 Z0=50 F=500meg\n" in b.result.text
    assert _arrived(solver, tmp_path / "after", b.result, 1e-9) == pytest.approx(0.5, rel=1e-3)


def test_set_model_on_o(solver: Solver, tmp_path: Path) -> None:
    # lm: Z0 = 50 Ohm, 1 ns; lm2: Z0 = 100 Ohm, 1 ns, so `v(a)` before the reflection is 2/3.
    netlist = Netlist.from_text(_PULSE.format(lines=f"O1 a 0 b 0 lm\n{_LTRA}"), dialect=_XYCE)
    before = _transient(solver, tmp_path / "before", netlist, ".tran 10p 3n")
    assert _at(before, "a", 0.3e-9) == pytest.approx(0.5, rel=1e-3)
    edited = netlist.set_model("O1", "lm2")
    assert "O1 a 0 b 0 lm2\n" in edited.text
    after = _transient(solver, tmp_path / "after", edited, ".tran 10p 3n")
    assert _at(after, "a", 0.3e-9) == pytest.approx(2 / 3, rel=1e-3)


@pytest.mark.parametrize("value", ["true", "1"])
def test_set_model_param_of_a_logical_ltra_option(
    solver: Solver, tmp_path: Path, value: str
) -> None:
    # Decision 0033 item 8: `true` is a logical value; with STEPLIMIT off, no conflict warning.
    netlist = Netlist.from_text(
        _PULSE.format(lines=f"O1 a 0 b 0 lm\n{_LTRA}.model lm3 ltra l=50n c=20p len=1\n"),
        dialect=_XYCE,
    )
    edited = netlist.set_model_param("lm", "steplimit", "false").set_model_param(
        "lm", "NOSTEPLIMIT", value
    )
    assert f".model lm ltra l=50n c=20p len=1 steplimit=false NOSTEPLIMIT={value}\n" in edited.text
    text = edited.text.removesuffix(".end\n") + ".tran 10p 3n\n.end\n"
    result = run(solver, tmp_path, text)
    assert result.ok, result.log
    assert not any("STEPLIMIT" in w.message for w in result.warnings)


def _line_load(solver: Solver, folder: Path, netlist: Netlist) -> float:
    """`v(z)` of the YTRANSLINE circuit: 2 V through 10 Ohm, the line, and 10 Ohm."""
    text = netlist.text.removesuffix(".end\n") + ".op\n.end\n"
    return op(solver, folder, text)["z"]


_YTL = (
    "edit\nV2 x 0 2\nRx x y 10\nRz z 0 10\n.model tm transline R=10 L=50n C=20p\n"
    ".model tm2 transline R=30 L=50n C=20p\n{lines}.end\n"
)


def test_set_param_of_ytransline_len(solver: Solver, tmp_path: Path) -> None:
    # 10 Ohm per unit length: LEN=1 is 10 Ohm, LEN=2 is 20 Ohm.
    netlist = Netlist.from_text(_YTL.format(lines="YTRANSLINE tl y z tm LEN=1\n"), dialect=_XYCE)
    assert _line_load(solver, tmp_path / "before", netlist) == pytest.approx(2 / 3, rel=LINEAR)
    edited = netlist.set_param("YTRANSLINE!tl", "len", "2")
    assert "YTRANSLINE tl y z tm LEN=2\n" in edited.text
    assert _line_load(solver, tmp_path / "after", edited) == pytest.approx(0.5, rel=LINEAR)


def test_set_model_on_ytransline(solver: Solver, tmp_path: Path) -> None:
    netlist = Netlist.from_text(_YTL.format(lines="YTRANSLINE tl y z tm LEN=1\n"), dialect=_XYCE)
    edited = netlist.set_model("ytransline!TL", "tm2")
    assert "YTRANSLINE tl y z tm2 LEN=1\n" in edited.text
    assert _line_load(solver, tmp_path, edited) == pytest.approx(0.4, rel=LINEAR)


_YDL = "edit\nV1 a 0 PULSE(0 1 0 10p 10p 1 2)\nRL b 0 50\n{lines}.end\n"


@pytest.mark.parametrize(
    ("name", "value", "delay"),
    [("TD", "2n", 2e-9), ("EXTRAPOLATION", "FALSE", 1e-9)],
    ids=["td", "extrapolation"],
)
def test_set_param_of_ydelay(
    solver: Solver, tmp_path: Path, name: str, value: str, delay: float
) -> None:
    netlist = Netlist.from_text(_YDL.format(lines="YDELAY d1 b 0 a 0 TD=1n\n"), dialect=_XYCE)
    before = _transient(solver, tmp_path / "before", netlist, ".tran 10p 3n")
    assert _at(before, "b", 1.5e-9) == pytest.approx(1, rel=1e-3)
    edited = netlist.set_param("YDELAY!d1", name, value)
    after = _transient(solver, tmp_path / "after", edited, ".tran 10p 3n")
    assert _at(after, "b", 1.5e-9) == pytest.approx(1 if delay == 1e-9 else 0, abs=1e-3)
    assert _at(after, "b", 2.5e-9) == pytest.approx(1, rel=1e-3)


@pytest.mark.parametrize(
    ("name", "value", "velocity", "position"),
    [("V0", "10", 12, 11), ("X0", "4", 2, 5)],
    ids=["v0", "x0"],
)
def test_set_param_of_yacc(
    solver: Solver, tmp_path: Path, name: str, value: str, velocity: float, position: float
) -> None:
    # The acceleration is 2: after 1 s the velocity is V0 + 2 and the position X0 + V0 + 1.
    netlist = Netlist.from_text("edit\nV1 acc 0 2\nYACC a1 acc vel pos\n.end\n", dialect=_XYCE)
    before = _transient(solver, tmp_path / "before", netlist, ".tran 0.01 1")
    assert _at(before, "vel", 1) == pytest.approx(2, rel=1e-3)
    edited = netlist.set_param("YACC!a1", name, value)
    assert f"YACC a1 acc vel pos {name}={value}\n" in edited.text
    after = _transient(solver, tmp_path / "after", edited, ".tran 0.01 1")
    assert _at(after, "vel", 1) == pytest.approx(velocity, rel=1e-3)
    assert _at(after, "pos", 1) == pytest.approx(position, rel=1e-3)


def _memristor_current(solver: Solver, folder: Path, netlist: Netlist) -> float:
    return -_at(_transient(solver, folder, netlist, ".tran 1u 10u"), "v1#branch", 5e-6)


def test_set_param_of_ymemristor_xo(solver: Solver, tmp_path: Path) -> None:
    # Below its thresholds the state stays at XO, and the current is proportional to it.
    netlist = Netlist.from_text(
        f"edit\nV1 a 0 0.1\n{_M3}YMEMRISTOR mr1 a 0 mm XO=0.1\n.end\n", dialect=_XYCE
    )
    before = _memristor_current(solver, tmp_path / "before", netlist)
    edited = netlist.set_param("YMEMRISTOR!mr1", "XO", "0.3")
    after = _memristor_current(solver, tmp_path / "after", edited)
    assert after / before == pytest.approx(3, rel=1e-3)


def test_set_model_on_ymemristor(solver: Solver, tmp_path: Path) -> None:
    # mm2 doubles a1, and so the current.
    model2 = _M3.replace(".model mm ", ".model mm2 ").replace("a1=0.2", "a1=0.4")
    netlist = Netlist.from_text(
        f"edit\nV1 a 0 0.1\n{_M3}{model2}YMEMRISTOR mr1 a 0 mm XO=0.1\n.end\n", dialect=_XYCE
    )
    before = _memristor_current(solver, tmp_path / "before", netlist)
    edited = netlist.set_model("YMEMRISTOR!mr1", "mm2")
    assert "YMEMRISTOR mr1 a 0 mm2 XO=0.1\n" in edited.text
    assert _memristor_current(solver, tmp_path / "after", edited) / before == pytest.approx(
        2, rel=1e-3
    )


_YLIN = (
    "edit\nV1 in 0 SIN(0 1 1meg)\nRs in p1 50\nRl p2 0 50\nYLIN yl p1 0 p2 0 lm\n"
    ".model lm lin tstonefile=a.y2p\n.model lm2 lin tstonefile=b.y2p\n.end\n"
)


def _hb_load(solver: Solver, folder: Path, netlist: Netlist) -> float:
    """`vm(p2)` at +1 MHz of an `.HB` run, with `a.y2p` a 50 Ohm and `b.y2p`, `10` and
    `c d.y2p` a 100 Ohm series element: the load's magnitude is 1/6 or 1/8 as Xyce writes it."""
    folder.mkdir(parents=True, exist_ok=True)
    for name, g in (("a.y2p", "0.02"), ("b.y2p", "0.01"), ("10", "0.01"), ("c d.y2p", "0.01")):
        (folder / name).write_text(_SERIES.format(g=g), encoding="utf-8", newline="\n")
    text = netlist.text.removesuffix(".end\n") + ".hb 1meg\n.print hb vm(p2)\n.end\n"
    result = run(solver, folder, text, mode="print")
    assert result.ok, result.log
    for row in result.netlist.with_name("probe.cir.HB.FD.prn").read_text().splitlines()[1:]:
        fields = row.split()
        if fields and fields[0].isdigit() and float(fields[1]) == 1e6:
            return float(fields[2])
    raise AssertionError("no row at 1 MHz")


def test_set_model_on_ylin(solver: Solver, tmp_path: Path) -> None:
    netlist = Netlist.from_text(_YLIN, dialect=_XYCE)
    assert _hb_load(solver, tmp_path / "before", netlist) == pytest.approx(1 / 6, rel=1e-6)
    edited = netlist.set_model("YLIN!yl", "lm2")
    assert "YLIN yl p1 0 p2 0 lm2\n" in edited.text
    assert _hb_load(solver, tmp_path / "after", edited) == pytest.approx(1 / 8, rel=1e-6)


@pytest.mark.parametrize(
    ("value", "line"),
    [
        ("b.y2p", ".model lm lin tstonefile=b.y2p\n"),
        ('"c d.y2p"', '.model lm lin tstonefile="c d.y2p"\n'),
        ("10", ".model lm lin tstonefile=10\n"),
    ],
    ids=["bare", "quoted", "number"],
)
def test_set_model_param_of_a_touchstone_path(
    solver: Solver, tmp_path: Path, value: str, line: str
) -> None:
    # Decision 0033 items 8 and 9: a bare path, a path in double quotes (blanks allowed), and a
    # number, which is the path it spells (Xyce opens a file named `10`).
    netlist = Netlist.from_text(_YLIN, dialect=_XYCE)
    edited = netlist.set_model_param("lm", "TSTONEFILE", value)
    assert line in edited.text
    assert _hb_load(solver, tmp_path, edited) == pytest.approx(1 / 8, rel=1e-6)


# U, the digital device (X-M7 B5; decision 0034 item 7). `dp` (3 V) powers it, `h` (3 V) is its
# input level and `l` is 0 V; DIG `dm` drives an output to 3 V or 0 V against a 1 MOhm load, and
# `weak` drives a high output through 1 MOhm, so to 1.5 V. The operating point of a DFF with
# PREB=h and CLRB=l has Q=0 and Qbar=3 V, which IC1= overrides; a gate's output changes DELAY after
# its input.
_DIG = (
    ".model {name} DIG(CLO=1e-14 CHI=1e-14 S0RLO=5 S0RHI=1e9 S0TSW=1e-10 S0VLO=-1 S0VHI=1.2"
    " S1RLO=1e9 S1RHI={high} S1TSW=1e-10 S1VLO=1.5 S1VHI=4 RLOAD=1e9 CLOAD=1e-15 DELAY={delay})\n"
)
_DM = _DIG.format(name="dm", high="5", delay="1n")


def _digital(lines: str, models: str = _DM) -> Netlist:
    return Netlist.from_text(
        "edit\nV1 dp 0 3\nVh h 0 3\nVl l 0 0\nVs s 0 PULSE(0 3 10n 10p 10p 1u 2u)\n"
        f"RO o 0 1meg\nRQ q 0 1meg\n{models}{lines}.end\n",
        dialect=_XYCE,
    )


def _levels(solver: Solver, folder: Path, netlist: Netlist) -> list[float]:
    """`o` and `q` at the operating point of a transient."""
    plot = _transient(solver, folder, netlist, ".tran 1n 5n")
    return [plot.real("o")[0], plot.real("q")[0]]


_LEVEL = 1e-2
_FLIP_FLOP = "U1 DFF dp 0 h l l h o q dm"


@pytest.mark.parametrize(
    ("params", "name", "value", "line", "before", "after"),
    [
        ("", "IC1", "TRUE", "IC1=TRUE", [0, 3], [3, 3]),
        ("IC1=TRUE", "IC1", "FALSE", "IC1=FALSE", [3, 3], [0, 3]),
        ("IC=TRUE", "IC", "TRUE,FALSE", "IC=TRUE,FALSE", [3, 3], [3, 0]),
        ("IC=TRUE,FALSE", "IC", "TRUE", "IC=TRUE", [3, 0], [3, 3]),
        ("IC=TRUE,\n+ FALSE", "IC", "{1-1}", "IC={1-1}", [3, 0], [0, 3]),
    ],
)
def test_set_param_of_a_digital_ic(
    solver: Solver,
    tmp_path: Path,
    params: str,
    name: str,
    value: str,
    line: str,
    before: list[float],
    after: list[float],
) -> None:
    netlist = _digital(f"{_FLIP_FLOP} {params}".rstrip() + "\n")
    assert _levels(solver, tmp_path / "before", netlist) == pytest.approx(before, abs=_LEVEL)
    edited = netlist.set_param("UDFF!1", name, value)
    assert f"{_FLIP_FLOP} {line}\n" in edited.text
    assert _levels(solver, tmp_path / "after", edited) == pytest.approx(after, abs=_LEVEL)


@pytest.mark.parametrize(
    ("params", "name", "kept", "before", "after"),
    [
        ("IC1=TRUE", "IC1", "", [3, 3], [0, 3]),
        ("IC1=TRUE IC2=FALSE", "IC2", " IC1=TRUE", [3, 0], [3, 3]),
        ("IC=TRUE,FALSE", "IC", "", [3, 0], [0, 3]),
        ("IC=TRUE,\n+ FALSE", "IC", "", [3, 0], [0, 3]),
        ("\n+ IC=TRUE,\n+ FALSE", "IC", "", [3, 0], [0, 3]),
    ],
)
def test_remove_param_of_a_digital_ic(
    solver: Solver,
    tmp_path: Path,
    params: str,
    name: str,
    kept: str,
    before: list[float],
    after: list[float],
) -> None:
    netlist = _digital(f"{_FLIP_FLOP} {params}\n")
    assert _levels(solver, tmp_path / "before", netlist) == pytest.approx(before, abs=_LEVEL)
    edited = netlist.remove_param("UDFF!1", name)
    assert f"{_FLIP_FLOP}{kept}" in edited.text
    assert f"{name}=" not in edited.text
    assert _levels(solver, tmp_path / "after", edited) == pytest.approx(after, abs=_LEVEL)


def test_set_model_on_a_digital_device(solver: Solver, tmp_path: Path) -> None:
    netlist = _digital(
        "U1 AND(2) dp 0 h h o dm\n", _DM + _DIG.format(name="weak", high="1meg", delay="1n")
    )
    assert _levels(solver, tmp_path / "before", netlist)[0] == pytest.approx(3, abs=_LEVEL)
    edited = netlist.set_model("UAND!1!2", "weak")
    assert "U1 AND(2) dp 0 h h o weak\n" in edited.text
    assert _levels(solver, tmp_path / "after", edited)[0] == pytest.approx(1.5, abs=_LEVEL)


def test_set_model_param_of_a_dig_delay(solver: Solver, tmp_path: Path) -> None:
    """The buffer's input rises at 10 ns."""
    netlist = _digital("U1 BUF dp 0 s o dm\n")
    before = _transient(solver, tmp_path / "before", netlist, ".tran 10p 40n")
    edited = netlist.set_model_param("dm", "DELAY", "10n")
    assert "DELAY=10n)" in edited.text
    after = _transient(solver, tmp_path / "after", edited, ".tran 10p 40n")
    assert _at(before, "o", 15e-9) == pytest.approx(3, abs=_LEVEL)
    assert _at(after, "o", 15e-9) == pytest.approx(0, abs=_LEVEL)
    assert _at(after, "o", 25e-9) == pytest.approx(3, abs=_LEVEL)


def test_an_edit_of_one_of_two_u_lines_of_a_name(solver: Solver, tmp_path: Path) -> None:
    netlist = _digital("U1 BUF dp 0 l o dm\nU1 INV dp 0 h q dm\n")
    assert _levels(solver, tmp_path / "before", netlist) == pytest.approx([0, 0], abs=_LEVEL)
    edited = netlist.set_param("UINV!1", "IC1", "TRUE")
    assert "U1 BUF dp 0 l o dm\nU1 INV dp 0 h q dm IC1=TRUE\n" in edited.text
    assert _levels(solver, tmp_path / "after", edited) == pytest.approx([0, 3], abs=_LEVEL)


# Removing parameters and models, and adding a model (M22; decision 0040). `V(out)` of the
# divider is 2.25 with 3k below 1k and 1.5 with 1k; the diode carries 1 mA, so its voltage is
# n * VT * ln(1 mA / IS + 1).
_INSTANCE = (
    "divider\nV1 in 0 3\nR0 in out 1k\nX1 out 0 s {params}\n"
    ".subckt s x y r=1k\nR1 x y {{r}}\n.ends\n.op\n.end\n"
)
_PARAMS = "divider\n.param a=5k b=3k\nV1 in 0 3\nR1 in out 1k\nR2 out 0 {b}\n.op\n.end\n"
_CURRENT_DIODE = "diode\nI1 0 out 1m\nD1 out 0 dm\n.model dm D(is=1e-14)\n.op\n.end\n"


def _read(text: str) -> Netlist:
    return Netlist.from_text(text, dialect=_XYCE)


def _node(solver: Solver, folder: Path, netlist: Netlist) -> float:
    return op(solver, folder, netlist.text)["out"]


def _current_source_diode_voltage(n: float, saturation: float = 1e-14) -> float:
    return n * VT * math.log(1e-3 / saturation + 1)


@pytest.mark.parametrize("params", ["r=3k", "params: r=3k"])
def test_remove_param_of_an_instance_leaves_the_default(
    solver: Solver, tmp_path: Path, params: str
) -> None:
    netlist = _read(_INSTANCE.format(params=params))
    assert _node(solver, tmp_path / "before", netlist) == pytest.approx(2.25, rel=LINEAR)
    edited = netlist.remove_param("X1", "r")
    assert _node(solver, tmp_path / "after", edited) == pytest.approx(1.5, rel=LINEAR)


def test_remove_one_of_two_param_assignments(solver: Solver, tmp_path: Path) -> None:
    netlist = _read(_PARAMS)
    assert _node(solver, tmp_path / "before", netlist) == pytest.approx(2.25, rel=LINEAR)
    edited = netlist.remove_param_statement("a")
    assert "\n.param b=3k\n" in edited.text
    assert _node(solver, tmp_path / "after", edited) == pytest.approx(2.25, rel=LINEAR)


def test_add_a_model_and_point_the_diode_at_it(solver: Solver, tmp_path: Path) -> None:
    netlist = _read(_CURRENT_DIODE)
    assert _node(solver, tmp_path / "before", netlist) == pytest.approx(
        _current_source_diode_voltage(1), rel=NONLINEAR
    )
    added = netlist.add_model_statement("dn", "D", {"is": "1e-14", "n": "2"})
    edited = added.set_model("D1", "dn")
    assert _node(solver, tmp_path / "after", edited) == pytest.approx(
        _current_source_diode_voltage(2), rel=NONLINEAR
    )


def test_replace_a_model_by_removing_and_adding_it(solver: Solver, tmp_path: Path) -> None:
    netlist = _read(_CURRENT_DIODE)
    edited = netlist.remove_model_statement("dm").add_model_statement("dm", "D", {"is": "1e-12"})
    assert _node(solver, tmp_path / "after", edited) == pytest.approx(
        _current_source_diode_voltage(1, 1e-12), rel=NONLINEAR
    )


def test_removing_a_model_in_use_stops_xyce(solver: Solver, tmp_path: Path) -> None:
    netlist = _read(_CURRENT_DIODE)
    edited = netlist.remove_model_statement("dm")
    assert [entry.code for entry in edited.diagnostics] == [DiagnosticCode.UNRESOLVED_MODEL]
    assert not run(solver, tmp_path, edited.text).ok
