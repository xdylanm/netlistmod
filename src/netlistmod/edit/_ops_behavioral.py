"""Expression operations: the expression of a behavioural line (decision 0016 item 7)."""

from __future__ import annotations

from netlistmod.document import ScopePath
from netlistmod.document.document import Document
from netlistmod.edit._ops_common import (
    _BARE_ENDS_AT_BLANK,
    _TWO_TERMINAL,
    _a_kind,
    _comment_inside,
    _element,
    _refuse_over_comment,
)
from netlistmod.edit._ops_nonlinear import use_instead
from netlistmod.edit.plan import Edit, SlotCheck
from netlistmod.errors import EditError
from netlistmod.model.nodes import (
    BehavioralSource,
    Capacitor,
    Component,
    ControlledSource,
    ExpressionSwitch,
    Inductor,
)
from netlistmod.model.values import Formula

_CLOSING = {"{": "}", "'": "'", "": ""}


def set_expression(
    netlist: Document,
    designator: str,
    text: str,
    *,
    scope: ScopePath = (),
    in_definition: bool = False,
) -> list[Edit]:
    """Replace the text of a line's expression, keeping its delimiters as written (braces,
    quotes or none).

    The expression is a B line's, the expression form of an E, F, G or H line, a C line's
    charge (``q=``, ``Q=``), an LTspice L line's ``Flux=``, an xyce S line's ``CONTROL=``
    (decision 0032 item 10), or an R, C or L value written as a formula. The quantity (``V=``)
    and the form (``vol=``) are not changed. Text that would change the delimiter is refused: a
    brace or quote that closes it early, or a whole ``{...}`` or ``'...'`` in place of a bare
    expression. On xyce a bare expression ends at a blank, so new text with one is refused there
    (decision 0032 item 2).
    """
    element = _element(netlist, designator, scope, in_definition)
    formula = _expression_of(element, designator)
    comment = _comment_inside(element, formula.span)
    if comment is not None:
        raise _refuse_over_comment(netlist, comment, f"the expression of `{designator}`")
    if (
        _BARE_ENDS_AT_BLANK[netlist.dialect]
        and not formula.delimiter
        and any(blank in text for blank in " \t")
    ):
        raise EditError(
            f"`{text}` holds a blank, but the expression of `{designator}` is written without "
            f"braces or quotes, and {netlist.dialect.display_name} ends such an expression at the "
            "first blank; write it without blanks, or put the expression in braces by hand first"
        )
    replacement = f"{formula.delimiter}{text}{_CLOSING[formula.delimiter]}"
    slot = SlotCheck((Formula,), "an expression", delimiter=formula.delimiter)
    return [Edit(formula.span, replacement, f"set_expression {designator}", (slot,))]


def _expression_of(element: Component, designator: str) -> Formula:
    if isinstance(element, BehavioralSource | ExpressionSwitch):
        return element.expression
    if isinstance(element, ControlledSource):
        if element.expression is None:
            if element.value is None:
                raise EditError(
                    f"`{designator}` ({element.form}) reads its control nodes and has no "
                    f"expression; use {use_instead(element)}"
                )
            raise EditError(f"`{designator}` has a gain, not an expression; use set_value")
        return element.expression
    if isinstance(element, Capacitor) and element.charge is not None:
        return element.charge
    if isinstance(element, Inductor) and element.flux is not None:
        return element.flux
    if isinstance(element, _TWO_TERMINAL) and isinstance(element.value, Formula):
        return element.value
    if isinstance(element, _TWO_TERMINAL):
        raise EditError(
            f"`{designator}` has no expression: its value is not a formula; use set_formula"
        )
    raise EditError(f"`{designator}` is {_a_kind(element)} line and has no expression")
