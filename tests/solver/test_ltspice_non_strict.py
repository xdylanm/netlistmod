"""LTspice 26.1.1 runs of the non-strict forms (M23 T8; LT-NST-001, LT-NST-002).

Each netlist is run as written and as ``to_strict()`` writes it, and the two give one result.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from netlistmod import Dialect, Netlist, ParseError
from tests.grammar.test_non_strict_functions import _ACCEPTED
from tests.support.ltspice import Run, run
from tests.support.solvers import Solver

pytestmark = pytest.mark.solver("ltspice")

_HEAD = "t\nV1 a 0 SIN(0 1 1k)\nR1 a b 1k\nR2 b 0 1k\n"
_TRAN = ".tran 10u 1m\n"
# The last lines of a netlist without `.end`: (id, the whole text). LTspice stops on a `.tran`
# that has no line end, so those of this list do not end with one.
_LAST_LINES = [
    ("element", "t\nV1 a 0 SIN(0 1 1k)\n.tran 10u 1m\nR1 a b 1k\nR2 b 0 1k"),
    ("op", "t\nV1 a 0 2\nR1 a b 1k\nR2 b 0 1k\n.op"),
    ("model", _HEAD + _TRAN + "D1 b 0 dm\n.model dm D(is=1e-14)"),
    ("param", "t\nV1 a 0 SIN(0 1 1k)\nR1 a b {r}\nR2 b 0 1k\n.tran 10u 1m\n.param r=1k"),
    ("ends", _HEAD + _TRAN + "X1 b 0 s\n.subckt s p q\nR9 p q 1k\n.ends"),
    ("ends with a name", _HEAD + _TRAN + "X1 b 0 s\n.subckt s p q\nR9 p q 1k\n.ends s"),
    ("trailing comment", _HEAD + _TRAN + "R9 b 0 1k ; c"),
    ("comment line", _HEAD + _TRAN + "* last"),
    ("only blanks", _HEAD + _TRAN + "  "),
    ("open plus", _HEAD + _TRAN + "R9 b 0 1k\n+"),
    ("plus line", _HEAD + _TRAN + "R9 b 0\n+ 1k"),
    ("ac", "t\nV1 a 0 AC 1\nR1 a b 1k\nC1 b 0 1u\n.ac dec 5 1 1k"),
    ("dc", "t\nV1 a 0 1\nR1 a b 1k\nR2 b 0 1k\n.dc V1 0 1 0.1"),
    ("options", _HEAD + _TRAN + ".options reltol=1e-3"),
    ("meas", _HEAD + _TRAN + ".meas tran x max v(a)"),
    ("step", "t\nV1 a 0 SIN(0 1 1k)\nR1 a b 1k\nR2 b 0 {r}\n.tran 10u 1m\n.step param r 1 2 1"),
    ("save", _HEAD + _TRAN + ".save v(a)"),
    ("temp", _HEAD + _TRAN + ".temp 27"),
    ("ic", "t\nV1 a 0 1\nR1 a b 1k\nC1 b 0 1u\n.tran 10u 1m uic\n.ic v(b)=0.5"),
    ("crlf", (_HEAD + _TRAN + "R9 b 0 1k").replace("\n", "\r\n")),
]


def _netlist(text: str) -> Netlist:
    return Netlist.from_text(text, dialect=Dialect.LTSPICE, strict=False)


def _plots(result: Run) -> list[tuple[str, tuple[str, ...], object]]:
    assert result.ok, result.log
    assert result.plots, result.log
    return [(plot.name, tuple(plot.variables), plot.rows) for plot in result.plots]


def _both(solver: Solver, tmp_path: Path, netlist: Netlist) -> None:
    written = run(solver, tmp_path / "written", netlist.text)
    strict = run(solver, tmp_path / "strict", netlist.to_strict().text)
    assert _plots(written) == _plots(strict)


@pytest.mark.parametrize("ending", ["", "\n"], ids=["eof", "lf"])
@pytest.mark.parametrize("text", [c[1] for c in _LAST_LINES], ids=[c[0] for c in _LAST_LINES])
def test_a_netlist_without_end_runs_as_with_it(
    solver: Solver, tmp_path: Path, text: str, ending: str
) -> None:
    _both(solver, tmp_path, _netlist(text + ending))


def test_a_title_alone_is_no_circuit_with_or_without_end(solver: Solver, tmp_path: Path) -> None:
    netlist = _netlist("t")
    assert not run(solver, tmp_path / "written", netlist.text).plots
    assert not run(solver, tmp_path / "strict", netlist.to_strict().text).plots


def test_an_unterminated_last_tran_stops_until_to_strict_ends_it(
    solver: Solver, tmp_path: Path
) -> None:
    netlist = _netlist(_HEAD + ".tran 10u 1m")
    written = run(solver, tmp_path / "written", netlist.text)
    assert not written.ok
    assert "Expected end of line here" in written.log
    assert run(solver, tmp_path / "strict", netlist.to_strict().text).ok


def _source(letter: str, line: str) -> str:
    return (
        f"t\n.param x=2\n{letter}1 a 0 {line}\nR1 a 0 1k\n"
        "Vc c 0 PULSE(0 1 10u 1u 1u 50u 200u)\nRc c 0 1k\n.tran 10u 2m\n.end\n"
    )


# LTspice stops on these with and without parentheses: a current source needs two values, and
# takes no trigger.
_STOPPED = {("I", "one argument"), ("I", "current trigger")}
# And on an odd number of PWL values, on V and I (test_an_odd_pwl_stops_in_both_forms).
_STOPPED |= {("V", "pwl three"), ("I", "pwl three")}
_FUNCTIONS = [
    pytest.param(letter, bare, id=f"{letter}-{name}")
    for name, bare, _, dialects, letters in _ACCEPTED
    if Dialect.LTSPICE in dialects
    for letter in letters
    if (letter, name) not in _STOPPED
]


@pytest.mark.parametrize(("letter", "line"), _FUNCTIONS)
def test_a_function_without_parentheses_runs_as_with_them(
    solver: Solver, tmp_path: Path, letter: str, line: str
) -> None:
    netlist = _netlist(_source(letter, line))
    assert netlist.to_strict().text != netlist.text
    _both(solver, tmp_path, netlist)


@pytest.mark.parametrize(
    "line",
    ["SIN 1", "PULSE 0 1 0 1u 1u 0.1m 1 Trigger=V(c)>0.5"],
    ids=["one argument", "trigger"],
)
def test_what_a_current_source_stops_on_stops_in_both_forms(
    solver: Solver, tmp_path: Path, line: str
) -> None:
    netlist = _netlist(_source("I", line))
    assert not run(solver, tmp_path / "written", netlist.text).ok
    assert not run(solver, tmp_path / "strict", netlist.to_strict().text).ok


def test_an_edited_netlist_without_end_runs(solver: Solver, tmp_path: Path) -> None:
    netlist = _netlist(_HEAD + _TRAN + "R9 b 0 1meg")
    with netlist.batch() as batch:
        batch.set_value("R2", "3k")
        batch.directives.add(".options reltol=1e-4")
    edited = batch.result
    assert edited.text.endswith("R9 b 0 1meg\n.options reltol=1e-4\n")
    _both(solver, tmp_path, edited)
    values = run(solver, tmp_path / "again", edited.text).plot("Transient")
    assert max(values.real("V(b)")) == pytest.approx(0.75, abs=1e-2)


def test_a_one_value_pwl_runs_bare_and_stops_in_parentheses(solver: Solver, tmp_path: Path) -> None:
    # Why non-strict mode refuses it: it has no strict form that LTspice runs.
    assert run(solver, tmp_path / "bare", _source("V", "PWL 0")).ok
    assert not run(solver, tmp_path / "parenthesised", _source("V", "PWL(0)")).ok


@pytest.mark.parametrize("line", ["PWL 0 0 1m", "PWL 0 0 1m 1 2m"])
@pytest.mark.parametrize("letter", ["V", "I"])
def test_an_odd_pwl_stops_in_both_forms(
    solver: Solver, tmp_path: Path, letter: str, line: str
) -> None:
    netlist = _netlist(_source(letter, line))
    assert not run(solver, tmp_path / "written", netlist.text).ok
    assert not run(solver, tmp_path / "strict", netlist.to_strict().text).ok


@pytest.mark.parametrize("model", ["D", "NPN", "PNP", "LPNP", "VDMOS", "NIGBT", "PIGBT", "SW"])
def test_noiseless_runs_on_the_types_the_library_reads_it_on(
    solver: Solver, tmp_path: Path, model: str
) -> None:
    text = f"t\nV1 a 0 1\nR1 a 0 1k\n.model m {model}(noiseless)\n.op\n.end\n"
    assert run(solver, tmp_path, text).returncode == 0
    _netlist(text)


@pytest.mark.parametrize(
    "model",
    [
        "NMOS(noiseless)",
        "PMOS(noiseless)",
        "NJF(noiseless)",
        "PJF(noiseless)",
        "NMF(noiseless)",
        "PMF(noiseless)",
        "CSW(noiseless)",
        "LTRA(noiseless)",
        "URC(noiseless)",
        "NPN(level=2 noiseless)",
        "NPN(level=4 noiseless)",
        "NPN(level=9 noiseless)",
        "NPN(level=504 noiseless)",
        "D(level=2 noiseless)",
        "D(foo)",
    ],
)
def test_noiseless_stops_ltspice_where_the_library_refuses_it(
    solver: Solver, tmp_path: Path, model: str
) -> None:
    text = f"t\nV1 a 0 1\nR1 a 0 1k\n.model m {model}\n.op\n.end\n"
    assert run(solver, tmp_path, text).returncode != 0
    with pytest.raises(ParseError):
        _netlist(text)


def _output_noise(solver: Solver, folder: Path, netlist: Netlist) -> float:
    result = run(solver, folder, netlist)
    assert result.ok, result.log
    (plot,) = [p for p in result.plots if "v(onoise)" in p.variables]
    return abs(complex(plot.column("v(onoise)")[0]))


def test_a_noiseless_diode_has_less_output_noise(solver: Solver, tmp_path: Path) -> None:
    circuit = "t\nV1 a 0 1 AC 1\nR1 a b 1k\nD1 b 0 dm\n{}\n.noise V(b) V1 dec 1 1k 10k\n.end\n"
    clean = _netlist(circuit.format(".model dm D(Is=1e-12 N=2)"))
    flagged = _netlist(circuit.format(".model dm D(Is=1e-12 N=2 noiseless)"))
    quiet = _output_noise(solver, tmp_path / "flagged", flagged)
    noisy = _output_noise(solver, tmp_path / "clean", clean)
    assert quiet < noisy * (1 - 1e-3)
    removed = flagged.remove_model_param("dm", "noiseless")
    assert _output_noise(solver, tmp_path / "removed", removed) == pytest.approx(noisy, rel=1e-6)


def test_noiseless_with_a_value_stops_ltspice(solver: Solver, tmp_path: Path) -> None:
    text = "t\nV1 a 0 1\nR1 a 0 1k\n.model m D(noiseless=1)\n.op\n.end\n"
    assert run(solver, tmp_path, text).returncode != 0
    Netlist.from_text(text, dialect=Dialect.LTSPICE)
