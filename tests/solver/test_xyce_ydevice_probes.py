"""XyceNF 7.10 probes of the Y designator and the five Y devices (X-M6 B6; decision 0033 items 2,
3 and 7 to 12, decision X-D4; xm6-tasks 5.1 points 25 to 77).

Each probe is a minimal netlist authored here and run with ``Xyce`` through
``tests/support/xyce.py``, in a temporary folder; nothing Xyce writes is committed, and the data
files a probe needs (a Touchstone file, a memristor's tables) are written by the test. The circuits:

- YDELAY: ``V1`` steps node ``a`` to 1 V at time 0 and the delay copies it to ``b`` (``RL``,
  50 Ohm): ``v(b)`` is 0 before the delay and 1 after it.
- YTRANSLINE: ``V2`` (2 V) feeds the line through ``Rx`` (10 Ohm) and ``Rz`` (10 Ohm) loads it;
  the TRANSLINE model's ``R`` is 10 Ohm per unit length, so at DC the line is ``10·LEN`` Ohm and
  ``v(z)`` is 2·10/(20 + 10·LEN).
- YLIN: a two-port Touchstone file of Y parameters for a 50 Ohm series element, between a 50 Ohm
  source resistance and a 50 Ohm load, in `.HB` at 1 MHz: the load's magnitude is the divider
  1/3 of the 1 V sine, which Xyce writes as 1/6 at +1 MHz (and 1/6 at -1 MHz).
- YACC: ``V1`` holds the acceleration at 2, so after 1 s the velocity is ``V0 + 2`` and the
  position ``X0 + V0 + 1``.
- YMEMRISTOR: level 3 with thresholds above 0.1 V, so at 0.1 V the state stays at ``XO`` and the
  current, ``a1·XO·sinh(b·V)``, is proportional to it.
"""

from __future__ import annotations

import math
import subprocess
from pathlib import Path

import pytest

from netlistmod import (
    AcceleratedMass,
    DiagnosticCode,
    IdealDelay,
    LinearDevice,
    LumpedLine,
    Memristor,
    Netlist,
    ParseError,
    UnsupportedConstruct,
)
from netlistmod.dialects import _XYCE
from tests.support.solvers import Solver
from tests.support.xyce import Run, run

pytestmark = pytest.mark.solver("xyce")

CLOSE = 1e-3
_DELAY = "t\nV1 a 0 PULSE(0 1 0 10p 10p 1 2)\nRL b 0 50\n{lines}\n.tran 10p 3n\n.end\n"
_LINE = (
    "t\nV2 x 0 2\nRx x y 10\nRz z 0 10\n.model tm transline R=10 L=50n C=20p\n{lines}\n.op\n.end\n"
)
_HB = (
    "t\nV1 in 0 SIN(0 1 1meg)\nRs in p1 50\nRl p2 0 50\n{lines}\n.hb 1meg\n.print hb vm(p2)\n.end\n"
)
_ACC = "t\nV1 acc 0 2\n{lines}\n.tran 0.01 1\n.end\n"
_M3 = (
    ".model mm memristor level=3 a1=0.2 a2=0.2 b=1 vp=0.5 vn=0.5 ap=1000 an=1000 xp=0.3 xn=0.5"
    " alphap=1 alphan=5 eta=1"
)
_M2 = (
    ".model m2 memristor level=2 ron=100 roff=1k koff=1e-18 kon=-1e-22 alphaoff=1 alphaon=1"
    " wc=1e-12 ioff=1 ion=-1 xscaling=1e9 wt=4"
)
_M4 = "I1=1e-4 I2=1e-4 V1=0.3 V2=0.3 G0=1e-4 VP=0.7 VN=1.0 d1=10 d2=-5 C1=1000 C2=1000"
_MEM = "t\nV1 a 0 0.1\n{lines}\n.tran 1u 10u\n.end\n"
# A two-port of Y parameters (`# MHZ Y RI R 50`): a 50 Ohm series element at 1 and 10 MHz.
_TWO_PORT = (
    "! a 50 Ohm series element\n# MHZ Y RI R 50\n"
    "1 0.02 0 -0.02 0 -0.02 0 0.02 0\n10 0.02 0 -0.02 0 -0.02 0 0.02 0\n"
)
_ONE_PORT = "! 100 Ohm to ground\n# MHZ Y RI R 50\n1 0.01 0\n10 0.01 0\n"
_TABLE = "0 0\n0.5 0.5\n1 1\n"


def _netlist(text: str) -> Netlist:
    return Netlist.from_text(text, dialect=_XYCE)


def _refused(text: str, fragment: str = "") -> ParseError:
    with pytest.raises(ParseError) as captured:
        _netlist(text)
    assert fragment in captured.value.reason
    return captured.value


def _findings(netlist: Netlist) -> list[DiagnosticCode]:
    """The findings, without the note that `.HB` is kept as text."""
    return [
        d.code
        for d in netlist.diagnostics
        if d.code is not DiagnosticCode.UNTYPED_DIRECTIVE_PRESERVED
    ]


def _files(netlist: Netlist) -> list[str]:
    """The references other than to models: a path parameter makes none."""
    return [str(r.kind) for r in netlist.references if str(r.kind) != "model"]


def _write(folder: Path, name: str, text: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(text, encoding="utf-8", newline="\n")


def _at(result: Run, variable: str, time: float) -> float:
    """``variable`` of the transient plot at ``time``, interpolated between its two points."""
    assert result.ok, result.log
    plot = result.plot("Transient")
    times = plot.real("time")
    values = plot.real(variable)
    for index in range(1, len(times)):
        if times[index] >= time:
            t0, t1 = times[index - 1], times[index]
            v0, v1 = values[index - 1], values[index]
            return v0 if t1 == t0 else v0 + (v1 - v0) * (time - t0) / (t1 - t0)
    raise AssertionError(f"{time} is past the plot's end")


def _delayed(solver: Solver, folder: Path, text: str) -> float:
    """The delay, 1 or 2 ns, of a YDELAY run: `v(b)` at 1.5 ns is 1 after 1 ns and 0 after 2."""
    result = run(solver, folder, text)
    assert _at(result, "b", 0.5e-9) == pytest.approx(0, abs=1e-9)
    late = _at(result, "b", 2.5e-9)
    assert late == pytest.approx(1, rel=CLOSE)
    return 1e-9 if _at(result, "b", 1.5e-9) > 0.5 else 2e-9


def _z(solver: Solver, folder: Path, text: str) -> float:
    result = run(solver, folder, text)
    assert result.ok, result.log
    (row,) = result.plot("DC transfer characteristic").rows
    return dict(zip(result.plots[0].variables, row, strict=True))["Z"].real


def _load(solver: Solver, folder: Path, text: str, data: str = _TWO_PORT) -> float:
    """`vm(p2)` at +1 MHz of an `.HB` run with the Touchstone file `y.y2p` (or `y.y1p`)."""
    _write(folder, "y.y2p", data)
    _write(folder, "y.y1p", _ONE_PORT)
    result = run(solver, folder, text, mode="print")
    assert result.ok, result.log
    rows = result.netlist.with_name("probe.cir.HB.FD.prn").read_text().splitlines()
    assert rows[0].split() == ["Index", "FREQ", "VM(P2)"]
    for row in rows[1:]:
        fields = row.split()
        if fields and fields[0].isdigit() and float(fields[1]) == 1e6:
            return float(fields[2])
    raise AssertionError("no row at 1 MHz")


def _current(solver: Solver, folder: Path, text: str) -> float:
    """The current a memristor draws from `V1` at 5 us."""
    return -_at(run(solver, folder, text), "v1#branch", 5e-6)


def _stops(solver: Solver, folder: Path, text: str) -> None:
    assert run(solver, folder, text).returncode != 0


# --- the designator (decision 0033 items 2 and 3; XY-YDS-001; 5.1 points 25 to 39) -----------


@pytest.mark.parametrize(
    "line",
    [
        "YDELAY d1 b 0 a 0 TD=1n",
        "ydelay D1 b 0 a 0 td=1n",
        "YDELAY\td1 b 0 a 0 TD=1n",
        "YDELAY ; the type, then the name on a + line\n+ d1 b 0 a 0 TD=1n",
    ],
    ids=["plain", "folded", "tab", "plus-line"],
)
def test_the_type_and_the_name_are_two_fields(solver: Solver, tmp_path: Path, line: str) -> None:
    """Point 25: the type and the name fold, and blanks, tabs, a comment and a `+` line may stand
    between them; the designator is the two joined by `!`."""
    text = _DELAY.format(lines=line)
    netlist = _netlist(text)
    assert type(netlist.element("YDELAY!d1")) is IdealDelay
    assert netlist.diagnostics == ()
    assert _delayed(solver, tmp_path, text) == 1e-9


@pytest.mark.parametrize(
    "lines",
    [
        f"YDELAY d1 b 0 a 0 TD=1n\nYMEMRISTOR d1 a 0 mm XO=0.1\n{_M3}",
        "YDELAY RL b 0 a 0 TD=1n",
    ],
    ids=["two-types", "another-letter"],
)
def test_a_name_is_unique_only_with_its_type(solver: Solver, tmp_path: Path, lines: str) -> None:
    """Point 29: one name under two types, and `YDELAY RL` beside `RL`, are distinct devices in
    Xyce and in the library; the manual says a Y name is unique with its type only for the digital
    devices (§2.3.29 p780; the row `reads/runs`, `imprecise`)."""
    text = _DELAY.format(lines=lines)
    assert _netlist(text).diagnostics == ()
    assert _delayed(solver, tmp_path, text) == 1e-9


def test_the_same_type_and_name_twice_is_a_duplicate(solver: Solver, tmp_path: Path) -> None:
    text = _DELAY.format(lines="YDELAY d1 b 0 a 0 TD=1n\nydelay D1 b 0 a 0 TD=2n")
    (finding,) = _netlist(text).diagnostics
    assert finding.code is DiagnosticCode.DUPLICATE_ELEMENT
    result = run(solver, tmp_path, text)
    assert result.returncode != 0
    assert "Duplicate device YDELAY!D1" in result.log


@pytest.mark.parametrize(
    ("line", "fragment"),
    [
        # Point 28: the type and the name in one field.
        ("YDELAY!d1 b 0 a 0 TD=1n", "two fields"),
        ("YDELAY_d1 b 0 a 0 TD=1n", "two fields"),
        # Point 26: the name is a word.
        ("YDELAY d(1) b 0 a 0 TD=1n", ""),
        # Point 27: a missing name; Xyce reads `b` as the name.
        ("YDELAY b 0 a 0 TD=1n", "two fields"),
        # Point 39: another type.
        ("YFOO d1 b 0 a 0 TD=1n", "not an Xyce Y device type"),
        ("YDELAY2 d1 b 0 a 0 TD=1n", "not an Xyce Y device type"),
        ("Y1 a 0 b 0 tm len=1", "TXL"),
    ],
    ids=["bang", "underscore", "parenthesis", "no-name", "foo", "delay2", "txl"],
)
def test_a_y_line_xyce_stops_on_is_refused(
    solver: Solver, tmp_path: Path, line: str, fragment: str
) -> None:
    """No rows: Xyce stops on each."""
    text = _DELAY.format(lines=line)
    _refused(text, fragment)
    _stops(solver, tmp_path, text)


def test_an_excluded_type_is_unsupported_and_xyce_reads_it(solver: Solver, tmp_path: Path) -> None:
    """Point 39 and decision 0034 item 9: Xyce reads the power-grid types, which the library
    excludes."""
    text = _DELAY.format(lines="YPGBR br1 vr1 vr2 vi1 vi2 AT=IV R=0.05 B=0.1 X=0.05")
    with pytest.raises(UnsupportedConstruct) as captured:
        _netlist(text)
    assert captured.value.construct == "YPGBR device, out of scope on Xyce"
    assert run(solver, tmp_path, text, mode="syntax").ok


@pytest.mark.parametrize(
    "lines",
    [
        "YDELAY d1 b 0 a 0 TD=1n\n.step YDELAY!d1:TD list 0.5n 2n",
        "YDELAY d1 b 0 a 0 TD=1n\n.step ydelay!D1:td list 0.5n 2n",
        ".subckt s o i\nYDELAY d1 o 0 i 0 TD=1n\n.ends\nX1 b a s\n"
        ".step X1:YDELAY!d1:TD list 0.5n 2n",
    ],
    ids=["step", "step-folded", "step-path"],
)
def test_a_sweep_of_a_y_parameter_resolves_and_runs(
    solver: Solver, tmp_path: Path, lines: str
) -> None:
    """Points 32 and 33: `Y<type>!<name>`, with a path before it, names the device."""
    text = _DELAY.format(lines=lines)
    assert _netlist(text).diagnostics == ()
    result = run(solver, tmp_path, text)
    assert result.ok, result.log
    first, second = result.plots
    if "X1" not in lines:
        assert first.real("b")[-1] == pytest.approx(1, rel=CLOSE)
        times, values = second.real("time"), second.real("b")
        assert max(v for t, v in zip(times, values, strict=True) if t < 1.9e-9) < 1e-6


@pytest.mark.parametrize(
    ("lines", "fragment"),
    [
        ("YDELAY d1 b 0 a 0 TD=1n\nBx x 0 V={I(YDELAY!d1)}\nRx x 0 1", "ideal delay"),
        ("YDELAY d1 b 0 a 0 TD=1n\nF1 x 0 YDELAY!d1 1\nRx x 0 1", ""),
        ("YDELAY d1 b 0 a 0 TD=1n\nH1 x 0 YDELAY!d1 1\nRx x 0 1", ""),
        (f"YMEMRISTOR m1 a 0 mm\n{_M3}\nBx x 0 V={{I(YMEMRISTOR!m1)}}\nRx x 0 1", ""),
        ("YACC a1 a v p\nBx x 0 V={I(YACC!a1)}\nRx x 0 1", ""),
        (
            "O1 a 0 b 0 lm\n.model lm ltra R=0.1 L=1n C=1p LEN=1\nBx x 0 V={I(O1)}\nRx x 0 1",
            "lossy transmission line",
        ),
        (
            "YTRANSLINE y a b tm LEN=1\n.model tm transline R=0.1 L=1n C=1p\n"
            "Bx x 0 V={I(YTRANSLINE!y)}\nRx x 0 1",
            "lumped transmission line",
        ),
        (
            "YTRANSLINE y a b tm LEN=1\n.model tm transline R=0.1 L=1n C=1p\n"
            "F1 x 0 YTRANSLINE!y 1\nRx x 0 1",
            "",
        ),
        (
            "YLIN yl a 0 b 0 lm\n.model lm lin TSTONEFILE=y.y2p\nBx x 0 V={I(YLIN!yl)}\nRx x 0 1",
            "linear device",
        ),
    ],
    ids=[
        "i-delay",
        "f-delay",
        "h-delay",
        "i-memristor",
        "i-acc",
        "i-o",
        "i-ytl",
        "f-ytl",
        "i-ylin",
    ],
)
def test_the_current_of_a_y_device_warns_and_stops_xyce(
    solver: Solver, tmp_path: Path, lines: str, fragment: str
) -> None:
    """Point 35: `CONTROL_SOURCE_MISMATCH` ("Illegal use of lead current"); the `I()`-target row
    gains the Y devices (`reads/stops`, `library-limit`), and O, YTRANSLINE and YLIN (X-M6 R1)."""
    text = _DELAY.format(lines=lines)
    _write(tmp_path, "y.y2p", _TWO_PORT)
    (finding,) = _netlist(text).diagnostics
    assert finding.code is DiagnosticCode.CONTROL_SOURCE_MISMATCH
    assert fragment in finding.message
    result = run(solver, tmp_path, text)
    assert result.returncode != 0
    assert "Illegal use of lead current" in result.log


def test_a_y_accessor_warns_and_stops_xyce(solver: Solver, tmp_path: Path) -> None:
    """Point 36: the formula `IDENT` takes `!` (XY-FML-001), so the accessor is scanned; the
    accessor row gains the Y form (`reads/stops`, `library-limit`)."""
    text = _DELAY.format(lines="YDELAY d1 b 0 a 0 TD=1n\nBx x 0 V={YDELAY!d1:TD*1e9}\nRx x 0 1")
    (finding,) = _netlist(text).diagnostics
    assert (finding.code, finding.severity) == (DiagnosticCode.UNRESOLVED_PARAM, "warning")
    result = run(solver, tmp_path, text)
    assert result.returncode != 0
    assert "unrecognized symbol" in result.log


@pytest.mark.parametrize(
    "lines",
    [
        "YDELAY d1 b 0 a 0 TD=1n\n.step YDELAY!d1 list 1n 2n",
        "YACC a1 a v p\n.step YACC!a1 list 1 2",
    ],
    ids=["ydelay", "yacc"],
)
def test_a_step_of_a_device_without_a_default_parameter_stops_xyce(
    solver: Solver, tmp_path: Path, lines: str
) -> None:
    """G1 point 37 (a): read silently; Xyce passes `-norun` and stops at the run (the row
    `reads/stops`, `library-limit`)."""
    text = _DELAY.format(lines=lines)
    assert _netlist(text).diagnostics == ()
    assert run(solver, tmp_path / "norun", text, mode="norun").ok
    result = run(solver, tmp_path / "run", text)
    assert result.returncode != 0
    assert "is not defined" in result.log


# --- YTRANSLINE (XY-YTL-001; 5.1 points 46 to 56) ---------------------------------------------


@pytest.mark.parametrize(
    ("line", "length"),
    [
        ("YTRANSLINE tl y z tm LEN=1 LUMPS=4", 1),
        ("ytransline TL y z TM len=2", 2),
        ("YTRANSLINE tl y z tm\n+ LUMPS={n} LEN='l'", 2),
    ],
    ids=["len-lumps", "len-only", "delimited"],
)
def test_ytransline_is_its_length_of_line(
    solver: Solver, tmp_path: Path, line: str, length: float
) -> None:
    """Point 53, G1 point 54 (a): `LEN=` sets the length; `LUMPS=` is optional."""
    text = _LINE.format(lines=f".param n=3 l=2\n{line}")
    netlist = _netlist(text)
    assert type(netlist.element("YTRANSLINE!tl")) is LumpedLine
    assert netlist.diagnostics == ()
    assert _z(solver, tmp_path, text) == pytest.approx(20 / (20 + 10 * length), rel=CLOSE)


@pytest.mark.parametrize(
    ("line", "fragment", "length"),
    [
        # Point 46: a word before the model is dropped (the row `refuses/ignores`, `manual`).
        ("YTRANSLINE tl y z junk tm LEN=2", "", 2),
        # Point 47: a missing `=` (the row `refuses/runs`, `manual`); the repeat row.
        ("YTRANSLINE tl y z tm LEN 2", "`=`", 2),
        ("YTRANSLINE tl y z tm LEN=1 LEN=2", "", 2),
        # Across (ii): a model named by a number (the numeric-model row).
        ("YTRANSLINE tl y z 5 LEN=2\n.model 5 transline R=10 L=50n C=20p", "number", 2),
    ],
    ids=["word-before-model", "no-equals", "len-twice", "numeric-model"],
)
def test_a_ytransline_form_the_library_refuses_runs(
    solver: Solver, tmp_path: Path, line: str, fragment: str, length: float
) -> None:
    text = _LINE.format(lines=line)
    _refused(text, fragment)
    assert _z(solver, tmp_path, text) == pytest.approx(20 / (20 + 10 * length), rel=CLOSE)


@pytest.mark.parametrize(
    "line",
    [
        "YTRANSLINE tl y z tm LUMPS=2",
        "YTRANSLINE tl y z LEN=1",
        "YTRANSLINE tl y z tm LEN=1 M=2",
        "YTRANSLINE tl y z tm LEN=1 TD=1n",
        "YTRANSLINE tl y tm LEN=1",
        "YTRANSLINE tl y z w tm LEN=1 3",
        "YTRANSLINE tl y z tm LUMPS LEN=1",
        "YTRANSLINE tl y z tm LEN",
    ],
    ids=["no-len", "no-model", "m", "td", "one-node", "positional", "lumps-name", "len-name"],
)
def test_a_ytransline_form_xyce_stops_on_is_refused(
    solver: Solver, tmp_path: Path, line: str
) -> None:
    """Points 46 to 48, 54: without `LEN=` Xyce's operating point fails silently (exit 1); a
    listed name that no value follows stops it, as the message says (X-M6 R1)."""
    text = _LINE.format(lines=line)
    _refused(text, "no value follows" if "LUMPS L" in line or line.endswith("LEN") else "")
    _stops(solver, tmp_path, text)


@pytest.mark.parametrize(
    "model",
    [".model tm2 txl R=10 L=50n C=20p", ".model tm2 r r=1", ".model tm2 ltra r=1 l=1n c=1p len=1"],
    ids=["txl", "r", "ltra"],
)
def test_another_model_type_on_ytransline_is_a_mismatch_that_stops_xyce(
    solver: Solver, tmp_path: Path, model: str
) -> None:
    """Points 48 and 75: TRANSLINE only; ngspice's TXL is a mismatch."""
    text = _LINE.format(lines=f"{model}\nYTRANSLINE tl y z tm2 LEN=1")
    (finding,) = _netlist(text).diagnostics
    assert finding.code is DiagnosticCode.MODEL_TYPE_MISMATCH
    assert "Xyce" in finding.message
    _stops(solver, tmp_path, text)


@pytest.mark.parametrize(
    "lines",
    [
        "YTRANSLINE tl y z tm LEN=1 LUMPS=0.5",
        "YTRANSLINE tl y z tm LEN=1 LUMPS=-1",
        "YTRANSLINE tl y z tm LEN=1 LUMPS=0",
        ".model tm3 transline R=10 L=50n C=20p level=2\nYTRANSLINE tl y z tm3 LEN=1",
    ],
    ids=["lumps-fraction", "lumps-negative", "lumps-zero", "level-2"],
)
def test_ytransline_values_are_not_checked_and_xyce_stops(
    solver: Solver, tmp_path: Path, lines: str
) -> None:
    """Point 52: the range row (`reads/stops`, `library-limit`); point 55: TRANSLINE joins the
    `LEVEL=2` row."""
    text = _LINE.format(lines=lines)
    assert _netlist(text).diagnostics == ()
    _stops(solver, tmp_path, text)


def test_ytransline_runs_in_ac(solver: Solver, tmp_path: Path) -> None:
    """Point 53: the line is lumped, so `.AC` sees its sections."""
    text = (
        "t\nV1 in 0 AC 1\nRs in a 50\nRL b 0 50\n.model tm transline L=50n C=20p\n"
        "YTRANSLINE tl a b tm LEN=1 LUMPS=20\n.ac lin 2 1meg 500meg\n.end\n"
    )
    assert _netlist(text).diagnostics == ()
    result = run(solver, tmp_path, text)
    assert result.ok, result.log
    low, high = (complex(v) for v in result.plot("AC").column("b"))
    assert abs(low) == pytest.approx(0.5, rel=1e-2)
    assert abs(math.degrees(math.atan2(high.imag, high.real))) > 10


# --- YDELAY (XY-YDL-001; 5.1 points 51, 52 and 57 to 59) ---------------------------------------


@pytest.mark.parametrize(
    ("line", "delay"),
    [
        ("YDELAY d1 b 0 a 0 TD=1n", 1e-9),
        ("YDELAY d1 b 0 a 0 TD={2*t}", 2e-9),
        ("YDELAY d1 b 0 a 0 TD=t EXTRAPOLATION=false", 1e-9),
        ("YDELAY d1 b 0 a 0 TD=1n EXTRAPOLATION=FALSE BPENABLED=True LINEARINTERP=1", 1e-9),
        ("YDELAY d1 b 0 a 0 LINEARINTERP=2 BPENABLED={0} TD=2n", 2e-9),
        ("YDELAY d1 b 0 a 0 TD=1n linearinterp='1'", 1e-9),
    ],
    ids=["td", "braced", "bare-false", "three-logical", "numbers", "quoted"],
)
def test_ydelay_copies_its_control_after_the_delay(
    solver: Solver, tmp_path: Path, line: str, delay: float
) -> None:
    """Points 57 and 58; G1 point 51 (a): a logical parameter takes `true`/`false` in any case
    or a number, braced or quoted (the logical-value row, `reads/runs`, `imprecise`)."""
    text = _DELAY.format(lines=f".param t=1n\n{line}")
    netlist = _netlist(text)
    assert netlist.diagnostics == ()
    assert _delayed(solver, tmp_path, text) == delay


@pytest.mark.parametrize(
    ("lines", "fragment", "delay"),
    [
        # Point 59: the undocumented DELAY model (the row `refuses/runs`, `manual`).
        ("YDELAY d1 b 0 a 0 dm TD=1n\n.model dm delay", "", 1e-9),
        # Point 47: a missing `=`; the repeat row.
        ("YDELAY d1 b 0 a 0 TD 1n", "`=`", 1e-9),
        ("YDELAY d1 b 0 a 0 TD=2n TD=1n", "", 1e-9),
    ],
    ids=["delay-model", "no-equals", "td-twice"],
)
def test_a_ydelay_form_the_library_refuses_runs(
    solver: Solver, tmp_path: Path, lines: str, fragment: str, delay: float
) -> None:
    text = _DELAY.format(lines=lines)
    _refused(text, fragment)
    assert _delayed(solver, tmp_path, text) == delay


@pytest.mark.parametrize(
    ("line", "outcome"),
    [
        ("YDELAY d1 b 0 a 0 TD=1n LINEARINTERP=T", "manual-error"),
        ("YDELAY d1 b 0 a 0 TD=1n EXTRAPOLATION=F", "manual-error"),
        ("YDELAY d1 b 0 a 0 TD=1n BPENABLED=yes", ""),
        ("YDELAY d1 b 0 a 0", ""),
        ("YDELAY d1 b 0 a 0 TD=1n M=2", ""),
        ("YDELAY d1 b 0 a 0 TD=1n EXTRAPOLATION", ""),
        ("YDELAY d1 b 0 a TD=1n", ""),
        ("YDELAY d1 b 0 a 0 0 TD=1n", ""),
        # A listed name that no value follows (X-M6 R1): the message says Xyce stops.
        ("YDELAY d1 b 0 a 0 TD", "no value follows"),
        ("YDELAY d1 b 0 a 0 TD EXTRAPOLATION=TRUE", "no value follows"),
    ],
    ids=[
        "t",
        "f",
        "yes",
        "no-td",
        "m",
        "flag",
        "three-nodes",
        "five-nodes",
        "td-name",
        "td-name-then-param",
    ],
)
def test_a_ydelay_form_xyce_stops_on_is_refused(
    solver: Solver, tmp_path: Path, line: str, outcome: str
) -> None:
    """Decision 0033 item 8: `T` and `F`, which the manual writes, stop Xyce (the row
    `refuses/stops`, `manual-error`); the rest, no rows."""
    text = _DELAY.format(lines=line)
    _refused(text, outcome if outcome == "no value follows" else "")
    result = run(solver, tmp_path, text)
    assert result.returncode != 0
    if outcome == "manual-error":
        assert "to a logical value" in " ".join(result.log.split())


@pytest.mark.parametrize("value", ["0", "-1n"], ids=["zero", "negative"])
def test_a_ydelay_td_out_of_range_is_read_and_stops_xyce(
    solver: Solver, tmp_path: Path, value: str
) -> None:
    """Point 52: the range row (`reads/stops`, `library-limit`)."""
    text = _DELAY.format(lines=f"YDELAY d1 b 0 a 0 TD={value}")
    assert _netlist(text).diagnostics == ()
    result = run(solver, tmp_path, text)
    assert result.returncode != 0
    assert "Zero or negative time delay" in result.log


def test_ydelay_has_unity_gain_in_ac(solver: Solver, tmp_path: Path) -> None:
    """Point 57: the manual is silent; no row."""
    text = "t\nV1 a 0 AC 1\nRL b 0 50\nYDELAY d1 b 0 a 0 TD=1n\n.ac lin 2 1meg 100meg\n.end\n"
    assert _netlist(text).diagnostics == ()
    result = run(solver, tmp_path, text)
    assert result.ok, result.log
    for value in result.plot("AC").column("b"):
        assert abs(complex(value)) == pytest.approx(1, rel=CLOSE)


# --- YLIN (XY-YLN-001; 5.1 points 60 to 65) ----------------------------------------------------


@pytest.mark.parametrize(
    ("lines", "expected"),
    [
        # The manual's example form: two nodes per port (G1 point 60 (a)).
        ("YLIN yl p1 0 p2 0 lm\n.model lm LIN TSTONEFILE=y.y2p", 1 / 6),
        ('ylin YL p1 0 p2 0 LM\n.MODEL lm lin tstonefile="y.y2p"', 1 / 6),
        ("YLIN yl p1 0 p2 0 lm\n.model lm LIN TSTONEFILE=./y.y2p isc_fd=false", 1 / 6),
        # A one-port file takes two nodes; the load is then unconnected.
        ("YLIN yl p1 0 lm\n.model lm LIN TSTONEFILE=y.y1p", 0),
    ],
    ids=["two-port", "quoted", "dotted-false", "one-port"],
)
def test_ylin_reads_its_touchstone_file_in_hb(
    solver: Solver, tmp_path: Path, lines: str, expected: float
) -> None:
    """Points 60, 61 and 64: the file is a path on the model, read by Xyce, never by the library
    (decision 0033 item 9); the two-port gives the divider of a 50 Ohm series element."""
    text = _HB.format(lines=lines)
    netlist = _netlist(text)
    assert type(netlist.element("YLIN!yl")) is LinearDevice
    assert _findings(netlist) == []
    assert _files(netlist) == []
    assert _load(solver, tmp_path, text) == pytest.approx(expected, abs=1e-8)


def test_ylin_is_a_series_element_in_hb_as_a_resistor_is(solver: Solver, tmp_path: Path) -> None:
    text = _HB.format(lines="Ry p1 p2 50")
    assert _load(solver, tmp_path, text) == pytest.approx(1 / 6, rel=1e-8)


def test_ylin_is_an_open_circuit_outside_hb(solver: Solver, tmp_path: Path) -> None:
    """Point 62: the manual says `.HB` only; Xyce runs `.op` with YLIN open, silently. No row."""
    text = (
        "t\nV1 in 0 1\nRs in p1 50\nRl p2 0 50\nYLIN yl p1 0 p2 0 lm\n"
        ".model lm lin tstonefile=y.y2p\n.op\n.end\n"
    )
    _write(tmp_path, "y.y2p", _TWO_PORT)
    result = run(solver, tmp_path, text)
    assert result.ok, result.log
    (row,) = result.plot("DC transfer characteristic").rows
    values = dict(zip(result.plots[0].variables, row, strict=True))
    assert values["P2"].real == pytest.approx(0, abs=1e-12)
    assert values["P1"].real == pytest.approx(1, rel=CLOSE)


@pytest.mark.parametrize(
    "lines",
    [
        # G1 point 60 (a): a count that does not match the file (`reads/stops`, `library-limit`).
        "YLIN yl p1 p2 lm\n.model lm lin tstonefile=y.y2p",
        "YLIN yl p1 0 p2 0 x1 x2 lm\n.model lm lin tstonefile=y.y2p",
        # Point 63: a missing TSTONEFILE (`reads/stops`, `library-limit`).
        "YLIN yl p1 0 p2 0 lm\n.model lm lin",
        # Point 64: a missing file (the PWL FILE row, `reads/stops`, `library-limit`).
        "YLIN yl p1 0 p2 0 lm\n.model lm lin tstonefile=nofile.y2p",
    ],
    ids=["two-nodes", "six-nodes", "no-file-parameter", "missing-file"],
)
def test_a_ylin_xyce_stops_on_is_read(solver: Solver, tmp_path: Path, lines: str) -> None:
    text = _HB.format(lines=lines)
    assert _findings(_netlist(text)) == []
    _write(tmp_path, "y.y2p", _TWO_PORT)
    _stops(solver, tmp_path, text)


@pytest.mark.parametrize(
    "lines",
    [
        "YLIN yl p1 0 p2 lm\n.model lm lin tstonefile=y.y2p",
        "YLIN yl p1 0 p2 0 lm TEMP=27\n.model lm lin tstonefile=y.y2p",
        "YLIN yl p1 0 p2 0 lm tstonefile=y.y2p\n.model lm lin tstonefile=y.y2p",
        "YLIN yl p1 0 p2 0\n.model lm lin tstonefile=y.y2p",
        "YLIN yl p1 0 p2 0 lm\n.model lm lin tstonefile='y.y2p'",
        "YLIN yl p1 0 p2 0 lm\n.model lm lin tstonefile={y.y2p}",
        "YLIN yl p1 0 p2 0 lm\n.model lm lin tstonefile=y.y2p isc_fd=F",
    ],
    ids=["odd", "temp", "file-on-the-line", "no-model", "single-quotes", "braces", "isc-fd-f"],
)
def test_a_ylin_form_xyce_stops_on_is_refused(solver: Solver, tmp_path: Path, lines: str) -> None:
    """Points 60, 61 and 64; decision 0033 item 8 (`ISC_FD=F`, the row `refuses/stops`,
    `manual-error`)."""
    text = _HB.format(lines=lines)
    _refused(text)
    _write(tmp_path, "y.y2p", _TWO_PORT)
    _stops(solver, tmp_path, text)


@pytest.mark.parametrize("value", ["2", "0.5"])
def test_m_on_ylin_is_refused_and_xyce_ignores_it(
    solver: Solver, tmp_path: Path, value: str
) -> None:
    """Observed at X-M6 B6, beyond 5.1 point 61: Xyce takes an undocumented `M=` on YLIN (and only
    there among the Y devices), with no effect on the load in `.HB`; it stops on `M=0`, "must be
    non-negative". The library refuses every parameter on YLIN (the row `refuses/ignores`,
    `manual`)."""
    text = _HB.format(lines=f"YLIN yl p1 0 p2 0 lm M={value}\n.model lm lin tstonefile=y.y2p")
    _refused(text, "Xyce takes an undocumented `M=` here and ignores it")
    assert _load(solver, tmp_path, text) == pytest.approx(1 / 6, rel=1e-8)


def test_a_relative_touchstone_file_is_found_in_the_working_directory(
    solver: Solver, tmp_path: Path
) -> None:
    """Point 64: the PWL FILE row (`reads/runs`, `imprecise`) extends to `TSTONEFILE`."""
    text = _HB.format(lines="YLIN yl p1 0 p2 0 lm\n.model lm lin tstonefile=y.y2p")
    outcomes = {}
    for where in ("netlist", "working"):
        folder = tmp_path / where
        _write(folder / "sub", "probe.cir", text)
        _write(folder / "sub" if where == "netlist" else folder, "y.y2p", _TWO_PORT)
        completed = subprocess.run(
            [str(solver.path), str(folder / "sub" / "probe.cir")],
            capture_output=True,
            check=False,
            cwd=folder,
            stdin=subprocess.DEVNULL,
            timeout=60,
        )
        outcomes[where] = completed.returncode
    assert outcomes == {"netlist": 1, "working": 0}


# --- YACC (XY-YAC-001; 5.1 points 66 and 67) ---------------------------------------------------


@pytest.mark.parametrize(
    ("line", "v0", "x0"),
    [
        ("YACC a1 acc vel pos", 0, 0),
        ("YACC a1 acc vel pos V0=10 X0=1", 10, 1),
        ("yacc A1 acc vel pos x0={x} v0='2*x'", 6, 3),
    ],
    ids=["defaults", "v0-x0", "delimited"],
)
def test_yacc_integrates_its_acceleration(
    solver: Solver, tmp_path: Path, line: str, v0: float, x0: float
) -> None:
    """Point 66: `V0=` and `X0=` default to 0; Xyce warns that `vel` and `pos` have one
    connection, which is expected."""
    text = _ACC.format(lines=f".param x=3\n{line}")
    netlist = _netlist(text)
    assert type(netlist.element("YACC!a1")) is AcceleratedMass
    assert netlist.diagnostics == ()
    result = run(solver, tmp_path, text)
    assert _at(result, "vel", 1) == pytest.approx(v0 + 2, rel=CLOSE)
    assert _at(result, "pos", 1) == pytest.approx(x0 + v0 + 1, rel=CLOSE)


@pytest.mark.parametrize(
    ("line", "fragment", "v0"),
    [
        ("YACC a1 acc vel pos V0 3", "`=`", 3),
        ("YACC a1 acc vel pos V0=1 V0=3", "", 3),
    ],
    ids=["no-equals", "v0-twice"],
)
def test_a_yacc_form_the_library_refuses_runs(
    solver: Solver, tmp_path: Path, line: str, fragment: str, v0: float
) -> None:
    """Point 47: a missing `=` (`refuses/runs`, `manual`); the repeat row."""
    text = _ACC.format(lines=line)
    _refused(text, fragment)
    assert _at(run(solver, tmp_path, text), "vel", 1) == pytest.approx(v0 + 2, rel=CLOSE)


@pytest.mark.parametrize(
    "lines",
    [
        "YACC a1 acc vel pos am V0=10\n.model am r r=1",
        "YACC a1 acc vel V0=10",
        "YACC a1 acc vel pos x V0=10",
        "YACC a1 acc vel pos M=2",
    ],
    ids=["model", "two-nodes", "four-nodes", "m"],
)
def test_a_yacc_form_xyce_stops_on_is_refused(solver: Solver, tmp_path: Path, lines: str) -> None:
    text = _ACC.format(lines=lines)
    _refused(text)
    _stops(solver, tmp_path, text)


# --- YMEMRISTOR (XY-YMR-001; 5.1 points 68 to 72) ----------------------------------------------


def test_ymemristor_current_follows_its_state(solver: Solver, tmp_path: Path) -> None:
    """Points 68 and 70: `XO=` (levels 3 and 4) sets the state; twice the state, twice the
    current."""
    first = _MEM.format(lines=f"{_M3}\nYMEMRISTOR mr1 a 0 mm XO=0.1")
    second = _MEM.format(lines=f"{_M3}\nymemristor MR1 a 0 MM xo={{2*0.1}}")
    for text in (first, second):
        netlist = _netlist(text)
        assert type(netlist.element("YMEMRISTOR!mr1")) is Memristor
        assert netlist.diagnostics == ()
    low = _current(solver, tmp_path / "low", first)
    assert low == pytest.approx(0.2 * 0.1 * math.sinh(0.1), rel=CLOSE)
    assert _current(solver, tmp_path / "high", second) == pytest.approx(2 * low, rel=CLOSE)


@pytest.mark.parametrize(
    "line", ["YMEMRISTOR mr1 a 0 m2", "YMEMRISTOR mr1 a 0 m2 IVRELATION=1"], ids=["l2", "ivrel"]
)
def test_a_level_2_memristor_runs(solver: Solver, tmp_path: Path, line: str) -> None:
    text = _MEM.format(lines=f"{_M2}\n{line}")
    assert _netlist(text).diagnostics == ()
    assert run(solver, tmp_path, text).ok


def test_a_level_4_memristor_reads_its_tables(solver: Solver, tmp_path: Path) -> None:
    """Point 71: `FXPDATA` and `FXMDATA`, bare or in double quotes, are paths (decision 0033
    item 9)."""
    text = _MEM.format(
        lines=f'.model m4 memristor level=4 fxpdata=fp.dat fxmdata="fm.dat" {_M4}\n'
        "YMEMRISTOR mr1 a 0 m4 XO=0.5"
    )
    netlist = _netlist(text)
    assert netlist.diagnostics == ()
    assert _files(netlist) == []
    _write(tmp_path, "fp.dat", _TABLE)
    _write(tmp_path, "fm.dat", _TABLE)
    assert run(solver, tmp_path, text).ok


@pytest.mark.parametrize(
    "lines",
    [
        # Point 71: a missing table, named or by default (the PWL FILE row).
        f".model m4 memristor level=4 fxpdata=nofile.dat fxmdata=fm.dat {_M4}",
        f".model m4 memristor level=4 {_M4}",
    ],
    ids=["missing", "default"],
)
def test_a_missing_memristor_table_is_read_and_stops_xyce(
    solver: Solver, tmp_path: Path, lines: str
) -> None:
    text = _MEM.format(lines=f"{lines}\nYMEMRISTOR mr1 a 0 m4 XO=0.5")
    assert _netlist(text).diagnostics == ()
    _write(tmp_path, "fm.dat", _TABLE)
    _stops(solver, tmp_path, text)


@pytest.mark.parametrize(
    "lines",
    [
        # G1 point 69 (a): no level, level 1 and level 5 (`reads/stops`, `library-limit`).
        f"{_M3.replace('level=3 ', '')}\nYMEMRISTOR mr1 a 0 mm XO=0.1",
        f"{_M3.replace('level=3', 'level=1')}\nYMEMRISTOR mr1 a 0 mm XO=0.1",
        f"{_M3.replace('level=3', 'level=5')}\nYMEMRISTOR mr1 a 0 mm XO=0.1",
        # Point 70: another level's parameter (the level row).
        f"{_M3}\nYMEMRISTOR mr1 a 0 mm IVRELATION=1",
        f"{_M2}\nYMEMRISTOR mr1 a 0 m2 XO=0.1",
    ],
    ids=["no-level", "level-1", "level-5", "ivrelation-on-3", "xo-on-2"],
)
def test_a_memristor_level_is_not_checked_and_xyce_stops(
    solver: Solver, tmp_path: Path, lines: str
) -> None:
    text = _MEM.format(lines=lines)
    assert _netlist(text).diagnostics == ()
    _stops(solver, tmp_path, text)


@pytest.mark.parametrize(
    ("lines", "fragment"),
    [
        # Point 46: a word before the model (the row `refuses/ignores`, `manual`).
        (f"{_M3}\nYMEMRISTOR mr1 a 0 junk mm XO=0.1", ""),
        (f"{_M3}\nYMEMRISTOR mr1 a 0 b mm XO=0.1", ""),
        # Point 47: a missing `=`; the repeat row.
        (f"{_M3}\nYMEMRISTOR mr1 a 0 mm XO 0.1", "`=`"),
        (f"{_M3}\nYMEMRISTOR mr1 a 0 mm XO=0.3 XO=0.1", ""),
        # Across (ii): a model named by a number.
        (f"{_M3.replace('mm', '7')}\nYMEMRISTOR mr1 a 0 7 XO=0.1", "number"),
    ],
    ids=["word-before-model", "node-before-model", "no-equals", "xo-twice", "numeric-model"],
)
def test_a_ymemristor_form_the_library_refuses_runs(
    solver: Solver, tmp_path: Path, lines: str, fragment: str
) -> None:
    text = _MEM.format(lines=lines)
    _refused(text, fragment)
    assert _current(solver, tmp_path, text) == pytest.approx(0.2 * 0.1 * math.sinh(0.1), rel=CLOSE)


@pytest.mark.parametrize(
    "lines",
    [
        f"{_M3}\nYMEMRISTOR mr1 a 0 mm M=2",
        f"{_M3}\nYMEMRISTOR mr1 a 0",
        f"{_M3} resnoise=T\nYMEMRISTOR mr1 a 0 mm",
        f".model mm memristor level=4 fxpdata='fp.dat' fxmdata=fp.dat {_M4}\n"
        "YMEMRISTOR mr1 a 0 mm XO=0.5",
        f".model mm memristor level=4 fxpdata={{fp.dat}} fxmdata=fp.dat {_M4}\n"
        "YMEMRISTOR mr1 a 0 mm XO=0.5",
        ".model mm r r=1\nYMEMRISTOR mr1 a 0 mm",
    ],
    ids=["m", "no-model", "resnoise-t", "single-quoted-path", "braced-path", "r-model"],
)
def test_a_ymemristor_form_xyce_stops_on_is_refused_or_a_mismatch(
    solver: Solver, tmp_path: Path, lines: str
) -> None:
    """Points 47, 48 and 68; decision 0033 item 8 (`RESNOISE=T`, `refuses/stops`,
    `manual-error`). Another model type is read with `MODEL_TYPE_MISMATCH`."""
    text = _MEM.format(lines=lines)
    _write(tmp_path, "fp.dat", _TABLE)
    if lines.startswith(".model mm r"):
        (finding,) = _netlist(text).diagnostics
        assert finding.code is DiagnosticCode.MODEL_TYPE_MISMATCH
    else:
        _refused(text)
    _stops(solver, tmp_path, text)


@pytest.mark.parametrize(
    "lines",
    [
        f"{_M3} foo=1\nYMEMRISTOR mr1 a 0 mm XO=0.1",
        f"{_M3} resnoise=true xnoise=0\nYMEMRISTOR mr1 a 0 mm XO=0.1",
    ],
    ids=["unknown", "logical"],
)
def test_memristor_model_values_xyce_runs(solver: Solver, tmp_path: Path, lines: str) -> None:
    """Point 49: an unknown model parameter is read and Xyce warns and ignores it (`reads/ignores`,
    `library-limit`); `RESNOISE` and `XNOISE` are logical (the logical-value row)."""
    text = _MEM.format(lines=lines)
    assert _netlist(text).diagnostics == ()
    result = run(solver, tmp_path, text)
    assert result.ok, result.log
    unknown = any("No model parameter FOO" in w.message for w in result.warnings)
    assert unknown is ("foo=" in lines)
