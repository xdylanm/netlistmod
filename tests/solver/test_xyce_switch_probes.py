"""XyceNF 7.10 probes of the switches S and W and the switch models (X-M5 B6; decision 0032 items
5, 8 to 11; xm5-tasks 5.1 points 39 to 49).

Each probe is a minimal netlist authored here and run with ``Xyce`` through
``tests/support/xyce.py``, in a temporary folder; nothing Xyce writes is committed. ``V1`` holds
node ``in`` at 2 V, the switch joins ``in`` and ``out``, and ``RL`` (1 kOhm) loads ``out``: with
the switch on (RON 1 Ohm) ``v(out)`` is near 2 V, and off (ROFF 1 MOhm) near 2 mV. ``Vc`` holds
the control node ``c``; ``Vw`` carries ``v(c)``/1 kOhm, the current a W reads.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from netlistmod import (
    CurrentSwitch,
    DiagnosticCode,
    ExpressionSwitch,
    Netlist,
    ParseError,
    VoltageSwitch,
)
from netlistmod.dialects import _XYCE
from tests.support.solvers import Solver
from tests.support.xyce import op, run

pytestmark = pytest.mark.solver("xyce")

_MODELS = (
    ".model vm vswitch von=1 voff=0.5\n"
    ".model im iswitch ion=1m ioff=0.5m\n"
    ".model gm switch on=1 off=0.5\n"
)
_SUB = ".subckt sub p q\nVq p q 0\n.ends\n"


def _text(lines: str, control: float = 2.0) -> str:
    return (
        f"t\nV1 in 0 2\nVc c 0 {control}\nVw c w 0\nRw w 0 1k\n{_MODELS}{lines}\n"
        "RL out 0 1k\n.op\n.end\n"
    )


def _netlist(text: str) -> Netlist:
    return Netlist.from_text(text, dialect=_XYCE)


def _refused(text: str, fragment: str = "") -> None:
    with pytest.raises(ParseError) as captured:
        _netlist(text)
    assert fragment in captured.value.reason


def _on(solver: Solver, folder: Path, text: str) -> bool:
    """Whether the switch is on: `v(out)` near 2 V, or near 2 mV when it is off."""
    out = op(solver, folder, text)["out"]
    assert out == pytest.approx(2 * 1e3 / 1001, rel=1e-3) or out < 0.01, out
    return out > 1


# --- the three forms (decision 0032 item 8; 5.1 points 39 to 44) -------------------------------


@pytest.mark.parametrize(
    ("line", "kind"),
    [
        ("S1 out in c 0 vm", VoltageSwitch),
        ("s1 out in c 0 vm ON", VoltageSwitch),
        ("S1 out in vm CONTROL={V(c)}", ExpressionSwitch),
        ("S1 out in vm off control='V(c)'", ExpressionSwitch),
        ("S1 out in gm CONTROL={V(c)}", ExpressionSwitch),
        ("S1 out in gm CONTROL=V(c)*1", ExpressionSwitch),
        ("W1 out in Vw im", CurrentSwitch),
        ("w1 out in Vw im OFF", CurrentSwitch),
    ],
    ids=[
        "four-node",
        "four-node-on",
        "generic",
        "generic-quoted",
        "generic-switch",
        "generic-bare",
        "w",
        "w-off",
    ],
)
@pytest.mark.parametrize("control", [2.0, 0.0], ids=["on", "off"])
def test_each_form_switches_on_its_control(
    solver: Solver, tmp_path: Path, line: str, kind: type, control: float
) -> None:
    """The four-node S on `v(c)`, the generic S on its `CONTROL=` expression (braced, quoted, or
    bare without blanks: the row `reads/runs`, `imprecise`), W on the current through `Vw`; the
    state is an initial guess only."""
    text = _text(line, control)
    assert type(_netlist(text).element(line.split()[0])) is kind
    assert _on(solver, tmp_path, text) is (control > 1)


@pytest.mark.parametrize("model", ["vm", "im", "gm"])
@pytest.mark.parametrize(
    "line",
    ["S1 out in c 0 {m}", "S1 out in {m} CONTROL={{V(c)}}", "W1 out in Vw {m}"],
    ids=["four-node", "generic", "w"],
)
def test_every_form_takes_the_three_xyce_types(
    solver: Solver, tmp_path: Path, line: str, model: str
) -> None:
    """G1 point 46 (a): VSWITCH, ISWITCH and SWITCH on every form, with no finding; SWITCH on the
    four-node form and W runs though the manual lists VSWITCH and ISWITCH there (the row
    `reads/runs`, `imprecise`)."""
    text = _text(line.format(m=model))
    assert _netlist(text).diagnostics == ()
    assert run(solver, tmp_path, text).ok


@pytest.mark.parametrize(
    ("models", "line"),
    [
        (".model sm sw", "S1 out in c 0 sm"),
        (".model sm csw", "W1 out in Vw sm"),
        (".model sm sw", "S1 out in sm CONTROL={V(c)}"),
    ],
    ids=["sw", "csw", "generic-sw"],
)
def test_another_type_is_a_mismatch_and_stops_xyce(
    solver: Solver, tmp_path: Path, models: str, line: str
) -> None:
    """ngspice's SW and CSW: `MODEL_TYPE_MISMATCH`, which says Xyce stops ("No model found")."""
    text = _text(f"{models}\n{line}")
    (finding,) = _netlist(text).diagnostics
    assert (finding.code, finding.severity) == (DiagnosticCode.MODEL_TYPE_MISMATCH, "warning")
    assert "VSWITCH" in finding.message
    assert run(solver, tmp_path, text).returncode != 0


def test_level_2_stops_xyce(solver: Solver, tmp_path: Path) -> None:
    """The manual is silent; Xyce finds no model (the row `reads/stops`, `library-limit`)."""
    text = _text(".model sl vswitch level=2\nS1 out in c 0 sl")
    assert _netlist(text).diagnostics == ()
    assert run(solver, tmp_path, text).returncode != 0


@pytest.mark.parametrize(
    ("models", "line", "on"),
    [
        (".model sx vswitch ion=10 ioff=5", "S1 out in c 0 sx", True),
        (".model sx vswitch von=10 voff=5", "S1 out in c 0 sx", False),
        (".model sx iswitch von=10 voff=5", "W1 out in Vw sx", True),
        (".model sx iswitch ion=10 ioff=5", "W1 out in Vw sx", False),
        (".model sx switch von=10 voff=5 ion=10 ioff=5", "S1 out in sx CONTROL={V(c)}", True),
        (".model sx switch on=10 off=5", "S1 out in sx CONTROL={V(c)}", False),
    ],
    ids=["vswitch-ion", "vswitch-von", "iswitch-von", "iswitch-ion", "switch-v-i", "switch-on"],
)
def test_the_type_picks_the_thresholds(
    solver: Solver, tmp_path: Path, models: str, line: str, on: bool
) -> None:
    """Another type's thresholds are read and silently ignored (the row `reads/ignores`,
    `imprecise`): the switch is on at its own defaults, and off where its own thresholds are
    raised above the control."""
    text = _text(f"{models}\n{line}")
    assert _netlist(text).diagnostics == ()
    assert _on(solver, tmp_path, text) is on


@pytest.mark.parametrize("name", ["on", "control"])
def test_a_model_named_on_or_control_is_the_model(
    solver: Solver, tmp_path: Path, name: str
) -> None:
    text = _text(f".model {name} vswitch\nS1 out in c 0 {name}\nS2 a 0 {name} CONTROL={{V(c)}}")
    netlist = _netlist(text)
    for designator in ("S1", "S2"):
        element = netlist.element(designator)
        assert isinstance(element, VoltageSwitch | ExpressionSwitch)
        assert element.model.model_name == name and element.flags == ()
    assert run(solver, tmp_path, text.replace("RL out", "Ra a 0 1k\nRL out")).ok


# --- the refusals (5.1 points 40 to 43) --------------------------------------------------------


@pytest.mark.parametrize(
    ("line", "fragment"),
    [
        ("S1 out in c 0 vm ON OFF", "either on or off"),
        ("S1 out in vm on off CONTROL={V(c)}", "either on or off"),
        ("S1 out in vm", "four nodes and a model, or two nodes"),
        ("S1 out in c vm", "four nodes and a model, or two nodes"),
        ("S1 out in c 0 vm CONTROL={V(c)}", "with four nodes"),
        ("S1 out in CONTROL={V(c)}", "needs the model before it"),
        ("S1 out in vm m=2 CONTROL={V(c)}", "stops on a field before `CONTROL=`"),
        ("S1 out in vm on x CONTROL={V(c)}", "between the state and `CONTROL=`"),
        ("S1 out in vm CONTROL=", "has no expression"),
        ("W1 out in Vw im CONTROL={I(Vw)}", "on a W line"),
        ("W1 out in Vw", "a controlling source and a model"),
        ("W1 out in Vw 10", "cannot be a number"),
        ("W1 out in 5 im", "a source name cannot be a number"),
    ],
    ids=[
        "both-states",
        "generic-both-states",
        "two-nodes-no-control",
        "three-nodes",
        "four-nodes-control",
        "control-before-model",
        "field-before-control",
        "field-after-state",
        "empty-control",
        "w-control",
        "w-no-model",
        "w-number-model",
        "w-number-source",
    ],
)
def test_a_switch_form_xyce_stops_on_is_refused(
    solver: Solver, tmp_path: Path, line: str, fragment: str
) -> None:
    """Both states stop at setup though the manual writes `[ON] [OFF]` (the row `refuses/stops`,
    `imprecise`); the node counts and places agree with the manual."""
    text = _text(line)
    _refused(text, fragment)
    assert run(solver, tmp_path, text).returncode != 0


@pytest.mark.parametrize(
    ("line", "fragment"),
    [
        ("S1 out in c 0 vm on ON", "written twice"),
        ("W1 out in Vw im off off", "written twice"),
        ("S1 out in c 0 vm ON=0", "write `ON` or `OFF`"),
        ("W1 out in Vw im off=1", "write `ON` or `OFF`"),
        ("S1 out in vm CONTROL={V(c)} ON", "the state before `CONTROL=`"),
        ("S1 out in vm CONTROL {V(c)}", "without `=`"),
    ],
    ids=["repeat", "w-repeat", "on-equals", "w-off-equals", "state-after-control", "no-equals"],
)
def test_a_switch_form_the_library_refuses_runs(
    solver: Solver, tmp_path: Path, line: str, fragment: str
) -> None:
    """The repeat row; `ON=v` runs as the bare flag; a state after `CONTROL=` and `CONTROL`
    without `=` run (rows `refuses/runs`, `manual`)."""
    text = _text(line)
    _refused(text, fragment)
    assert _on(solver, tmp_path, text)


def test_a_model_named_by_a_number_is_refused_and_xyce_runs_it(
    solver: Solver, tmp_path: Path
) -> None:
    """The row `refuses/runs`, `imprecise` (as X-M4 point 4)."""
    text = _text(".model 5 vswitch\nS1 out in c 0 5")
    _refused(text, "cannot be a number")
    assert run(solver, tmp_path, text).ok


@pytest.mark.parametrize(
    ("line", "without"),
    [
        ("S1 out in c 0 vm ron=1k", "S1 out in c 0 vm"),
        ("S1 out in c 0 vm ON 2", "S1 out in c 0 vm ON"),
        ("W1 out in Vw im m=2", "W1 out in Vw im"),
        ("W1 out in Vw im {2}", "W1 out in Vw im"),
        ("S1 out in vm CONTROL={V(c)} m=2", "S1 out in vm CONTROL={V(c)}"),
        ("S1 out in vm CONTROL={V(c)} x", "S1 out in vm CONTROL={V(c)}"),
    ],
    ids=["four-node-ron", "four-node-number", "w-m", "w-braced", "generic-m", "generic-word"],
)
def test_a_trailing_field_is_refused_and_xyce_ignores_it(
    solver: Solver, tmp_path: Path, line: str, without: str
) -> None:
    """No instance parameters: a trailing field is a `ParseError`, and Xyce ignores it (the row
    `refuses/ignores`, `manual`): `ron=1k` leaves RON at the model's 1 Ohm."""
    _refused(_text(line))
    assert op(solver, tmp_path / "with", _text(line))["out"] == pytest.approx(
        op(solver, tmp_path / "without", _text(without))["out"], rel=1e-9
    )


def test_control_twice_is_refused_and_xyce_uses_the_last(solver: Solver, tmp_path: Path) -> None:
    """The row `refuses/runs`, `manual`."""
    text = _text("S1 out in vm CONTROL={V(c)} CONTROL={V(c)*0}")
    _refused(text, "written twice")
    assert not _on(solver, tmp_path, text)


def test_a_bare_control_with_blanks_is_refused_and_xyce_drops_the_rest(
    solver: Solver, tmp_path: Path
) -> None:
    """Xyce reads the text before the blank and silently drops the rest, so the switch is on (the
    row on a bare expression with blanks, `refuses/ignores`)."""
    text = _text("S1 out in vm CONTROL=V(c) * 0")
    _refused(text, "ends at a blank")
    assert _on(solver, tmp_path, text)


@pytest.mark.parametrize(
    ("lines", "outcome"),
    [
        ("S1 out in gm CONTROL={0}", "stops"),
        ("S1 out in gm CONTROL=2", "stops"),
        (".param k=2\nS1 out in gm CONTROL={k}", "stops"),
        (".global_param k=2\nS1 out in gm CONTROL={k}", "runs"),
        ("S1 out in gm CONTROL={if(time>0.5,1,0)}", "runs"),
    ],
    ids=["zero", "bare-number", "param", "global-param", "time"],
)
def test_a_constant_control_is_read_and_xyce_crashes_at_setup(
    solver: Solver, tmp_path: Path, lines: str, outcome: str
) -> None:
    """G1 point 43 (a): read with no warning, though a constant `CONTROL=` crashes Xyce at setup
    (the row `reads/stops`, `manual`); a `.global_param` and an expression of `time` run."""
    text = _text(lines)
    assert _netlist(text).diagnostics == ()
    result = run(solver, tmp_path, text)
    assert result.ok if outcome == "runs" else result.returncode != 0


# --- what controls W (decision 0032 item 5; 5.1 point 44) -------------------------------------


@pytest.mark.parametrize(
    ("lines", "finding", "outcome"),
    [
        ("W1 out in Vw im", [], "runs"),
        (
            "E1 e 0 c 0 1\nRe e 0 1k\nW1 out in E1 im",
            [(DiagnosticCode.CONTROL_SOURCE_MISMATCH, "warning")],
            "runs",
        ),
        (
            "H1 h 0 Vw 1k\nRh h 0 1k\nW1 out in H1 im",
            [(DiagnosticCode.CONTROL_SOURCE_MISMATCH, "warning")],
            "runs",
        ),
        (
            "L1 c l 1u\nRx l 0 1k\nW1 out in L1 im",
            [(DiagnosticCode.CONTROL_SOURCE_MISMATCH, "warning")],
            "runs",
        ),
        (
            "B1 b 0 V={V(c)}\nRb b 0 1k\nW1 out in B1 im",
            [(DiagnosticCode.CONTROL_SOURCE_MISMATCH, "warning")],
            "runs",
        ),
        (
            f"{_SUB}X1 c x sub\nRx x 0 1k\nW1 out in X1:Vq im",
            [(DiagnosticCode.UNRESOLVED_ELEMENT, "info")],
            "runs",
        ),
        ("W1 out in Rw im", [(DiagnosticCode.CONTROL_SOURCE_MISMATCH, "warning")], "stops"),
        (
            "P1 p 0 port=1\nRp p 0 1\nW1 out in P1 im",
            [(DiagnosticCode.CONTROL_SOURCE_MISMATCH, "warning")],
            "stops",
        ),
        (
            "B1 b 0 I={1m}\nRb b 0 1k\nW1 out in B1 im",
            [(DiagnosticCode.CONTROL_SOURCE_MISMATCH, "warning")],
            "stops",
        ),
        ("W1 out in Vnone im", [(DiagnosticCode.UNRESOLVED_ELEMENT, "warning")], "stops"),
        (
            f"{_SUB}X1 c x sub\nRx x 0 1k\nW1 out in X1:V9 im",
            [(DiagnosticCode.UNRESOLVED_ELEMENT, "warning")],
            "stops",
        ),
    ],
    ids=["v", "e", "h", "l", "b-v", "path", "r", "p", "b-i", "missing", "path-missing"],
)
def test_w_runs_on_the_currents_xyce_reads(
    solver: Solver, tmp_path: Path, lines: str, finding: object, outcome: str
) -> None:
    """The shared xyce table: V, E, H, L and a B with `V=` run (the row `reads/runs`,
    `imprecise`), any other element stops (X-M3's P row gains W); `X1:Vq` is text, and a path
    to no element is a warning (X-M5 R1; the row `reads/runs`; `reads/stops`, `library-limit`)."""
    text = _text(lines)
    assert [(d.code, d.severity) for d in _netlist(text).diagnostics] == finding
    for item in _netlist(text).diagnostics:
        if item.code is DiagnosticCode.CONTROL_SOURCE_MISMATCH:
            phrase = "Xyce 7.10 stops on it" if outcome == "stops" else "Xyce 7.10 runs it"
            assert phrase in item.message
    result = run(solver, tmp_path, text)
    assert result.ok if outcome == "runs" else result.returncode != 0


# --- the edits (decision 0032 item 10; 5.1 point 48) -------------------------------------------


@pytest.mark.parametrize(
    ("line", "edit", "before", "after"),
    [
        ("S1 out in vm CONTROL={V(c)}", lambda n: n.set_expression("S1", "V(c)*0"), True, False),
        ("S1 out in vm CONTROL=V(c)", lambda n: n.set_expression("S1", "V(c)-2"), True, False),
        (
            "S1 out in vm CONTROL={V(c)}",
            lambda n: n.set_model("S1", "gx"),
            True,
            False,
        ),
        ("S1 out in c 0 vm", lambda n: n.set_model("S1", "vx"), True, False),
        ("W1 out in Vw im", lambda n: n.set_model("W1", "ix"), True, False),
        ("W1 out in Vw im", lambda n: n.set_model("W1", "gm"), True, False),
        ("S1 out in c 0 vm", lambda n: n.set_switch_state("S1", "off"), True, True),
        ("S1 out in vm on CONTROL={V(c)}", lambda n: n.set_switch_state("S1", None), True, True),
    ],
    ids=[
        "generic-expression",
        "generic-bare-expression",
        "generic-model",
        "four-node-model",
        "w-model",
        "w-switch-type",
        "state",
        "state-removed",
    ],
)
def test_an_edited_switch_runs(
    solver: Solver, tmp_path: Path, line: str, edit: object, before: bool, after: bool
) -> None:
    """`set_expression` on `CONTROL=`, `set_model` to any xyce type and `set_switch_state` give
    netlists Xyce runs; a model with raised thresholds turns the switch off, and so does SWITCH
    on W, whose ON=1 is compared with the 2 mA through `Vw`."""
    extra = (
        ".model gx switch on=10 off=5\n.model vx vswitch von=10 voff=5\n"
        ".model ix iswitch ion=10 ioff=5\n"
    )
    netlist = _netlist(_text(f"{extra}{line}"))
    assert _on(solver, tmp_path / "before", netlist.text) is before
    edited = edit(netlist)  # type: ignore[operator]
    assert isinstance(edited, Netlist) and edited.text != netlist.text
    assert _on(solver, tmp_path / "after", edited.text) is after
