"""xyce switches S and W (X-M5 B4; decision 0032 items 2, 8 and 11; xm5-tasks 5.1 points 39 to
45 and 49).

S takes four nodes and a model, or two nodes, a model and `CONTROL=` (an `ExpressionSwitch`); W
two nodes, a controlling source and a model; each then an optional `ON` or `OFF` and nothing
else. A refused form is a ParseError at its first offending character, with an xyce message.
"""

from __future__ import annotations

from typing import Any

import pytest

from netlistmod import (
    CurrentSwitch,
    ExpressionSwitch,
    ParseError,
    SourceText,
    Switch,
    VoltageSwitch,
    parse,
)
from netlistmod.dialects import _XYCE, Dialect


def _parse(text: str, dialect: Dialect = _XYCE) -> Any:
    return parse(SourceText(text), dialect)


def _element(line: str) -> Any:
    text = f"t\n{line}\n.END\n"
    items = _parse(text).items
    position = 0
    for item in items:
        assert item.span.start == position
        position = item.span.end
    assert position == len(text)
    return items[1]


def _error(line: str) -> ParseError:
    with pytest.raises(ParseError) as captured:
        _parse(f"t\n{line}\n.END\n")
    return captured.value


# --- accepted forms --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("line", "nodes", "model", "state"),
    [
        ("S1 out 0 in 0 sm", ("out", "0", "in", "0"), "sm", None),
        ("s1 out 0 in 0 sm ON", ("out", "0", "in", "0"), "sm", "ON"),
        ("S1 out 0 in 0 sm off", ("out", "0", "in", "0"), "sm", "off"),
        # A model named `on` or `control` is the model (5.1 point 40).
        ("S1 out 0 in 0 on", ("out", "0", "in", "0"), "on", None),
        ("S1 out 0 in 0 control off", ("out", "0", "in", "0"), "control", "off"),
        ("S1 out 0 X1:c 0 sm", ("out", "0", "X1:c", "0"), "sm", None),
        ("S1 out 0\n+ in 0 sm ; c\n+ ON", ("out", "0", "in", "0"), "sm", "ON"),
    ],
)
def test_the_four_node_form(
    line: str, nodes: tuple[str, ...], model: str, state: str | None
) -> None:
    element = _element(line)
    assert type(element) is VoltageSwitch
    assert tuple(node.name for node in element.nodes) == nodes
    assert tuple(node.name for node in element.control_nodes) == nodes[2:]
    assert element.model.model_name == model
    assert [flag.name for flag in element.flags] == ([state] if state else [])
    assert element.params == ()


@pytest.mark.parametrize(
    ("line", "model", "state", "text", "delimiter"),
    [
        ("S1 out 0 sw CONTROL={V(c)}", "sw", None, "V(c)", "{"),
        ("S1 out 0 sw OFF control='V(c)*2'", "sw", "OFF", "V(c)*2", "'"),
        ("S1 out 0 sw on CONTROL = {if(time>0.5,1,0)}", "sw", "on", "if(time>0.5,1,0)", "{"),
        # Bare without blanks (decision 0032 item 2), a number included.
        ("S1 out 0 sw CONTROL=V(c)*0", "sw", None, "V(c)*0", ""),
        ("S1 out 0 sw CONTROL=2", "sw", None, "2", ""),
        # A model named `on` or `control` is the model (5.1 point 40).
        ("S1 out 0 on CONTROL={V(c)}", "on", None, "V(c)", "{"),
        ("S1 out 0 control on CONTROL={V(c)}", "control", "on", "V(c)", "{"),
        ("S1 out 0 sw ; c\n* d\n+ CONTROL={V(c)}", "sw", None, "V(c)", "{"),
    ],
)
def test_the_generic_form(
    line: str, model: str, state: str | None, text: str, delimiter: str
) -> None:
    element = _element(line)
    assert type(element) is ExpressionSwitch
    assert isinstance(element, Switch)
    assert tuple(node.name for node in element.nodes) == ("out", "0")
    assert element.model.model_name == model
    assert [flag.name for flag in element.flags] == ([state] if state else [])
    assert (element.expression.text, element.expression.delimiter) == (text, delimiter)


@pytest.mark.parametrize(
    ("line", "source", "model", "state"),
    [
        ("W1 out 0 Vs wm", "Vs", "wm", None),
        ("w1 out 0 Vs wm OFF", "Vs", "wm", "OFF"),
        ("W1 out 0 X1:Vq wm on", "X1:Vq", "wm", "on"),
        ("W1 out 0 Vs on", "Vs", "on", None),
    ],
)
def test_the_w_form(line: str, source: str, model: str, state: str | None) -> None:
    element = _element(line)
    assert type(element) is CurrentSwitch
    assert tuple(node.name for node in element.nodes) == ("out", "0")
    assert [reference.designator for reference in element.control] == [source]
    assert element.model.model_name == model
    assert [flag.name for flag in element.flags] == ([state] if state else [])


# --- refused forms ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("line", "column", "fragment"),
    [
        # Other node counts (5.1 point 39).
        ("S1 out 0", 9, "four nodes and a model, or two nodes"),
        ("S1 out 0 sw", 12, "four nodes and a model, or two nodes"),
        ("S1 out 0 in sw", 15, "four nodes and a model, or two nodes"),
        ("S1 out 0 in 0 sw CONTROL={V(c)}", 18, "with four nodes"),
        ("S1 out 0 in sw CONTROL={V(c)}", 16, "four nodes and a model, or two nodes"),
        ("S1 out 0 CONTROL={V(c)}", 10, "needs the model before it"),
        ("W1 out 0 Vs", 12, "a controlling source and a model"),
        # The state (5.1 point 41).
        ("S1 out 0 in 0 sm ON OFF", 21, "either on or off"),
        ("S1 out 0 in 0 sm on ON", 21, "written twice"),
        ("S1 out 0 sw on off CONTROL={V(c)}", 16, "either on or off"),
        ("S1 out 0 in 0 sm ON=1", 18, "write `ON` or `OFF`"),
        ("W1 out 0 Vs wm off=0", 16, "write `ON` or `OFF`"),
        ("S1 out 0 sw CONTROL={V(c)} ON", 28, "the state before `CONTROL=`"),
        # No instance parameters (5.1 point 42).
        ("S1 out 0 in 0 sm ron=5", 18, "silently ignores"),
        ("S1 out 0 in 0 sm ON 2", 21, "silently ignores"),
        ("W1 out 0 Vs wm extra", 16, "no instance parameters"),
        ("W1 out 0 Vs wm {2}", 16, "silently ignores"),
        ("S1 out 0 sw m=2 CONTROL={V(c)}", 13, "stops on a field before `CONTROL=`"),
        ("S1 out 0 sw on x CONTROL={V(c)}", 16, "between the state and `CONTROL=`"),
        ("S1 out 0 sw CONTROL={V(c)} x", 28, "takes nothing after it"),
        ("S1 out 0 sw CONTROL={V(c)} m=2", 28, "silently ignores"),
        # CONTROL= (5.1 point 43; decision 0032 item 2).
        ("S1 out 0 sw CONTROL={V(c)} CONTROL={V(d)}", 28, "written twice"),
        ("S1 out 0 sw CONTROL {V(c)}", 13, "without `=`"),
        ("S1 out 0 sw CONTROL=", 20, "has no expression"),
        ("S1 out 0 sw CONTROL=V(c) * 0", 26, "ends at a blank"),
        ("W1 out 0 Vs wm CONTROL={I(Vs)}", 16, "on a W line"),
        # The model (5.1 point 40) and W's source.
        ("S1 out 0 in 0 5", 15, "cannot be a number"),
        ("S1 out 0 2k CONTROL={V(c)}", 10, "cannot be a number"),
        ("W1 out 0 Vs 10", 13, "cannot be a number"),
        ("S1 out 0 in 0 X1:sm", 15, "cannot hold `:`"),
        ("W1 out 0 5 wm", 10, "a source name cannot be a number"),
    ],
)
def test_switch_forms_are_refused(line: str, column: int, fragment: str) -> None:
    error = _error(line)
    assert (error.line, error.column) == (2, column), error.reason
    assert fragment in error.reason


def test_the_other_dialects_keep_their_switch_lines() -> None:
    # ngspice and LTspice do not change (decision 0032 item 12): no CONTROL= form there.
    for dialect in (Dialect.NGSPICE, Dialect.LTSPICE):
        element = _parse("t\nS1 out 0 in 0 sm on\n.end\n", dialect).items[1]
        assert type(element) is VoltageSwitch
        with pytest.raises(ParseError):
            _parse("t\nS1 out 0 sw CONTROL={V(c)}\n.end\n", dialect)
