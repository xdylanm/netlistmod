"""The document layer on xyce switches (X-M5 B4; decision 0032 items 5, 7, 9 and 11; xm5-tasks 5.1
points 44, 46 and 49): the switch model types, what controls W, and the reads of S's
`CONTROL=`."""

from __future__ import annotations

import pytest

from netlistmod import DiagnosticCode, Dialect, ExpressionSwitch, Netlist
from netlistmod.dialects import _XYCE

_SUB = ".subckt sub p q\nR1 p mid 1\nVq mid q 0\n.ends\nX1 a 0 sub\n"


def _netlist(body: str, dialect: Dialect = _XYCE) -> Netlist:
    return Netlist.from_text(f"t\nV1 c 0 1\nR1 c 0 1\nR2 out 0 1\n{body}.end\n", dialect=dialect)


def _findings(netlist: Netlist) -> list[tuple[DiagnosticCode, str, str]]:
    return [(d.code, d.severity, d.message) for d in netlist.diagnostics]


# --- model types (decision 0032 item 9; 5.1 point 46) ----------------------------------------


@pytest.mark.parametrize(
    "line",
    ["S1 out 0 c 0 sm", "W1 out 0 V1 sm", "S1 out 0 sm CONTROL={V(c)}"],
)
@pytest.mark.parametrize("kind", ["VSWITCH", "iswitch", "Switch"])
def test_every_switch_form_takes_the_three_xyce_types(line: str, kind: str) -> None:
    assert _netlist(f"{line}\n.model sm {kind}\n").diagnostics == ()


@pytest.mark.parametrize(
    ("line", "kind", "phrase"),
    [
        ("S1 out 0 c 0 sm", "sw", "a voltage-controlled switch"),
        ("W1 out 0 V1 sm", "csw", "a current-controlled switch"),
        ("S1 out 0 sm CONTROL={V(c)}", "SW", "an expression-controlled switch"),
        ("S1 out 0 c 0 sm", "nmos", "a voltage-controlled switch"),
    ],
)
def test_another_type_is_a_mismatch_that_stops_xyce(line: str, kind: str, phrase: str) -> None:
    netlist = _netlist(f"{line}\n.model sm {kind}\n")
    assert _findings(netlist) == [
        (
            DiagnosticCode.MODEL_TYPE_MISMATCH,
            "warning",
            f"`{line.split()[0]}` refers to model `sm` of type `{kind}`, but {phrase} takes a "
            "model of type `ISWITCH`, `SWITCH`, `VSWITCH`; Xyce 7.10 stops on the line (it finds "
            "no valid model card); ngspice's `SW` and `CSW` are not Xyce switch types (Xyce "
            "reference manual Table 2-151 p764)",
        )
    ]


def test_ngspice_switch_types_do_not_change() -> None:
    netlist = Netlist.from_text(
        "t\nV1 c 0 1\nR2 out 0 1\nS1 out 0 c 0 sm\n.model sm vswitch\n.end\n",
        dialect=Dialect.NGSPICE,
    )
    (finding,) = _findings(netlist)
    assert finding[0] is DiagnosticCode.MODEL_TYPE_MISMATCH
    assert "takes a model of type `SW`" in finding[2]
    assert "Xyce" not in finding[2]


# --- what controls W (decision 0032 item 5; 5.1 point 44) ------------------------------------


@pytest.mark.parametrize(
    "element", ["V9 x 0 1", "E9 x 0 c 0 2", "H9 x 0 V1 2", "L9 x 0 1m", "B9 x 0 V={V(c)}"]
)
def test_w_runs_on_a_source_whose_current_xyce_reads(element: str) -> None:
    name = element.split()[0]
    netlist = _netlist(f"{element}\nR9 x 0 1\nW1 out 0 {name} wm\n.model wm iswitch\n")
    found = [d for d in netlist.diagnostics if d.code is DiagnosticCode.CONTROL_SOURCE_MISMATCH]
    if name.startswith("V"):
        assert found == []
    else:
        (finding,) = found
        assert finding.severity == "warning"
        assert finding.message.endswith(f"Xyce 7.10 runs it, with the current through `{name}`")
        assert "Xyce reference manual §2.3.22 p762" in finding.message


@pytest.mark.parametrize(
    "element", ["R9 x 0 1", "G9 x 0 c 0 2", "F9 x 0 V1 2", "I9 x 0 1", "B9 x 0 I={V(c)}"]
)
def test_w_stops_on_any_other_source(element: str) -> None:
    name = element.split()[0]
    netlist = _netlist(f"{element}\nR9 x 0 1\nW1 out 0 {name} wm\n.model wm iswitch\n")
    found = [d for d in netlist.diagnostics if d.code is DiagnosticCode.CONTROL_SOURCE_MISMATCH]
    (finding,) = found
    assert finding.severity == "warning"
    assert finding.message.endswith("Xyce 7.10 stops on it")


def test_w_reads_a_source_inside_an_instance_as_text() -> None:
    netlist = _netlist(f"{_SUB}W1 out 0 X1:Vq wm\n.model wm iswitch\n")
    assert _findings(netlist) == [
        (
            DiagnosticCode.UNRESOLVED_ELEMENT,
            "info",
            "source `X1:Vq` names `Vq` inside instance `X1`, which Xyce 7.10 reads and the "
            "library does not resolve",
        )
    ]
    assert netlist.topology.connections("W1")[0].net.name == "out"


# Probed in X-M5 B5: Xyce 7.10 aborts on each ("refers to unknown solution node").
@pytest.mark.parametrize(
    "line", ["F1 out 0 Vx 2", "H1 out 0 Vx 2", "W1 out 0 Vx wm", "F1 out 0 POLY(1) Vx 0 1"]
)
def test_an_undefined_controlling_source_stops_xyce(line: str) -> None:
    assert _findings(_netlist(f"{line}\n.model wm iswitch\n")) == [
        (
            DiagnosticCode.UNRESOLVED_ELEMENT,
            "warning",
            "element `Vx` is not defined (searched: top level); Xyce 7.10 stops on it",
        )
    ]


def test_an_undefined_controlling_source_is_unchanged_on_ngspice() -> None:
    netlist = _netlist("F1 out 0 Vx 2\nW1 out 0 Vx wm\n.model wm csw\n", dialect=Dialect.NGSPICE)
    assert [message for _, _, message in _findings(netlist)] == [
        "element `Vx` is not defined (searched: top level)"
    ] * 2


# --- the reads of CONTROL= (decision 0032 items 7 and 11) ------------------------------------


def test_control_reads_join_the_expression_scan() -> None:
    netlist = _netlist("S1 out 0 sm CONTROL={V(c)+I(V1)+V(nope)+I(R1)}\n.model sm switch\n")
    (switch,) = [item for item in netlist.parse_result.items if isinstance(item, ExpressionSwitch)]
    assert switch.expression.text == "V(c)+I(V1)+V(nope)+I(R1)"
    reads = netlist.topology.expression_reads("S1")
    assert [(read.kind, read.name) for read in reads] == [
        ("node", "c"),
        ("source", "V1"),
        ("node", "nope"),
        ("source", "R1"),
    ]
    assert [(code, severity) for code, severity, _ in _findings(netlist)] == [
        (DiagnosticCode.UNRESOLVED_NODE, "warning"),
        (DiagnosticCode.CONTROL_SOURCE_MISMATCH, "warning"),
    ]
    assert "Xyce 7.10 stops on it" in netlist.diagnostics[0].message
    assert netlist.diagnostics[1].message.startswith("`I(R1)` reads the current through")
    # The two nodes are topology; the expression's reads are not connections.
    assert [c.net.name for c in netlist.topology.connections("S1")] == ["out", "0"]


def test_control_reads_into_an_instance() -> None:
    netlist = _netlist(f"{_SUB}S1 out 0 sm CONTROL='I(X1:Vq)+V(X1:mid)'\n.model sm switch\n")
    assert [(code, severity) for code, severity, _ in _findings(netlist)] == [
        (DiagnosticCode.UNRESOLVED_ELEMENT, "info"),
        (DiagnosticCode.NODE_INTO_INSTANCE, "warning"),
    ]


def test_a_bare_control_and_its_model_resolve() -> None:
    netlist = _netlist("S1 out 0 sm CONTROL=V(c)*2\n.model sm switch\n")
    assert netlist.diagnostics == ()
    (model,) = [r for r in netlist.references if r.kind == "model"]
    assert model.target is not None
    missing = _netlist("S1 out 0 sm CONTROL=V(c)*2\n")
    assert [d.code for d in missing.diagnostics] == [DiagnosticCode.UNRESOLVED_MODEL]


# --- controlling sources through an instance (X-M5 R1) ----------------------------------------


@pytest.mark.parametrize("line", ["H1 out 0 X1:Vq 3", "F1 out 0 X1:Vq 3", "W1 out 0 X1:Vq sm"])
def test_a_control_path_to_a_v_is_info(line: str) -> None:
    findings = _findings(_netlist(f"{_SUB}{line}\n.model sm iswitch\n"))
    assert findings == [
        (
            DiagnosticCode.UNRESOLVED_ELEMENT,
            "info",
            "source `X1:Vq` names `Vq` inside instance `X1`, which Xyce 7.10 reads and the "
            "library does not resolve",
        )
    ]


@pytest.mark.parametrize("line", ["H1 out 0 X1:zz 3", "W1 out 0 X1:zz sm"])
def test_a_control_path_to_no_element_stops(line: str) -> None:
    # Probed (X-M5 R1): Xyce 7.10 aborts on `H1 o 0 X1:zz 3`.
    findings = _findings(_netlist(f"{_SUB}{line}\n.model sm iswitch\n"))
    assert findings == [
        (
            DiagnosticCode.UNRESOLVED_ELEMENT,
            "warning",
            "source `X1:zz` names no element inside instance `X1`; Xyce 7.10 stops on it",
        )
    ]


def test_a_control_path_to_a_resistor_is_a_mismatch() -> None:
    codes = [
        (code, severity) for code, severity, _ in _findings(_netlist(f"{_SUB}H1 out 0 X1:R1 3\n"))
    ]
    assert codes == [
        (DiagnosticCode.UNRESOLVED_ELEMENT, "info"),
        (DiagnosticCode.CONTROL_SOURCE_MISMATCH, "warning"),
    ]
    (mismatch,) = [
        m
        for c, _, m in _findings(_netlist(f"{_SUB}H1 out 0 X1:R1 3\n"))
        if c is DiagnosticCode.CONTROL_SOURCE_MISMATCH
    ]
    assert mismatch.startswith("`H1` is controlled by `X1:R1`, a resistor")
    assert mismatch.endswith("Xyce 7.10 stops on it")


def test_a_control_path_is_unchanged_on_ltspice() -> None:
    netlist = _netlist(f"{_SUB}H1 out 0 X1:zz 3\n", Dialect.LTSPICE)
    assert [(d.code, d.severity) for d in netlist.diagnostics] == [
        (DiagnosticCode.UNRESOLVED_ELEMENT, "info")
    ]
