"""The model types each element accepts (decision 0007 item 3).

The table is data (``model/model-types.json``, read by :mod:`netlistmod.model.model_types`): an
element class name maps to the ``.model`` types it may refer to, compared case-insensitively.
ngspice's code models and OSDI devices take any type that is not a built-in one (decision 0020
items 5 and 6). It backs the ``MODEL_TYPE_MISMATCH`` diagnostic and the type check of
``set_model``, whose messages on xyce also say what Xyce does (decision 0031 item 6).
"""

from __future__ import annotations

from netlistmod.dialects import _XYCE, Dialect
from netlistmod.model.model_types import (
    builtin_model_types,
    model_type_table,
    takes_any_other_type,
)
from netlistmod.model.nodes import (
    Component,
    DigitalDevice,
    LinearDevice,
    LossyLine,
    LumpedLine,
    Memristor,
    Mosfet,
    Switch,
    Transistor,
)


def allowed_model_types(element: Component, dialect: Dialect) -> frozenset[str]:
    """The folded model types ``element`` may refer to in ``dialect``; empty if it takes none or
    takes any type that is not built in (see :func:`model_type_requirement`)."""
    return model_type_table(dialect).get(type(element).__name__, frozenset())


def model_type_allowed(element: Component, model_type: str, dialect: Dialect) -> bool:
    """Whether a model of ``model_type`` (as written) fits ``element`` in ``dialect``."""
    if takes_any_other_type(type(element).__name__):
        return model_type.lower() not in builtin_model_types(dialect)
    return model_type.lower() in allowed_model_types(element, dialect)


def model_type_requirement(element: Component, dialect: Dialect) -> str:
    """What a message says ``element`` takes: ``a model of type `NPN`, `PNP```, or, for a code
    model or an OSDI device, a model whose type is not a built-in one."""
    name = type(element).__name__
    if takes_any_other_type(name):
        what = (
            "an OSDI module's type, from a module loaded with `pre_osdi`"
            if name == "OsdiDevice"
            else "a code model's type"
        )
        return f"a model whose type is not a built-in SPICE type ({what})"
    allowed = ", ".join(
        f"`{kind.upper()}`" for kind in sorted(allowed_model_types(element, dialect))
    )
    return f"a model of type {allowed}"


# What a wrong model type does to the solver, where it was observed: Xyce 7.10 stops on a Q, M,
# J or Z line whose model has another type, as it does on a missing model (decision 0031 item 6;
# xm4-tasks 5.1 point 14), on an S or W line (decision 0032 item 9; xm5-tasks 5.1 point 46), on an
# O line (decision 0033 item 11; xm6-tasks 5.1 point 19), and on a YTRANSLINE, YLIN or YMEMRISTOR
# line (decision 0033 item 11; xm6-tasks 5.1 points 48 and 73), and on a U line (decision 0034 item
# 7; xm7-tasks 5.1 point 10).
# The other dialects' messages state no outcome.
_MISMATCH_STOPS: dict[Dialect, tuple[type[Component], ...]] = {
    Dialect.NGSPICE: (),
    Dialect.LTSPICE: (),
    _XYCE: (
        Transistor,
        Switch,
        LossyLine,
        LumpedLine,
        LinearDevice,
        Memristor,
        DigitalDevice,
    ),
}
# The hint for an element class whose dialect has no type of a name users may expect: Xyce's
# VDMOS is an NMOS or PMOS model at LEVEL=18 ([xyce-ref] Table 2-36 p180, §2.3.20.8 p377), and
# ngspice's switch types SW and CSW are not Xyce's ([xyce-ref] Table 2-151 p764).
_TYPE_HINTS: dict[Dialect, dict[type[Component], str]] = {
    Dialect.NGSPICE: {},
    Dialect.LTSPICE: {},
    _XYCE: {
        Mosfet: (
            "a VDMOS is an `NMOS` or `PMOS` model with `LEVEL=18` (Xyce reference manual "
            "Table 2-36 p180)"
        ),
        Switch: (
            "ngspice's `SW` and `CSW` are not Xyce switch types (Xyce reference manual Table "
            "2-151 p764)"
        ),
    },
}


def model_type_outcome(element: Component, dialect: Dialect) -> str:
    """What a message about a model of the wrong type adds: on xyce, for a transistor, a switch, an
    O line, a Y device with a model or a U, that Xyce 7.10 stops and, on an M, the VDMOS hint, on a
    switch the switch types; empty elsewhere. Starts with ``; `` when not empty."""
    parts = []
    if isinstance(element, _MISMATCH_STOPS[dialect]):
        parts.append("Xyce 7.10 stops on the line (it finds no valid model card)")
    hint = next(
        (text for kind, text in _TYPE_HINTS[dialect].items() if isinstance(element, kind)), None
    )
    if hint is not None:
        parts.append(hint)
    return "".join(f"; {part}" for part in parts)
