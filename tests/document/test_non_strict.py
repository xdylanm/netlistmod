"""``NON_STRICT_SYNTAX``: one warning for each non-strict form a netlist holds (M23).

Run on ngspice and LTspice; the xyce case is marked ``ngspice_only`` so that it runs once.
"""

from __future__ import annotations

import pytest

from netlistmod import Diagnostic, DiagnosticCode, Dialect, Netlist
from tests.support.dialects import current_dialect, is_ltspice, ltspice_only


def _findings(netlist: Netlist) -> list[Diagnostic]:
    return [d for d in netlist.diagnostics if d.code is DiagnosticCode.NON_STRICT_SYNTAX]


def _netlist(text: str) -> Netlist:
    return Netlist.from_text(text, dialect=current_dialect(), strict=False)


def _function(name: str) -> str:
    spec = "LT-NST-002" if is_ltspice() else "NG-NST-002"
    return (
        f"the arguments of `{name}` are written without parentheses ({spec}); to_strict() adds them"
    )


def _no_end() -> str:
    spec = "LT-NST-001" if is_ltspice() else "NG-NST-001"
    return f"the netlist has no `.end` ({spec}); to_strict() adds it"


@pytest.mark.parametrize("newline", ["\n", "\r\n"], ids=["lf", "crlf"])
def test_each_form_is_reported_in_source_order(newline: str) -> None:
    text = "t\nV1 a 0 DC 1 SIN 0 1 1k\nR1 a 0 1k\nI1 a 0 pwl 0 0 1m 1\n".replace("\n", newline)
    netlist = _netlist(text)
    found = _findings(netlist)
    assert [(d.severity, d.message) for d in found] == [
        ("warning", _function("SIN")),
        ("warning", _function("pwl")),
        ("warning", _no_end()),
    ]
    assert [netlist.text[d.span.start : d.span.end] for d in found] == [
        "SIN 0 1 1k",
        "pwl 0 0 1m 1",
        "",
    ]
    end = netlist.source.position(len(text))
    assert [(d.line, d.column) for d in found] == [(2, 13), (4, 8), end]
    assert found[-1].span.start == len(text)


def test_an_unterminated_last_line_places_the_missing_end_after_it() -> None:
    (found,) = _findings(_netlist("t\nR1 a 0 1k"))
    assert (found.span.start, found.span.end, found.line, found.column) == (11, 11, 2, 10)


def test_a_function_in_a_subcircuit_body_is_reported() -> None:
    (found,) = _findings(_netlist("t\n.subckt s a\nV1 a 0 SIN 0 1 1k\n.ends\n.end\n"))
    assert (found.message, found.line) == (_function("SIN"), 3)


@pytest.mark.parametrize(
    "text",
    ["t\nR1 a 0 1k\n.end\n", "t\nV1 a 0 SIN(0 1 1k)\n.end\n"],
    ids=["plain", "function"],
)
def test_a_netlist_without_a_form_has_no_finding(text: str) -> None:
    for strict in (True, False):
        netlist = Netlist.from_text(text, dialect=current_dialect(), strict=strict)
        assert _findings(netlist) == []


@pytest.mark.ngspice_only
def test_xyce_reports_only_the_missing_end() -> None:
    netlist = Netlist.from_text(
        "t\nV1 a 0 SIN 0 1 1k\nR1 a 0 1k", dialect=Dialect.XYCE, strict=False
    )
    (found,) = _findings(netlist)
    assert found.message == "the netlist has no `.end` (XY-NST-001); to_strict() adds it"
    strict = Netlist.from_text("t\nV1 a 0 SIN 0 1 1k\n.end\n", dialect=Dialect.XYCE)
    assert _findings(strict) == []


@ltspice_only
def test_the_flag_noiseless_is_reported_at_the_flag() -> None:
    netlist = _netlist("t\n.model dm D(Is=1e-14 NoiseLess)\n.end\n")
    (found,) = _findings(netlist)
    assert (found.severity, found.message) == (
        "warning",
        "`NoiseLess` on model `dm` is not in the reference's `.model` syntax (LT-NST-003); "
        "to_strict() refuses it",
    )
    assert netlist.slice(found.span) == "NoiseLess"
    assert (found.line, found.column) == (2, 22)
