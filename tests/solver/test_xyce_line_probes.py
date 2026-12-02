"""XyceNF 7.10 probes of the transmission lines T and O, the LTRA model and words on `.MODEL` (X-M6
B6; decision 0033 items 4 to 6, 8 and 12; xm6-tasks 5.1 points 1 to 24).

Each probe is a minimal netlist authored here and run with ``Xyce`` through
``tests/support/xyce.py``, in a temporary folder; nothing Xyce writes is committed. ``V1`` steps
node ``in`` to 1 V at time 0, ``Rs`` (50 Ohm) feeds the line's input ``a``, and ``RL`` (50 Ohm)
loads its output ``b``. Before the step reaches ``b``, ``v(a)`` is the divider of ``Rs`` and the
line's impedance, Z0/(50+Z0); ``v(b)`` is 0 until the delay, and then that wave times 1 plus the
load's reflection coefficient, Z0/(50+Z0)·100/(50+Z0): 0.5 for Z0 = 50 and 4/9 for Z0 = 100,
until the reflection comes back after three delays. The O line's LTRA model is
lossless (`L=50n C=20p LEN=1`: Z0 = 50 Ohm, a delay of 1 ns).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from netlistmod import DiagnosticCode, LosslessLine, LossyLine, Netlist, ParseError
from netlistmod.dialects import _XYCE
from tests.support.solvers import Solver
from tests.support.xyce import Run, run

pytestmark = pytest.mark.solver("xyce")

CLOSE = 1e-3
_LTRA = ".model lm ltra l=50n c=20p len=1"


def _text(lines: str, analysis: str = ".tran 10p 3n") -> str:
    return (
        f"t\nV1 in 0 PULSE(0 1 0 10p 10p 1 2)\nRs in a 50\nRL b 0 50\n{lines}\n{analysis}\n.end\n"
    )


def _netlist(text: str) -> Netlist:
    return Netlist.from_text(text, dialect=_XYCE)


def _refused(text: str, fragment: str = "") -> None:
    with pytest.raises(ParseError) as captured:
        _netlist(text)
    assert fragment in captured.value.reason


def _warnings(result: Run) -> list[str]:
    """The warnings of a run, without the one for a netlist with no `.PRINT`."""
    return [w.message for w in result.warnings if "No print specified" not in w.message]


def _at(result: Run, variable: str, time: float) -> float:
    """``variable`` of the transient plot at ``time``, interpolated between its two points."""
    plot = result.plot("Transient")
    times = plot.real("time")
    values = plot.real(variable)
    for index in range(1, len(times)):
        if times[index] >= time:
            t0, t1 = times[index - 1], times[index]
            v0, v1 = values[index - 1], values[index]
            return v0 if t1 == t0 else v0 + (v1 - v0) * (time - t0) / (t1 - t0)
    raise AssertionError(f"{time} is past the plot's end")


def _delay_of(solver: Solver, folder: Path, text: str, z0: float) -> float:
    """The delay of the line, 1 or 2 ns, from the run's `v(b)`; `v(a)` checks the impedance."""
    result = run(solver, folder, text)
    assert result.ok, result.log
    assert _at(result, "a", 0.3e-9) == pytest.approx(z0 / (50 + z0), rel=CLOSE)
    arrived = z0 / (50 + z0) * 100 / (50 + z0)
    early = _at(result, "b", 1.5e-9)
    late = _at(result, "b", 2.5e-9)
    assert late == pytest.approx(arrived, rel=1e-2), (early, late)
    return 1e-9 if early > arrived / 2 else 2e-9


# --- T (decision 0033 item 4; 5.1 points 1 to 15) ---------------------------------------------


@pytest.mark.parametrize(
    ("line", "z0", "delay"),
    [
        ("T1 a 0 b 0 Z0=50 TD=1n", 50, 1e-9),
        ("T1 a 0 b 0 Z0=100 TD=1n", 100, 1e-9),
        ("t1 a 0 b 0 zo=100 td=2n", 100, 2e-9),
        # F= alone: NL defaults to 0.25, so TD = NL/F (point 8).
        ("T1 a 0 b 0 Z0=100 F=250meg", 100, 1e-9),
        ("T1 a 0 b 0 Z0=100 F=250meg NL=0.5", 100, 2e-9),
        # X-D5's instance values (point 3), and a `+` line (point 15).
        ("T1 a 0 b 0 Z0={z} TD='t'", 100, 1e-9),
        ("T1 a 0 b 0 Z0=z\n+ TD=2*t", 100, 2e-9),
    ],
    ids=["z50", "z100", "zo-folded", "f", "f-nl", "delimited", "bare-plus"],
)
def test_t_runs_with_its_impedance_and_length(
    solver: Solver, tmp_path: Path, line: str, z0: float, delay: float
) -> None:
    text = _text(f".param z=100 t=1n\n{line}")
    netlist = _netlist(text)
    assert type(netlist.element("T1")) is LosslessLine
    assert netlist.diagnostics == ()
    assert _delay_of(solver, tmp_path, text, z0) == delay


@pytest.mark.parametrize(
    ("line", "fragment", "z0", "delay"),
    [
        # Point 4: the row `refuses/runs`, `manual`.
        ("T1 a 0 b 0 Z0 100 TD 1n", "Xyce runs it, reading the next field as the value", 100, 1e-9),
        # Point 6: Xyce uses `Z0=` in either order (the row `refuses/runs`, `imprecise`).
        ("T1 a 0 b 0 Z0=100 ZO=50 TD=1n", "silently uses `Z0=`", 100, 1e-9),
        ("T1 a 0 b 0 ZO=50 Z0=100 TD=1n", "silently uses `Z0=`", 100, 1e-9),
        # Points 7 and 11: the repeat row, with the last.
        ("T1 a 0 b 0 Z0=50 Z0=100 TD=1n", "", 100, 1e-9),
        ("T1 a 0 b 0 Z0=100 TD=2n TD=1n", "", 100, 1e-9),
        # Point 10: NL beside TD is ignored (the row `refuses/runs`, `manual`).
        ("T1 a 0 b 0 Z0=100 TD=1n NL=0.5", "`NL=` without `F=`", 100, 1e-9),
    ],
    ids=["no-equals", "both-spellings", "both-spellings-reversed", "z0-twice", "td-twice", "nl-td"],
)
def test_a_t_form_the_library_refuses_runs(
    solver: Solver, tmp_path: Path, line: str, fragment: str, z0: float, delay: float
) -> None:
    text = _text(line)
    _refused(text, fragment)
    assert _delay_of(solver, tmp_path, text, z0) == delay


@pytest.mark.parametrize(
    ("line", "fragment"),
    [
        ("T1 a 0 b 0 TD=1n", "impedance"),
        ("T1 a 0 b 0 Z0=100", "Xyce stops"),
        ("T1 a 0 b 0 Z0=100 TD=1n F=1g", "Xyce stops"),
        ("T1 a 0 b 0 Z0=100 NL=0.5", "`NL=` without `F=`"),
        ("T1 a 0 b 0 Z0=100 TD=1n IC=1", "no initial condition"),
        ("T1 a 0 b 0 Z0=100 TD=1n M=2", ""),
        ("T1 a 0 b 0 Z0=100 TD=1n LEN=1", ""),
        ("T1 a 0 b 0 c Z0=100 TD=1n", ""),
        ("T1 a 0 b 0 Z0=100 TD=1n, F=1g", ""),
        # A listed name that no value follows (X-M6 R1).
        ("T1 a 0 b 0 Z0=100 TD=1n f", "Xyce stops on a parameter name that no value follows"),
        ("T1 a 0 b 0 Z0=100 F=1g NL", "Xyce stops on a parameter name that no value follows"),
        ("T1 a 0 b 0 Z0=100 TD F=1g", "Xyce stops on a parameter name that no value follows"),
    ],
    ids=[
        "no-z0",
        "no-length",
        "td-and-f",
        "nl-alone",
        "ic",
        "m",
        "len",
        "fifth-node",
        "comma",
        "trailing-f",
        "trailing-nl",
        "td-then-f",
    ],
)
def test_a_t_form_xyce_stops_on_is_refused(
    solver: Solver, tmp_path: Path, line: str, fragment: str
) -> None:
    """Points 2, 5 and 9: no rows; the length messages say Xyce stops (decision 0033 item 4);
    so does the message on a listed name that no value follows (X-M6 R1)."""
    text = _text(line)
    _refused(text, fragment)
    assert run(solver, tmp_path, text).returncode != 0


def test_v_in_z0_is_read_and_stops_xyce(solver: Solver, tmp_path: Path) -> None:
    """Point 3: the solution-variable row gains `Z0=` (`reads/stops`, `library-limit`)."""
    text = _text("T1 a 0 b 0 Z0={V(a)+50} TD=1n")
    assert _netlist(text).diagnostics == ()
    result = run(solver, tmp_path, text)
    assert result.returncode != 0
    assert "not allowed to depend on voltage/current" in result.log


@pytest.mark.parametrize(
    ("lines", "code"),
    [
        ("T1 a 0 b 0 Z0=50 TD=1n\nBx x 0 V={I(T1)}\nRx x 0 1", "CONTROL_SOURCE_MISMATCH"),
        ("T1 a 0 b 0 Z0=50 TD=1n\nBx x 0 V={I1(T1)}\nRx x 0 1", "UNRESOLVED_PARAM"),
        ("T1 a 0 b 0 Z0=50 TD=1n\nH1 x 0 T1 1\nRx x 0 1", "CONTROL_SOURCE_MISMATCH"),
    ],
    ids=["i", "i1", "h"],
)
def test_a_lead_current_of_t_warns_and_stops_xyce(
    solver: Solver, tmp_path: Path, lines: str, code: str
) -> None:
    """Point 14: the library's warnings stand (`I1(T1)` reads as a function `I1` of a parameter
    `T1`, neither defined); no row."""
    text = _text(lines)
    assert {d.code for d in _netlist(text).diagnostics} == {DiagnosticCode[code]}
    assert run(solver, tmp_path, text).returncode != 0


def test_t_in_a_step_runs(solver: Solver, tmp_path: Path) -> None:
    """Point 15: `.STEP T1:TD` sweeps the delay."""
    text = _text("T1 a 0 b 0 Z0=50 TD=1n\n.step T1:TD list 1n 2n")
    assert _netlist(text).diagnostics == ()
    result = run(solver, tmp_path, text)
    assert result.ok, result.log
    assert len(result.plots) == 2 and all(plot.rows for plot in result.plots)


@pytest.mark.parametrize(
    "line", ["T1 a 0 b 0 Z0=100 TD=1n", f"O1 a 0 b 0 lm\n{_LTRA}"], ids=["t", "o"]
)
def test_a_line_in_ac_is_a_dc_through_connection(solver: Solver, tmp_path: Path, line: str) -> None:
    """G1 point 13 (a): the manual says neither line works in AC (p760, p769); Xyce runs `.AC`
    silently with `a` joined to `b`, so `v(b)` is the divider 1/2, with no phase, at every
    frequency (the row `reads/ignores`, `library-limit`)."""
    text = f"t\nV1 in 0 AC 1\nRs in a 50\nRL b 0 50\n{line}\n.ac lin 3 1meg 250meg\n.end\n"
    assert _netlist(text).diagnostics == ()
    result = run(solver, tmp_path, text)
    assert result.ok, result.log
    values = result.plot("AC").column("b")
    assert len(values) == 3
    for value in values:
        assert complex(value) == pytest.approx(0.5, abs=1e-9)
    assert _warnings(result) == []


# --- O and the LTRA model (decision 0033 items 5 and 6; 5.1 points 16 to 24) -----------------


@pytest.mark.parametrize(
    "lines",
    [
        f"O1 a 0 b 0 lm\n{_LTRA}",
        "o1 a 0 b 0 LM\n.MODEL lm LTRA L=50n C=20p LEN=1",
        f"O1 a 0 b 0 lm\n{_LTRA} nosteplimit=true steplimit=false",
        f"O1 a 0 b 0 lm\n{_LTRA} truncdontcut={{1}} lininterp='0'",
    ],
    ids=["ltra", "folded", "true-false", "delimited"],
)
def test_o_runs_with_its_ltra_model(solver: Solver, tmp_path: Path, lines: str) -> None:
    """Four nodes and an LTRA model; the logical options take `true`/`false` or a number (the
    logical-value row, `reads/runs`, `imprecise`)."""
    text = _text(lines)
    netlist = _netlist(text)
    assert type(netlist.element("O1")) is LossyLine
    assert netlist.diagnostics == ()
    assert _delay_of(solver, tmp_path, text, 50) == 1e-9


@pytest.mark.parametrize(
    ("lines", "fragment", "outcome"),
    [
        # Point 16: the model is required (the row `refuses/stops`, `manual-error`).
        (f"O1 a 0 b 0\n{_LTRA}", "", "stops"),
        # Point 17: a fifth node is dropped (the row `refuses/ignores`, `manual`).
        (f"O1 a 0 b 0 c lm\n{_LTRA}", "drops a fifth or sixth node", "runs"),
        # Point 18: nothing after the model; `IC=` (the row `refuses/stops`, `manual-error`).
        (f"O1 a 0 b 0 lm IC=1\n{_LTRA}", "", "stops"),
        (f"O1 a 0 b 0 lm len=1\n{_LTRA}", "", "stops"),
        # Across (ii): a model named by a number (the row `refuses/runs`, `imprecise`).
        ("O1 a 0 b 0 5\n.model 5 ltra l=50n c=20p len=1", "number", "runs"),
        # Point 20: a repeated model parameter.
        (f"O1 a 0 b 0 lm\n{_LTRA} len=2", "", "stops"),
    ],
    ids=["no-model", "fifth-node", "ic", "len", "numeric-model", "model-param-twice"],
)
def test_an_o_form_the_library_refuses(
    solver: Solver, tmp_path: Path, lines: str, fragment: str, outcome: str
) -> None:
    text = _text(lines)
    _refused(text, fragment)
    if outcome == "runs":
        assert _delay_of(solver, tmp_path, text, 50) == 1e-9
    else:
        assert run(solver, tmp_path, text).returncode != 0


@pytest.mark.parametrize(
    "model",
    [".model lm r r=1", ".model lm transline r=1 l=1n c=1p", ".model lm txl r=1 l=1n c=1p"],
    ids=["r", "transline", "txl"],
)
def test_another_model_type_on_o_is_a_mismatch_that_stops_xyce(
    solver: Solver, tmp_path: Path, model: str
) -> None:
    """Point 19: LTRA only."""
    text = _text(f"O1 a 0 b 0 lm\n{model}")
    (finding,) = _netlist(text).diagnostics
    assert finding.code is DiagnosticCode.MODEL_TYPE_MISMATCH
    assert "Xyce" in finding.message
    assert run(solver, tmp_path, text).returncode != 0


def test_a_binned_ltra_model_is_unresolved_and_stops_xyce(solver: Solver, tmp_path: Path) -> None:
    """Point 19: a bin `lm.1` does not stand for `lm` on O."""
    text = _text("O1 a 0 b 0 lm\n.model lm.1 ltra l=50n c=20p len=1")
    (finding,) = _netlist(text).diagnostics
    assert finding.code is DiagnosticCode.UNRESOLVED_MODEL
    assert run(solver, tmp_path, text).returncode != 0


def test_nosteplimit_is_read_and_steplimit_wins(solver: Solver, tmp_path: Path) -> None:
    """Point 22: p761's `NOSTEPLIMIT=1` conflicts with STEPLIMIT, true by default, which Xyce
    uses (the row `reads/ignores`, `manual-error`)."""
    text = _text(f"O1 a 0 b 0 lm\n{_LTRA} nosteplimit=1")
    assert _netlist(text).diagnostics == ()
    result = run(solver, tmp_path, text)
    assert result.ok, result.log
    assert any("Using STEPLIMIT" in w.message for w in result.warnings), result.log


@pytest.mark.parametrize(
    "model",
    [
        ".model lm ltra",
        ".model lm ltra r=1 len=1",
        ".model lm ltra r=1 l=50n len=1",
        ".model lm ltra r=1 l=50n c=20p g=1m len=1",
        ".model lm ltra l=50n c=20p",
        ".model lm ltra l=50n c=20p len=0",
        ".model lm ltra l=-50n c=20p len=1",
    ],
    ids=["empty", "r", "rl", "rlcg", "no-len", "zero-len", "negative"],
)
def test_ltra_contents_are_not_checked_and_xyce_stops(
    solver: Solver, tmp_path: Path, model: str
) -> None:
    """G1 point 24 (a): decision 0019 checks no model contents (the row `reads/stops`,
    `library-limit`)."""
    text = _text(f"O1 a 0 b 0 lm\n{model}")
    assert _netlist(text).diagnostics == ()
    assert run(solver, tmp_path, text).returncode != 0


@pytest.mark.parametrize(
    "model",
    [".model lm ltra r=10 c=20p len=1", ".model lm ltra r=10 g=1m len=1"],
    ids=["rc", "rg"],
)
def test_other_ltra_contents_run(solver: Solver, tmp_path: Path, model: str) -> None:
    text = _text(f"O1 a 0 b 0 lm\n{model}")
    assert _netlist(text).diagnostics == ()
    assert run(solver, tmp_path, text).ok


def test_level_2_on_ltra_is_read_and_stops_xyce(solver: Solver, tmp_path: Path) -> None:
    """Point 20: the `LEVEL=2` row gains LTRA (`reads/stops`, `library-limit`)."""
    text = _text(f"O1 a 0 b 0 lm\n{_LTRA} level=2")
    assert _netlist(text).diagnostics == ()
    assert run(solver, tmp_path, text).returncode != 0


def test_an_unknown_model_parameter_is_read_and_xyce_ignores_it(
    solver: Solver, tmp_path: Path
) -> None:
    """Point 49: model parameter names are not checked; Xyce warns and ignores the name (the row
    `reads/ignores`, `library-limit`)."""
    text = _text(f"O1 a 0 b 0 lm\n{_LTRA} foo=1")
    assert _netlist(text).diagnostics == ()
    result = run(solver, tmp_path, text)
    assert result.ok, result.log
    assert any("No model parameter FOO" in w.message for w in result.warnings)


# --- words on `.MODEL` (decision 0033 items 6 and 8; XY-MOD-002) ------------------------------


@pytest.mark.parametrize(
    "model",
    [f"{_LTRA} junk", f"{_LTRA} nosteplimit", ".model lm ltra (l=50n c=20p len=1 truncnr)"],
    ids=["word", "ngspice-flag", "parenthesised"],
)
def test_a_bare_word_after_the_parameters_is_refused_and_xyce_ignores_it(
    solver: Solver, tmp_path: Path, model: str
) -> None:
    """Point 21: Xyce silently ignores the word (the row `refuses/ignores`, `manual`)."""
    text = _text(f"O1 a 0 b 0 lm\n{model}")
    _refused(text, "bare word")
    result = run(solver, tmp_path, text)
    assert result.ok, result.log
    assert _warnings(result) == []


@pytest.mark.parametrize(
    ("lines", "outcome"),
    [
        ("O1 a 0 b 0 lm\n.model lm ltra junk l=50n c=20p len=1", "stops"),
        ("R1 a b rm 100\n.model rm r junk r=2", "runs"),
    ],
    ids=["ltra", "r"],
)
def test_a_first_bare_word_shifts_the_pairs(
    solver: Solver, tmp_path: Path, lines: str, outcome: str
) -> None:
    """Point 21: first, the word shifts the name-value pairs; LTRA then stops, and an R model
    runs, warning that `JUNK`, `=` and the value are no parameters (decision 0033 item 6)."""
    text = _text(lines)
    _refused(text, "bare word")
    result = run(solver, tmp_path, text)
    if outcome == "stops":
        assert result.returncode != 0
    else:
        assert result.ok, result.log
        assert any("No model parameter JUNK" in w.message for w in result.warnings)


@pytest.mark.parametrize(
    ("value", "outcome"),
    [("T", "stops"), ("F", "stops"), ("yes", "stops"), ("on", "stops")],
)
def test_a_word_other_than_true_or_false_is_refused(
    solver: Solver, tmp_path: Path, value: str, outcome: str
) -> None:
    """Decision 0033 item 8: Xyce stops on `T` and `F`, although Table 2-150 writes "logical
    (T/F)" (the row `refuses/stops`, `manual-error`), and on any other word."""
    text = _text(f"O1 a 0 b 0 lm\n{_LTRA} nosteplimit={value} steplimit=false")
    _refused(text)
    result = run(solver, tmp_path, text)
    assert result.returncode != 0
    assert "logical value" in result.log


@pytest.mark.parametrize(
    ("lines", "outcome"),
    [
        ("D1 a b dm\n.model dm D IS=p", "runs"),
        (f"O1 a 0 b 0 lm\n.model lm ltra R=p {_LTRA[15:]}", "runs"),
        (f"O1 a 0 b 0 lm\n{_LTRA} STEPLIMIT=p", "runs"),
        ("D1 a b dm\n.model dm D IS=q", "stops"),
        (f"O1 a 0 b 0 lm\n{_LTRA} STEPLIMIT=q", "stops"),
    ],
    ids=["d-is", "ltra-r", "ltra-steplimit", "d-is-undefined", "ltra-steplimit-undefined"],
)
def test_a_parameter_name_as_a_model_value_is_refused(
    solver: Solver, tmp_path: Path, lines: str, outcome: str
) -> None:
    """X-M6 R1: Xyce reads a `.param` name as a `.MODEL` value, on a number and on a logical
    parameter, and stops on any other word ("Cannot convert"); the library refuses both and
    suggests `{p}` (the row `refuses/runs`, `imprecise`)."""
    text = _text(f".param p=1e-14\n{lines}")
    _refused(text, "Xyce reads a parameter name there")
    result = run(solver, tmp_path, text)
    if outcome == "runs":
        assert result.ok, result.log
        assert run(solver, tmp_path / "braced", text.replace("=p", "={p}")).ok
    else:
        assert result.returncode != 0
        assert "Cannot convert" in result.log


@pytest.mark.parametrize("value", ["true", "FALSE", "1", "0", "2", "{1}", "'0'"])
def test_true_false_and_numbers_are_logical_values(
    solver: Solver, tmp_path: Path, value: str
) -> None:
    """Decision 0033 item 8: the manual writes T/F; Xyce takes `true`/`false` in any case and any
    number (the row `reads/runs`, `imprecise`)."""
    text = _text(f"O1 a 0 b 0 lm\n{_LTRA} nosteplimit={value} steplimit=false")
    assert _netlist(text).diagnostics == ()
    assert run(solver, tmp_path, text).ok
