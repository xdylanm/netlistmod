"""Parameters without a default on xyce netlists (M22 T2; decision 0040 item 1).

The circuits are those of ``test_instance_params.py``; xyce differs from LTspice in one row (a
default that reads a parameter is left unread when it is passed) and has its own ``.func`` and
device accessor forms.
"""

from __future__ import annotations

import pytest

from netlistmod import DiagnosticCode, Netlist
from netlistmod.dialects import _XYCE
from tests.document.test_instance_params import ROWS, circuit, found

U = DiagnosticCode.UNRESOLVED_PARAM
M = DiagnosticCode.MISSING_INSTANCE_PARAM


def _netlist(body: str) -> Netlist:
    return Netlist.from_text(circuit(body), dialect=_XYCE)


@pytest.mark.parametrize("row", list(ROWS))
def test_probe_rows(row: str) -> None:
    body, expected = ROWS[row]
    assert found(_netlist(body)) == sorted(expected, key=lambda pair: (pair[1], pair[0].value))


def test_a_passed_default_is_left_unread() -> None:
    # Row 15: `q={p}` with `q` passed and no `p`.
    body = "X1 b 0 s q=3k\n.subckt s x y q={p}\nR1 x y {q}\n.ends\n"
    assert _netlist(body).diagnostics == ()


def test_the_default_is_still_needed_when_it_is_not_passed() -> None:
    body = "X1 b 0 s\n.subckt s x y q={p}\nR1 x y {q}\n.ends\n"
    assert found(_netlist(body)) == [(U, ".subckt"), (M, "X1")]


def test_the_message_names_what_xyce_does() -> None:
    netlist = _netlist("X2 b 0 s\n.subckt s x y\nR1 x y {p}\n.ends\n")
    (entry,) = [entry for entry in netlist.diagnostics if entry.code is M]
    assert entry.severity == "warning"
    assert entry.message == (
        "`X2` does not pass `p`, which subcircuit `s` reads without a default (searched: "
        "subcircuit `s`, top level); Xyce 7.10 stops on it, or silently uses the value that an "
        "earlier instance of the subcircuit passes"
    )


def test_a_func_body_read_is_supplied_like_any_other() -> None:
    body = "X1 b 0 s p=3k\n.subckt s x y\n.func f(z) {z*p}\nR1 x y {f(1)}\n.ends\n"
    assert _netlist(body).diagnostics == ()
    lacking = _netlist(body.replace(" p=3k", ""))
    assert [entry.code for entry in lacking.diagnostics if entry.code is M] == [M]


def test_a_device_accessor_is_no_instance_parameter() -> None:
    body = "X1 b 0 s\n.subckt s x y\nR1 x y {R9:R}\n.ends\n"
    assert M not in [entry.code for entry in _netlist(body).diagnostics]
