"""Element operations: values, parameters, models and couplings (architecture §7.2)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

from netlistmod.dialects import Dialect
from netlistmod.document import ScopePath
from netlistmod.document.document import Document
from netlistmod.document.index import model_binning, model_set
from netlistmod.document.models import (
    model_type_allowed,
    model_type_outcome,
    model_type_requirement,
)
from netlistmod.edit import conventions
from netlistmod.edit._ops_common import (
    _DEPENDENT_PARAMS,
    _LTSPICE_FORMS,
    _MODEL,
    _NAMED_AREA_ADDED,
    _NO_AREA,
    _PORT_PARAMS,
    _POSITIONAL_AREA,
    _POSITIONAL_AREAS,
    _RCL_FORMS,
    _SOURCES,
    _TRANSISTORS,
    _TWO_TERMINAL,
    _VALUE,
    _VALUE_KEYWORDS,
    _a_kind,
    _charge_is_not_a_param,
    _comment_inside,
    _element,
    _insert,
    _last_field_end,
    _ngspice_model_point,
    _refuse_impedance_flag,
    _refuse_over_comment,
    _removal_edit,
    _values_in_model,
    held_in_sections,
)
from netlistmod.edit._ops_nonlinear import use_instead
from netlistmod.edit._ops_remove import _removal
from netlistmod.edit.plan import Edit, SlotCheck
from netlistmod.errors import EditError
from netlistmod.model.nodes import (
    AcceleratedMass,
    BehavioralSource,
    BipolarTransistor,
    Capacitor,
    Cccs,
    Ccvs,
    CodeModelDevice,
    Component,
    ControlledSource,
    CurrentSwitch,
    DigitalDevice,
    Diode,
    ExpressionSwitch,
    FraProbe,
    FrequencyAnalyzer,
    IdealDelay,
    Inductor,
    Jfet,
    LinearDevice,
    LosslessLine,
    Memristor,
    Mesfet,
    MutualCoupling,
    OsdiDevice,
    PortSource,
    Resistor,
    SpecialFunction,
    SubcktInstance,
    Switch,
    TransmissionLine,
    Vccs,
    Vcvs,
    VoltageSource,
    VoltageSwitch,
)
from netlistmod.model.values import (
    Flag,
    Formula,
    ModelReference,
    ParamAssignment,
    ValueList,
)
from netlistmod.source import Span

_LAPLACE_PARAMS = ("window", "nfft", "mtol")
# The two spellings of a T line's impedance, which name one parameter (decision 0019).
_IMPEDANCE = ("z0", "zo")


def set_value(
    netlist: Document,
    designator: str,
    value: str,
    *,
    scope: ScopePath = (),
    in_definition: bool = False,
    reason: str = "",
) -> list[Edit]:
    """Replace the value of an R, C or L line, or add one after the model (decision 0027 item 5
    on xyce, decision 0036 on ngspice), or after the nodes when the line has no model;
    replace a source's DC value (never adding one or a ``DC`` keyword); or replace the gain of an
    E, F, G or H line (decision 0015 item 10). A C written with its charge (``q=``) takes no
    value: use ``set_expression`` (ngspice: issue #45).

    On xyce T, O and the five Y devices have no value slot (decision 0033 item 13): YLIN, like
    O, keeps its values in its model (use ``set_model_param``); T, YTRANSLINE, YDELAY, YACC and
    YMEMRISTOR take ``set_param``, and so does a digital U (decision 0034 item 7)."""
    element = _element(netlist, designator, scope, in_definition)
    reason = reason or f"set_value {designator}"
    if isinstance(element, _TWO_TERMINAL):
        if element.value is not None:
            return [Edit(element.value.span, value, reason, (_VALUE,))]
        model_first = _RCL_FORMS[netlist.dialect].model_first
        if model_first and isinstance(element, Capacitor) and element.charge is not None:
            raise EditError(
                f"`{designator}` is written with a charge `Q=`, which takes no capacitance "
                "beside it (Xyce silently uses one of them); use set_expression to change the "
                "charge"
            )
        charged = isinstance(element, Capacitor) and element.charge is not None
        if charged and netlist.dialect is Dialect.NGSPICE:
            # Issue #45; NG-CAP-001. LTspice's charge form is refused by the reparse.
            raise EditError(
                f"`{designator}` writes its charge as `q=`, a form that takes no capacitance: "
                "ngspice silently ignores a plain value beside it, and runs one in braces or "
                "quotes as the charge itself; use set_expression to change the charge"
            )
        last = element.model if element.model is not None else element.nodes[-1]
        # Before a parameter that the same batch adds (decision 0036 item 5).
        edit = _insert(last.span.end, conventions.field(value), reason, _VALUE, 1)
        return [replace(edit, leads=True)]
    if isinstance(element, _SOURCES):
        if element.dc is None:
            raise EditError(f"`{designator}` has no DC value to replace; use set_dc to add one")
        return [Edit(element.dc.span, value, reason, (_VALUE,))]
    if isinstance(element, ControlledSource):
        if element.value is None:
            if element.form in ("vol", "cur", "value"):
                raise EditError(
                    f"`{designator}` is written as an expression (`{element.form}`); "
                    "use set_expression"
                )
            raise EditError(
                f"`{designator}` is written as {element.form} and has no gain; "
                f"use {use_instead(element)}"
            )
        return [Edit(element.value.span, value, reason, (_VALUE,))]
    if isinstance(element, MutualCoupling):
        raise EditError(f"`{designator}` is a coupling; use set_coupling to set its value")
    held = _values_in_model(element)
    if held is not None:
        raise EditError(
            f"`{designator}` is {_a_kind(element)} and has no value slot; its values are in its "
            f"{held} model (use set_model_param)"
        )
    if isinstance(
        element,
        TransmissionLine
        | OsdiDevice
        | SpecialFunction
        | FrequencyAnalyzer
        | IdealDelay
        | AcceleratedMass
        | Memristor
        | DigitalDevice,
    ):
        raise EditError(
            f"`{designator}` is {_a_kind(element)} and has no value slot; use set_param to set "
            "its parameters"
        )
    if isinstance(element, CodeModelDevice):
        raise EditError(
            f"`{designator}` is {_a_kind(element)} and has no value slot; its values are on its "
            "`.model` line (use set_model_param)"
        )
    if isinstance(element, BehavioralSource):
        raise EditError(
            f"`{designator}` is {_a_kind(element)} line and has no value slot; use "
            "set_expression to change its expression"
        )
    raise EditError(f"`{designator}` is {_a_kind(element)} line and has no value slot")


def set_param(
    netlist: Document,
    designator: str,
    name: str,
    value: str,
    *,
    scope: ScopePath = (),
    in_definition: bool = False,
) -> list[Edit]:
    """Set or add an instance parameter of an R, C, L, D, Q, M, J or Z line, ``m=`` of an
    ngspice F or G line (decision 0015 item 7), a parameter of an LTspice V or I line, or one of
    a T, U, Y or P line (decision 0019; a T keeps its spelling of ``Z0=`` or ``Zo=``), or one of an
    ngspice N, an LTspice A or an ``@`` line (decision 0020 item 9).
    ``area`` goes in the positional slot where the dialect writes one (decision 0014 item 5),
    unless the line already writes ``area=``; an xyce Q, J or Z without an area gets ``area=v``
    at the end of the line, and an xyce M, which has no area, refuses it (decision 0031 item
    9). ``q`` on an ngspice or xyce C is its charge form, not a parameter (issue #45; decision
    0027 item 5): ``set_expression`` changes a charge the line writes.

    On xyce the dependent sources take closed lists by form (decision 0032 item 2): ``M=`` on
    a linear G and a G with ``VALUE=`` or ``CUR=``, ``RCCONST=`` and ``SMOOTHBSRC=`` on an E with
    ``VALUE=`` or ``VOL=``, nothing on F, H or the other forms; B's parameters are checked by the
    reparse against its list. S and W take none, and ``control`` on S points to
    ``set_expression`` (decision 0032 item 10).

    On xyce a T takes the closed list ``Z0`` (or ``ZO``), ``TD``, ``F`` and ``NL`` (decision 0033
    items 4 and 13): any other name, ``IC=`` among them, is refused by the reparse, as is a
    second length; to switch from ``TD=`` to ``F=``, set one and remove the other in one
    ``batch()``. The Y devices take their closed lists, which the reparse checks with their
    values (decision 0033 items 7 and 8): YTRANSLINE ``LEN`` and ``LUMPS``, YDELAY ``TD``,
    ``EXTRAPOLATION``, ``BPENABLED`` and ``LINEARINTERP`` (a logical value is ``TRUE``,
    ``FALSE``, a number or an expression), YACC ``V0`` and ``X0``, YMEMRISTOR ``IVRELATION`` and
    ``XO``. YLIN, like O, takes none: its values are in its LIN model (use ``set_model_param``).
    A digital U takes ``IC1``, ``IC2`` and ``IC`` (decision 0034 items 4 and 7): ``TRUE``,
    ``FALSE``, a number or an expression, or on ``IC`` of a type with two outputs two of them with
    a comma (``"TRUE,FALSE"``), which replace its value whole; its type and ``(N)`` are not
    parameters."""
    element = _element(netlist, designator, scope, in_definition)
    reason = f"set_param {designator} {name}"
    found_fold = netlist.scope(scope).fold
    folded = found_fold(name)
    ltspice = _LTSPICE_FORMS[netlist.dialect]
    if isinstance(element, SubcktInstance):
        raise EditError(f"`{designator}` is a subcircuit call; use set_instance_param")
    dependent = _DEPENDENT_PARAMS[netlist.dialect]
    if isinstance(element, ControlledSource | Switch) and dependent is not None:
        listed = dependent(element)
        if folded not in {found_fold(word) for word in listed}:
            raise _no_dependent_param(element, name, listed, found_fold)
        assert isinstance(element, ControlledSource)  # a switch lists none
        return _assign(element.params, element, name, value, reason, folded=found_fold)
    if isinstance(element, ControlledSource | Switch):
        # An ngspice F or G takes m= (decision 0015 item 7), and an LTspice E or G with Laplace=
        # takes window=, nfft= and mtol= (decision 0017).
        laplace = (
            ltspice
            and isinstance(element, Vcvs | Vccs)
            and element.form == "laplace"
            and folded in {found_fold(word) for word in _LAPLACE_PARAMS}
        )
        meter = not ltspice and isinstance(element, Cccs | Vccs) and folded == found_fold("m")
        if not (laplace or meter):
            if ltspice and isinstance(element, Vcvs | Vccs) and folded == found_fold("laplace"):
                if element.form == "laplace":
                    raise EditError(
                        f"`Laplace=` of `{designator}` is its transfer function, not a "
                        "parameter; use set_expression to set it"
                    )
                raise EditError(
                    f"`{designator}` takes no parameter `{name}`: `Laplace=` is a form of an E or "
                    "G line, not a parameter. set_expression sets the transfer function of a line "
                    "written with `Laplace=`; to change the line's form, edit it by hand"
                )
            if ltspice:
                named = folded in {found_fold(word) for word in _LAPLACE_PARAMS}
                only = "; only a line with `Laplace=` takes it" if named else ""
            else:
                only = "; on ngspice only F and G take `m=`"
            raise EditError(f"`{designator}` takes no parameter `{name}`{only}")
        return _assign(element.params, element, name, value, reason, folded=found_fold)
    held = _values_in_model(element)
    if held is not None:
        raise EditError(
            f"`{designator}` is {_a_kind(element)} and takes no parameter; its values are in its "
            f"{held} model (use set_model_param)"
        )
    if isinstance(element, CodeModelDevice):
        raise EditError(
            f"`{designator}` is {_a_kind(element)} and takes no parameter on its line; a code "
            "model's parameters are on its `.model` line (use set_model_param)"
        )
    if isinstance(element, FraProbe):
        raise EditError(
            f"`{designator}` is {_a_kind(element)}: four nodes and no parameters; its analyzer's "
            "parameters are on the `@` line"
        )
    if isinstance(element, FrequencyAnalyzer):
        return _analyzer_param(netlist, element, name, value, reason, found_fold)
    if isinstance(
        element,
        OsdiDevice | SpecialFunction | IdealDelay | AcceleratedMass | Memristor | DigitalDevice,
    ):
        # The closed lists and values of the xyce Y devices and U are the grammar's (decision 0033
        # item 13; decision 0034 item 7).
        return _assign(element.params, element, name, value, reason, folded=found_fold)
    if isinstance(element, TransmissionLine):
        if isinstance(element, LosslessLine) and folded in _IMPEDANCE:
            # Z0= and Zo= are one parameter: the line keeps the spelling it writes.
            written = [param for param in element.params if found_fold(param.name) in _IMPEDANCE]
            if len(written) == 1:
                return [Edit(written[0].value.span, value, reason, (_VALUE,))]
        return _assign(element.params, element, name, value, reason, folded=found_fold)
    if isinstance(element, PortSource):
        return _port_param(element, name, value, reason, found_fold)
    takes_params = (*_TWO_TERMINAL, Diode, *_TRANSISTORS, *_SOURCES, BehavioralSource)
    port = isinstance(element, VoltageSource) and folded in _PORT_PARAMS[netlist.dialect]
    if not isinstance(element, takes_params) or (
        not ltspice and isinstance(element, _SOURCES) and not port
    ):
        raise EditError(f"`{designator}` is {_a_kind(element)} line and takes no parameters")
    if (
        isinstance(element, _TWO_TERMINAL)
        and not ltspice
        and folded in _VALUE_KEYWORDS[type(element)]
    ):
        if element.value_keyword is None or element.value is None:
            raise EditError(
                f"`{name}` names the value of `{designator}`, which is not written as "
                f"`{name}=…`; use set_value"
            )
        return [Edit(element.value.span, value, reason, (_VALUE,))]
    if (
        isinstance(element, Capacitor)
        and netlist.dialect is Dialect.NGSPICE
        and folded == "cap"
        and element.value is not None
    ):
        # ngspice reads `cap=` as the capacitance, so beside a value it is the value given twice
        # (#48).
        raise EditError(
            f"`{name}` gives the capacitance of `{designator}`, which the line already has; use "
            "set_value"
        )
    if (
        isinstance(element, Capacitor)
        and _RCL_FORMS[netlist.dialect].model_first
        and folded == found_fold("q")
    ):
        raise _charge_is_not_a_param(element, name)
    if (
        isinstance(element, Capacitor)
        and netlist.dialect is Dialect.NGSPICE
        and folded == found_fold("q")
    ):
        if element.charge is not None:
            raise EditError(
                f"`{name}` names the charge of `{designator}` (`q=…`), not a parameter, and "
                "ngspice silently ignores a second `q=`; use set_expression to change it"
            )
        raise EditError(
            f"`{name}` names the charge form of an ngspice C (`q=…`), not a parameter, and "
            f"`{designator}` has no charge; beside a value or a model ngspice runs the line as a "
            "charge, so edit the line by hand to write one"
        )
    for flag in getattr(element, "flags", ()):
        # A flag takes its value in place: `noiseless=1` -> `noiseless=0`, `off` -> `off=1`.
        if found_fold(flag.name) == folded:
            if flag.value is not None:
                return [Edit(flag.value.span, value, reason, (_VALUE,))]
            text = f"={value}"
            return [_insert(flag.span.end, text, reason, _VALUE, 1)]
    # The area is positional, right after the model, unless it is written `area=`: the elements
    # of the dialect's table (`_POSITIONAL_AREAS`).
    if (
        isinstance(element, Diode | BipolarTransistor | Jfet | Mesfet)
        and folded == _POSITIONAL_AREA
        # issubclass on the type, not isinstance: the table's tuple is typed as Component classes,
        # and narrowing on it would widen `element` back to Component.
        and issubclass(type(element), _POSITIONAL_AREAS[netlist.dialect])
    ):
        if any(found_fold(param.name) == folded for param in element.params):
            return _assign(element.params, element, name, value, reason, folded=found_fold)
        if element.area is not None:
            return [Edit(element.area.span, value, reason, (_VALUE,))]
        if issubclass(type(element), _NAMED_AREA_ADDED[netlist.dialect]):
            # xyce Q, J, Z: `area=v` at the end of the line (decision 0031 item 9).
            return _assign(element.params, element, name, value, reason, folded=found_fold)
        return [_insert(element.model.span.end, conventions.field(value), reason, _VALUE, 1)]
    if folded == _POSITIONAL_AREA and issubclass(type(element), _NO_AREA[netlist.dialect]):
        raise EditError(
            f"`{designator}` is {_a_kind(element)}, which has no area on "
            f"{netlist.dialect.display_name} (Xyce reference manual §2.3.20 p292); scale it with "
            "`M=` or its geometry instead"
        )
    if ltspice and isinstance(element, BehavioralSource):
        after = _before_laplace(element, folded, found_fold)
        return _assign(element.params, element, name, value, reason, after, folded=found_fold)
    return _assign(element.params, element, name, value, reason, folded=found_fold)


# Where the Xyce reference manual gives each dependent source's and switch's line.
_XYCE_DEPENDENT_CITED: dict[type[Component], str] = {
    Vcvs: "Xyce reference manual §2.3.12 p232",
    Cccs: "Xyce reference manual §2.3.13 p234",
    Vccs: "Xyce reference manual §2.3.14 p235",
    Ccvs: "Xyce reference manual §2.3.15 p237",
    VoltageSwitch: "Xyce reference manual §2.3.22 p762",
    CurrentSwitch: "Xyce reference manual §2.3.22 p762",
    ExpressionSwitch: "Xyce reference manual §2.3.23 p766",
}


def _no_dependent_param(
    element: ControlledSource | Switch,
    name: str,
    listed: tuple[str, ...],
    fold: Callable[[str], str],
) -> EditError:
    """The refusal of a parameter outside an xyce E, F, G, H, S or W line's closed list
    (decision 0032 items 2, 8 and 10): ``control`` names S's ``CONTROL=``, which set_expression
    edits; no operation adds ``CONTROL=`` or changes W's source."""
    designator = element.designator
    cited = _XYCE_DEPENDENT_CITED[type(element)]
    if isinstance(element, Switch) and fold(name) == fold("control"):
        if isinstance(element, ExpressionSwitch):
            return EditError(
                f"`{name}` names the `CONTROL=` expression of `{designator}`, not a parameter; "
                "use set_expression to change it"
            )
        what = (
            "its controlling source is topology and is not edited"
            if isinstance(element, CurrentSwitch)
            else "only the generic S writes `CONTROL=`, and no operation adds one"
        )
        return EditError(
            f"`{designator}` is {_a_kind(element)} line and has no `CONTROL=` ({cited}): {what}; "
            "edit the line by hand to change its form"
        )
    if isinstance(element, Switch):
        return EditError(
            f"`{designator}` is {_a_kind(element)} line, which takes no instance parameters on "
            f"Xyce ({cited}); its model's parameters are on its `.model` line (use "
            "set_model_param)"
        )
    form = "linear" if element.form is None else f"`{element.form.upper()}`"
    takes = " and ".join(f"`{word.upper()}=`" for word in listed) or "no instance parameters"
    ignored = (
        "; Xyce silently ignores anything after the gain"
        if isinstance(element, Cccs | Ccvs) and element.value is not None
        else ""
    )
    return EditError(
        f"`{designator}` takes no parameter `{name}`: on Xyce the {form} form of "
        f"{_a_kind(element)} takes {takes} ({cited}){ignored}"
    )


# The parameters of an xyce P line (decision 0030 item 6).
_PORT_LINE_PARAMS = ("port", "z0")


def _port_param(
    element: PortSource, name: str, value: str, reason: str, fold: Callable[[str], str]
) -> list[Edit]:
    """`port=` or `Z0=` of an xyce P line, its only parameters; a new `Z0=` goes right after
    `port=`, between the DC and AC parts (decision 0030 item 6)."""
    if fold(name) not in {fold(word) for word in _PORT_LINE_PARAMS}:
        raise EditError(
            f"`{element.designator}` is a port, which takes only `port=` and `Z0=`; Xyce stops "
            f"on any other parameter, so `{name}` cannot be set"
        )
    (port,) = (param for param in element.params if fold(param.name) == fold("port"))
    return _assign(element.params, element, name, value, reason, port.span.end, folded=fold)


def _before_laplace(
    element: BehavioralSource, folded: str, fold: Callable[[str], str]
) -> int | None:
    """Where a new parameter of an LTspice B line goes when the line writes ``laplace=``: after
    the last field before it, since only ``window=``, ``nfft=`` and ``mtol=`` follow
    ``laplace=`` (decision 0017 item 4; M18 D7). ``None``: after the last field."""
    if folded in {fold(word) for word in (*_LAPLACE_PARAMS, "laplace")}:
        return None
    laplace = [param for param in element.params if fold(param.name) == fold("laplace")]
    if not laplace:
        return None
    return _last_field_end(element, before=laplace[0].span.start)


def _analyzer_param(
    netlist: Document,
    element: FrequencyAnalyzer,
    name: str,
    value: str,
    reason: str,
    folded: Callable[[str], str],
) -> list[Edit]:
    """A parameter of an ``@`` line: a list is replaced whole, unless a comment lies inside it;
    ``refnode=`` and ``intnode=`` take a net name; ``zm`` is not editable (decision 0020
    item 9)."""
    designator = element.designator
    _refuse_impedance_flag(element, name)
    matches = [param for param in element.params if folded(param.name) == folded(name)]
    if len(matches) == 1 and isinstance(matches[0].value, ValueList):
        comment = _comment_inside(element, matches[0].value.span)
        if comment is not None:
            raise _refuse_over_comment(
                netlist, comment, f"the list `{matches[0].name}=` of `{designator}`"
            )
    return _assign(element.params, element, name, value, reason, folded=folded)


def set_instance_param(
    netlist: Document,
    designator: str,
    name: str,
    value: str,
    *,
    scope: ScopePath = (),
    in_definition: bool = False,
) -> list[Edit]:
    """Set or add a parameter override on an X line (the per-instance edit of §7.4)."""
    element = _element(netlist, designator, scope, in_definition)
    if not isinstance(element, SubcktInstance):
        raise EditError(f"`{designator}` is not a subcircuit call; use set_param")
    reason = f"set_instance_param {designator} {name}"
    return _assign(element.params, element, name, value, reason, folded=netlist.scope(scope).fold)


def _assign(
    params: tuple[ParamAssignment, ...],
    owner: object,
    name: str,
    value: str,
    reason: str,
    after: int | None = None,
    *,
    folded: Callable[[str], str],
) -> list[Edit]:
    """Replace the value of parameter ``name`` or add ``name=value`` after the last field
    (or after offset ``after``); ``folded`` is the dialect's name comparison."""
    matches = [param for param in params if folded(param.name) == folded(name)]
    if len(matches) > 1:
        raise EditError(f"{reason}: parameter `{name}` is repeated; the edit has no single target")
    if matches:
        return [Edit(matches[0].value.span, value, reason, (_VALUE,))]
    point = _last_field_end(owner) if after is None else after
    text = conventions.field(conventions.assignment(name, value))
    # A flag's keyword may be written with a value too (LTspice), which parses as a Flag.
    return [_insert(point, text, reason, SlotCheck((ParamAssignment, Flag), "a parameter"), 1)]


def set_model(
    netlist: Document,
    designator: str,
    model: str,
    *,
    scope: ScopePath = (),
    in_definition: bool = False,
    allow_external: bool | None = None,
) -> list[Edit]:
    """Replace the model name of an R, C, L, D, Q, M, J, Z, S, W, O, U, Y, P, ngspice A or N line,
    or add one to an R, C or L line that has none: right after the nodes, but on an ngspice R
    with a plain number after it when the name starts with a digit (decision 0007 item 3; review
    round 1; decision 0036 items 5 and 8). O takes LTRA, U
    URC, Y TXL and P CPL (decision 0019); A and N take any type that is not built in (decision
    0020); on xyce O takes LTRA, YTRANSLINE TRANSLINE, YLIN LIN and YMEMRISTOR MEMRISTOR, and a
    wrong type says that Xyce stops; YDELAY and YACC take no model (decision 0033); a digital U
    takes DIG, and a wrong type says the same (decision 0034). The switch types
    are the dialect's: on ngspice and LTspice S takes an SW model and W a CSW model (decisions
    0014 and 0015); on xyce every form of S and W takes VSWITCH, ISWITCH or SWITCH (decision 0032
    item 9). On xyce the model of an R, C or L goes right after the nodes, also beside a value
    written ``R=``, ``C=`` or ``L=`` (decision 0027 item 5). An xyce M may
    take the name of a set of bins (``nch`` for ``nch.1``, ``nch.2``), resolved as the index
    resolves it; a set with a bin whose type the M does not take is refused (decision 0031
    item 9).

    On ngspice an L whose value is written ``l=1u`` (decision 0036) and a C written with its
    charge (``q=``; issue #28) are forms that take no model."""
    element = _element(netlist, designator, scope, in_definition)
    if isinstance(element, LosslessLine):
        raise EditError(f"`{designator}` is {_a_kind(element)} and has no model")
    if isinstance(element, IdealDelay | AcceleratedMass):
        raise EditError(
            f"`{designator}` is {_a_kind(element)} and has no model ({_NO_MODEL[type(element)]})"
        )
    if isinstance(element, SpecialFunction):
        raise EditError(
            f"`{designator}` is {_a_kind(element)}: its function `{element.function.name}` is not "
            "a model and is not editable, because it changes what the device is; edit the line "
            "by hand"
        )
    if not isinstance(
        element,
        (
            *_TWO_TERMINAL,
            Diode,
            *_TRANSISTORS,
            Switch,
            TransmissionLine,
            CodeModelDevice,
            OsdiDevice,
            LinearDevice,
            Memristor,
            DigitalDevice,
        ),
    ):
        raise EditError(f"`{designator}` is {_a_kind(element)} line and has no model")
    form = _RCL_FORMS[netlist.dialect]
    if form.no_model is not None and isinstance(element, _TWO_TERMINAL):
        raise EditError(f"`{designator}` takes no model: {form.no_model}")
    if (
        isinstance(element, Inductor)
        and element.model is None
        and element.value_keyword is not None
        and element.value_keyword.lower() == "l"
        and not form.model_first
    ):
        # ngspice 47 stops on `l=` beside a model, though it runs `inductance=` (decision 0036).
        raise EditError(
            f"`{designator}` writes its value as `{element.value_keyword}=…`, a form that takes "
            "no model: ngspice stops on it; write the value without its keyword by hand first"
        )
    if isinstance(element, Capacitor) and element.charge is not None and not form.model_first:
        # ngspice 47 runs the charge form as a behavioural source and ignores a model, before or
        # after `q=` (issue #28; NG-CAP-001); the grammar has no slot for one.
        raise EditError(
            f"`{designator}` writes its charge as `q=`, a form that takes no model: ngspice runs "
            "it as a behavioural source and ignores a model; use set_expression to change the "
            "charge"
        )
    chain = tuple(netlist.scope(scope).chain())
    key = chain[0].fold(model)
    definition = next((found.models[key][0] for found in chain if key in found.models), None)
    # An xyce M may name a set of bins, resolved as the index resolves it (decision 0031 item 9).
    bins = model_set(chain[0], model, type(element), binning=model_binning(netlist.scope()))
    if definition is not None:
        if not model_type_allowed(element, definition.model_type, netlist.dialect):
            raise EditError(
                f"model `{model}` has type `{definition.model_type}`, but `{designator}` "
                f"takes {model_type_requirement(element, netlist.dialect)}"
                f"{model_type_outcome(element, netlist.dialect)}"
            )
    elif bins:
        wrong = [
            entry
            for entry in bins
            if not model_type_allowed(element, entry.model_type, netlist.dialect)
        ]
        if wrong:
            listed = ", ".join(f"`{entry.name}` of type `{entry.model_type}`" for entry in wrong)
            raise EditError(
                f"model `{model}` names a set of bins, among them {listed}, but `{designator}` "
                f"takes {model_type_requirement(element, netlist.dialect)}"
                f"{model_type_outcome(element, netlist.dialect)}"
            )
    else:
        searched = ", ".join(found.describe() for found in chain)
        if not (not netlist.strict if allow_external is None else allow_external):
            where = (
                "it may be defined in an `.include` or `.lib` file or an opaque block, which is "
                "not read; "
                if any(found.may_define_elsewhere for found in chain)
                else ""
            )
            raise EditError(
                f"model `{model}` is not defined (searched: {searched}); {where}pass "
                "allow_external=True to set it without a type check"
                + held_in_sections(netlist, (), lambda other: other.fold(model) in other.models)
            )
    reason = f"set_model {designator}"
    current = getattr(element, "model", None)
    if isinstance(current, ModelReference):
        return [Edit(current.span, model, reason, (_MODEL,))]
    if form.model_first:
        # xyce: the model comes right after the nodes, before any value (decision 0027 item 5).
        assert isinstance(element, _TWO_TERMINAL)
        point = element.nodes[-1].span.end
        return [_insert(point, conventions.field(model), reason, _MODEL, 1)]
    assert isinstance(element, _TWO_TERMINAL)
    point = _ngspice_model_point(element, model)
    return [_insert(point, conventions.field(model), reason, _MODEL, 1)]


# Why an xyce Y device without a model takes none (decision 0033 item 7).
_NO_MODEL: dict[type[Component], str] = {
    IdealDelay: (
        "Xyce reference manual §2.3.27 p773; Xyce also runs an undocumented DELAY model, which "
        "the library refuses"
    ),
    AcceleratedMass: "Xyce reference manual §2.3.30 p785; Xyce stops on a model",
}


def remove_value(
    netlist: Document,
    designator: str,
    *,
    scope: ScopePath = (),
    in_definition: bool = False,
) -> list[Edit]:
    """Remove the value of an R, C or L line that also names a model, so the model's geometry
    applies (review round 1). On an ngspice R whose value comes before its model the separator
    before the value stays; after the model the whole field goes with the separator before it, a
    value written ``r=``, ``c=`` or ``inductance=`` with its keyword (decision 0036).

    On xyce (decision 0027 item 5; xm1-tasks 5.1 points 10 and 11) the whole field goes with the
    separator before it, a value written ``R=``, ``C=`` or ``L=`` with its keyword. It is
    refused on L, which needs its value; on R unless the line keeps the geometry form, the
    model with ``L=`` (point 10 as corrected at R1); and on C unless ``L=`` remains (point 30; a
    C written with ``Q=`` has no value to remove)."""
    element = _element(netlist, designator, scope, in_definition)
    if not isinstance(element, _TWO_TERMINAL):
        raise EditError(f"`{designator}` is {_a_kind(element)} line; only R, C and L have a value")
    form = _RCL_FORMS[netlist.dialect]
    if form.no_model is not None:
        raise EditError(f"`{designator}` needs its value: {form.no_model}")
    if element.value is None:
        raise EditError(f"`{designator}` has no value to remove")
    if form.model_first and isinstance(element, Inductor):
        raise EditError(
            f"`{designator}` needs its value: an inductor has no other form "
            f"({_XYCE_RCL_CITED[Inductor]})"
        )
    # On xyce a C keeps a form without its value while `L=` remains, model or not (xm1-tasks 5.1
    # point 30); an R's geometry form needs its model.
    if element.model is None and not (form.model_first and isinstance(element, Capacitor)):
        raise EditError(
            f"`{designator}` has no model, so it needs its value; add a model with set_model first"
        )
    reason = f"remove_value {designator}"
    if form.model_first:
        _refuse_without_geometry(netlist, element)
    elif element.model is not None and element.value.span.end <= element.model.span.start:
        return [Edit(element.value.span, "", reason)]
    field = element.value.span
    name = "value"
    if element.value_keyword is not None:
        # The keyword goes with its value; the parse keeps its span (`value_keyword_span`).
        assert element.value_keyword_span is not None
        field = Span(element.value_keyword_span.start, field.end)
        name = element.value_keyword
    held = ParamAssignment(name, element.value, field, Span(field.start, field.start))
    return [_removal_edit(netlist, element, _removal(netlist, element, held), reason)]


def remove_model(
    netlist: Document,
    designator: str,
    *,
    scope: ScopePath = (),
    in_definition: bool = False,
) -> list[Edit]:
    """Remove the model name of an R, C or L line that is complete without it: one with a value
    or a charge (decision 0038 item 3), the inverse of ``set_model`` adding a model. The name goes
    with the separator before it, as a removed parameter does; ``l=`` and ``w=`` stay, which
    ngspice 47 then ignores (``remove_param`` removes them)."""
    element = _element(netlist, designator, scope, in_definition)
    if not isinstance(element, _TWO_TERMINAL):
        if getattr(element, "model", None) is not None:
            raise EditError(
                f"`{designator}` needs its model: {_a_kind(element)} line has no form without one"
            )
        raise EditError(f"`{designator}` is {_a_kind(element)} line and names no model")
    form = _RCL_FORMS[netlist.dialect]
    if form.no_model is not None:
        raise EditError(f"`{designator}` names no model: {form.no_model}")
    model = element.model
    if model is None:
        raise EditError(f"`{designator}` has no model to remove")
    if element.value is None and getattr(element, "charge", None) is None:
        raise EditError(
            f"`{designator}` needs its model: the line has no value, so the model gives it; set "
            "a value with set_value first"
        )
    if netlist.dialect is Dialect.NGSPICE:
        _refuse_parameters_before_the_value(element, model)
    held = ParamAssignment(
        model.model_name, Formula(model.model_name, "", model.span), model.span, model.span
    )
    reason = f"remove_model {designator}"
    return [_removal_edit(netlist, element, _removal(netlist, element, held), reason)]


def _refuse_parameters_before_the_value(
    element: Resistor | Capacitor | Inductor, model: ModelReference
) -> None:
    """Refuse to remove an ngspice model that parameters follow before a keyword value or the
    charge: without the model they would come first, which the grammar refuses (decision 0038
    item 3), and before `q=` ngspice 47 ignores `m=` there."""
    designator = element.designator
    charge = getattr(element, "charge", None)
    if charge is not None:
        start, what, why = (
            charge.span.start,
            "its charge `q=`",
            " and where ngspice 47 ignores `m=`",
        )
    elif element.value_keyword_span is not None:
        start, what, why = element.value_keyword_span.start, f"`{element.value_keyword}=`", ""
    else:
        return
    if any(model.span.end <= param.span.start < start for param in element.params):
        raise EditError(
            f"`{designator}` writes parameters between its model and {what}: without the model "
            f"they would come first, which the library refuses{why}; move them after "
            f"{'the charge' if charge is not None else 'the value'} first"
        )


# Where the Xyce reference manual gives each letter's line, its value and its geometry.
_XYCE_RCL_CITED = {
    Resistor: "Xyce reference manual §2.3.7 p201",
    Capacitor: "Xyce reference manual §2.3.4 p186",
    Inductor: "Xyce reference manual §2.3.5 p191",
}


def _refuse_without_geometry(netlist: Document, element: Resistor | Capacitor | Inductor) -> None:
    """Refuse to leave an xyce R or C without a value unless the line keeps the form whose value
    Xyce computes from the model (decision 0027 item 5, as amended and corrected at R1): an R
    with ``L=`` (``W=`` defaults to the model's ``DEFW``), a C with ``L=``."""
    fold = netlist.scope().fold
    given = {fold(param.name) for param in element.params}
    designator = element.designator
    cited = _XYCE_RCL_CITED[type(element)]
    if isinstance(element, Resistor) and "l" not in given:
        raise EditError(
            f"`{designator}` needs its value: without one, Xyce computes the resistance from the "
            f"model only when the line writes `L=` ({cited}; a missing `W=` is the model's "
            "`DEFW`), and otherwise uses a default of 1 kOhm, which the library refuses; set "
            "`L=` first"
        )
    if isinstance(element, Capacitor) and "l" not in given:
        raise EditError(
            f"`{designator}` needs its value: without one, Xyce computes the capacitance from the "
            f"model only when the line writes `L=` ({cited}); set `L=` first"
        )


def set_coupling(
    netlist: Document,
    designator: str,
    value: str,
    *,
    scope: ScopePath = (),
    in_definition: bool = False,
) -> list[Edit]:
    """Replace the coupling value of a ``K`` line."""
    element = _element(netlist, designator, scope, in_definition)
    if not isinstance(element, MutualCoupling):
        raise EditError(f"`{designator}` is {_a_kind(element)} line, not a coupling")
    return [Edit(element.value.span, value, f"set_coupling {designator}", (_VALUE,))]
