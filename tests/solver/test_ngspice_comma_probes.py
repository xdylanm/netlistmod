"""Commas on ngspice 47 element, ``.model`` and ``.subckt`` lines (decision 0037; issue #50).

Each line is compared with the same line written with blanks, in one circuit whose node voltages
depend on every field the probe touches.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from netlistmod import BehavioralSource, Dialect, Netlist, ParseError, SourceText, parse
from tests.support.ngspice import op, run
from tests.support.solvers import Solver, require_osdi

pytestmark = pytest.mark.solver("ngspice")

_CIRCUIT = (
    "commas\nV1 in 0 1\nRin in a 1k\nRb b 0 1k\nV2 c 0 2\nRd d c 1k\n{lines}\n"
    ".model dm d(is=1e-14)\n.model qn npn(bf=50)\n.model mn nmos(vto=0.3 kp=1m)\n"
    ".model jn njf(vto=-2 beta=1m)\n.model zn nmf(vto=-2 beta=1m)\n"
    ".model sw1 sw(vt=0.5 ron=100)\n.model cs1 csw(it=1u ron=100)\n"
    ".model lt1 ltra(r=100 l=5e-7 g=0 c=2e-10 len=1)\n.model ur1 urc(rperl=100 cperl=1p)\n"
    ".model ga1 gain(gain=3)\n.model rm r(tc1=0.01)\n.model cm c(tc1=0.01)\n"
    "{osdi}.subckt sub1 p q rr=2k\nRs p q {{rr}}\n.ends\n.op\n.end\n"
)
_OSDI = ".control\npre_osdi r2_cmc.osdi\n.endc\n.model om1 r2_cmc(rsh=200)\n"


def _text(lines: str) -> str:
    return _CIRCUIT.format(lines=lines, osdi=_OSDI if lines.startswith("N") else "")


def _loads(lines: str) -> bool:
    try:
        parse(SourceText(_text(lines)), Dialect.NGSPICE)
    except ParseError:
        return False
    return True


def _voltages(solver: Solver, folder: Path, text: str) -> list[float]:
    result = op(solver, folder, text)
    return [result[f"v({node})"] for node in "abd"]


@pytest.mark.parametrize(
    ("blanks", "commas"),
    [
        ("D1 a 0 dm m=2", ["D1 a,0 dm m=2", "D1 a 0,dm m=2", "D1 a 0 dm, m=2"]),
        ("Q1 d a 0 qn area=2", ["Q1 d a 0,qn area=2", "Q1 d a 0 qn, area=2"]),
        ("Q1 d a 0 qn area=2 off", ["Q1 d a 0 qn area=2,off", "Q1 d a 0 qn off,area=2"]),
        ("M1 d a 0 0 mn w=20u", ["M1 d a 0 0,mn w=20u", "M1 d a 0 0 mn, w=20u"]),
        ("J1 d a 0 jn 2", ["J1 d,a 0 jn 2", "J1 d a 0 ,jn 2", "J1 d a 0 jn, 2"]),
        ("Z1 d a 0 zn m=2", ["Z1 d , a 0 zn m=2", "Z1 d a 0,zn m=2", "Z1 d a 0 zn,m=2"]),
        ("S1 d 0 a 0 sw1 on", ["S1 d,0 a 0 sw1 on", "S1 d 0 a 0 sw1, on"]),
        ("W1 d 0 V1 cs1 off", ["W1 d 0 V1,cs1 off", "W1 d 0 V1 cs1, off"]),
        ("O1 a 0 b 0 lt1", ["O1 a,0 b 0 lt1", "O1 a 0 b 0,lt1"]),
        ("U1 a b 0 ur1 l=2", ["U1 a,b 0 ur1 l=2", "U1 a b 0 ur1, l=2"]),
        ("A1 a b ga1", ["A1 a b,ga1", "A1 a b ,ga1"]),
        ("X1 a b sub1 rr=3k m=2", ["X1 a b,sub1", "X1 a b sub1, rr=3k", "X1 a b sub1 rr=3k, m=2"]),
        ("X1 a b sub1 rr=3k\n+ m=2", ["X1 a b sub1 rr=3k,\n+ m=2"]),
        ("C1 a 0 cm 1n", ["C1 a 0 cm, 1n"]),
        ("E1 b 0 vol={2*v(a)}", ["E1 b 0,vol={2*v(a)}", "E1 b 0 ,vol={2*v(a)}"]),
        ("G1 b 0 cur={1m*v(a)}", ["G1 b 0,cur={1m*v(a)}", "G1 b 0 ,cur={1m*v(a)}"]),
        ("N1 a b om1 w=1u l=20u", ["N1 a b,om1 w=1u l=20u", "N1 a b om1, w=1u l=20u"]),
        ("D1 a 0 dx\n.model dx d", ["D1 a 0 dx\n.model dx, d", "D1 a 0 dx\n.model,dx d"]),
        (
            "X1 a b sx\n.subckt sx p q r=2k\nRs p q {r}\n.ends",
            [
                "X1 a b sx\n.subckt sx, p q r=2k\nRs p q {r}\n.ends",
                "X1 a b sx\n.subckt sx p q,r=2k\nRs p q {r}\n.ends",
            ],
        ),
    ],
    ids=lambda value: value.split()[0] if isinstance(value, str) else "",
)
def test_a_comma_that_stops_ngspice_is_refused(
    solver: Solver, tmp_path: Path, blanks: str, commas: list[str]
) -> None:
    if blanks.startswith("N"):
        require_osdi(solver, ["r2_cmc.osdi"])
    assert run(solver, tmp_path, _text(blanks)).ok
    assert _loads(blanks)
    for line in commas:
        assert not run(solver, tmp_path, _text(line)).ok, line
        assert not _loads(line), line


@pytest.mark.parametrize(
    ("blanks", "comma", "as_read"),
    [
        # ngspice connects N1 to a new node named `a,`, so nothing drives b.
        ("N1 a b om1 w=1u l=20u", "N1 a, b om1 w=1u l=20u", "N1 x b om1 w=1u l=20u"),
        ("X1 a b sub1 rr=3k", "X1 a b sub1 ,rr=3k", "X1 a b sub1"),
        ("X1 a b sub1 rr=3k m=2", "X1 a b sub1 rr=3k ,m=2", "X1 a b sub1 rr=3k"),
    ],
)
def test_a_comma_that_ngspice_misreads_without_a_word_is_refused(
    solver: Solver, tmp_path: Path, blanks: str, comma: str, as_read: str
) -> None:
    if blanks.startswith("N"):
        require_osdi(solver, ["r2_cmc.osdi"])
    misread = _voltages(solver, tmp_path, _text(comma))
    assert misread == pytest.approx(_voltages(solver, tmp_path, _text(as_read)))
    assert misread != pytest.approx(_voltages(solver, tmp_path, _text(blanks)))
    assert not _loads(comma)


@pytest.mark.parametrize(
    ("blanks", "comma"),
    [
        ("Q1 d a 0 qn area=2", "Q1 d,a,0 qn area=2"),
        ("D1 a 0 dm m=2", "D1 a, 0 dm ,m=2"),
        ("Q1 d a 0 qn area=2 off", "Q1 d a 0 qn area=2,\n+ off"),
        ("X1 a b sub1 rr=3k m=2", "X1 a b sub1 rr=3k ,\n+ m=2"),
        ("X1 a b sub1 rr=3k", "X1 a,b sub1 rr=3k"),
        ("R1 a b rm 1k", "R1 a, b, rm 1k"),
        ("R1 a b 1k rm", "R1 a, b, 1k, rm"),
    ],
)
def test_one_rule_refuses_some_lines_that_run(
    solver: Solver, tmp_path: Path, blanks: str, comma: str
) -> None:
    expected = _voltages(solver, tmp_path, _text(blanks))
    assert _voltages(solver, tmp_path, _text(comma)) == pytest.approx(expected)
    assert not _loads(comma)


@pytest.mark.parametrize(
    ("blanks", "comma"),
    [
        ("D1 a 0 dm area=2 m=3", "D1 a 0 dm area=2,m=3"),
        ("Q1 d a 0 qn area=2 temp=50", "Q1 d a 0 qn area=2, temp=50"),
        ("M1 d a 0 0 mn w=20u l=2u off m=2", "M1 d a 0 0 mn w=20u,l=2u , off,m=2"),
        ("J1 d a 0 jn 2 temp=50", "J1 d a 0 jn 2,temp=50"),
        ("U1 a b 0 ur1 l=2 n=3", "U1 a b 0 ur1 l=2,n=3"),
        ("N1 a b om1 w=2u l=20u", "N1 a b om1 w=2u, l=20u"),
        ("R1 a b rm 1k temp=50", "R1 a b rm 1k,temp=50"),
        ("R1 a b 1k m=2", "R1 a,b, 1k ,m=2"),
        ("E1 b 0 vol={2*v(a)}", "E1 b,0, vol={2*v(a)}"),
        ("E1 b 0 vol={2*v(a)}", "E1 b 0,\n+ vol={2*v(a)}"),
        ("G1 b 0 cur={1m*v(a)} m=2", "G1 b 0,\n+ cur={1m*v(a)}, m=2"),
        ("E1 b 0 a 0 3", "E1,b,0,a,0,3"),
        ("B1 b 0 i={1m*v(a)} tc1=0.01", "B1 b 0 i={1m*v(a)},\n+ tc1=0.01"),
        ("F1 b 0 V1 3 m=2", "F1 b,0,V1,3,m=2"),
        ("B1 b 0 i={1m*v(a)} tc1=0.01 temp=50", "B1 b 0 i={1m*v(a)}, tc1=0.01 ,temp=50"),
        ("B1 b 0 i=1m*v(a) tc1=0.01 temp=50", "B1 b 0 i=1m*v(a) , tc1=0.01,temp=50"),
        ("D1 a 0 dx\n.model dx d is=1e-12 n=2", "D1 a 0 dx\n.model dx d,is=1e-12, n=2"),
    ],
)
def test_the_commas_that_load_change_nothing(
    solver: Solver, tmp_path: Path, blanks: str, comma: str
) -> None:
    if blanks.startswith("N"):
        require_osdi(solver, ["r2_cmc.osdi"])
    expected = _voltages(solver, tmp_path, _text(blanks))
    assert _voltages(solver, tmp_path, _text(comma)) == pytest.approx(expected)
    assert _loads(comma)


def test_an_edited_b_expression_before_a_comma_runs(solver: Solver, tmp_path: Path) -> None:
    text = _text("B1 b 0 i={1m*v(a)}, tc1=0.01")
    netlist = Netlist.from_text(text, dialect=Dialect.NGSPICE)
    source = netlist.element("B1")
    assert isinstance(source, BehavioralSource) and source.expression.text == "1m*v(a)"
    edited = netlist.set_expression("B1", "2m*v(a)")
    first = _voltages(solver, tmp_path, text)[1]
    assert _voltages(solver, tmp_path, edited.text)[1] == pytest.approx(2 * first)
