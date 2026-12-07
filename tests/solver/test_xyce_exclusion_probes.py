"""XyceNF 7.10 probes of the excluded Y types (X-M7 B5; decision 0034 items 9 to 12; xm7-tasks 5.1
points 60 to 80; X-M7 B3; XY-UNS-001).

The library refuses each type with ``UnsupportedConstruct``, whose message says what to write
instead; a probe shows that Xyce runs the line (or stops on it), and, for the types with a hint,
that the hinted line gives the same results. Each probe is a minimal netlist authored here and run
with ``Xyce`` through ``tests/support/xyce.py``, in a temporary folder; nothing Xyce writes is
committed.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from netlistmod import Netlist, ParseError, UnsupportedConstruct
from netlistmod.dialects import _XYCE
from tests.support.solvers import Solver
from tests.support.xyce import Plot, Run, run

pytestmark = pytest.mark.solver("xyce")

CLOSE = 1e-6
# 1 V through two 1 kOhm, with the node `out` loaded by 1 kOhm.
_DIVIDER = "t\nV1 a 0 DC 1 AC 1\nR1 b 0 1k\nR2 a b 1k\nRl out 0 1k\n{lines}\n{analysis}\n.end\n"
_OP = ".op"
_AC = ".ac lin 1 1k 1k"


def _text(lines: str, analysis: str = _OP) -> str:
    return _DIVIDER.format(lines=lines, analysis=analysis)


def _netlist(text: str) -> Netlist:
    return Netlist.from_text(text, dialect=_XYCE)


def _unsupported(text: str, kind: str, hint: str | None = None) -> None:
    with pytest.raises(UnsupportedConstruct) as captured:
        _netlist(text)
    construct = f"{kind} device, out of scope on Xyce"
    assert captured.value.construct == (construct if hint is None else f"{construct}: {hint}")


def _plot(result: Run) -> Plot:
    assert result.ok, f"{result.log}\n{result.stderr}"
    return result.plots[0]


def _stops(solver: Solver, folder: Path, text: str) -> Run:
    result = run(solver, folder, text)
    assert result.returncode != 0
    return result


def _last(plot: Plot, *nodes: str) -> list[float]:
    return [plot.real(node)[-1] for node in nodes]


def _same(solver: Solver, folder: Path, one: str, other: str, *nodes: str) -> list[float]:
    """Both netlists run and end with the same values at ``nodes``, which it returns."""
    first = _last(_plot(run(solver, folder / "one", one)), *nodes)
    second = _last(_plot(run(solver, folder / "other", other)), *nodes)
    assert first == pytest.approx(second, rel=CLOSE, abs=1e-12)
    return first


# --- the deprecated digital devices (points 60 to 62) -------------------------------------------

_DM = (
    ".model dm DIG(CLO=1e-14 CHI=1e-14 S0RLO=5 S0RHI=1e6 S0TSW=1e-10 S0VLO=-1 S0VHI=1.2 S1RLO=1e6"
    " S1RHI=5 S1TSW=1e-10 S1VLO=1.5 S1VHI=4 RLOAD=1e6 CLOAD=1e-15 DELAY=1n{levels})"
)


@pytest.mark.parametrize(
    ("kind", "gate", "nodes"),
    [
        ("YINV", "INV", "l o"),
        ("YNOT", "NOT", "l o"),
        ("YBUF", "BUF", "h o"),
        ("YAND", "AND(2)", "h h o"),
        ("YNAND", "NAND(2)", "h l o"),
        ("YOR", "OR(2)", "h l o"),
        ("YNOR", "NOR(2)", "l l o"),
        ("YXOR", "XOR", "h l o"),
        ("YNXOR", "NXOR", "h h o"),
        ("YADD", "ADD", "h h l q o"),
        ("YDFF", "DFF", "l h l l o q"),
        ("YJKFF", "JKFF", "l h l l l o q"),
        ("YTFF", "TFF", "h l o q"),
        ("YDLTCH", "DLTCH", "l h l l o q"),
    ],
)
def test_a_y_digital_type_is_excluded_and_equals_its_u_line(
    solver: Solver, tmp_path: Path, kind: str, gate: str, nodes: str
) -> None:
    """The hint "write a U line": the same inputs, outputs and model parameters give the same
    outputs, 3 V at `o` and 0 V at `q`."""
    head = "t\nV1 dp 0 3\nVh h 0 3\nVl l 0 0\nRO o 0 1meg\nRQ q 0 1meg"
    tail = ".tran 1n 20n\n.end\n"
    y = f"{head}\n{kind} u1 {nodes} dm\n{_DM.format(levels=' VREF=0 VLO=0 VHI=3')}\n{tail}"
    u = f"{head}\nU1 {gate} dp 0 {nodes} dm\n{_DM.format(levels='')}\n{tail}"
    _unsupported(y, kind, "write a U line")
    assert _netlist(u).diagnostics == ()
    first, second = _same(solver, tmp_path, y, u, "o", "q")
    assert [first, second] == pytest.approx([3, 0], abs=1e-2)
    warnings = run(solver, tmp_path / "log", y).warnings
    assert any("deprecated" in warning.message for warning in warnings)


# --- the power-grid devices (points 63 to 66) ---------------------------------------------------


@pytest.mark.parametrize(
    ("short", "verbose", "params"),
    [
        ("YPGBR", "YPOWERGRIDBRANCH", "AT=IV R=0.05 B=0.1 X=0.05"),
        ("YPGBS", "YPOWERGRIDBUSSHUNT", "AT=IV G=0.05 B=0.1"),
        ("YPGTR", "YPOWERGRIDTRANSFORMER", "AT=IV R=0.05 X=0.05 TR=0.9 PS=0.1"),
        ("YPGGB", "YPOWERGRIDGENBUS", "AT=PQP VM=1.045 P=0.4"),
    ],
)
def test_a_power_grid_type_is_excluded_and_runs_under_both_spellings(
    solver: Solver, tmp_path: Path, short: str, verbose: str, params: str
) -> None:
    text = "t\nVA a 0 1\nVB b 0 0.1\nRC c 0 1\nRD d 0 1\n{} g1 a c b d " + f"{params}\n.op\n.end\n"
    for kind in (short, verbose):
        _unsupported(text.format(kind), kind)
    values = _same(solver, tmp_path, text.format(short), text.format(verbose), "c", "d")
    assert any(abs(value) > 1e-3 for value in values)


# --- YPDE, YEXT, YGENEXT and YNEURONPOP (points 67 to 70 and 72) --------------------------------


def test_ypde_is_excluded_and_runs(solver: Solver, tmp_path: Path) -> None:
    """A 1-D diode of 1e17 doping: 0.6 V forward leaves some of the supply on its resistor."""
    text = (
        "t\nVs s 0 1\nRs s a 1k\nYPDE d1 a 0 zm na=1e17 nd=1e17 graded=1 l=5e-4 nx=101\n"
        ".model zm ZOD\n.op\n.end\n"
    )
    _unsupported(text, "YPDE")
    (value,) = _last(_plot(run(solver, tmp_path, text)), "a")
    assert 0.1 < value < 0.999


def test_yext_is_excluded_and_runs_another_netlist(solver: Solver, tmp_path: Path) -> None:
    """The inner netlist puts 1 kOhm between `a` and `out`, which 1 kOhm loads."""
    inner = "t\nR1 a b 1k\nVconnect0000 a 0 0\nVconnect0001 b 0 0\n.op\n.print dc v(a)\n.end\n"
    (tmp_path / "inner.cir").write_text(inner, encoding="utf-8", newline="\n")
    text = _text("YEXT x1 a out externcode=xyce netlist=inner.cir")
    _unsupported(text, "YEXT")
    assert _last(_plot(run(solver, tmp_path, text)), "out") == pytest.approx([0.5], rel=1e-3)


def test_ygenext_is_excluded_and_stops_xyce(solver: Solver, tmp_path: Path) -> None:
    """Point 72: only a program that calls Xyce as a library can use it; no row."""
    text = _text("YGENEXT x1 a out")
    _unsupported(text, "YGENEXT")
    assert run(solver, tmp_path / "syntax", text, mode="syntax").ok
    _stops(solver, tmp_path / "run", text)


def test_yneuronpop_is_excluded_and_runs(solver: Solver, tmp_path: Path) -> None:
    text = _text("V5 out 0 1\nYNEURONPOP n1 a out m\n.model m neuronpop(level=1)", ".tran 1m 10m")
    _unsupported(text, "YNEURONPOP")
    assert _plot(run(solver, tmp_path, text)).real("time")[-1] == pytest.approx(10e-3)


# --- the types the manual does not document (point 72) ------------------------------------------


@pytest.mark.parametrize(
    "line",
    [
        "YADC x a out m\n.model m adc",
        "YANTIWINDUPLIMITER x a out T=1 UL=1 LL=-1",
        "YAWL x a out T=1 UL=1 LL=-1",
        "YDAC x a out m\n.model m dac",
        "YNEURON x a out m\n.model m neuron level=1 cmem=1u gmem=1m",
        "YRXN x a out m\n.model m rxn",
        "YSYNAPSE x a out m\n.model m synapse",
    ],
)
def test_an_undocumented_type_is_excluded_and_runs(
    solver: Solver, tmp_path: Path, line: str
) -> None:
    text = _text(line)
    _unsupported(text, line.split()[0])
    assert run(solver, tmp_path, text).ok


@pytest.mark.parametrize(
    "line",
    [
        "YBATTERY x a b out m\n.model m battery",
        "YOPAMP x a b out m\n.model m opamp",
        "YIBIS x a out FILE=absent.ibs MODEL=m",
        "YPOWERGRID x a b out 0",
        "YROM x a out BASE_FILENAME=absent",
    ],
)
def test_an_undocumented_type_is_excluded_and_its_probe_stops(
    solver: Solver, tmp_path: Path, line: str
) -> None:
    """Types Xyce knows and for which no line that runs was found: the manual documents neither
    their nodes nor the files three of them read."""
    text = _text(line)
    _unsupported(text, line.split()[0])
    _stops(solver, tmp_path, text)


def test_an_unknown_type_is_refused_and_stops_xyce(solver: Solver, tmp_path: Path) -> None:
    """YK is no type, as K lines are not devices: both sides refuse it."""
    text = _text("YK k1 a out 1")
    with pytest.raises(ParseError) as captured:
        _netlist(text)
    assert not isinstance(captured.value, UnsupportedConstruct)
    _stops(solver, tmp_path, text)


# --- the letters as types (point 72; B3's hints) ------------------------------------------------


@pytest.mark.parametrize(
    ("kind", "rest", "line", "analysis"),
    [
        ("YB", "x out 0 V={2*V(a)}", "B1 out 0 V={2*V(a)}", _OP),
        ("YB", "x out 0 I={-1m*V(a)}", "B1 out 0 I={-1m*V(a)}", _OP),
        ("YC", "x a out 1n", "C1 a out 1n", _AC),
        ("YD", "x a out dm\n.model dm D", "D1 a out dm\n.model dm D", _OP),
        ("YE", "x out 0 a b 2", "E1 out 0 a b 2", _OP),
        ("YG", "x out 0 a b 2m", "G1 out 0 a b 2m", _OP),
        ("YI", "x 0 out 1m", "I1 0 out 1m", _OP),
        (
            "YJ",
            "x a 0 out jm\n.model jm NJF VTO=-2 BETA=1m",
            "J1 a 0 out jm\n.model jm NJF VTO=-2 BETA=1m",
            _OP,
        ),
        ("YL", "x a out 1u", "L1 a out 1u", _OP),
        (
            "YM",
            "x a a out 0 mm\n.model mm NMOS VTO=0.2 KP=10m",
            "M1 a a out 0 mm\n.model mm NMOS VTO=0.2 KP=10m",
            _OP,
        ),
        (
            "YO",
            "x a 0 out 0 lm\n.model lm LTRA R=100 L=1u C=1n LEN=1",
            "O1 a 0 out 0 lm\n.model lm LTRA R=100 L=1u C=1n LEN=1",
            _OP,
        ),
        ("YQ", "x a a out qm\n.model qm NPN", "Q1 a a out qm\n.model qm NPN", _OP),
        ("YR", "x a out 1k", "R1x a out 1k", _OP),
        (
            "YS",
            "x a out sm CONTROL={V(b)}\n.model sm SWITCH RON=1k ON=0.4 OFF=0.1",
            "S1 a out sm CONTROL={V(b)}\n.model sm SWITCH RON=1k ON=0.4 OFF=0.1",
            _OP,
        ),
        ("YT", "x a 0 out 0 Z0=50 TD=1n", "T1 a 0 out 0 Z0=50 TD=1n", ".tran 1n 20n"),
        (
            "YZ",
            "x a 0 out zm\n.model zm NMF VTO=-2 BETA=1m",
            "Z1 a 0 out zm\n.model zm NMF VTO=-2 BETA=1m",
            _OP,
        ),
    ],
)
def test_a_letter_type_is_excluded_and_equals_its_letter(
    solver: Solver, tmp_path: Path, kind: str, rest: str, line: str, analysis: str
) -> None:
    letter = kind[1]
    article = "an" if letter in "EILMORS" else "a"
    text = _text(f"{kind} {rest}", analysis)
    _unsupported(text, kind, f"write {article} {letter} line")
    assert _netlist(_text(line, analysis)).diagnostics == ()
    if analysis == _AC:
        one = _plot(run(solver, tmp_path / "one", text)).column("out")
        other = _plot(run(solver, tmp_path / "other", _text(line, analysis))).column("out")
        assert one == pytest.approx(other)
        assert abs(one[-1]) > 1e-6
    else:
        (value,) = _same(solver, tmp_path, text, _text(line, analysis), "out")
        assert abs(value) > 1e-6


@pytest.mark.parametrize("kind", ["YF", "YH"])
@pytest.mark.parametrize(
    "params", ["V={V(b)*3}", "I={-V(b)*1m}", "V={I(V1)*2k}", "I={-V(b)*1m} M=2 TEMP=37"]
)
def test_yf_and_yh_are_excluded_and_equal_a_b_line(
    solver: Solver, tmp_path: Path, kind: str, params: str
) -> None:
    text = _text(f"{kind} x out 0 {params}")
    _unsupported(text, kind, "write a B line")
    line = _text(f"B1 out 0 {params}")
    assert _netlist(line).diagnostics == ()
    (value,) = _same(solver, tmp_path, text, line, "out")
    assert abs(value) > 1e-3


@pytest.mark.parametrize(
    "line",
    [
        "YF x out 0 V1 2",
        "YF x out 0 POLY(1) V1 0 2",
        "YH x out 0 V1 2k",
        "YH x out 0 POLY(1) V1 0 2k",
    ],
)
def test_yf_and_yh_stop_xyce_on_f_and_h_forms(solver: Solver, tmp_path: Path, line: str) -> None:
    """So the hint is a B line, not an F or H line, which run these forms."""
    kind, _, rest = line.partition(" x ")
    text = _text(line)
    _unsupported(text, kind, "write a B line")
    _stops(solver, tmp_path / "y", text)
    assert run(solver, tmp_path / "letter", _text(f"{kind[1]}1 {rest}")).ok


@pytest.mark.parametrize("kind", ["YP", "YV"])
@pytest.mark.parametrize(
    ("rest", "line"),
    [
        ("out 0 1", "V9 out 0 1"),
        ("out 0 {1+1}", "V9 out 0 {1+1}"),
        ("out 0 DCV0=1", "V9 out 0 1"),
        ("out 0 1 port=1 z0=50", "P9 out 0 1 port=1 z0=50"),
        ("out 0 DCV0=1 port=1 z0=50", "P9 out 0 1 port=1 z0=50"),
    ],
)
def test_yp_and_yv_are_excluded_and_equal_a_v_line_or_with_a_port_a_p_line(
    solver: Solver, tmp_path: Path, kind: str, rest: str, line: str
) -> None:
    text = _text(f"{kind} x {rest}")
    _unsupported(text, kind, "write a V line, or a P line for a `port=`")
    assert _netlist(_text(line)).diagnostics == ()
    (value,) = _same(solver, tmp_path, text, _text(line), "out")
    assert value > 0.1


@pytest.mark.parametrize("kind", ["YP", "YV"])
@pytest.mark.parametrize("rest", ["out 0 DC 1", "out 0 AC 1", "out 0 SIN(0.5 1 300)"])
def test_yp_and_yv_stop_xyce_on_the_v_lines_other_forms(
    solver: Solver, tmp_path: Path, kind: str, rest: str
) -> None:
    text = _text(f"{kind} x {rest}", ".tran 1u 1m")
    _unsupported(text, kind, "write a V line, or a P line for a `port=`")
    _stops(solver, tmp_path / "y", text)
    assert run(solver, tmp_path / "v", _text(f"V9 {rest}", ".tran 1u 1m")).ok


@pytest.mark.parametrize(
    "rest",
    [
        "a out 3k",
        "a out R=3k",
        "a out 3k TC=0.01 TEMP=37",
        "a out 3k M=3",
        "a out rm L=10u W=1u\n.model rm R RSH=100",
    ],
)
def test_yres_is_excluded_and_equals_an_r_line(solver: Solver, tmp_path: Path, rest: str) -> None:
    text = _text(f"YRES x {rest}")
    _unsupported(text, "YRES", "write an R line")
    line = _text(f"R9 {rest}")
    assert _netlist(line).diagnostics == ()
    (value,) = _same(solver, tmp_path, text, line, "out")
    assert 0.01 < value < 0.99


@pytest.mark.parametrize("level", ["2", "3"])
def test_yres_stops_xyce_on_the_other_levels(solver: Solver, tmp_path: Path, level: str) -> None:
    """R and YR run them: YRES is R's first level only."""
    rest = f"a out rm R=1k\n.model rm R LEVEL={level}"
    text = _text(f"YRES x {rest}")
    _unsupported(text, "YRES", "write an R line")
    _stops(solver, tmp_path / "yres", text)
    assert run(solver, tmp_path / "yr", _text(f"YR x {rest}")).ok
    assert run(solver, tmp_path / "r", _text(f"R9 {rest}")).ok


# --- YMIL and YMIN (point 71) -------------------------------------------------------------------


@pytest.mark.parametrize(
    "line",
    [
        "YMIL k1 a b",
        "YMIL k1 L1 L2 0.5",
        "YMIN k1 a b m\n.model m CORE",
        "YMIN k1 L1 L2 0.5 m\n.model m CORE",
    ],
)
def test_xyces_inductor_names_are_refused_and_stop_xyce(
    solver: Solver, tmp_path: Path, line: str
) -> None:
    inductors = "L1 a x 1u\nR3 x 0 1\nL2 b 0 1u"
    text = _text(f"{inductors}\n{line}")
    with pytest.raises(ParseError) as captured:
        _netlist(text)
    assert "an Xyce internal name for a mutual inductor: write a K line" in captured.value.reason
    _stops(solver, tmp_path / "y", text)
    assert run(solver, tmp_path / "k", _text(f"{inductors}\nK1 L1 L2 0.5")).ok
