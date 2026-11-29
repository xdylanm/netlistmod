"""The xyce expression scan and its diagnostics (X-M5 B3; decision 0032 item 7; xm5-tasks 5.1
points 31 to 38).

An expression's reads of nodes and sources, in B, E and G's `VALUE=` and TABLE, POLY inside
braces and the other device expressions, are judged as Xyce reads them: an unresolved read
stops Xyce, a path into an instance is classified as an `.IC` condition's node is, an `I()` of an
element whose current Xyce does not read is a `CONTROL_SOURCE_MISMATCH`, a device accessor stops
Xyce, and a `.FUNC` body gives no reads.
"""

from __future__ import annotations

import pytest

from netlistmod import DiagnosticCode, Netlist
from netlistmod.dialects import _XYCE, Dialect

_SUB = ".subckt sub p q\nR1 p mid 1\nVq mid q 0\nRx mid q 1\n.ends\n"


def _netlist(body: str) -> Netlist:
    return Netlist.from_text(f"t\n{body}.END\n", dialect=_XYCE)


def _findings(netlist: Netlist) -> list[tuple[DiagnosticCode, str, str]]:
    return [(d.code, d.severity, d.message) for d in netlist.diagnostics]


# --- nodes (points 31 and 32) ----------------------------------------------------------------


@pytest.mark.parametrize(
    "line",
    [
        "B1 b 0 V={V(nope)*2}",
        "E1 b 0 VALUE={V(nope)}",
        "G1 b 0 TABLE {V(nope)} = (0,0) (1,1)",
        "B1 b 0 V={POLY(1) V(nope) 0 2}",
        "B1 b 0 V={Table {V(nope)}=(0,0) (1,2)}",
        "B1 b 0 I=table(V(nope),0,0,1,1)",
    ],
)
def test_an_unconnected_node_read_stops_xyce(line: str) -> None:
    netlist = _netlist(f"V1 a 0 1\n{line}\n")
    assert _findings(netlist) == [
        (
            DiagnosticCode.UNRESOLVED_NODE,
            "warning",
            "node `nope` is not defined (searched: top level); Xyce 7.10 stops on it",
        )
    ]


def test_the_scan_reads_e_and_g_expressions() -> None:
    netlist = _netlist(
        "V1 a 0 1\nE1 b 0 VALUE={V(a)*2}\nG1 c 0 TABLE {V(a,b)} = (0,0) (1,1)\n"
        "B1 d 0 V={POLY(1) V(a) 0 2}\n"
    )
    assert netlist.diagnostics == ()
    assert [read.name for read in netlist.topology.expression_reads("E1")] == ["a"]
    assert [read.name for read in netlist.topology.expression_reads("G1")] == ["a", "b"]
    assert [read.name for read in netlist.topology.expression_reads("B1")] == ["a"]


def test_a_dollar_g_read_resolves_only_when_connected() -> None:
    unconnected = _netlist("V1 a 0 1\nB1 b 0 V={V($G_x)}\n")
    assert [d.code for d in unconnected.diagnostics] == [DiagnosticCode.UNRESOLVED_NODE]
    assert unconnected.diagnostics[0].message.endswith("Xyce 7.10 stops on it")
    # An element anywhere, or a `.global`, connects it.
    assert _netlist(f"{_SUB}V1 a 0 1\nB1 b 0 V={{V($G_x)}}\nR9 $G_x 0 1\n").diagnostics == ()
    body = ".subckt s2 p\nR1 p $G_x 1\n.ends\n"
    assert _netlist(f"{body}X2 a s2\nV1 a 0 1\nB1 b 0 V={{V($G_x)}}\n").diagnostics == ()
    assert _netlist(".global $G_x\nB1 b 0 V={V($G_x)}\n").diagnostics == ()


@pytest.mark.parametrize("dialect", [Dialect.NGSPICE, Dialect.LTSPICE])
def test_the_other_dialects_keep_their_reads(dialect: Dialect) -> None:
    text = "t\nV1 a 0 1\nB1 b 0 V={V(nope)}\nB2 c 0 V={I(R1)}\nR1 a 0 1\n.end\n"
    netlist = Netlist.from_text(text, dialect=dialect)
    assert [(d.code, d.message) for d in netlist.diagnostics] == [
        (DiagnosticCode.UNRESOLVED_NODE, "node `nope` is not defined (searched: top level)")
    ]


def test_a_read_of_an_internal_node_is_node_into_instance() -> None:
    netlist = _netlist(f"{_SUB}X1 a 0 sub\nV1 a 0 1\nB1 b 0 V={{V(X1:mid)}}\n")
    assert _findings(netlist) == [
        (
            DiagnosticCode.NODE_INTO_INSTANCE,
            "warning",
            "node `X1:mid` names an instance; Xyce 7.10 reads that node inside the instance "
            "(Xyce reference manual §2.3.1.2 p182), and the library does not resolve it",
        )
    ]


@pytest.mark.parametrize("node", ["X1:p", "X1:zz"])
def test_a_read_of_a_port_or_a_missing_node_stops_xyce(node: str) -> None:
    netlist = _netlist(f"{_SUB}X1 a 0 sub\nV1 a 0 1\nB1 b 0 V={{V({node})}}\n")
    assert _findings(netlist) == [
        (
            DiagnosticCode.UNRESOLVED_NODE,
            "warning",
            f"node `{node}` names instance `X1`, but none of its internal nodes (a port, a "
            "global or a missing node); Xyce 7.10 reads only an internal node through an "
            "instance in an expression, and stops on it",
        )
    ]


def test_a_read_into_a_missing_instance_stops_xyce() -> None:
    netlist = _netlist("V1 a 0 1\nB1 b 0 V={V(X9:a)}\n")
    assert _findings(netlist) == [
        (
            DiagnosticCode.UNRESOLVED_NODE,
            "warning",
            "node `X9:a` is not defined (searched: top level); Xyce 7.10 stops on it",
        )
    ]


def test_a_read_into_an_included_definition_is_info() -> None:
    netlist = _netlist(".include 'x.lib'\nX1 a 0 ext\nV1 a 0 1\nB1 b 0 V={V(X1:m)}\n")
    (finding,) = [d for d in netlist.diagnostics if d.code is DiagnosticCode.NODE_INTO_INSTANCE]
    assert finding.severity == "info"
    assert "if the included definition has it as an internal node" in finding.message


# --- sources (point 33) ----------------------------------------------------------------------


def test_the_current_xyce_reads_is_no_finding() -> None:
    netlist = _netlist(
        "V1 a 0 1\nL1 a 0 1u\nE1 e 0 a 0 2\nH1 h 0 V1 2\nB0 v 0 V={1}\n"
        "B1 b 0 I={I(V1)+I(L1)+I(E1)+I(H1)+I(B0)}\n"
    )
    assert netlist.diagnostics == ()


@pytest.mark.parametrize(
    ("element", "phrase"),
    [
        ("R1 a 0 1", "a resistor"),
        ("C1 a 0 1p", "a capacitor"),
        ("G1 a 0 a 0 1", "a voltage-controlled current source"),
        ("F1 a 0 V1 1", "a current-controlled current source"),
        ("B9 a 0 I={1}", "a behavioral source"),
        ("P1 a 0 port=1", "a port"),
    ],
)
def test_a_current_xyce_does_not_read_is_a_control_source_mismatch(
    element: str, phrase: str
) -> None:
    name = element.split()[0]
    netlist = _netlist(f"V1 a 0 1\n{element}\nB1 b 0 V={{I({name})*2}}\n")
    found = [d for d in netlist.diagnostics if d.code is DiagnosticCode.CONTROL_SOURCE_MISMATCH]
    assert [(d.severity, d.line) for d in found] == [("warning", 4)]
    assert found[0].message == (
        f"`I({name})` reads the current through {phrase}, but Xyce 7.10 reads in an expression "
        "only the current through a V, E, H or L or a B with `V=`, and stops on it "
        '("Illegal use of lead current")'
    )


def test_a_missing_source_stops_xyce() -> None:
    netlist = _netlist("V1 a 0 1\nB1 b 0 V={I(Vnone)}\n")
    assert _findings(netlist) == [
        (
            DiagnosticCode.UNRESOLVED_ELEMENT,
            "warning",
            "element `Vnone` is not defined (searched: top level); Xyce 7.10 stops on it",
        )
    ]


def test_an_out_of_scope_source_stops_xyce() -> None:
    netlist = _netlist(".subckt s p\nB1 p 0 V={I(V1)}\n.ends\nV1 a 0 1\nX1 a s\n")
    (finding,) = netlist.diagnostics
    assert (finding.code, finding.severity) == (DiagnosticCode.UNRESOLVED_ELEMENT, "warning")
    assert finding.message.endswith("Xyce 7.10 stops on it")


def test_a_path_to_a_source_is_checked_through_the_instance() -> None:
    netlist = _netlist(f"{_SUB}X1 a 0 sub\nV1 a 0 1\nB1 b 0 I={{I(X1:Vq)+I(X1:Rx)+I(X1:V9)}}\n")
    assert _findings(netlist) == [
        (
            DiagnosticCode.UNRESOLVED_ELEMENT,
            "info",
            "source `X1:Vq` names `Vq` inside instance `X1`, which Xyce 7.10 reads and the "
            "library does not resolve",
        ),
        (
            DiagnosticCode.UNRESOLVED_ELEMENT,
            "info",
            "source `X1:Rx` names `Rx` inside instance `X1`, which Xyce 7.10 reads and the "
            "library does not resolve",
        ),
        (
            DiagnosticCode.CONTROL_SOURCE_MISMATCH,
            "warning",
            "`I(X1:Rx)` reads the current through a resistor, but Xyce 7.10 reads in an "
            "expression only the current through a V, E, H or L or a B with `V=`, and stops on "
            'it ("Illegal use of lead current")',
        ),
        (
            DiagnosticCode.UNRESOLVED_ELEMENT,
            "warning",
            "source `X1:V9` names no element inside instance `X1`; Xyce 7.10 stops on it",
        ),
    ]
    (read,) = [r for r in netlist.references if r.name == "X1:Vq"]
    assert read.target is None  # kept as text (§7.8)


def test_a_controlling_source_keeps_its_own_finding() -> None:
    # F's controlling source is no expression read (B2): one finding, the control message.
    netlist = _netlist("V1 a 0 1\nR1 a 0 1\nF1 b 0 R1 2\n")
    (finding,) = netlist.diagnostics
    assert finding.code is DiagnosticCode.CONTROL_SOURCE_MISMATCH
    assert finding.message.startswith("`F1` is controlled by `R1`")


# --- device accessors (point 34) -------------------------------------------------------------


@pytest.mark.parametrize(
    "line",
    [".param p={R1:R*2}", "B1 b 0 V={R1:R*1m}", "E1 b 0 VALUE={R1:R*V(a)}"],
)
def test_a_device_accessor_stops_xyce(line: str) -> None:
    netlist = _netlist(f".include 'x.lib'\nV1 a 0 1\nR1 a 0 1k\n{line}\n")
    found = [d for d in netlist.diagnostics if d.code is DiagnosticCode.UNRESOLVED_PARAM]
    assert [(d.severity, d.message) for d in found] == [
        (
            "warning",
            "`R1:R` reads a device parameter, which Xyce reads only on `.PRINT` and `.MEASURE` "
            "lines; it stops on it here (Xyce reference manual §2.2.2 p172)",
        )
    ]


# --- .FUNC bodies (point 35) -----------------------------------------------------------------


def test_a_function_body_gives_no_reads() -> None:
    netlist = _netlist(".func f(x) {V(zz)*x+I(V9)}\nV1 a 0 1\nR3 a 0 {f(1)}\n")
    assert netlist.diagnostics == ()
    assert [r.kind for r in netlist.references] == ["function"]
