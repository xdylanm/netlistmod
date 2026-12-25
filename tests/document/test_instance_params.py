"""Parameters without a default that instances pass or leave out (M22 T2; decision 0040 item 1).

The circuits are the rows of m22-tasks.md section 3 that need only a load to check. LTspice (and
xyce, in ``test_xyce_missing_instance_params.py``) reports them as the table of section 4.1 says;
ngspice reports what it did before, and never ``MISSING_INSTANCE_PARAM``.
"""

from __future__ import annotations

from typing import Any

import pytest

from netlistmod import Diagnostic, DiagnosticCode, Dialect, Netlist
from netlistmod.document import instance_params
from tests.support.dialects import current_dialect, is_ltspice, ltspice_only

C = DiagnosticCode
U = DiagnosticCode.UNRESOLVED_PARAM
M = DiagnosticCode.MISSING_INSTANCE_PARAM

_S = ".subckt s x y\nR1 x y {p}\n.ends\n"
_INNER = ".subckt inner x y\nR1 x y {q}\n.ends\n"
_NESTED = ".subckt outer x y\n.subckt inner x y\nR1 x y {p}\n.ends\n"
# `inner` is top-level and reads `p`; `outer`, which gets `p`, calls it without passing it.
_OUTER_WITHOUT = ".subckt inner x y\nR1 x y {p}\n.ends\n.subckt outer x y\nX2 x y inner\n.ends\n"


def circuit(body: str) -> str:
    return f"probe\nV1 a 0 1\nR0 a b 1k\n{body}.end\n"


def found(netlist: Netlist) -> list[tuple[DiagnosticCode, str]]:
    """Each diagnostic's code and the first word of its line, in a fixed order."""
    lines = netlist.text.splitlines()
    return sorted(
        ((entry.code, lines[entry.line - 1].split()[0]) for entry in netlist.diagnostics),
        key=lambda pair: (pair[1], pair[0].value),
    )


# Row 15: the default `q={p}` is passed and `p` is not.
ROW_15 = "X1 b 0 s q=3k\n.subckt s x y q={p}\nR1 x y {q}\n.ends\n"

# Row of the probe table, body, and what LTspice and xyce report. `ngspice` reports the `U` rows
# that nothing resolves, and no `M`.
ROWS: dict[str, tuple[str, list[tuple[DiagnosticCode, str]]]] = {
    "1": (f"X1 b 0 s p=3k\n{_S}", []),
    "1-upper": (f"X1 b 0 s P=3k\n{_S}", []),
    "1-beside-a-default": (
        "X1 b 0 s p=3k\n.subckt s x y r=1\nR1 x y {p}\nR2 x y {r}\n.ends\n",
        [],
    ),
    "2": (f"X1 b 0 s\n{_S}", [(U, "R1"), (M, "X1")]),
    "3": (f".param p=3k\nX1 b 0 s\n{_S}", []),
    "4": (f".param p=1k\nX1 b 0 s p=3k\n{_S}", []),
    "5": (f"X1 b 0 outer p=3k\n.subckt outer x y\nX2 x y inner q={{p}}\n.ends\n{_INNER}", []),
    "5-same-name": (f"X1 b 0 outer p=3k\n.subckt outer x y\nX2 x y s p={{p}}\n.ends\n{_S}", []),
    "6": (
        f"X1 b 0 outer\n.subckt outer x y\nX2 x y inner q={{p}}\n.ends\n{_INNER}",
        [(M, "X1"), (U, "X2")],
    ),
    "7": (f"X1 b 0 outer p=3k\n{_OUTER_WITHOUT}", [(U, "R1"), (M, "X2")]),
    "8-default": (
        "X1 b 0 outer\n.subckt inner x y\nR1 x y {p}\n.ends\n"
        ".subckt outer x y p=3k\nX2 x y inner\n.ends\n",
        [(U, "R1"), (M, "X2")],
    ),
    "8-param": (
        "X1 b 0 outer\n.subckt inner x y\nR1 x y {p}\n.ends\n"
        ".subckt outer x y\n.param p=3k\nX2 x y inner\n.ends\n",
        [(U, "R1"), (M, "X2")],
    ),
    "9": (f"X1 b 0 outer p=3k\n{_NESTED}X2 x y inner\n.ends\n", []),
    "9-three-levels": (
        "X1 b 0 top p=3k\n.subckt top x y\n.subckt mid x y\n.subckt low x y\nR1 x y {p}\n.ends\n"
        "X3 x y low\n.ends\nX2 x y mid\n.ends\n",
        [],
    ),
    "10": (f"X1 b 0 outer\n{_NESTED}X2 x y inner p=3k\n.ends\n", []),
    "11": (f"X1 b 0 s p=3k\nX2 b 0 s\n{_S}", [(U, "R1"), (M, "X2")]),
    "12": (f"X2 b 0 s\nX1 b 0 s p=3k\n{_S}", [(U, "R1"), (M, "X2")]),
    "13-no-instance": (_S, [(U, "R1")]),
    "13-in-an-uncalled-definition": (
        f".subckt dead x y\nX9 x y s\n.ends\n{_S}",
        [(U, "R1"), (M, "X9")],
    ),
    "14": ("X1 b 0 s p=3k\n.subckt s x y q={p}\nR1 x y {q}\n.ends\n", []),
    "16": (
        "X1 b 0 s\n.subckt s x y\n.param q={p}\nR1 x y 1k\n.ends\n",
        [(U, ".param"), (M, "X1")],
    ),
    "17": (
        "X1 b 0 s\n.subckt s x y\n.model dm D(is={p})\nR1 x y 1k\n.ends\n",
        [(U, ".model"), (M, "X1")],
    ),
    "18": ("X1 b 0 s\n.subckt s x y\nR1 x y {if(1,3k,p)}\n.ends\n", [(U, "R1"), (M, "X1")]),
}


@pytest.mark.parametrize("row", list(ROWS))
def test_probe_rows(row: str) -> None:
    body, expected = ROWS[row]
    netlist = Netlist.from_text(circuit(body), dialect=current_dialect())
    if is_ltspice():
        assert found(netlist) == sorted(expected, key=lambda pair: (pair[1], pair[0].value))
    else:
        assert M not in [entry.code for entry in netlist.diagnostics]


@pytest.mark.parametrize(
    ("row", "unresolved"),
    [("1", ["R1"]), ("2", ["R1"]), ("5", ["X2", "R1"]), ("10", ["R1"]), ("13-no-instance", ["R1"])],
)
def test_ngspice_reports_a_read_whatever_the_instances_pass(
    row: str, unresolved: list[str]
) -> None:
    if is_ltspice():
        return
    netlist = Netlist.from_text(circuit(ROWS[row][0]), dialect=current_dialect())
    assert found(netlist) == sorted(
        [(U, word) for word in unresolved], key=lambda pair: (pair[1], pair[0].value)
    )


def _missing(netlist: Netlist) -> list[Diagnostic]:
    return [entry for entry in netlist.diagnostics if entry.code is M]


def _at(netlist: Netlist, entry: Diagnostic) -> str:
    return netlist.text[entry.span.start : entry.span.end]


_PASSES_NEITHER = "`X2` does not pass `p`, which subcircuit `s` reads without a default "
_SEARCHED = "(searched: subcircuit `s`, top level)"


@ltspice_only
def test_the_message_span_and_severity() -> None:
    netlist = Netlist.from_text(circuit(f"X2 b 0 s\n{_S}"), dialect=current_dialect())
    (entry,) = _missing(netlist)
    assert entry.severity == "warning"
    assert entry.message == f"{_PASSES_NEITHER}{_SEARCHED}; LTspice 26.1.1 stops on it"
    assert _at(netlist, entry) == "s"
    assert netlist.text[: entry.span.start].endswith("X2 b 0 ")


@ltspice_only
@pytest.mark.parametrize(
    "source",
    ['.include "p.inc"\n', ".lib p.lib\n", ".lib tt\n.param p=1\n.endl\n"],
    ids=["include", "lib", "block"],
)
def test_an_unread_source_makes_it_info(source: str) -> None:
    netlist = Netlist.from_text(circuit(f"{source}X2 b 0 s\n{_S}"), dialect=current_dialect())
    (entry,) = _missing(netlist)
    assert entry.severity == "info"
    assert entry.message == (
        f"{_PASSES_NEITHER}{_SEARCHED}; it may be defined in an `.include` or `.lib` file or an "
        "opaque block, which is not read"
    )
    assert [d.severity for d in netlist.diagnostics if d.code is U] == ["info"]


@ltspice_only
def test_two_missing_names_on_one_line_and_one_warning_for_a_name_read_twice() -> None:
    body = "X1 b 0 s\n.subckt s x y\nR1 x y {P}\nR2 x y {p+r}\n.ends\n"
    netlist = Netlist.from_text(circuit(body), dialect=current_dialect())
    assert [entry.message.split(", which")[0] for entry in _missing(netlist)] == [
        "`X1` does not pass `P`",
        "`X1` does not pass `r`",
    ]


@ltspice_only
def test_a_repeated_definition_name_keeps_the_reads_of_each_apart() -> None:
    # The calls go to one definition of the name, so the other is uncalled.
    netlist = Netlist.from_text(circuit(f"X1 b 0 s p=3k\n{_S}{_S}"), dialect=current_dialect())
    assert [entry.code for entry in netlist.diagnostics] == [C.DUPLICATE_DEFINITION, U]


@ltspice_only
def test_a_recursive_definition_ends() -> None:
    body = ".subckt a x y\nX1 x y a\nR1 x y {p}\n.ends\n"
    netlist = Netlist.from_text(circuit(body), dialect=current_dialect())
    assert [entry.code for entry in _missing(netlist)] == [M]


@ltspice_only
def test_a_supplied_read_keeps_no_target() -> None:
    netlist = Netlist.from_text(circuit(ROWS["1"][0]), dialect=current_dialect())
    (reference,) = [entry for entry in netlist.references if entry.kind == "param"]
    assert reference.target is None


@ltspice_only
def test_a_default_that_reads_a_parameter_stops_ltspice_when_only_it_is_passed() -> None:
    # Row 15: xyce leaves the passed default's expression unread, LTspice does not.
    netlist = Netlist.from_text(circuit(ROW_15), dialect=current_dialect())
    assert [entry.code for entry in netlist.diagnostics] == [M, U]


# `m=` on an X line: LTspice reads it as any parameter; on xyce it is the multiplier of the
# instance and defines nothing in the body. The rows are those of the two solver tests.
_M_S = ".subckt s x y\nR1 x y {m*1k}\n.ends\n"
M_ROWS: dict[str, str] = {
    "m": f"X1 b 0 s m=2\n{_M_S}",
    "params": f"X1 b 0 s params: m=2\n{_M_S}",
    "enclosing": (
        "X1 b 0 outer m=2\n.subckt outer x y\n.subckt inner x y\nR1 x y {m*1k}\n.ends\n"
        "X2 x y inner\n.ends\n"
    ),
    "default": "X1 b 0 s m=2\n.subckt s x y k={m}\nR1 x y {k*1k}\n.ends\n",
}


@ltspice_only
@pytest.mark.parametrize("row", list(M_ROWS))
def test_ltspice_reads_an_m_that_an_instance_passes(row: str) -> None:
    netlist = Netlist.from_text(circuit(M_ROWS[row]), dialect=current_dialect())
    assert netlist.diagnostics == ()


@ltspice_only
@pytest.mark.parametrize("reads", [1, 50])
def test_instances_are_looked_at_once_however_many_the_reads(
    monkeypatch: pytest.MonkeyPatch, reads: int
) -> None:
    """The instance parameters of a line are folded once, and the lines that lack a name are
    sought once for each name, so the work does not grow as lines times reads."""
    counts = {"_passed_names": 0, "_lacking": 0}
    for name in counts:
        original = getattr(instance_params, name)

        def counted(*args: object, _name: str = name, _original: Any = original) -> object:
            counts[_name] += 1
            return _original(*args)

        monkeypatch.setattr(instance_params, name, counted)
    lines = "".join(f"X{i} b 0 s p=1k\n" for i in range(20))
    body = "".join(f"R{i + 1} x y {{p}}\n" for i in range(reads))
    Netlist.from_text(circuit(f"{lines}.subckt s x y\n{body}.ends\n"), dialect=Dialect.LTSPICE)
    assert counts == {"_passed_names": 20, "_lacking": 1}
