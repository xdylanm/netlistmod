"""Removal operations: a named parameter of an element line or of a ``.model`` (decision 0019).

The removed span is chosen from where the field sits on its physical line (review R1): after
another field, the separator before it goes; first on its line with more after it, the separator
after it; alone on its line, the line break before it, so that a comment after it moves to the
end of the line before. A comment only ends a physical line, so no removal takes one, except
from inside a CPL list over ``+`` lines, which is refused (review R3).
"""

from __future__ import annotations

from dataclasses import fields, is_dataclass

from netlistmod.document import ScopePath
from netlistmod.document.document import Netlist
from netlistmod.edit._ops_common import (
    _LTSPICE_FORMS,
    _RCL_FORMS,
    _TRANSISTORS,
    _TWO_TERMINAL,
    _VALUE_KEYWORDS,
    _a_kind,
    _charge_is_not_a_param,
    _comment_inside,
    _element,
    _refuse_impedance_flag,
    _refuse_over_comment,
    _removal_edit,
    _spans,
    _values_in_model,
    resolve_scope,
)
from netlistmod.edit.plan import Edit
from netlistmod.errors import EditError
from netlistmod.model.nodes import (
    AcceleratedMass,
    BehavioralSource,
    BipolarTransistor,
    Capacitor,
    CodeModelDevice,
    Component,
    ControlledSource,
    CurrentSource,
    DigitalDevice,
    Diode,
    FrequencyAnalyzer,
    IdealDelay,
    Inductor,
    Jfet,
    LosslessLine,
    Memristor,
    Mesfet,
    ModelStatement,
    OsdiDevice,
    ParamStatement,
    PortSource,
    Resistor,
    SpecialFunction,
    SubcktInstance,
    TransmissionLine,
    Vccs,
    Vcvs,
    VoltageSource,
)
from netlistmod.model.values import ParamAssignment
from netlistmod.source import Span

_IMPEDANCE = ("z0", "zo")


def remove_param(
    netlist: Netlist,
    designator: str,
    name: str,
    *,
    scope: ScopePath = (),
    in_definition: bool = False,
) -> list[Edit]:
    """Remove the named parameter ``name`` of an element line: every line on which
    :func:`~netlistmod.edit._ops_elements.set_param` sets one. ``z0`` and ``zo`` name one
    parameter of a T line.

    On xyce (decision 0033 item 13) the Y devices' parameters are removed as any other; the
    reparse refuses removing a required one (YTRANSLINE's ``LEN=``, YDELAY's ``TD=``, a T's
    ``Z0=`` and length). YLIN, like O, takes no parameter on its line (use
    ``remove_model_param``). A digital U's ``IC=`` list goes whole (decision 0034 item 7)."""
    element = _element(netlist, designator, scope, in_definition)
    reason = f"remove_param {designator} {name}"
    fold = netlist.scope(scope).fold
    folded = fold(name)
    ltspice = _LTSPICE_FORMS[netlist.dialect]
    held = _values_in_model(element)
    if held is not None:
        raise EditError(
            f"`{designator}` is {_a_kind(element)} and takes no parameter; its values are in its "
            f"{held} model (use remove_model_param)"
        )
    if isinstance(element, CodeModelDevice):
        raise EditError(
            f"`{designator}` is a code model and takes no parameter on its line; a code model's "
            "parameters are on its `.model` line (use remove_model_param)"
        )
    takes = (
        *_TWO_TERMINAL,
        Diode,
        *_TRANSISTORS,
        BehavioralSource,
        ControlledSource,
        TransmissionLine,
        VoltageSource,
        CurrentSource,
        PortSource,
        OsdiDevice,
        SpecialFunction,
        FrequencyAnalyzer,
        IdealDelay,
        AcceleratedMass,
        Memristor,
        DigitalDevice,
        SubcktInstance,
    )
    if not isinstance(element, takes):
        raise EditError(f"`{designator}` is {_a_kind(element)} line and takes no parameters")
    if isinstance(element, PortSource) and folded == fold("port"):
        # Decision 0030 item 8: a P line needs its port number.
        raise EditError(
            f"`port=` of `{designator}` is its port number, which a P line needs; set_param "
            "changes it"
        )
    if (
        ltspice
        and isinstance(element, Vcvs | Vccs)
        and element.form == "laplace"
        and folded == fold("Laplace")
    ):
        # As set_param (M20 D2): `Laplace=` is the line's form, which set_expression edits.
        raise EditError(
            f"`Laplace=` of `{designator}` is its transfer function, not a parameter, and cannot "
            "be removed; use set_expression to change it"
        )
    if (
        isinstance(element, _TWO_TERMINAL)
        and not ltspice
        and folded in _VALUE_KEYWORDS[type(element)]
        and element.value_keyword is not None
    ):
        raise EditError(
            f"`{name}` names the value of `{designator}` (`{element.value_keyword}=…`), not a "
            "parameter; use remove_value"
        )
    if (
        isinstance(element, Capacitor)
        and _RCL_FORMS[netlist.dialect].model_first
        and folded == fold("q")
    ):
        raise _charge_is_not_a_param(element, name)
    for flag in getattr(element, "flags", ()):
        if fold(flag.name) == folded:
            raise EditError(
                f"`{flag.name}` is a flag of `{designator}`, not a parameter; flags are not "
                "removable"
            )
    if isinstance(element, FrequencyAnalyzer):
        _refuse_impedance_flag(element, name)
    names = {folded}
    if isinstance(element, LosslessLine) and folded in _IMPEDANCE:
        names = set(_IMPEDANCE)
    matches = [param for param in element.params if fold(param.name) in names]
    if (
        not matches
        and folded == "area"
        and isinstance(element, Diode | BipolarTransistor | Jfet | Mesfet)
        and element.area is not None
    ):
        raise EditError(
            f"the area of `{designator}` is positional, not a named parameter; set it with "
            "set_param"
        )
    if not matches:
        raise EditError(f"`{designator}` has no parameter `{name}`")
    if len(matches) > 1:
        raise EditError(f"{reason}: parameter `{name}` is repeated; the edit has no single target")
    if (
        isinstance(element, _TWO_TERMINAL)
        and _RCL_FORMS[netlist.dialect].model_first
        and element.value is None
        and getattr(element, "charge", None) is None
        and folded in _GEOMETRY[type(element)]
    ):
        # An xyce R or C without a value reads its value from this geometry (decision 0027
        # item 5, as amended); without it the line does not parse.
        raise EditError(
            f"`{designator}` has no value, so `{matches[0].name}=` is part of the geometry Xyce "
            "computes its value from; set a value with set_value first"
        )
    return [_removal_edit(netlist, element, _removal(netlist, element, matches[0]), reason)]


# The parameters an xyce R or C without a value needs: the geometry Xyce computes the value from.
_GEOMETRY: dict[type, frozenset[str]] = {
    Resistor: frozenset({"l"}),
    Capacitor: frozenset({"l"}),
    Inductor: frozenset(),
}


def remove_model_param(
    netlist: Netlist,
    model: str,
    name: str,
    *,
    scope: ScopePath = (),
    in_definition: bool = False,
) -> list[Edit]:
    """Remove parameter ``name`` of the ``.model`` named ``model`` defined in ``scope``. A CPL
    matrix goes whole, and is refused when a comment lies inside it (review R3); flags are not
    removable."""
    found = resolve_scope(netlist, scope, in_definition)
    definitions = found.models.get(found.fold(model))
    if not definitions:
        raise EditError(f"no model `{model}` in {found.describe()}")
    statement = definitions[0]  # ngspice uses the first definition (decision 0006)
    reason = f"remove_model_param {model} {name}"
    folded = found.fold(name)
    if any(found.fold(flag.name) == folded for flag in statement.flags):
        raise EditError(f"`{name}` is a flag of model `{model}`; flags are not removable")
    matches = [param for param in statement.params if found.fold(param.name) == folded]
    if not matches:
        raise EditError(f"model `{model}` has no parameter `{name}`")
    if len(matches) > 1:
        raise EditError(f"{reason}: parameter `{name}` is repeated; the edit has no single target")
    return [_removal_edit(netlist, statement, _removal(netlist, statement, matches[0]), reason)]


def _removal(
    netlist: Netlist,
    owner: Component | ModelStatement | ParamStatement,
    param: ParamAssignment,
) -> Span:
    """The text a removed field takes with it, chosen from where the field sits on its physical
    line (decision 0019 item 11, review R1). A comment can only end a physical line, so none of
    these spans holds one, unless the field itself does: a CPL list over ``+`` lines with a
    comment inside it is refused (review R3).

    1. after another field (or a ``.model``'s ``(``) on its line: the separator before it and the
       field; first inside ``(``, the field and the separator after it, when a field or the
       ``)`` follows on the line;
    2. first on its line, with a later field or the ``)`` on that line: the field and the
       separator after it;
    3. alone on its line: from the line break that ends the line before (with a ``\\``
       continuation's backslashes and the blanks before them) to the end of the field, so that
       what followed the field, a comment say, moves to the end of the line before.

    The first parameter of an X line's list (after ``params:``, else after the subcircuit's
    name) or of a ``.param`` goes with the separator after it, as in case 1's ``(``, only when
    that separator holds a comma, which may not stand first in the list (decision 0040 item 2).
    """
    comment = _comment_inside(owner, param.span)
    if comment is not None:
        where = (
            f"model `{owner.name}`"
            if isinstance(owner, ModelStatement)
            else f"`{owner.keyword}`"
            if isinstance(owner, ParamStatement)
            else f"`{owner.designator}`"
        )
        raise _refuse_over_comment(netlist, comment, f"`{param.name}=` of {where}")
    text = netlist.source.text
    spans = _field_spans(owner)
    before = max(span.end for span in spans if span.end <= param.span.start)
    # The next field or the closing parenthesis, whichever comes first.
    after = min((span.start for span in spans if span.start >= param.span.end), default=None)
    followed = after is not None and "\n" not in text[param.span.end : after]
    if "\n" not in text[before : param.span.start]:
        opened = before == _list_start(owner) and (
            isinstance(owner, ModelStatement)
            or (after is not None and "," in text[param.span.end : after])
        )
        if opened and followed and after is not None:
            return Span(param.span.start, after)
        return Span(before, param.span.end)
    if followed and after is not None:
        return Span(param.span.start, after)
    start = text.rfind("\n", before, param.span.start)
    if start > before and text[start - 1] == "\r":
        start -= 1
    if text[start - 1 : start] == "\\":
        # A `\\` continuation: its backslashes and the blanks before them go with it. A comment
        # never ends in a backslash continuation, so this never cuts into one.
        while start > before and text[start - 1] == "\\":
            start -= 1
        while start > before and text[start - 1] in " \t":
            start -= 1
    return Span(start, param.span.end)


def _list_start(owner: Component | ModelStatement | ParamStatement) -> int | None:
    """Where the list of parameters starts, on a line where no comma may follow that place: the
    first parameter goes with the separator after it, so that no comma is left there."""
    if isinstance(owner, ModelStatement):
        return owner.open_paren_span.end if owner.open_paren_span is not None else None
    if isinstance(owner, ParamStatement):
        return owner.span.start + len(owner.keyword)
    if isinstance(owner, SubcktInstance):
        return (owner.params_keyword_span or owner.subckt.span).end
    return None


def _field_spans(owner: Component | ModelStatement | ParamStatement) -> list[Span]:
    """The spans of a line's fields, its designator or keyword among them; not its own span or
    its comments."""
    assert is_dataclass(owner)
    found: list[Span] = []
    if isinstance(owner, ParamStatement):
        found.append(Span(owner.span.start, owner.span.start + len(owner.keyword)))
    for field in fields(owner):
        if field.name in {"span", "trailing_comments"}:
            continue
        found.extend(_spans(getattr(owner, field.name)))
    return found
