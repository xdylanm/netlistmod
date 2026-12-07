"""XyceNF 7.10 probes of the dependent sources E, F, G and H and the B source (X-M5 B6; decision
0032 items 1 to 6 and 10; xm5-tasks 5.1 points 1 to 30).

Each probe is a minimal netlist authored here and run with ``Xyce`` through
``tests/support/xyce.py``, in a temporary folder; nothing Xyce writes is committed. ``V1`` holds
node ``in`` at 2 V across ``R9`` (1 kOhm), so the current through ``V1`` is -2 mA, and the source
under test drives ``out`` into ``RL`` (1 kOhm). Where the library reads a line, the probe compares
the value the library holds with what Xyce computes; where it refuses one, the probe records what
Xyce does instead (the rows of ``docs/grammars/xyce/discrepancies.md``).
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from netlistmod import (
    BehavioralSource,
    Cccs,
    Ccvs,
    DiagnosticCode,
    Netlist,
    ParseError,
    Vccs,
    Vcvs,
)
from netlistmod.dialects import _XYCE
from tests.support.solvers import Solver
from tests.support.xyce import op, run

pytestmark = pytest.mark.solver("xyce")

CLOSE = 1e-5
_SUB = ".subckt sub p q\nR1 p mid 1\nVq mid q 0\nRx mid q 1\n.ends\nX1 in 0 sub\n"


def _text(lines: str) -> str:
    return f"t\nV1 in 0 2\nR9 in 0 1k\n{lines}\nRL out 0 1k\n.op\n.end\n"


def _netlist(text: str) -> Netlist:
    return Netlist.from_text(text, dialect=_XYCE)


def _refused(text: str, fragment: str = "") -> None:
    with pytest.raises(ParseError) as captured:
        _netlist(text)
    assert fragment in captured.value.reason


def _findings(text: str) -> list[tuple[DiagnosticCode, str]]:
    return [(d.code, d.severity) for d in _netlist(text).diagnostics]


def _out(solver: Solver, folder: Path, text: str) -> float:
    return op(solver, folder, text)["out"]


# --- E, F, G and H: the gain (decision 0032 item 1; 5.1 points 1 to 5) -------------------------


@pytest.mark.parametrize(
    ("lines", "kind", "expected"),
    [
        ("E1 out 0 in 0 3", Vcvs, 6.0),
        ("E1 out 0 in 0 -2.5", Vcvs, -5.0),
        (".param k=2\nE1 out 0 in 0 {2*k}", Vcvs, 8.0),
        (".param k=2\nE1 out 0 in 0 '2*k'", Vcvs, 8.0),
        # A G's current flows from its first node through it to the second.
        ("G1 out 0 in 0 1m", Vccs, -2.0),
        ("G1 out 0 in 0 1m m=2", Vccs, -4.0),
        # I(V1) is -2 mA.
        ("F1 out 0 V1 2", Cccs, 4.0),
        (".param k=2\nF1 out 0 V1 {k}", Cccs, 4.0),
        ("F1 out 0 V1 {V(in)}", Cccs, 4.0),
        ("H1 out 0 V1 1k", Ccvs, -2.0),
    ],
    ids=["e", "e-negative", "e-braced", "e-quoted", "g", "g-m", "f", "f-braced", "f-reads", "h"],
)
def test_the_gain_forms_run_with_the_gain(
    solver: Solver, tmp_path: Path, lines: str, kind: type, expected: float
) -> None:
    """A number, a negative number, `{...}` and `'...'` run on all four; F's and H's braced gain
    may read the circuit."""
    text = _text(lines)
    assert type(_netlist(text).element(lines.split("\n")[-1].split()[0])) is kind
    assert _out(solver, tmp_path, text) == pytest.approx(expected, rel=CLOSE)


@pytest.mark.parametrize(
    "lines",
    [
        ".param k=2\nE1 out 0 in 0 k",
        ".param k=2\nG1 out 0 in 0 k",
        ".param k=2\nF1 out 0 V1 k",
        ".param k=2\nH1 out 0 V1 k",
    ],
    ids=["e", "g", "f", "h"],
)
def test_a_bare_parameter_name_as_the_gain_is_refused_and_xyce_runs_it(
    solver: Solver, tmp_path: Path, lines: str
) -> None:
    """G1 point 2 (c): refused on all four letters; Xyce runs it on all four (the row
    `refuses/runs`, `library-limit`)."""
    _refused(_text(lines), "bare parameter name in the gain's place")
    assert run(solver, tmp_path, _text(lines)).ok


@pytest.mark.parametrize("letter", ["F", "H"])
def test_a_bare_expression_gain_is_refused_and_xyce_runs_it_on_f_and_h(
    solver: Solver, tmp_path: Path, letter: str
) -> None:
    """A bare expression as the gain runs on F and H (the row `refuses/runs`, `manual`) and stops
    E and G (below)."""
    text = _text(f".param k=2\n{letter}1 out 0 V1 2*k")
    _refused(text, "bare expression in the gain's place")
    assert run(solver, tmp_path, text).ok


@pytest.mark.parametrize(
    ("lines", "fragment"),
    [
        (".param k=2\nE1 out 0 in 0 2*k", "bare expression"),
        ("E1 out 0 in 0 {2*V(in)}", "write the expression form"),
        ("G1 out 0 in 0 'I(V1)'", "`I(` in the gain of a Xyce G"),
        ("E1 out 0 in 0 gain=2", "`gain=`"),
        ("E1 out 0 in 2", ""),
        ("E1 out 0 in 0 2 3", "a second value"),
        ("E1 out 0 in 0 2 M=2", "lists none"),
        ("G1 out 0 in 0 2 temp=50", "lists M"),
        ("E1 out 0 VALUE={V(in)} temp=50", "RCCONST and SMOOTHBSRC"),
        ("E1 out 0 CUR={V(in)}", "`CUR=` is G's"),
        ("E1 out 0 V={V(in)}", "`V=` is B's"),
        ("E1 out 0 VALUE=", ""),
        ("Rp poly 0 1\nE1 out 0 poly 0 2", "the POLY keyword to Xyce"),
        ("Rt table 0 1\nE1 out 0 table 0 2", "if `table` is a net"),
        ("F1 out 0 2 3", "a source name cannot be a number"),
        ("F1 out 0 VALUE={I(V1)}", "no expression form"),
    ],
    ids=[
        "e-bare-expression",
        "e-reads-v",
        "g-reads-i",
        "gain-keyword",
        "three-nodes",
        "second-value",
        "e-m",
        "g-temp",
        "e-value-temp",
        "cross-form",
        "b-form",
        "empty-value",
        "poly-net",
        "table-net",
        "number-source",
        "f-value",
    ],
)
def test_a_gain_or_form_xyce_stops_on_is_refused(
    solver: Solver, tmp_path: Path, lines: str, fragment: str
) -> None:
    text = _text(lines)
    _refused(text, fragment)
    assert run(solver, tmp_path, text).returncode != 0


@pytest.mark.parametrize(
    ("lines", "without"),
    [
        ("F1 out 0 V1 2 M=3", "F1 out 0 V1 2"),
        ("H1 out 0 V1 1k 3", "H1 out 0 V1 1k"),
        ("H1 out 0 V1 1k word", "H1 out 0 V1 1k"),
        ("E1 out 0 VALUE={V(in)*2} M=2", "E1 out 0 VALUE={V(in)*2}"),
        ("G1 out 0 VALUE={V(in)/1k} smoothbsrc=1", "G1 out 0 VALUE={V(in)/1k}"),
        ("G1 out 0 CUR={V(in)/1k} rcconst=1n", "G1 out 0 CUR={V(in)/1k}"),
    ],
    ids=["f-m", "h-number", "h-word", "e-value-m", "g-smoothbsrc", "g-rcconst"],
)
def test_a_field_xyce_ignores_is_refused(
    solver: Solver, tmp_path: Path, lines: str, without: str
) -> None:
    """F and H ignore anything after the gain, so `M=` on F is refused, unlike ngspice; `M=` on
    E's expression form and `SMOOTHBSRC`/`RCCONST` on G are ignored too (rows `refuses/ignores`,
    `manual`): the result is the line's without the field."""
    _refused(_text(lines))
    assert _out(solver, tmp_path / "with", _text(lines)) == pytest.approx(
        _out(solver, tmp_path / "without", _text(without)), rel=CLOSE
    )


@pytest.mark.parametrize(
    ("lines", "expected"),
    [
        ("G1 out 0 in 0 1m M=2 m=3", -6.0),
        ("G1 out 0 CUR={V(in)/1k} M=2 M=3", -6.0),
        ("B1 out 0 I={V(in)/1k} M=1 m=2", -4.0),
        ("E1 out 0 VALUE={V(in)} smoothbsrc=1 SMOOTHBSRC=0", 2.0),
    ],
    ids=["g", "g-cur", "b", "e-value"],
)
def test_a_parameter_written_twice_is_refused_and_xyce_takes_the_last(
    solver: Solver, tmp_path: Path, lines: str, expected: float
) -> None:
    """The repeat row (`refuses/runs`, `manual`)."""
    _refused(_text(lines), "written twice")
    assert _out(solver, tmp_path, _text(lines)) == pytest.approx(expected, rel=CLOSE)


# --- VALUE=, VOL=, CUR= (decision 0032 item 2; 5.1 points 6 to 10) ------------------------------


@pytest.mark.parametrize(
    ("lines", "form", "delimiter", "expected"),
    [
        ("E1 out 0 VALUE={V(in)*2}", "value", "{", 4.0),
        ("E1 out 0 vol='V(in)*2'", "vol", "'", 4.0),
        ("E1 out 0 Value=V(in)*2", "value", "", 4.0),
        ("E1 out 0 VALUE=3", "value", "", 3.0),
        ("E1 out 0 VALUE={V(in)} RCCONST=1n smoothbsrc=1", "value", "{", 2.0),
        ("G1 out 0 VALUE={V(in)/1k}", "value", "{", -2.0),
        ("G1 out 0 CUR={V(in)/1k} M=2", "cur", "{", -4.0),
        ("G1 out 0 cur=V(in)/1k", "cur", "", -2.0),
    ],
    ids=["e-value", "e-vol", "e-bare", "e-number", "e-params", "g-value", "g-cur-m", "g-bare"],
)
def test_the_expression_forms_run(
    solver: Solver, tmp_path: Path, lines: str, form: str, delimiter: str, expected: float
) -> None:
    """`VALUE` on E and G, `VOL` on E, `CUR` on G, in any case, braced, quoted or bare without
    blanks (bare on E and G: the row `reads/runs`, `imprecise`)."""
    element = _netlist(_text(lines)).element(lines.split()[0])
    assert isinstance(element, Vcvs | Vccs)
    assert element.form == form
    assert element.expression is not None and element.expression.delimiter == delimiter
    assert _out(solver, tmp_path, _text(lines)) == pytest.approx(expected, rel=CLOSE)


@pytest.mark.parametrize(
    "lines",
    [
        "E1 out 0 VALUE {V(in)*2}",
        "G1 out 0 cur 'V(in)/1k'",
    ],
    ids=["e-value", "g-cur"],
)
def test_a_form_without_its_equals_is_refused_and_xyce_runs_it(
    solver: Solver, tmp_path: Path, lines: str
) -> None:
    """The row `refuses/runs`, `manual`."""
    _refused(_text(lines), "without `=`")
    assert run(solver, tmp_path, _text(lines)).ok


@pytest.mark.parametrize(
    "lines",
    ["E1 out 0 VALUE=3 * V(in)", "E1 out 0 TABLE V(in) * 1 = (0,0) (4,8)"],
    ids=["value", "table"],
)
def test_a_bare_expression_with_blanks_is_refused_and_xyce_runs_it(
    solver: Solver, tmp_path: Path, lines: str
) -> None:
    """A bare text with blanks is refused with a brace hint; Xyce runs it on `VALUE=` and TABLE
    (rows `refuses/runs`, `manual` and `imprecise`)."""
    _refused(_text(lines), "a bare expression ends at a blank")
    assert run(solver, tmp_path, _text(lines)).ok


def test_value_twice_is_refused_and_xyce_uses_the_first(solver: Solver, tmp_path: Path) -> None:
    """The row `refuses/runs`, `manual`."""
    text = _text("E1 out 0 VALUE={V(in)} VALUE={5}")
    _refused(text, "Xyce silently uses the first")
    assert _out(solver, tmp_path, text) == pytest.approx(2.0, rel=CLOSE)


@pytest.mark.parametrize(
    "lines",
    [
        "E1 out 0 VALUE={V(in)\n+ *2}",
        "E1 out 0 TABLE {V(in)\n+ } = (0,0) (4,8)",
        "F1 out 0 V1 {2\n+ *1}",
        "B1 out 0 V={V(in)\n+ *2}",
        ".model sw switch\nS1 out in sw CONTROL={V(in)\n+ *1}",
        ".param q={1\n+ +2}\nRq in 0 {q}",
    ],
    ids=["value", "table", "f-gain", "b", "control", "param"],
)
def test_a_braced_formula_over_a_plus_line_is_refused_and_xyce_runs_it(
    solver: Solver, tmp_path: Path, lines: str
) -> None:
    """One row for every xyce formula, `.param` included: `refuses/runs`, `library-limit`."""
    _refused(_text(lines))
    assert run(solver, tmp_path, _text(lines)).ok


def _words(line: str) -> str:
    """Nets named `value`, `vol` and `cur`, and `a`, each held at 0.5 V."""
    sources = "Va value 0 0.5\nVb vol 0 0.5\nVc cur 0 0.5\nVd a 0 0.5\n"
    return f"t\n{sources}{line}\nRL out 0 1k\n.op\n.end\n"


@pytest.mark.parametrize(
    ("line", "linear", "keyword"),
    [
        ("E1 out 0 value 0 3", 1.5, 3.0),
        ("E1 out 0 vol 0 3", 1.5, 3.0),
        ("G1 out 0 value 0 3m", -1.5, -3.0),
        ("G1 out 0 cur 0 3m", -1.5, -3.0),
    ],
    ids=["e-value", "e-vol", "g-value", "g-cur"],
)
def test_a_form_word_as_the_third_field_is_refused_and_xyce_reads_the_form(
    solver: Solver, tmp_path: Path, line: str, linear: float, keyword: float
) -> None:
    """With `value` or `vol` as E's third field (`value` or `cur` on G), Xyce reads the form
    keyword without `=` and joins the fields after it into the expression (`VALUE {03}`), with
    nothing at that net read, not the linear source the line would otherwise be; the library
    refuses it, as the third-field `poly` (X-M5 B6, the maintainer)."""
    text = _words(line)
    _refused(text, "give the net another name")
    found = _out(solver, tmp_path, text)
    assert found == pytest.approx(keyword, rel=CLOSE)
    assert found != pytest.approx(linear, rel=CLOSE)


@pytest.mark.parametrize(
    ("line", "expected"),
    [("E1 out 0 cur 0 3", 1.5), ("G1 out 0 vol 0 3m", -1.5), ("E1 out 0 a value 3", 0.0)],
    ids=["e-cur", "g-vol", "e-fourth-field"],
)
def test_a_form_word_elsewhere_is_a_net(
    solver: Solver, tmp_path: Path, line: str, expected: float
) -> None:
    """`cur` on E, `vol` on G and any of the words as another node are nets, to Xyce too."""
    text = _words(line)
    element = _netlist(text).element(line.split()[0])
    assert isinstance(element, Vcvs | Vccs) and element.form is None
    assert _out(solver, tmp_path, text) == pytest.approx(expected, abs=1e-9)


# --- TABLE (decision 0032 item 3; 5.1 points 11 and 12) ----------------------------------------


@pytest.mark.parametrize(
    ("lines", "expected"),
    [
        ("E1 out 0 TABLE {V(in)} = (0,0) (4,8)", 4.0),
        ("E1 out 0 table{V(in)}=(0,0)(4,8)", 4.0),
        ("E1 out 0 TABLE 'V(in)' = (0, 0) ( 4 , 8 )", 4.0),
        ("E1 out 0 TABLE {V(in)} = (0,1)", 1.0),
        (".param k=2\nE1 out 0 TABLE {V(in)} = (0,{k}) ('2*k',10)", 6.0),
        ("G1 out 0 TABLE V(in)=(0,0) (4,8m)", -4.0),
    ],
    ids=["braced", "tight", "quoted", "one-pair", "expression-points", "g-bare"],
)
def test_the_table_forms_run(solver: Solver, tmp_path: Path, lines: str, expected: float) -> None:
    """The points interpolate linearly and the end values hold beyond them. A bare expression on
    G runs (the row `reads/runs`, `imprecise`)."""
    element = _netlist(_text(lines)).element(lines.split("\n")[-1].split()[0])
    assert isinstance(element, Vcvs | Vccs) and element.form == "table"
    assert _out(solver, tmp_path, _text(lines)) == pytest.approx(expected, rel=CLOSE)


@pytest.mark.parametrize(
    "lines",
    [
        "E1 out 0 TABLE {V(in)+{0}} = (0,0) (4,8)",
        ".param k=2\nE1 out 0 TABLE {V(in)} = (0,k) (4,8)",
    ],
    ids=["nested-braces", "bare-point"],
)
def test_a_table_form_the_library_refuses_runs(solver: Solver, tmp_path: Path, lines: str) -> None:
    """Rows: nested braces `refuses/runs`, `manual`; a bare point value `refuses/runs`,
    `imprecise`."""
    _refused(_text(lines))
    assert run(solver, tmp_path, _text(lines)).ok


@pytest.mark.parametrize(
    "lines",
    [
        "E1 out 0 TABLE {V(in)} =",
        "E1 out 0 TABLE {V(in)} = (0,0),(4,8)",
        "E1 out 0 TABLE {V(in)} = (0,0,4,8)",
        "E1 out 0 TABLE {V(in)} = (0,0) (4)",
        "E1 out 0 in 0 TABLE {V(in)} = (0,0) (4,8)",
        "E1 out 0 TABLE {V(in)} = (0,0) (4,8) M=2",
    ],
    ids=["zero-pairs", "comma", "flat", "odd", "four-nodes", "parameter"],
)
def test_a_table_form_xyce_stops_on_is_refused(solver: Solver, tmp_path: Path, lines: str) -> None:
    """Zero pairs is the row `refuses/stops`, `manual-error` (the manual writes `<...>*`)."""
    _refused(_text(lines))
    assert run(solver, tmp_path, _text(lines)).returncode != 0


# --- POLY (decision 0032 item 4; 5.1 points 13 to 15) ------------------------------------------


@pytest.mark.parametrize(
    ("lines", "expected"),
    [
        ("E1 out 0 POLY(1) in 0 1 2", 5.0),
        ("V2 b 0 1\nE1 out 0 POLY(2) in 0 b 0 0 1 1", 3.0),
        ("E1 out 0 POLY(1) in 0 2", 2.0),
        ("G1 out 0 poly( 1 ) in 0 0 1m", -2.0),
        ("V2 b 0 0\nF1 out 0 POLY(2) V1 V2 0 1 2", 2.0),
        ("H1 out 0 POLY(1) V1 0 1k", -2.0),
    ],
    ids=["e", "e-two", "e-one-coefficient", "g-blanks", "f-two", "h"],
)
def test_the_poly_forms_run(solver: Solver, tmp_path: Path, lines: str, expected: float) -> None:
    """POLY(N): 2N control nodes on E and G, N sources on F and H, then the coefficients
    `p0 p1 ...` of the polynomial in them (one coefficient, the constant, is enough). F's
    current is 0 + 1*I(V1) + 2*I(V2) = -2 mA, with I(V1) = -2 mA and I(V2) = 0."""
    _netlist(_text(lines))
    assert _out(solver, tmp_path, _text(lines)) == pytest.approx(expected, rel=CLOSE)


@pytest.mark.parametrize(
    "lines",
    [
        "E1 out 0 POLY(0) 1",
        "E1 out 0 POLY(1.0) in 0 0 1",
        ".param k=2\nE1 out 0 POLY(1) in 0 0 k",
        ".param k=2\nE1 out 0 POLY(1) in 0 0 2*k",
    ],
    ids=["dimension-zero", "dimension-decimal", "bare-name", "bare-expression"],
)
def test_a_poly_form_the_library_refuses_runs(solver: Solver, tmp_path: Path, lines: str) -> None:
    """Rows: `POLY(0)` and `POLY(1.0)` `refuses/runs`, `imprecise`; bare coefficients
    `refuses/runs`, `imprecise`."""
    _refused(_text(lines))
    assert run(solver, tmp_path, _text(lines)).ok


@pytest.mark.parametrize(
    "lines",
    [
        "E1 out 0 POLY(1) in 0 0 {2}",
        "E1 out 0 POLY(1) in 0 0 '2'",
        "E1 out 0 POLY(1) in 0",
        "E1 out 0 POLY(2) in 0 1",
        "E1 out 0 POLY(1) (in,0) 0 1",
    ],
    ids=["braced", "quoted", "none", "too-few-nodes", "pair"],
)
def test_a_poly_form_xyce_stops_on_is_refused(solver: Solver, tmp_path: Path, lines: str) -> None:
    """Rows: braced or quoted coefficients `refuses/stops`, `imprecise`; no coefficient
    `refuses/stops`, `manual-error`."""
    _refused(_text(lines))
    assert run(solver, tmp_path, _text(lines)).returncode != 0


@pytest.mark.parametrize(
    "lines",
    ["E1 out 0 POLY({1}) in 0 0 1", "E1 out 0 POLY(k) in 0 0 1"],
    ids=["braced-dimension", "name"],
)
def test_a_poly_dimension_that_is_not_an_integer_is_refused_and_xyce_stops_or_hangs(
    solver: Solver, tmp_path: Path, lines: str
) -> None:
    """`POLY({1})` and `POLY(k)` stop or crash Xyce, or now and then hang it (1 or 2 runs in 10,
    X-M7 R1); none runs (the row `refuses/stops; refuses/hangs`, `imprecise`)."""
    text = _text(lines)
    _refused(text)
    try:
        result = run(solver, tmp_path, text, timeout=20)
    except subprocess.TimeoutExpired:
        return
    assert result.returncode != 0


# --- controlling sources (decision 0032 item 5; 5.1 points 16 to 19) ---------------------------


@pytest.mark.parametrize(
    "lines",
    [
        "F1 out 0 V1 2",
        "E1 e 0 in 0 1\nRe e 0 1k\nF1 out 0 E1 2",
        "H0 h 0 V1 1\nRh h 0 1k\nF1 out 0 H0 2",
        "L1 in x 1u\nRx x 0 1k\nH1 out 0 L1 1k",
        "B0 b 0 V={1}\nRb b 0 1k\nF1 out 0 B0 2",
        "B0 b 0 V={1}\nRb b 0 1k\nH1 out 0 POLY(1) B0 0 1",
    ],
    ids=["v", "e", "h", "l", "b-v", "poly-b-v"],
)
def test_a_controlling_source_whose_current_xyce_reads_runs(
    solver: Solver, tmp_path: Path, lines: str
) -> None:
    """V, E, H, L and a B with `V=` run; the library warns on all but V, saying Xyce runs it (the
    row `reads/runs`, `imprecise`: the manual says "independent voltage source")."""
    text = _text(lines)
    expected = [] if "out 0 V1" in lines else [(DiagnosticCode.CONTROL_SOURCE_MISMATCH, "warning")]
    assert _findings(text) == expected
    assert run(solver, tmp_path, text).ok
    for finding in _netlist(text).diagnostics:
        assert "Xyce 7.10 runs it" in finding.message


@pytest.mark.parametrize(
    "lines",
    [
        "F1 out 0 R9 2",
        "C1 in 0 1p\nH1 out 0 C1 2",
        "G1 g 0 in 0 1m\nRg g 0 1\nF1 out 0 G1 2",
        "B0 b 0 I={1m}\nRb b 0 1k\nF1 out 0 B0 2",
        "P1 x 0 port=1\nRx x 0 1\nF1 out 0 P1 2",
        "H1 out 0 POLY(1) R9 0 1",
    ],
    ids=["r", "c", "g", "b-i", "p", "poly-r"],
)
def test_any_other_controlling_source_stops_xyce(
    solver: Solver, tmp_path: Path, lines: str
) -> None:
    """R, C, G, a B with `I=` and P stop Xyce, also in POLY; `CONTROL_SOURCE_MISMATCH` says so.
    P confirms X-M3's P row."""
    text = _text(lines)
    (finding,) = _netlist(text).diagnostics
    assert finding.code is DiagnosticCode.CONTROL_SOURCE_MISMATCH
    assert finding.message.endswith("Xyce 7.10 stops on it")
    assert run(solver, tmp_path, text).returncode != 0


def test_a_missing_controlling_source_stops_xyce(solver: Solver, tmp_path: Path) -> None:
    text = _text("F1 out 0 Vnone 2")
    assert _findings(text) == [(DiagnosticCode.UNRESOLVED_ELEMENT, "warning")]
    assert run(solver, tmp_path, text).returncode != 0


@pytest.mark.parametrize(
    ("lines", "findings", "outcome"),
    [
        (f"{_SUB}F1 out 0 X1:Vq 2", [(DiagnosticCode.UNRESOLVED_ELEMENT, "info")], "runs"),
        (
            f"{_SUB}H1 out 0 POLY(1) X1:Vq 0 1k",
            [(DiagnosticCode.UNRESOLVED_ELEMENT, "info")],
            "runs",
        ),
        (f"{_SUB}F1 out 0 X1:V9 2", [(DiagnosticCode.UNRESOLVED_ELEMENT, "warning")], "stops"),
        (
            f"{_SUB}F1 out 0 X1:Rx 2",
            [
                (DiagnosticCode.UNRESOLVED_ELEMENT, "info"),
                (DiagnosticCode.CONTROL_SOURCE_MISMATCH, "warning"),
            ],
            "stops",
        ),
    ],
    ids=["v", "poly", "missing", "resistor"],
)
def test_a_controlling_source_inside_an_instance_is_kept_as_text(
    solver: Solver, tmp_path: Path, lines: str, findings: object, outcome: str
) -> None:
    """`X1:Vq` is read as text with `UNRESOLVED_ELEMENT` info: Xyce runs it on a V of the
    instance and stops on a missing element (a warning) or another kind of element
    (`CONTROL_SOURCE_MISMATCH`), as the paths of `I()` reads are judged (X-M5 R1; the row
    `reads/runs`; `reads/stops`, `library-limit`)."""
    text = _text(lines)
    assert _findings(text) == findings
    result = run(solver, tmp_path, text)
    assert result.ok if outcome == "runs" else result.returncode != 0


# --- B (decision 0032 item 6; 5.1 points 21 to 29) ---------------------------------------------


@pytest.mark.parametrize(
    ("lines", "quantity", "expected"),
    [
        ("B1 out 0 V={V(in)*2}", "v", 4.0),
        ("b1 out 0 i='V(in)/1k' M=2", "i", -4.0),
        ("B1 out 0 V=V(in)*2", "v", 4.0),
        ("B1 out 0 V = {V(in)}", "v", 2.0),
        ("B1 out 0 V=5", "v", 5.0),
        ("B1 out 0 V={V(in)} SMOOTHBSRC=1 rcconst=1e-9 TEMP=27", "v", 2.0),
        ("B1 out 0 I={V(in)/1k} temp=30", "i", -2.0),
        ("B1 out 0 V={Table {V(in)}=(0,0) (1,2) (3,4)}", "v", 3.0),
        ("B1 out 0 V={POLY(1) V(in) 1 2}", "v", 5.0),
        ("B1 out 0 V=table(V(in),0,0,4,8)", "v", 4.0),
    ],
    ids=[
        "v",
        "i-m",
        "bare",
        "blanks-around-equals",
        "number",
        "v-params",
        "i-temp",
        "inline-table",
        "poly",
        "table-call",
    ],
)
def test_the_b_forms_run(
    solver: Solver, tmp_path: Path, lines: str, quantity: str, expected: float
) -> None:
    """`V=` or `I=`, braced, quoted or bare without blanks, with the parameters of its quantity;
    the manual's inline TABLE and POLY inside braces run (G1 point 29 (a); 5.1 point 28)."""
    element = _netlist(_text(lines)).element("B1")
    assert isinstance(element, BehavioralSource) and element.quantity == quantity
    assert _out(solver, tmp_path, _text(lines)) == pytest.approx(expected, rel=CLOSE)


_DATA = "0 2\n1 2\n"


@pytest.mark.parametrize(
    "line",
    [
        'B1 out 0 V=tablefile("f.dat")',
        'B1 out 0 V={tablefile("f.dat")}',
        'B1 out 0 V={TABLEFILE("f.dat")*1}',
        'B1 out 0 V={table("f.dat")}',
        'B1 out 0 V=spline("f.dat")',
    ],
    ids=["bare", "braced", "folded", "table", "spline"],
)
def test_tablefile_reads_its_file(solver: Solver, tmp_path: Path, line: str) -> None:
    """`tablefile("f")`, `table("f")` and `spline("f")` read a table of time and value from the
    file; the bare form runs, though the manual says braces are required on B (the row
    `reads/runs`, `imprecise`). The library holds the call as a formula with no reference."""
    text = _text(line)
    assert _netlist(text).diagnostics == ()
    tmp_path.mkdir(exist_ok=True)
    (tmp_path / "f.dat").write_text(_DATA, encoding="utf-8", newline="\n")
    assert _out(solver, tmp_path, text) == pytest.approx(2.0, rel=CLOSE)


@pytest.mark.parametrize(
    ("line", "outcome"),
    [("B1 out 0 V=tablefile(f.dat)", "runs"), ("B1 out 0 V={tablefile(f.dat)}", "stops")],
    ids=["bare", "braced"],
)
def test_an_unquoted_file_name_is_a_parameter_read(
    solver: Solver, tmp_path: Path, line: str, outcome: str
) -> None:
    """The library warns `UNRESOLVED_PARAM` on `f.dat`; Xyce reads the file when the expression
    is bare and stops when it is braced (the row `reads/runs`; `reads/stops`, `manual`)."""
    text = _text(line)
    assert _findings(text) == [(DiagnosticCode.UNRESOLVED_PARAM, "warning")]
    tmp_path.mkdir(exist_ok=True)
    (tmp_path / "f.dat").write_text(_DATA, encoding="utf-8", newline="\n")
    result = run(solver, tmp_path, text)
    assert result.ok if outcome == "runs" else result.returncode != 0


def test_a_missing_table_file_stops_xyce(solver: Solver, tmp_path: Path) -> None:
    """The PWL FILE row (`reads/stops`, `library-limit`) extends to `tablefile`."""
    text = _text('B1 out 0 V={tablefile("nofile.dat")}')
    assert _netlist(text).diagnostics == ()
    assert run(solver, tmp_path, text).returncode != 0


def test_a_relative_table_file_is_found_in_the_working_directory(
    solver: Solver, tmp_path: Path
) -> None:
    """The PWL FILE row (`reads/runs`, `imprecise`) extends to `tablefile`: no file reference."""
    text = _text('B1 out 0 V={tablefile("f.dat")}')
    outcomes = {}
    for where in ("netlist", "working"):
        folder = tmp_path / where
        (folder / "sub").mkdir(parents=True)
        (folder / "sub" / "probe.cir").write_text(text, encoding="utf-8", newline="\n")
        data = folder / "sub" / "f.dat" if where == "netlist" else folder / "f.dat"
        data.write_text(_DATA, encoding="utf-8", newline="\n")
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
    assert [r.kind for r in _netlist(text).references] == []


@pytest.mark.parametrize(
    ("lines", "fragment"),
    [
        ("B1 out 0 V={V(in)} v={5}", "silently uses the last"),
        ("B1 out 0 TEMP=27 V={V(in)}", "is a parameter before the quantity"),
    ],
    ids=["v-twice", "parameter-first"],
)
def test_a_b_form_the_library_refuses_runs(
    solver: Solver, tmp_path: Path, lines: str, fragment: str
) -> None:
    """Rows `refuses/runs`, `manual`; `V=` twice runs with the last."""
    _refused(_text(lines), fragment)
    result = _out(solver, tmp_path, _text(lines))
    assert result == pytest.approx(5.0 if "v={5}" in lines else 2.0, rel=CLOSE)


@pytest.mark.parametrize(
    ("lines", "without"),
    [
        ("B1 out 0 V={V(in)} M=2", "B1 out 0 V={V(in)}"),
        ("B1 out 0 I={V(in)/1k} SMOOTHBSRC=1", "B1 out 0 I={V(in)/1k}"),
        ("B1 out 0 I={V(in)/1k} rcconst=1n", "B1 out 0 I={V(in)/1k}"),
    ],
    ids=["m-on-v", "smoothbsrc-on-i", "rcconst-on-i"],
)
def test_a_parameter_of_the_other_quantity_is_refused_and_xyce_ignores_it(
    solver: Solver, tmp_path: Path, lines: str, without: str
) -> None:
    """G1 point 26 (a): refused, naming its quantity (the row `refuses/ignores`, `manual`)."""
    _refused(_text(lines), "is a parameter of a B source with")
    assert _out(solver, tmp_path / "with", _text(lines)) == pytest.approx(
        _out(solver, tmp_path / "without", _text(without)), rel=CLOSE
    )


@pytest.mark.parametrize(
    "lines",
    [
        "B1 out 0 V={1} I={2}",
        "B1 out 0 V=V(in) * 2",
        "B1 out 0 V={1} ic=1",
        "B1 out 0 R={1}",
        "B1 out 0 VALUE={1}",
        "B1 out 0",
        "B1 out 0 V=",
        "B1 out 0 V={1}, M=2",
        "B1 out 0 V=tablefile('f.dat')",
    ],
    ids=[
        "two-quantities",
        "blank",
        "ic",
        "ltspice-r",
        "value",
        "no-quantity",
        "empty",
        "comma",
        "single-quotes",
    ],
)
def test_a_b_form_xyce_stops_on_is_refused(solver: Solver, tmp_path: Path, lines: str) -> None:
    _refused(_text(lines))
    assert run(solver, tmp_path, _text(lines)).returncode != 0


# --- the edits (decision 0032 item 10; 5.1 points 30 and 48) -----------------------------------


@pytest.mark.parametrize(
    ("lines", "edit", "before", "after"),
    [
        ("B1 out 0 V={V(in)*2}", lambda n: n.set_expression("B1", "V(in)*3"), 4.0, 6.0),
        ("B1 out 0 V=V(in)*2", lambda n: n.set_expression("B1", "V(in)*0.5"), 4.0, 1.0),
        ("E1 out 0 VALUE={V(in)*2}", lambda n: n.set_expression("E1", "V(in) + 1"), 4.0, 3.0),
        (
            "E1 out 0 TABLE {V(in)} = (0,0) (4,8)",
            lambda n: n.set_table("E1", [("0", "0"), ("4", "4")]),
            4.0,
            2.0,
        ),
        (
            "E1 out 0 TABLE {V(in)} = (0,0) (4,8)",
            lambda n: n.set_expression("E1", "V(in)*2"),
            4.0,
            8.0,
        ),
        (
            "E1 out 0 POLY(1) in 0 1 2",
            lambda n: n.set_poly_coefficients("E1", ["0.5"]),
            5.0,
            0.5,
        ),
        (
            "H1 out 0 POLY(1) V1 0 1k",
            lambda n: n.set_poly_coefficients("H1", ["1", "1k", "0"]),
            -2.0,
            -1.0,
        ),
        ("G1 out 0 in 0 1m", lambda n: n.set_param("G1", "M", "3"), -2.0, -6.0),
        ("B1 out 0 I={V(in)/1k}", lambda n: n.set_param("B1", "M", "2"), -2.0, -4.0),
        ("F1 out 0 V1 2", lambda n: n.set_value("F1", "{3}"), 4.0, 6.0),
    ],
    ids=[
        "b-expression",
        "b-bare-expression",
        "e-value",
        "e-table-points",
        "e-table-expression",
        "e-poly",
        "h-poly",
        "g-m",
        "b-m",
        "f-gain",
    ],
)
def test_an_edited_source_runs_with_the_new_value(
    solver: Solver, tmp_path: Path, lines: str, edit: object, before: float, after: float
) -> None:
    netlist = _netlist(_text(lines))
    assert _out(solver, tmp_path / "before", netlist.text) == pytest.approx(before, rel=CLOSE)
    edited = edit(netlist)  # type: ignore[operator]
    assert isinstance(edited, Netlist)
    assert _out(solver, tmp_path / "after", edited.text) == pytest.approx(after, rel=CLOSE)


# --- the expression scan (decision 0032 item 7; 5.1 points 31 to 38) --------------------------


@pytest.mark.parametrize(
    "lines",
    [
        "B1 out 0 V={V(nope)*2}",
        "E1 out 0 VALUE={V(nope)}",
        "G1 out 0 TABLE {V(nope)} = (0,0) (1,1)",
        "B1 out 0 V={POLY(1) V(nope) 0 2}",
        "B1 out 0 V={Table {V(nope)}=(0,0) (1,2)}",
        "B1 out 0 I=table(V(nope),0,0,1,1)",
        "F1 out 0 V1 {V(nope)}",
        "B1 out 0 V={V($G_x)}",
    ],
    ids=["b", "e", "g-table", "poly", "inline-table", "table-call", "f-gain", "dollar-g"],
)
def test_an_unconnected_node_read_stops_xyce(solver: Solver, tmp_path: Path, lines: str) -> None:
    """`UNRESOLVED_NODE` says Xyce stops on it, in every device expression; a `$G` node resolves
    only when something connects it."""
    text = _text(lines)
    (finding,) = _netlist(text).diagnostics
    assert (finding.code, finding.severity) == (DiagnosticCode.UNRESOLVED_NODE, "warning")
    assert finding.message.endswith("Xyce 7.10 stops on it")
    assert run(solver, tmp_path, text).returncode != 0


def test_a_connected_dollar_g_node_resolves(solver: Solver, tmp_path: Path) -> None:
    text = _text("R8 $G_x 0 1\nB1 out 0 V={V($G_x)}")
    assert _netlist(text).diagnostics == ()
    assert run(solver, tmp_path, text).ok


@pytest.mark.parametrize(
    ("node", "finding", "outcome"),
    [
        ("X1:mid", (DiagnosticCode.NODE_INTO_INSTANCE, "warning"), "runs"),
        ("X1:p", (DiagnosticCode.UNRESOLVED_NODE, "warning"), "stops"),
        ("X1:zz", (DiagnosticCode.UNRESOLVED_NODE, "warning"), "stops"),
        ("X9:a", (DiagnosticCode.UNRESOLVED_NODE, "warning"), "stops"),
    ],
    ids=["internal", "port", "missing-node", "missing-instance"],
)
def test_a_read_into_an_instance_is_classified_as_xyce_reads_it(
    solver: Solver, tmp_path: Path, node: str, finding: object, outcome: str
) -> None:
    """G1 point 32 (a): an internal node runs; a port, a missing node and a missing instance stop
    Xyce, though the manual does not separate a port (the row `reads/stops`)."""
    text = _text(f"{_SUB}B1 out 0 V={{V({node})}}")
    assert _findings(text) == [finding]
    result = run(solver, tmp_path, text)
    assert result.ok if outcome == "runs" else result.returncode != 0


def test_a_current_xyce_reads_runs_without_a_finding(solver: Solver, tmp_path: Path) -> None:
    """`I()` of V, L, E, H and a B with `V=` (5.1 point 33)."""
    text = _text(
        "L1 in x 1u\nRx x 0 1\nE1 e 0 in 0 2\nRe e 0 1\nH1 h 0 V1 2\nRh h 0 1\n"
        "B0 v 0 V={1}\nRv v 0 1\nB1 out 0 I={I(V1)+I(L1)+I(E1)+I(H1)+I(B0)}"
    )
    assert _netlist(text).diagnostics == ()
    assert run(solver, tmp_path, text).ok


@pytest.mark.parametrize(
    "lines",
    [
        "B1 out 0 V={I(R9)*2}",
        "C1 in 0 1p\nB1 out 0 V={I(C1)*2}",
        "G1 x 0 in 0 1m\nRx x 0 1\nB1 out 0 V={I(G1)*2}",
        "B9 x 0 I={1m}\nRx x 0 1\nB1 out 0 V={I(B9)*2}",
        "P1 x 0 port=1\nRx x 0 1\nB1 out 0 V={I(P1)*2}",
        ".model sw switch\nS1 out 0 sw CONTROL={I(R9)}",
    ],
    ids=["r", "c", "g", "b-i", "p", "control"],
)
def test_a_current_xyce_does_not_read_stops_it(solver: Solver, tmp_path: Path, lines: str) -> None:
    """G1 point 33 (a): `CONTROL_SOURCE_MISMATCH` with the expression message ("Illegal use of
    lead current"); the manual does not list the devices (the row `reads/stops`)."""
    text = _text(lines)
    (finding,) = _netlist(text).diagnostics
    assert finding.code is DiagnosticCode.CONTROL_SOURCE_MISMATCH
    assert "Illegal use of lead current" in finding.message
    assert run(solver, tmp_path, text).returncode != 0


@pytest.mark.parametrize(
    ("lines", "finding", "outcome"),
    [
        ("B1 out 0 V={I(Vnone)}", [(DiagnosticCode.UNRESOLVED_ELEMENT, "warning")], "stops"),
        (
            ".subckt s p\nB1 p 0 V={I(V1)}\nRp p 0 1\n.ends\nX2 a s",
            [(DiagnosticCode.UNRESOLVED_ELEMENT, "warning")],
            "stops",
        ),
        (f"{_SUB}B1 out 0 I={{I(X1:Vq)}}", [(DiagnosticCode.UNRESOLVED_ELEMENT, "info")], "runs"),
        (
            f"{_SUB}B1 out 0 I={{I(X1:Rx)}}",
            [
                (DiagnosticCode.UNRESOLVED_ELEMENT, "info"),
                (DiagnosticCode.CONTROL_SOURCE_MISMATCH, "warning"),
            ],
            "stops",
        ),
        (
            f"{_SUB}B1 out 0 I={{I(X1:V9)}}",
            [(DiagnosticCode.UNRESOLVED_ELEMENT, "warning")],
            "stops",
        ),
    ],
    ids=["missing", "out-of-scope", "path", "path-resistor", "path-missing"],
)
def test_a_source_read_resolves_as_xyce_resolves_it(
    solver: Solver, tmp_path: Path, lines: str, finding: object, outcome: str
) -> None:
    text = _text(lines)
    assert _findings(text) == finding
    result = run(solver, tmp_path, text)
    assert result.ok if outcome == "runs" else result.returncode != 0


@pytest.mark.parametrize(
    "lines",
    [
        ".param p={R9:R*2}\nRp in 0 {p}",
        "B1 out 0 V={R9:R*1m}",
        "E1 out 0 VALUE={R9:R*V(in)}",
        ".model sw switch\nS1 out 0 sw CONTROL={R9:R}",
    ],
    ids=["param", "b", "e", "control"],
)
def test_a_device_accessor_stops_xyce(solver: Solver, tmp_path: Path, lines: str) -> None:
    """G1 point 34 (a): `UNRESOLVED_PARAM`, always a warning, with the accessor message; the
    manual calls an accessor legal in general (the row `reads/stops`)."""
    text = _text(lines)
    (finding,) = _netlist(text).diagnostics
    assert (finding.code, finding.severity) == (DiagnosticCode.UNRESOLVED_PARAM, "warning")
    assert "Xyce reads only on `.PRINT` and `.MEASURE`" in finding.message
    assert run(solver, tmp_path, text).returncode != 0


@pytest.mark.parametrize(
    ("lines", "outcome"),
    [
        (".func f(x) {V(in)*x}\nB1 out 0 V={f(2)}", "runs"),
        (".func f(x) {V(zz)*x}\nB1 out 0 V={f(1)}", "stops"),
        (".func f(x) {V(zz)*x}\nRf in 0 {f(1)}", "stops"),
        (
            ".func f(x) {V(p)*x}\n.subckt s p q\nB1 q 0 V={f(1)}\nRq q 0 1\n.ends\nX2 in b s",
            "runs",
        ),
    ],
    ids=["connected", "unconnected-in-b", "unconnected-in-r", "resolved-at-the-call"],
)
def test_a_function_body_gives_no_reads(
    solver: Solver, tmp_path: Path, lines: str, outcome: str
) -> None:
    """G1 point 35 (a): Xyce resolves a body's `V()` at each call, in the caller's scope; the
    library takes no reads from the body, so it misses the stop (the row `reads/stops`,
    `library-limit`)."""
    text = _text(lines)
    assert _netlist(text).diagnostics == ()
    result = run(solver, tmp_path, text)
    assert result.ok if outcome == "runs" else result.returncode != 0


@pytest.mark.parametrize(
    ("lines", "outcome"),
    [
        (".param p={V(in)}\nRp in 0 {p}", "stops"),
        (".model dm d is={1e-14*V(in)}\nD1 in 0 dm", "stops"),
        ("Lv in x {1u+V(in)*1n}\nRx x 0 1", "stops"),
        ("Rv in 0 {1k+V(in)}", "runs"),
        ("Ri in 0 {1k+I(V1)}", "runs"),
        ("Cv in 0 {1p+V(in)*1p}", "runs"),
    ],
    ids=["param", "model", "l-value", "r-value", "r-current", "c-value"],
)
def test_a_solution_variable_where_the_manual_forbids_it_is_read_silently(
    solver: Solver, tmp_path: Path, lines: str, outcome: str
) -> None:
    """G1 point 38 (b): rows only. `.param`, `.model` and an L value stop Xyce; R and C values
    run (the row `reads/stops`; `reads/runs`, `library-limit`)."""
    text = _text(lines)
    assert _netlist(text).diagnostics == ()
    result = run(solver, tmp_path, text)
    assert result.ok if outcome == "runs" else result.returncode != 0
