"""XyceNF 7.10 probes of the digital device U and the DIG model (X-M7 B5; decision 0034 items 2 to
5 and 8; xm7-tasks 5.1 points 1 to 26; XY-DIG-001).

Each probe is a minimal netlist authored here and run with ``Xyce`` through
``tests/support/xyce.py``, in a temporary folder; nothing Xyce writes is committed. ``dp`` is the
3 V power node, ``h`` (3 V) and ``l`` (0 V) are the input levels, and ``o`` and ``q`` the outputs,
loaded by 1 MOhm. The DIG model ``dm`` drives an output through 5 Ohm against 1 MOhm, so a high
output is 3 V and a low one 0 V to well within ``CLOSE``, and its input thresholds (1.2 V and
1.5 V) lie between the levels. A transient's first point is the operating point, where a digital
output shows its inputs, or the `IC` parameters that override them. An output that nothing drives
is 0 V.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from netlistmod import DiagnosticCode, DigitalDevice, Netlist, ParseError
from netlistmod.dialects import _XYCE
from tests.support.solvers import Solver
from tests.support.xyce import Run, run

pytestmark = pytest.mark.solver("xyce")

CLOSE = 1e-2
HIGH, LOW = 3.0, 0.0
_PARAMS = (
    "CLO=1e-14 CHI=1e-14 S0RLO=5 S0RHI=1e6 S0TSW=1e-10 S0VLO=-1 S0VHI=1.2 S1RLO=1e6 S1RHI=5"
    " S1TSW=1e-10 S1VLO=1.5 S1VHI=4 RLOAD=1e6 CLOAD=1e-15"
)
_DM = f".model dm DIG({_PARAMS} DELAY=1n)"


def _text(lines: str, *, model: str = _DM, analysis: str = ".tran 1n 20n") -> str:
    return (
        "t\nV1 dp 0 3\nVh h 0 3\nVl l 0 0\nRO o 0 1meg\nRQ q 0 1meg\nRX x 0 1meg\n"
        f"{lines}\n{model}\n{analysis}\n.end\n"
    )


def _netlist(text: str) -> Netlist:
    return Netlist.from_text(text, dialect=_XYCE)


def _reads(text: str) -> None:
    assert _netlist(text).diagnostics == ()


def _refused(text: str, fragment: str = "") -> None:
    with pytest.raises(ParseError) as captured:
        _netlist(text)
    assert fragment in captured.value.reason


def _outputs(result: Run, *nodes: str, plot: int = 0) -> list[float]:
    """The nodes at the operating point, the first point of a transient."""
    assert result.ok, f"{result.log}\n{result.stderr}"
    return [result.plots[plot].real(node)[0] for node in nodes]


def _o_and_q(solver: Solver, folder: Path, text: str) -> list[float]:
    return _outputs(run(solver, folder, text), "o", "q")


def _stops(solver: Solver, folder: Path, text: str) -> Run:
    result = run(solver, folder, text)
    assert result.returncode != 0
    return result


def _near(*values: float) -> object:
    return pytest.approx(list(values), abs=CLOSE)


def _dig(word: str) -> str:
    """A DIG model with ``word`` in place of the parameter it names."""
    name = word.partition("=")[0]
    kept = [item for item in _PARAMS.split() if not item.startswith(f"{name}=")]
    return f".model dm DIG({' '.join(kept)} {word})"


# --- the type, (N) and the nodes (decision 0034 item 2; points 1 to 8) --------------------------


@pytest.mark.parametrize(
    ("line", "first", "second"),
    [
        ("U1 INV dp 0 h o dm", LOW, LOW),
        ("U1 INV dp 0 l o dm", HIGH, LOW),
        ("u1 inv dp 0 l o DM", HIGH, LOW),
        ("U1 INV(1) dp 0 l o dm", HIGH, LOW),
        ("U1 BUF dp 0 h o dm", HIGH, LOW),
        ("U1 BUF dp 0 l o dm", LOW, LOW),
        ("U1 NOT dp 0 l o dm", HIGH, LOW),
        ("U1 NOT dp 0 h o dm", LOW, LOW),
        ("U1 AND(2) dp 0 h h o dm", HIGH, LOW),
        ("U1 AND(2) dp 0 h l o dm", LOW, LOW),
        ("U1 AND(3) dp 0 h h l o dm", LOW, LOW),
        ("U1 NAND(2) dp 0 h h o dm", LOW, LOW),
        ("U1 NAND(2) dp 0 h l o dm", HIGH, LOW),
        ("U1 OR(2) dp 0 l h o dm", HIGH, LOW),
        ("U1 OR(2) dp 0 l l o dm", LOW, LOW),
        ("U1 NOR(2) dp 0 l l o dm", HIGH, LOW),
        ("U1 NOR(2) dp 0 l h o dm", LOW, LOW),
        ("U1 XOR dp 0 h l o dm", HIGH, LOW),
        ("U1 XOR(2) dp 0 h h o dm", LOW, LOW),
        ("U1 NXOR dp 0 h h o dm", HIGH, LOW),
        ("U1 NXOR dp 0 l h o dm", LOW, LOW),
        # ADD's outputs are the sum and the carry.
        ("U1 ADD dp 0 h l l o q dm", HIGH, LOW),
        ("U1 ADD dp 0 h h l o q dm", LOW, HIGH),
        ("U1 ADD(3) dp 0 h h h o q dm", HIGH, HIGH),
        # PREB low sets Q and CLRB low clears it; the outputs are Q and Qbar.
        ("U1 DFF dp 0 l h l l o q dm", HIGH, LOW),
        ("U1 DFF dp 0 h l l h o q dm", LOW, HIGH),
        ("U1 DLTCH dp 0 l h l l o q dm", HIGH, LOW),
        ("U1 DLTCH dp 0 h l l h o q dm", LOW, HIGH),
        ("U1 JKFF dp 0 l h l l l o q dm", HIGH, LOW),
        ("U1 JKFF(5) dp 0 h l l h h o q dm", LOW, HIGH),
        # A TFF's Q is its T at the operating point (p778).
        ("U1 TFF dp 0 h l o q dm", HIGH, LOW),
        ("U1 TFF dp 0 l l o q dm", LOW, HIGH),
    ],
)
def test_each_type_runs(
    solver: Solver, tmp_path: Path, line: str, first: float, second: float
) -> None:
    """Points 1, 6 and 7: every type of the list, its nodes by place (power, ground, inputs,
    outputs, model), with the logic the manual gives it."""
    text = _text(line)
    _reads(text)
    assert _o_and_q(solver, tmp_path, text) == _near(first, second)


def test_twenty_inputs_run(solver: Solver, tmp_path: Path) -> None:
    text = _text(f"U1 NAND(20) dp 0 {'h ' * 19}l o dm")
    _reads(text)
    assert _o_and_q(solver, tmp_path, text) == _near(HIGH, LOW)


@pytest.mark.parametrize(
    "line",
    [
        "U1 AND (2) dp 0 h h o dm",
        "U1 AND( 2 ) dp 0 h h o dm",
        "U1\tAND\t(\t2\t)\tdp 0 h h o dm",
        "U1 AND\n+ (2) dp 0 h h o dm",
        "U1 AND(\n+ 2\n+ ) dp 0 h h o dm",
        "U1 AND ; c\n+ ( ; c\n+ 2 ; c\n+ ) dp 0 h h o dm",
        "U1 AND\n\n* c\n+(2) dp 0 h h o dm",
        "U1\n+ AND(2)\n+ dp 0 h h o\n+ dm",
    ],
)
def test_gaps_around_the_count_run(solver: Solver, tmp_path: Path, line: str) -> None:
    """Point 5: the row `reads/runs`, `imprecise`."""
    text = _text(line)
    _reads(text)
    assert _o_and_q(solver, tmp_path, text) == _near(HIGH, LOW)


@pytest.mark.parametrize(
    ("line", "fragment", "first"),
    [
        # Point 4: other integer spellings (the POLY dimension's row, `refuses/runs`, `imprecise`).
        ("U1 AND(2.0) dp 0 h h o dm", "Xyce runs it as `2`", HIGH),
        ("U1 AND(2.) dp 0 h h o dm", "Xyce runs it as `2`", HIGH),
        ("U1 AND(02) dp 0 h h o dm", "Xyce runs it as `2`", HIGH),
        ("U1 AND(+2) dp 0 h h o dm", "Xyce runs it as `2`", HIGH),
        ("U1 INV(01) dp 0 l o dm", "Xyce runs it as `1`", HIGH),
        ("U1 INV(1.0) dp 0 l o dm", "Xyce runs it as `1`", HIGH),
        # No input (the row `refuses/runs`, `manual`): AND's output is high, OR's low.
        ("U1 AND(0) dp 0 o dm", "a gate with no input", HIGH),
        ("U1 AND(-0) dp 0 o dm", "a gate with no input", HIGH),
        ("U1 OR(0) dp 0 o dm", "a gate with no input", LOW),
        # Point 5: no blank after `)` (the row `refuses/runs`, `manual`): Xyce reads the field as
        # the power node, `{dp}` as one of the odd name `{DP}` that nothing drives (R1).
        ("U1 AND(2)dp 0 h h o dm", "reads `dp` as the power node", HIGH),
        ("U1 AND(2){dp} 0 h h o dm", "under an odd name that no other line names", LOW),
        # A wrong (N) on a fixed type (point 6, the row `refuses/ignores`, `manual`).
        ("U1 INV(2) dp 0 l o dm", "Xyce ignores it", HIGH),
        ("U1 INV(0) dp 0 l o dm", "Xyce ignores it", HIGH),
        ("U1 INV(-1) dp 0 l o dm", "Xyce ignores it", HIGH),
        ("U1 XOR(7) dp 0 h l o dm", "Xyce ignores it", HIGH),
    ],
)
def test_a_count_the_library_refuses_runs(
    solver: Solver, tmp_path: Path, line: str, fragment: str, first: float
) -> None:
    text = _text(line)
    _refused(text, fragment)
    assert _o_and_q(solver, tmp_path, text) == _near(first, LOW)


@pytest.mark.parametrize(
    "line",
    [
        "U1 FOO dp 0 h o dm",
        "U1 SRFF dp 0 h l o q dm",
        "U1 XNOR dp 0 h l o dm",
        "U1 AND3 dp 0 h h h o dm",
        "U1 DLYLINE dp 0 h o dm",
        'U1 "INV" dp 0 h o dm',
        "U1 {INV} dp 0 h o dm",
        "U1 INV! dp 0 h o dm",
        "U1 dp o 0 dm l=1u",
        "U1 AN\n+ D(2) dp 0 h h o dm",
        "U1!a INV dp 0 h o dm",
        "U1:a INV dp 0 h o dm",
        "U1(2) INV dp 0 h o dm",
        "U1 AND dp 0 h h o dm",
        "U1 AND() dp 0 h h o dm",
        "U1 AND(1) dp 0 h o dm",
        "U1 AND(-2) dp 0 h h o dm",
        "U1 AND(2e0) dp 0 h h o dm",
        "U1 AND(2.5) dp 0 h h o dm",
        "U1 AND(2k) dp 0 h h o dm",
        "U1 AND({2}) dp 0 h h o dm",
        "U1 AND('2') dp 0 h h o dm",
        "U1 AND(2,1) dp 0 h h o dm",
        "U1 AND(2)(2) dp 0 h h o dm",
        "U1 AND(2)dp h h o dm",
        "U1 AND(2 dp 0 h h o dm",
        "U1 AND(0) dp 0 h h o dm",
        "U1 AND(3) dp 0 h h o dm",
        "U1 AND(2) dp 0 h h h o dm",
        "U1 INV() dp 0 h o dm",
        "U1 INV(x) dp 0 h o dm",
        "U1 INV dp 0 h dm",
        "U1 INV dp 0 h o x dm",
        "U1 XOR dp 0 h o dm",
        "U1 ADD dp 0 h h l o dm",
        "U1 DFF dp 0 h h l l o dm",
        "U1 DLTCH dp 0 h h l l o q x dm",
        "U1 TFF dp 0 h o q dm",
        "U1 JKFF dp 0 h h l l o q dm",
        "U1 INV dp 0 h o dm 1",
        "U1 INV dp 0 h o dm {1}",
        "U1 INV dp 0 h o dm OFF",
        "U1 INV dp 0 h o {dm}",
        "U1 INV dp, 0 h o dm",
        "U1 INV dp 0 h o dm, IC1=1",
        "U1 INV dp 0 h o",
    ],
)
def test_a_line_xyce_stops_on_is_refused(solver: Solver, tmp_path: Path, line: str) -> None:
    """Points 2, 3, 5, 7, 10 and 26: no rows, as both sides refuse."""
    text = _text(line)
    _refused(text)
    _stops(solver, tmp_path, text)


@pytest.mark.parametrize(
    "lines",
    [
        "U1 INV 5 0 l o dm\nR5 5 dp 1",
        "U1 INV dp 0 [a] o dm\nRa [a] l 1",
        "U1 INV dp 0 $G_a o dm\nRa $G_a l 1",
        "U1 INV dp 0 IC o dm\nRa IC l 1",
        "U INV dp 0 l o dm",
        "U_a.b#c INV dp 0 l o dm",
        "X1 dp l o s\n.subckt s d a o\nU1 INV d 0 a o dm\n.ends",
    ],
)
def test_node_words_and_names_run(solver: Solver, tmp_path: Path, lines: str) -> None:
    """Points 8 and 26."""
    text = _text(lines)
    _reads(text)
    assert _o_and_q(solver, tmp_path, text) == _near(HIGH, LOW)


@pytest.mark.parametrize(
    ("line", "fragment"),
    [
        # The input is an odd node nothing drives, which RLOAD holds low: the output is high,
        # where `h` there gives a low one.
        ("U1 INV dp 0 {h} o dm", "an odd node name"),
        ("U1 INV dp 0 'h' o dm", "an odd node name"),
        ('U1 INV dp 0 "h" o dm', "an odd node name"),
        # A name outside the class.
        ('U1"a" INV dp 0 l o dm', "in a U line's name"),
        ("U1é INV dp 0 l o dm", "printable ASCII"),
    ],
)
def test_a_name_the_library_refuses_runs(
    solver: Solver, tmp_path: Path, line: str, fragment: str
) -> None:
    """The X-M7 B2 facts: the rows `refuses/runs`, `manual`."""
    text = _text(line)
    _refused(text, fragment)
    assert _o_and_q(solver, tmp_path, text) == _near(HIGH, LOW)


def test_a_quoted_tail_is_part_of_the_name(solver: Solver, tmp_path: Path) -> None:
    """`U1"a"` is another device than `U1`, so both run; written twice it is a duplicate."""
    first = 'U1"a" INV dp 0 l o dm'
    text = _text(f"{first}\nU1 INV dp 0 l q dm")
    assert _o_and_q(solver, tmp_path / "two", text) == _near(HIGH, HIGH)
    text = _text(f"{first}\n{first.replace(' o ', ' q ')}")
    assert 'Duplicate device UINV!1"A"' in _stops(solver, tmp_path / "twice", text).log


# --- the model (points 9, 10, 20 and 21) --------------------------------------------------------


@pytest.mark.parametrize("model", [".model rm R", ".model rm D"])
def test_a_model_of_another_type_warns_and_stops_xyce(
    solver: Solver, tmp_path: Path, model: str
) -> None:
    text = _text(f"U1 INV dp 0 l o rm\n{model}")
    (finding,) = _netlist(text).diagnostics
    assert finding.code is DiagnosticCode.MODEL_TYPE_MISMATCH
    assert "Xyce 7.10 stops" in finding.message
    assert "no valid model card" in _stops(solver, tmp_path, text).log


def test_a_bin_is_named_exactly(solver: Solver, tmp_path: Path) -> None:
    model = _DM.replace(" dm ", " dm.1 ")
    text = _text("U1 INV dp 0 l o dm.1", model=model)
    _reads(text)
    assert _o_and_q(solver, tmp_path / "exact", text) == _near(HIGH, LOW)
    text = _text("U1 INV dp 0 l o dm", model=model)
    (finding,) = _netlist(text).diagnostics
    assert finding.code is DiagnosticCode.UNRESOLVED_MODEL
    _stops(solver, tmp_path / "bin", text)


def test_a_local_model_shadows(solver: Solver, tmp_path: Path) -> None:
    """The local model drives a high output through 1 MOhm against 5 Ohm, so it is low."""
    local = _DM.replace("S1RLO=1e6 S1RHI=5", "S1RLO=5 S1RHI=1e6")
    text = _text(f"X1 dp l o s\n.subckt s d a o\nU1 INV d 0 a o dm\n{local}\n.ends")
    _reads(text)
    assert _o_and_q(solver, tmp_path, text) == _near(LOW, LOW)


def test_a_model_named_by_a_number_is_refused_and_xyce_runs_it(
    solver: Solver, tmp_path: Path
) -> None:
    """The row on numeric model names gains DIG (`refuses/runs`, `imprecise`)."""
    text = _text("U1 INV dp 0 l o 5", model=_DM.replace(" dm ", " 5 "))
    _refused(text, "cannot be a number")
    assert _o_and_q(solver, tmp_path, text) == _near(HIGH, LOW)


_TWO_MODELS = f"{_DM}\n{_DM.replace(' dm ', ' d2 ')}"


@pytest.mark.parametrize(
    "lines",
    [
        "U1 INV dp 0 d2 o dm\nRd d2 l 1",
        "U1 AND(2) dp 0 h d2 o dm\nRd d2 h 1",
        "U1 INV dp 0 h d2 dm\nRd d2 0 1meg",
    ],
    ids=["input", "second-input", "output"],
)
def test_a_node_naming_a_dig_model_stops_xyce(solver: Solver, tmp_path: Path, lines: str) -> None:
    """Point 9: the row `reads/stops`, `library-limit`."""
    text = _text(lines, model=_TWO_MODELS)
    _reads(text)
    _stops(solver, tmp_path, text)


@pytest.mark.parametrize(
    ("lines", "model"),
    [
        ("U1 INV d2 0 l o dm\nRd d2 dp 1", _TWO_MODELS),
        ("U1 INV dp d2 l o dm\nRd d2 0 1", _TWO_MODELS),
        ("U1 INV dp 0 d2 o dm\nRd d2 l 1", f"{_DM}\n.model d2 D"),
    ],
    ids=["power", "ground", "another-type"],
)
def test_another_node_naming_a_model_runs(
    solver: Solver, tmp_path: Path, lines: str, model: str
) -> None:
    text = _text(lines, model=model)
    _reads(text)
    assert _o_and_q(solver, tmp_path, text) == _near(HIGH, LOW)


@pytest.mark.parametrize("word", ["VREF=0", "VLO=0", "VHI=3", "foo=1"])
def test_a_dig_parameter_xyce_warns_on_and_ignores(
    solver: Solver, tmp_path: Path, word: str
) -> None:
    """Point 20: the row on unknown model parameters gains DIG; VREF, VLO and VHI are the
    deprecated Y devices' and Xyce warns, as the manual says (p777)."""
    text = _text("U1 INV dp 0 l o dm", model=_dig(word))
    _reads(text)
    result = run(solver, tmp_path, text)
    assert _outputs(result, "o") == _near(HIGH)
    name = word.partition("=")[0].upper()
    assert any(name in warning.message.upper() for warning in result.warnings), result.log


@pytest.mark.parametrize("word", ["LEVEL=2", "LEVEL=0", "S0RLO=0", "RLOAD=0", "DELAY={V(h)*1n}"])
def test_dig_contents_are_not_checked_and_xyce_stops(
    solver: Solver, tmp_path: Path, word: str
) -> None:
    """Point 20: the rows on LEVEL, on ranges and on solution variables gain DIG (`reads/stops`,
    `library-limit`). A zero resistance stops Xyce where the output takes its state, so the output
    is low here."""
    text = _text("U1 INV dp 0 h o dm", model=_dig(word))
    _reads(text)
    _stops(solver, tmp_path, text)


@pytest.mark.parametrize("word", ["S0TSW=0", "DELAY=0", "CLO=0", "CHI=0", "CLOAD=0"])
def test_other_dig_zeros_run(solver: Solver, tmp_path: Path, word: str) -> None:
    text = _text("U1 INV dp 0 l o dm", model=_dig(word))
    _reads(text)
    assert _o_and_q(solver, tmp_path, text) == _near(HIGH, LOW)


def test_a_bare_word_on_a_dig_model_is_refused_and_xyce_ignores_it(
    solver: Solver, tmp_path: Path
) -> None:
    """The row on bare words of a `.MODEL` line gains DIG (`refuses/ignores`, `manual`)."""
    text = _text("U1 INV dp 0 l o dm", model=f".model dm DIG({_PARAMS} flag)")
    _refused(text, "is a bare word")
    assert _o_and_q(solver, tmp_path, text) == _near(HIGH, LOW)


@pytest.mark.parametrize("model", [f".model dm DIG({_PARAMS} CLO=2e-14)", _dig("S0VHI=TRUE")])
def test_a_dig_parameter_xyce_stops_on_is_refused(
    solver: Solver, tmp_path: Path, model: str
) -> None:
    """Point 20: a repeat, and `TRUE` on a numeric parameter; no row."""
    text = _text("U1 INV dp 0 l o dm", model=model)
    _refused(text)
    _stops(solver, tmp_path, text)


def test_the_fifteen_dig_parameters_run(solver: Solver, tmp_path: Path) -> None:
    """Table 2-158, without parentheses and over `+` lines."""
    lines = [f"+ {item}" for item in f"{_PARAMS} DELAY=1n".split()]
    assert len(lines) == 15
    text = _text("U1 INV dp 0 l o dm", model="\n".join([".model dm DIG", *lines]))
    _reads(text)
    assert _o_and_q(solver, tmp_path, text) == _near(HIGH, LOW)


@pytest.mark.parametrize(("value", "first", "second"), [("0", LOW, HIGH), ("1", HIGH, LOW)])
def test_diginitstate_sets_a_flip_flop(
    solver: Solver, tmp_path: Path, value: str, first: float, second: float
) -> None:
    """Point 21: 0 clears and 1 sets (p778)."""
    text = _text(f"{_DFF}\n.options device diginitstate={value}")
    _reads(text)
    assert _o_and_q(solver, tmp_path, text) == _near(first, second)


# --- the instance parameters (decision 0034 item 4; points 11 to 19) ----------------------------

_INV = "U1 INV dp 0 h o dm"  # low unless an IC sets it
_ADD = "U1 ADD dp 0 h h h o q dm"  # both outputs high unless an IC clears one
_DFF = "U1 DFF dp 0 h h l l o q dm"


@pytest.mark.parametrize("name", ["IC1", "ic1 ", "IC"])
@pytest.mark.parametrize(
    "value",
    ["TRUE", "true", "True", "1", "2", "0.5", "1V", "{1}", "'1'", "{p}"],
)
def test_a_true_ic_sets_the_output(solver: Solver, tmp_path: Path, name: str, value: str) -> None:
    """Point 12: the row on logical values gains U (`reads/runs`, `imprecise`)."""
    text = _text(f".param p=1\n{_INV} {name}= {value}")
    _reads(text)
    assert _o_and_q(solver, tmp_path, text) == _near(HIGH, LOW)


@pytest.mark.parametrize("params", ["IC1={TRUE}", "IC1='TRUE'", "IC={TRUE}", "IC='TRUE'"])
def test_a_logical_word_in_an_expression_runs_without_a_finding(
    solver: Solver, tmp_path: Path, params: str
) -> None:
    """Xyce reads `TRUE` in an expression as the constant 1, and so does the library (R1-F1;
    scoping.md S14)."""
    text = _text(f"{_INV} {params}")
    _reads(text)
    assert _o_and_q(solver, tmp_path, text) == _near(HIGH, LOW)


@pytest.mark.parametrize("value", ["1+0", "p-0", "-n"])
def test_a_bare_expression_in_ic1_runs(solver: Solver, tmp_path: Path, value: str) -> None:
    text = _text(f".param p=1 n=-1\n{_INV} IC1={value}")
    _reads(text)
    assert _o_and_q(solver, tmp_path, text) == _near(HIGH, LOW)


@pytest.mark.parametrize("value", ["FALSE", "false", "0", "0.0", "{0}", "1-1"])
def test_a_false_ic1_clears_the_output(solver: Solver, tmp_path: Path, value: str) -> None:
    text = _text(f"U1 INV dp 0 l o dm IC1={value}")
    _reads(text)
    assert _o_and_q(solver, tmp_path, text) == _near(LOW, LOW)


@pytest.mark.parametrize(
    ("params", "first", "second"),
    [
        ("", HIGH, HIGH),
        ("IC1=FALSE", LOW, HIGH),
        ("IC2=FALSE", HIGH, LOW),
        ("IC1=FALSE IC2=FALSE", LOW, LOW),
        ("ic2 = false\n+ ic1 = false", LOW, LOW),
        ("IC=FALSE", LOW, HIGH),
        ("IC=FALSE,TRUE", LOW, HIGH),
        ("IC=TRUE,FALSE", HIGH, LOW),
        ("IC = 0 , {1}", LOW, HIGH),
        ("IC='1',FALSE", HIGH, LOW),
        ("IC={z},{p}", LOW, HIGH),
        ("IC=FALSE,\n+ TRUE", LOW, HIGH),
        ("IC=TRUE,\n\n+ FALSE", HIGH, LOW),
        # Point 16: IC rules for the outputs it covers, in either order (the `IC=` row gains U).
        ("IC1=TRUE IC=FALSE,FALSE", LOW, LOW),
        ("IC=FALSE,FALSE IC1=TRUE IC2=TRUE", LOW, LOW),
        ("IC=FALSE IC2=FALSE", LOW, LOW),
        ("IC2=FALSE IC=FALSE", LOW, LOW),
    ],
)
def test_ic_sets_the_outputs(
    solver: Solver, tmp_path: Path, params: str, first: float, second: float
) -> None:
    """Points 14 to 16: the list, one value, blank lines after its comma (the row `reads/runs`,
    `imprecise`), and `IC=` beside `IC1=` and `IC2=`."""
    text = _text(f".param p=1 z=0\n{_ADD} {params}")
    _reads(text)
    assert _o_and_q(solver, tmp_path, text) == _near(first, second)


def test_ic1_overrides_diginitstate(solver: Solver, tmp_path: Path) -> None:
    """Point 19 (p778): both Q and Qbar are high at the operating point."""
    text = _text(f"{_DFF} IC1=TRUE\n.options device diginitstate=0")
    _reads(text)
    assert _o_and_q(solver, tmp_path, text) == _near(HIGH, HIGH)


@pytest.mark.parametrize(
    ("params", "fragment", "first", "second"),
    [
        # Point 12 and B2: quoted words and numbers (the row `refuses/runs`, `manual`).
        ('IC1="FALSE"', "without quotes", LOW, HIGH),
        ('IC1="0"', "without quotes", LOW, HIGH),
        ('IC="0"', "without quotes", LOW, HIGH),
        ('IC=TRUE,"FALSE"', "without quotes", HIGH, LOW),
        # Point 13: a bare `.PARAM` name in IC= (the row on `.PARAM` names, `imprecise`).
        ("IC=z", "a logical value", LOW, HIGH),
        ("IC=z,p", "a logical value", LOW, HIGH),
        # Point 14: the row `refuses/runs`, `library-limit`.
        ("IC=FALSE\n+ ,TRUE", "a comma first on a `+` line", LOW, HIGH),
        ("IC=FALSE, ; c\n+ TRUE", "a comment or an indented line", LOW, HIGH),
        ("IC=FALSE,\n* c\n+ TRUE", "a comment or an indented line", LOW, HIGH),
        ("IC=FALSE,\n c\n+ TRUE", "a comment or an indented line", LOW, HIGH),
        # Point 17: the repeat row, with the last, and the row on a missing `=`.
        ("IC1=TRUE IC1=FALSE", "written twice", LOW, HIGH),
        ("IC=TRUE,TRUE IC=FALSE,TRUE", "written twice", LOW, HIGH),
        ("IC1 FALSE", "`IC1` without `=`", LOW, HIGH),
        ("IC1=TRUE IC2 FALSE", "`IC2` without `=`", HIGH, LOW),
        ("IC FALSE,TRUE", "`IC` without `=`", LOW, HIGH),
    ],
)
def test_an_ic_form_the_library_refuses_runs(
    solver: Solver, tmp_path: Path, params: str, fragment: str, first: float, second: float
) -> None:
    text = _text(f".param p=1 z=0\n{_ADD} {params}")
    _refused(text, fragment)
    assert _o_and_q(solver, tmp_path, text) == _near(first, second)


@pytest.mark.parametrize(
    ("params", "first"),
    [("IC2=TRUE", LOW), ("IC2=FALSE", LOW), ("IC=TRUE,FALSE", HIGH), ("IC=FALSE,TRUE", LOW)],
)
def test_a_second_ic_on_one_output_is_refused_and_xyce_ignores_it(
    solver: Solver, tmp_path: Path, params: str, first: float
) -> None:
    """Point 15, G1 point 31 (a): the row `refuses/ignores`, `manual`."""
    text = _text(f"{_INV} {params}")
    _refused(text, "which has one output")
    assert _o_and_q(solver, tmp_path, text) == _near(first, LOW)


@pytest.mark.parametrize(
    "params",
    [
        "IC1=T",
        "IC1=F",
        "IC=T",
        "IC=FALSE,F",
        "IC1=yes",
        "IC1=on",
        'IC1="T"',
        "IC1=p",
        "IC1=FALSE,TRUE",
        "IC1=TRUE, IC2=TRUE",
        "IC=1+0",
        "IC=p-1",
        "IC=(1)",
        "IC=1,(0)",
        "IC=TRUE FALSE",
        "IC=,FALSE",
        "IC=FALSE,",
        "IC=FALSE,TRUE,TRUE",
        "IC=(FALSE,FALSE)",
        "IC1",
        "IC1 IC2=TRUE",
        "IC1=",
        "IC3=TRUE",
        "M=2",
        "TEMP=27",
        "DELAY=2n",
        "IC1=TRUE FALSE",
        "TRUE",
    ],
)
def test_an_ic_form_xyce_stops_on_is_refused(solver: Solver, tmp_path: Path, params: str) -> None:
    """Points 11 to 14 and 17: no row but `T` and `F`'s (`manual-error`) and, for a bare name in
    IC1 and a name alone, those of the forms Xyce runs."""
    text = _text(f".param p=1\n{_ADD} {params}")
    _refused(text)
    _stops(solver, tmp_path, text)


def test_a_one_letter_word_in_braces_is_unresolved_and_stops_xyce(
    solver: Solver, tmp_path: Path
) -> None:
    text = _text(f"{_INV} IC1={{T}}")
    (finding,) = _netlist(text).diagnostics
    assert finding.code is DiagnosticCode.UNRESOLVED_PARAM
    _stops(solver, tmp_path, text)


@pytest.mark.parametrize("params", ["IC1={V(h)}", "IC={V(h)}", "IC1={time}"])
def test_a_solution_variable_in_an_ic_is_read_and_stops_xyce(
    solver: Solver, tmp_path: Path, params: str
) -> None:
    """Point 18: the solution-variable row gains U's IC (`reads/stops`, `library-limit`)."""
    text = _text(f"{_INV} {params}")
    _reads(text)
    _stops(solver, tmp_path, text)


@pytest.mark.parametrize("params", ["IC1={p}", "IC={p}"])
def test_a_swept_parameter_in_an_ic_is_read_and_stops_xyce(
    solver: Solver, tmp_path: Path, params: str
) -> None:
    """Point 18: a row of its own (`reads/stops`, `library-limit`)."""
    text = _text(f".param p=0\n{_INV} {params}\n.step p list 0 1")
    _reads(text)
    _stops(solver, tmp_path, text)


# --- Xyce's name for the device (decision 0034 items 3 and 8; points 22 to 25) ------------------


@pytest.mark.parametrize(
    ("lines", "node"),
    [
        (f"{_INV}\n.step UINV!1:IC1 list 0 1", "o"),
        (f"{_INV}\n.step uinv!1:ic1 list 0 1", "o"),
        ("U1 NOT dp 0 h o dm\n.step UNOT!1:IC1 list 0 1", "o"),
        ("U1 INV(1) dp 0 h o dm\n.step UINV!1!1:IC1 list 0 1", "o"),
        ("U1 AND ( 2 ) dp 0 h l o dm\n.step UAND!1!2:IC1 list 0 1", "o"),
        ("U INV dp 0 h o dm\n.step UINV!:IC1 list 0 1", "o"),
        (
            "X1 dp h l o s\n.subckt s d a b o\nU1 AND(2) d 0 a b o dm\n.ends\n"
            ".step X1:UAND!1!2:IC1 list 0 1",
            "o",
        ),
        # The second of two U lines that write one name (point 23).
        ("U1 BUF dp 0 h o dm\nU1 INV dp 0 h q dm\n.step UINV!1:IC1 list 0 1", "q"),
    ],
    ids=["inv", "folded", "not", "inv-1", "and-2", "bare-u", "path", "two-types"],
)
def test_a_sweep_by_xyces_name_resolves_and_runs(
    solver: Solver, tmp_path: Path, lines: str, node: str
) -> None:
    text = _text(lines)
    _reads(text)
    result = run(solver, tmp_path, text)
    assert _outputs(result, node, plot=0) == _near(LOW)
    assert _outputs(result, node, plot=1) == _near(HIGH)


def test_a_dc_sweep_by_xyces_name_resolves_and_runs(solver: Solver, tmp_path: Path) -> None:
    text = _text(_INV, analysis=".dc UINV!1:IC1 0 1 1")
    _reads(text)
    result = run(solver, tmp_path, text)
    assert result.ok, result.log
    assert result.plots[0].real("o") == _near(LOW, HIGH)


@pytest.mark.parametrize(
    ("line", "target"),
    [
        (_INV, "U1:IC1"),
        ("U1 NOT dp 0 h o dm", "UINV!1:IC1"),
        ("U1 AND(2) dp 0 h l o dm", "UAND!1:IC1"),
        ("U1 INV(1) dp 0 h o dm", "UINV!1:IC1"),
    ],
)
def test_another_name_is_unresolved_and_stops_xyce(
    solver: Solver, tmp_path: Path, line: str, target: str
) -> None:
    """Point 25: no row."""
    text = _text(f"{line}\n.step {target} list 0 1")
    (finding,) = _netlist(text).diagnostics
    assert finding.code is DiagnosticCode.UNRESOLVED_ELEMENT
    _stops(solver, tmp_path, text)


@pytest.mark.parametrize(
    "lines",
    [
        "U1 INV dp 0 l o dm\nU1 BUF dp 0 h q dm",
        "U1 AND(2) dp 0 h h o dm\nU1 AND(3) dp 0 h h h q dm",
        "U1 INV dp 0 l o dm\nU1 INV(1) dp 0 l q dm",
        "U1 INV dp 0 l o dm\nU1 NOT dp 0 l q dm",
    ],
)
def test_a_name_is_unique_with_its_type_and_count(
    solver: Solver, tmp_path: Path, lines: str
) -> None:
    """Point 23: no row, since the designators differ."""
    text = _text(lines)
    _reads(text)
    assert _o_and_q(solver, tmp_path, text) == _near(HIGH, HIGH)


def test_the_same_type_name_and_count_twice_is_a_duplicate(solver: Solver, tmp_path: Path) -> None:
    text = _text("U1 AND(2) dp 0 h h o dm\nu1 and ( 2 ) dp 0 h h q dm")
    (finding,) = _netlist(text).diagnostics
    assert finding.code is DiagnosticCode.DUPLICATE_ELEMENT
    assert "Duplicate device UAND!1!2" in _stops(solver, tmp_path, text).log


@pytest.mark.parametrize(
    "reader",
    [
        "Bz x 0 V={I(UINV!1)}",
        "F1 x 0 UINV!1 1",
        "H1 x 0 UINV!1 1",
        "W1 x 0 UINV!1 ws\n.model ws iswitch",
    ],
)
def test_the_current_of_a_u_warns_and_stops_xyce(
    solver: Solver, tmp_path: Path, reader: str
) -> None:
    """Point 24: the `I()`-target row gains U (`reads/stops`, `library-limit`)."""
    text = _text(f"{_INV}\n{reader}")
    netlist = _netlist(text)
    assert type(netlist.element("UINV!1")) is DigitalDevice
    (finding,) = netlist.diagnostics
    assert finding.code is DiagnosticCode.CONTROL_SOURCE_MISMATCH
    assert "stops on it" in finding.message
    assert "Illegal use of lead current" in _stops(solver, tmp_path, text).log


def test_a_u_accessor_warns_and_stops_xyce(solver: Solver, tmp_path: Path) -> None:
    """The accessor row gains U (`reads/stops`, `library-limit`)."""
    text = _text(f"{_INV}\nBz x 0 V={{UINV!1:IC1}}")
    (finding,) = _netlist(text).diagnostics
    assert finding.code is DiagnosticCode.UNRESOLVED_PARAM
    assert "unrecognized symbol" in _stops(solver, tmp_path, text).log


def test_a_step_of_a_u_alone_stops_xyce(solver: Solver, tmp_path: Path) -> None:
    """The row on `.STEP` of a device without a default parameter gains U."""
    text = _text(f"{_INV}\n.step UINV!1 list 0 1")
    _reads(text)
    assert run(solver, tmp_path / "norun", text, mode="norun").ok
    assert "is not defined" in _stops(solver, tmp_path / "run", text).log
