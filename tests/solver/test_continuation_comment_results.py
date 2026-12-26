"""The solvers join a ``+`` line across comment and blank lines, as the library reads it
(NG-CNT-001, LT-CNT-001; decision 0042).

One circuit holds six kinds of statement, each over two lines. A row puts its lines between the two
of one statement; the operating point is then that of the clean circuit, and where the solver
stops or loses the ``+`` line the library refuses the text.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from netlistmod import Dialect, ParseError, SourceText, parse
from tests.support import ltspice, ngspice
from tests.support.solvers import Solver

_PARAM = (".param r=1k", "q=2k")
_PIECES: dict[str, tuple[str, str]] = {
    "param": _PARAM,
    "model": (".model dm D(is=1e-12", "n=2)"),
    "subckt": (".subckt half a b top=1k", "bot=1k"),
    "stimulus": ("V1 in 0", "DC 3"),
    "element": ("R4 in c", "{r}"),
    "x-line": ("X1 in d half bot=1k", "top=3k"),
}
_NODES = ("a", "c", "d")

# The gap lines, without their line ends.
_JOINS: dict[str, tuple[str, ...]] = {
    "comment": ("* c",),
    "comments": ("* c", "  * d, \" ' + ( }"),
    "tab": ("\t* c",),
    "blank": ("",),
    "blanks": ("   ", "\t"),
}


def _circuit(split: str, gap: tuple[str, ...], *, eol: str = "\n", plus: str = "+ ") -> str:
    """The circuit with ``gap`` before the ``+`` line of the statement ``split``."""

    def statement(name: str) -> str:
        first, rest = _PIECES[name]
        between = "".join(line + eol for line in gap) if name == split else ""
        return f"{first}{eol}{between}{plus}{rest}"

    return eol.join(
        [
            "continuation probe",
            statement("param"),
            statement("model"),
            statement("subckt"),
            "R1 a b {top}",
            "R2 b 0 {bot}",
            ".ends",
            statement("stimulus"),
            "R3 in a {q}",
            "D1 a 0 dm",
            statement("element"),
            "R5 c 0 1k",
            statement("x-line"),
            "R6 d 0 1k",
            ".op",
            ".end",
            "",
        ]
    )


def _voltages(result: ngspice.Run | ltspice.Run) -> list[float]:
    return [result.voltage(node) for node in _NODES]


def _check_joins(
    module: object, dialect: Dialect, solver: Solver, folder: Path, split: str, text: str
) -> None:
    run = ngspice.run if module is ngspice else ltspice.run
    clean = run(solver, folder / "clean", _circuit("", ()))
    gapped = run(solver, folder / "gap", text)
    assert clean.returncode == gapped.returncode == 0, gapped.log
    assert not isinstance(gapped, ltspice.Run) or gapped.ok, gapped.log
    assert _voltages(gapped) == pytest.approx(_voltages(clean), rel=1e-6), split
    parse(SourceText(text), dialect)


@pytest.mark.solver("ngspice")
@pytest.mark.parametrize("gap", _JOINS)
@pytest.mark.parametrize("split", _PIECES)
def test_ngspice_joins_across_the_lines(
    solver: Solver, tmp_path: Path, split: str, gap: str
) -> None:
    _check_joins(ngspice, Dialect.NGSPICE, solver, tmp_path, split, _circuit(split, _JOINS[gap]))


@pytest.mark.solver("ltspice")
@pytest.mark.parametrize("gap", [*_JOINS, "semicolon"])
@pytest.mark.parametrize("split", _PIECES)
def test_ltspice_joins_across_the_lines(
    solver: Solver, tmp_path: Path, split: str, gap: str
) -> None:
    lines = _JOINS.get(gap, ("; c", "  ; d"))
    _check_joins(ltspice, Dialect.LTSPICE, solver, tmp_path, split, _circuit(split, lines))


@pytest.mark.parametrize(
    ("eol", "plus"), [("\r\n", "+ "), ("\n", "  + "), ("\n", "+")], ids=["crlf", "indent", "bare"]
)
@pytest.mark.solver("ngspice")
def test_ngspice_joins_with_other_layouts(
    solver: Solver, tmp_path: Path, eol: str, plus: str
) -> None:
    text = _circuit("element", ("* c", ""), eol=eol, plus=plus)
    _check_joins(ngspice, Dialect.NGSPICE, solver, tmp_path, "element", text)


@pytest.mark.parametrize(
    ("eol", "plus"), [("\r\n", "+ "), ("\n", "  + "), ("\n", "+")], ids=["crlf", "indent", "bare"]
)
@pytest.mark.solver("ltspice")
def test_ltspice_joins_with_other_layouts(
    solver: Solver, tmp_path: Path, eol: str, plus: str
) -> None:
    text = _circuit("element", ("* c", ""), eol=eol, plus=plus)
    _check_joins(ltspice, Dialect.LTSPICE, solver, tmp_path, "element", text)


def _lost(result: ngspice.Run | ltspice.Run, clean: list[float]) -> bool:
    """Whether the solver stopped, or ran a circuit other than the clean one."""
    if result.returncode != 0 or result.raw_bytes is None:
        return True
    try:
        return _voltages(result) != pytest.approx(clean, rel=1e-6)
    except (AssertionError, KeyError):
        return True


@pytest.mark.solver("ngspice")
@pytest.mark.parametrize("split", _PIECES)
def test_ngspice_loses_the_line_after_a_semicolon_line(
    solver: Solver, tmp_path: Path, split: str
) -> None:
    clean = _voltages(ngspice.run(solver, tmp_path / "clean", _circuit("", ())))
    text = _circuit(split, ("; c",))
    assert _lost(ngspice.run(solver, tmp_path / "gap", text), clean)
    with pytest.raises(ParseError):
        parse(SourceText(text), Dialect.NGSPICE)


@pytest.mark.solver("ltspice")
@pytest.mark.parametrize("line", ["$ c", "// c"])
def test_ltspice_stops_on_a_dollar_or_slash_line(solver: Solver, tmp_path: Path, line: str) -> None:
    text = _circuit("element", (line,))
    assert ltspice.run(solver, tmp_path, text).returncode != 0
    with pytest.raises(ParseError):
        parse(SourceText(text), Dialect.LTSPICE)


_OTHER = "probe\nV1 in 0 3\nR1 in out 1k\nR2 out 0\n{}\n+ 1k\n.op\n.end\n"


@pytest.mark.solver("ngspice")
@pytest.mark.parametrize("line", ["$ c", "// c", "# c"])
def test_ngspice_runs_a_dollar_slash_or_hash_line(
    solver: Solver, tmp_path: Path, line: str
) -> None:
    text = _OTHER.format(line)
    assert ngspice.run(solver, tmp_path, text).voltage("out") == pytest.approx(1.5)
    with pytest.raises(ParseError):
        parse(SourceText(text), Dialect.NGSPICE)


@pytest.mark.solver("ltspice")
def test_ltspice_joins_across_a_hash_line(solver: Solver, tmp_path: Path) -> None:
    text = _OTHER.format("# c")
    assert ltspice.run(solver, tmp_path, text).voltage("out") == pytest.approx(1.5)
    with pytest.raises(ParseError):
        parse(SourceText(text), Dialect.LTSPICE)
