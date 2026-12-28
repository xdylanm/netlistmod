"""The edits that give a netlist read in non-strict mode its strict form (``Netlist.to_strict``).

The forms come from :func:`~netlistmod.document.non_strict.non_strict_forms`, which the
``NON_STRICT_SYNTAX`` diagnostics use too.
"""

from __future__ import annotations

from itertools import chain

from netlistmod.document.document import Netlist
from netlistmod.document.non_strict import NonStrictForm, non_strict_forms
from netlistmod.edit import conventions
from netlistmod.edit.plan import Edit, EditPlan, SlotCheck
from netlistmod.errors import EditError
from netlistmod.model.nodes import End
from netlistmod.source import Span

_REASON = "to_strict"


def strict_plan(netlist: Netlist) -> EditPlan:
    """The plan that rewrites every non-strict form of ``netlist``; ``EditError`` with every
    line whose form has no strict form, and then nothing is changed."""
    edits: list[Edit] = []
    refused: list[str] = []
    parts = (netlist._index, *netlist._index.sections)
    for form in chain.from_iterable(non_strict_forms(part, netlist.source) for part in parts):
        written = _strict_edits(netlist, form)
        if isinstance(written, str):
            line, _ = netlist.source.position(form.span.start)
            refused.append(f"line {line}: {written}")
        else:
            edits.extend(written)
    if refused:
        raise EditError(f"the {netlist._mode.noun} has no strict form: " + "; ".join(refused))
    return EditPlan(edits)


def _strict_edits(netlist: Netlist, form: NonStrictForm) -> list[Edit] | str:
    """The edits that rewrite one form, or why it has no strict form (no form of this release)."""
    if form.kind == "missing_end":
        end = len(netlist.text)
        text = conventions.END_KEYWORD + conventions.terminator_before(netlist.source, end)
        slot = SlotCheck((End,), "the `.end` line")
        return [Edit(Span(end, end), text, _REASON, (slot,), own_line=True)]
    if form.kind == "model_flag":
        return (
            f"the flag `noiseless` of model `{form.model}` is not strict syntax; "
            f'remove_model_param("{form.model}", "noiseless") removes it'
        )
    spec = form.spec
    assert spec is not None
    first, last = spec.args[0].span.start, spec.args[-1].span.end
    # The `(` takes the place of plain blanks after the name (`SIN(0 1 1k)`); across a comment
    # or a continuation nothing is removed.
    blanks = not netlist.text[spec.name_span.end : first].strip(" \t")
    opening = Span(spec.name_span.end if blanks else first, first)
    return [Edit(opening, "(", _REASON), Edit(Span(last, last), ")", _REASON)]
