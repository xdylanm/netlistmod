"""A comment before the line end of a statement that goes on: after a comma, and inside a bare
or an ``{}`` expression over ``+`` lines (decision 0042).

Each row is a statement with ``|`` where the line breaks. With a comment there the operating point
is that of the statement written on one line, and the log names no error.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from netlistmod import Dialect, SourceText, parse
from tests.support import ltspice, ngspice
from tests.support.solvers import Solver

# The statement, and the lines it needs to matter.
_CIRCUIT = "comment probe\nV1 in 0 3\nR0 in b 1k\nR2 b 0 1k\nR3 out 0 1k\n{}\n.op\n.end\n"
_B = "{}\nRb x 0 1k"
_COMMON: dict[str, str] = {
    "model": ".model dm D(is=1e-9,| n=2)\nR4 in d 1k\nD1 d out dm",
    "options": ".options reltol=1e-3,| abstol=1e-9\nR4 in out 1k",
    "source": "I1 0 out PULSE(1m,| 2m,| 0,| 1n)",
    "model-bare": ".model dm D is=1e-9,| n=2\nR4 in d 1k\nD1 d out dm",
    "save": ".save v(b),| v(out)\nR4 in out 1k",
    "b-before-operator": "B1 out 0 V=v(b)| +1",
    "b-after-operator": "B1 out 0 V=v(b)+| 1",
    "b-after-paren": "B1 out 0 V=v(|b)*2",
    "b-before-close": "B1 out 0 V=v(b|)*2",
    "b-after-comma": "B1 out 0 V=max(v(b),|1)+2",
}
_ROWS: dict[Dialect, dict[str, str]] = {
    Dialect.NGSPICE: {
        **_COMMON,
        "b-pwl": "B1 out 0 V=pwl(v(b),| 0,0,| 3,6)",
        "instance": "R4 in out 1k m=2,| temp=30",
        "e-table": "E1 out 0 TABLE {v(b)} = (0,| 0) (1,| 2) (2, 3)",
    },
    Dialect.LTSPICE: {
        **_COMMON,
        "param": ".param r1=1k,| r2=3k\nR4 in out {r1+r2}",
        "x-line": ("X1 in out s a=1k,| c=3k\n.subckt s p n a=1 c=1\nR1 p n {a+c}\n.ends"),
        # ngspice stops on `v (b)`, on one line too.
        "b-before-paren": "B1 out 0 V=v|(b)*2",
        "param-value": ".param r1| 4k\nR4 in out {r1}",
        "e-value": "E1 out 0 value={v(b)| +1}",
        "e-table": "E1 out 0 b 0 table=(0 0,| 1 2,| 2 3)",
        "laplace": "E1 out 0 b 0 Laplace=2/|(1+s/1k)",
    },
}
_MARKS = {Dialect.NGSPICE: (" ; c", " $ c", " // c"), Dialect.LTSPICE: (" ; c", " $ c")}
_COMPLAINT = re.compile(r"syntax error|unexpected|ignor|unknown", re.IGNORECASE)


def _text(row: str, mark: str | None) -> str:
    if mark is None:
        return _CIRCUIT.format(row.replace("|", ""))
    first, *rest = row.split("|")
    for part in rest:
        head, newline, tail = part.partition("\n")
        first += f"{mark}\n+ {head.lstrip()}{newline}{tail}"
    return _CIRCUIT.format(first)


def _voltages(result: ngspice.Run | ltspice.Run) -> list[float]:
    return [result.voltage(node) for node in ("b", "out")]


def _check(module: object, dialect: Dialect, solver: Solver, folder: Path, name: str) -> None:
    run = ngspice.run if module is ngspice else ltspice.run
    row = _ROWS[dialect][name]
    clean = run(solver, folder / "clean", _text(row, None))
    assert clean.returncode == 0, clean.log
    expected = _voltages(clean)
    for index, mark in enumerate(_MARKS[dialect]):
        text = _text(row, mark)
        result = run(solver, folder / str(index), text)
        assert result.returncode == 0, result.log
        assert not _COMPLAINT.search(result.log), result.log
        assert _voltages(result) == pytest.approx(expected, rel=1e-6), mark
        parse(SourceText(text), dialect)


@pytest.mark.solver("ngspice")
@pytest.mark.parametrize("name", _ROWS[Dialect.NGSPICE])
def test_ngspice_reads_the_statement_around_the_comment(
    solver: Solver, tmp_path: Path, name: str
) -> None:
    _check(ngspice, Dialect.NGSPICE, solver, tmp_path, name)


@pytest.mark.solver("ltspice")
@pytest.mark.parametrize("name", _ROWS[Dialect.LTSPICE])
def test_ltspice_reads_the_statement_around_the_comment(
    solver: Solver, tmp_path: Path, name: str
) -> None:
    _check(ltspice, Dialect.LTSPICE, solver, tmp_path, name)
