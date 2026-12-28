"""Statement operations: ``.param`` lines and ``.model`` lines and their parameters (decisions
0007 item 7 and 0040)."""

from __future__ import annotations

from collections.abc import Callable, Mapping

from netlistmod.dialects import _XYCE, Dialect
from netlistmod.document import Scope, ScopePath
from netlistmod.document.document import Document
from netlistmod.document.index import (
    _FIRST_PARAM_WINS,
    model_binning,
    model_set,
)
from netlistmod.edit import conventions
from netlistmod.edit._ops_common import (
    _VALUE,
    _comment_inside,
    _insert,
    _refuse_over_comment,
    held_in_sections,
    resolve_scope,
)
from netlistmod.edit._ops_directives import classify_text
from netlistmod.edit._ops_elements import _assign
from netlistmod.edit._ops_remove import _removal_edits
from netlistmod.edit.placement import Placement, insertion_point
from netlistmod.edit.plan import Edit, SlotCheck
from netlistmod.errors import EditError, ParseError, UnsupportedConstruct
from netlistmod.model.nodes import (
    ModelStatement,
    Mosfet,
    ParamStatement,
)
from netlistmod.model.transform import parse_as
from netlistmod.model.values import (
    ParamAssignment,
    ValueList,
)
from netlistmod.model.xyce_values import ModelValues, model_values
from netlistmod.source import SourceText, Span

# The table of a dialect's `.MODEL` parameters whose value need not be a number, by model type
# (decision 0033 items 8 and 9); None on a dialect without one.
_MODEL_VALUES: dict[Dialect, Callable[[str], ModelValues | None] | None] = {
    Dialect.NGSPICE: None,
    Dialect.LTSPICE: None,
    _XYCE: model_values,
}


def set_param_statement(
    netlist: Document,
    name: str,
    value: str,
    *,
    scope: ScopePath = (),
    in_definition: bool = False,
    placement: Placement | None = None,
) -> list[Edit]:
    """Upsert a parameter (decision 0007 item 7): replace the effective assignment of ``name``
    in ``scope`` (defaults count), or add a ``.param`` line by placement.

    On xyce the effective assignment is the first (a ``.PARAM`` before a ``.GLOBAL_PARAM`` of the
    same name), and a name that a visible ``.FUNC`` or ``.PARAM`` function defines is refused:
    functions are not edited by the library."""
    found = resolve_scope(netlist, scope, in_definition)
    reason = f"params.set {name}"
    key = found.fold(name)
    function = next((where for where in found.chain() if key in where.functions), None)
    if function is not None:
        raise EditError(
            f"params.set: `{name}` is a function defined in {function.describe()}, not a "
            "parameter; the library does not edit functions, so edit its line by hand"
        )
    assignments = found.params.get(key)
    if assignments:
        effective = assignments[0] if _FIRST_PARAM_WINS[netlist.dialect] else assignments[-1]
        return [Edit(effective.value.span, value, reason, (_VALUE,))]
    holders = [part.root for part in netlist._index.sections if key in part.root.params]
    if holders and not found.path:
        # ngspice and LTspice would not read the new line, and on Xyce it would win or lose
        # against the section's by its place in the file.
        names = ", ".join(root.describe() for root in holders)
        raise EditError(
            f"params.set: `{name}` is not defined at the {found.describe()}, but in {names}; "
            "library.section() edits it there"
        )
    point = insertion_point(placement or Placement.AFTER_LAST_PARAM, netlist, found.path)
    terminator = conventions.terminator_before(netlist.source, point)
    text = conventions.param_line(name, value, terminator)
    start = len(conventions.PARAM_KEYWORD) + len(conventions.FIELD_SEPARATOR)
    end = len(text) - len(terminator)
    slots = (
        SlotCheck((ParamStatement,), "one `.param` line"),
        SlotCheck((ParamAssignment,), "a parameter assignment", start, end),
        SlotCheck(_VALUE.kinds, "a parameter value", end - len(value), end),
    )
    return [Edit(Span(point, point), text, reason, slots, own_line=True)]


def set_model_param(
    netlist: Document,
    model: str,
    name: str,
    value: str,
    *,
    scope: ScopePath = (),
    in_definition: bool = False,
) -> list[Edit]:
    """Set or add a parameter of the ``.model`` named ``model`` defined in ``scope``.

    A CPL list with a comment inside it (over ``+`` lines) is set value for value when ``value``
    holds as many values, so the comment stays; another count is refused (review R3, after
    decision 0017 item 6). On xyce a path parameter's value with a blank must come in double
    quotes, or it is refused (X-M6 R1)."""
    found = resolve_scope(netlist, scope, in_definition)
    definitions = found.models.get(found.fold(model))
    if not definitions:
        _refuse_bin_set(
            netlist, found, model, "set the parameter on the bin it belongs to, by its full name"
        )
        raise EditError(
            f"no model `{model}` in {found.describe()}"
            + held_in_sections(netlist, found.path, lambda other: other.fold(model) in other.models)
        )
    statement = definitions[0]  # ngspice uses the first definition (decision 0006)
    _refuse_blank_path(netlist.dialect, statement.model_type, name, value)
    reason = f"set_model_param {model} {name}"
    matches = [param for param in statement.params if found.fold(param.name) == found.fold(name)]
    if len(matches) == 1 and isinstance(matches[0].value, ValueList):
        old = matches[0].value
        comment = _comment_inside(statement, old.span)
        if comment is not None:
            new = _list_values(netlist, statement.model_type, matches[0].name, value, reason)
            if len(new) != len(old.values):
                raise _refuse_over_comment(
                    netlist,
                    comment,
                    f"`{matches[0].name}=` of model `{model}` has {len(old.values)} values, not "
                    f"{len(new)}, and",
                )
            return [
                Edit(was.span, text, reason, (_VALUE,))
                for was, text in zip(old.values, new, strict=True)
            ]
    if statement.params:
        after = statement.params[-1].span.end  # inside the parentheses, if any
        return _assign(statement.params, statement, name, value, reason, after, folded=found.fold)
    if statement.flags:
        # Only a flag, `(pchan)` or `vdmos pchan`: the parameter goes after the last one.
        after = statement.flags[-1].span.end
        return _assign((), statement, name, value, reason, after, folded=found.fold)
    if statement.open_paren_span is not None:
        # Empty parentheses: `d()` -> `d(n=1.5)`, right after the `(` token.
        text = conventions.assignment(name, value)
        check = SlotCheck((ParamAssignment,), "a parameter")
        return [_insert(statement.open_paren_span.end, text, reason, check, 0)]
    # `.model dm d` -> `.model dm d n=1.5`.
    point = statement.model_type_span.end
    return _assign((), statement, name, value, reason, point, folded=found.fold)


def _refuse_blank_path(dialect: Dialect, model_type: str, name: str, value: str) -> None:
    """Refuse a path with a blank, not in double quotes, as the value of a path parameter
    (decision 0033 items 8 and 9: a bare path holds no blank). The value is written as given and
    never quoted for the caller (P11); X-M6 R1."""
    table_of = _MODEL_VALUES[dialect]
    table = table_of(model_type) if table_of is not None else None
    if table is None or table.kinds.get(name.lower()) != "path":
        return
    if value.startswith('"') or not any(blank in value.strip() for blank in " \t"):
        return
    raise EditError(
        f"`{value}` for `{name}=` of a {model_type} model: a path with a blank is written in "
        f'double quotes; pass `"{value.strip()}"` (the value is written as given)'
    )


def _refuse_bin_set(netlist: Document, scope: Scope, model: str, remedy: str) -> None:
    """Refuse the name of an xyce set of bins (``nch`` for ``nch.1``, ``nch.2``): it names no
    one model, so the caller names the bin (decision 0031 item 9). ``remedy`` ends the
    message with what to do instead."""
    bins = model_set(scope, model, Mosfet, binning=model_binning(netlist.scope()))
    if bins:
        listed = ", ".join(f"`{entry.name}`" for entry in bins)
        raise EditError(
            f"`{model}` names a set of binned models ({listed}), not one model; {remedy}"
        )


def _list_values(
    netlist: Document, model_type: str, name: str, value: str, reason: str
) -> list[str]:
    """The values of ``value`` as the grammar reads them in ``name=`` of a ``model_type`` model:
    a one-line probe is parsed, so the edit never scans the text itself (P13).

    The probe must read the whole of ``value`` as that one parameter's value, and nothing else:
    one parameter, no flag, no comment, and a value whose span covers all of ``value``. Otherwise
    the ``EditError`` is the one the whole-list edit gets from verification, so a value is
    accepted or refused the same way whether or not the list holds a comment (review R4).
    """
    newline = conventions.DEFAULT_TERMINATOR
    head = f"{conventions.PROBE_LINE}{newline}.model probe {model_type} {name}="
    probe = SourceText(f"{head}{value}{newline}.end{newline}")
    try:
        items = parse_as(probe, netlist._mode).items
    except (ParseError, UnsupportedConstruct) as error:
        raise EditError(f"`{name}={value}` does not parse as a list of values: {error}") from error
    statement = next(item for item in items if isinstance(item, ModelStatement))
    parsed = statement.params[0].value if len(statement.params) == 1 else None
    whole = Span(len(head), len(head) + len(value))
    if parsed is None or statement.flags or statement.trailing_comments or parsed.span != whole:
        raise EditError(
            f"{reason}: `{value}` does not re-parse as {_VALUE.description}; the text would "
            "change more than the intended slot"
        )
    values = parsed.values if isinstance(parsed, ValueList) else (parsed,)
    return [probe.text[v.span.start : v.span.end] for v in values]


def remove_param_statement(
    netlist: Document, name: str, *, scope: ScopePath = (), in_definition: bool = False
) -> list[Edit]:
    """Remove the ``.param`` assignment of ``name`` in ``scope`` (on xyce also a
    ``.GLOBAL_PARAM`` one), and the whole statement when nothing else is on it (decision 0040
    item 3). ``EditError`` for an unknown name, a name assigned more than once, a ``.subckt``
    default and a function."""
    found = resolve_scope(netlist, scope, in_definition)
    reason = f"remove_param_statement {name}"
    key = found.fold(name)
    if key in found.functions:
        raise EditError(
            f"{reason}: `{name}` is a function defined in {found.describe()}, not a parameter; "
            "the library does not edit functions, so edit its line by hand"
        )
    assignments = found.params.get(key)
    if not assignments:
        raise EditError(
            f"no parameter `{name}` in {found.describe()}"
            + held_in_sections(netlist, found.path, lambda other: other.fold(name) in other.params)
        )
    if len(assignments) > 1:
        raise EditError(
            f"{reason}: parameter `{name}` is defined {len(assignments)} times in "
            f"{found.describe()}; the edit has no single target"
        )
    target = assignments[0]
    if found.definition is not None and any(p is target for p in found.definition.params):
        raise EditError(
            f"`{name}` is a default on the `.subckt` line of {found.describe()}, not a `.param` "
            "line; params.set changes its value"
        )
    statement = next(
        line.item
        for line in found.lines.find_all(ParamStatement)
        if isinstance(line.item, ParamStatement)
        and any(entry is target for entry in line.item.assignments)
    )
    # A statement that would be left without an assignment or a function is removed whole.
    if len(statement.assignments) == 1 and not statement.functions:
        return [Edit(statement.span, "", reason)]
    return _removal_edits(netlist, statement, target, reason)


def add_model_statement(
    netlist: Document,
    name: str,
    model_type: str,
    params: Mapping[str, str] | None = None,
    *,
    scope: ScopePath = (),
    in_definition: bool = False,
    placement: Placement | None = None,
) -> list[Edit]:
    """Add ``.model name type(p=v …)`` to ``scope`` (decision 0040 item 4): after its last
    ``.model``, else before its ``.end`` or ``.ends``, unless ``placement`` says where.

    Each argument must re-parse as exactly the field given, so none can add a second one; the
    type and the parameters are not validated. ``EditError`` otherwise, and for a name the
    scope already defines."""
    found = resolve_scope(netlist, scope, in_definition)
    what = "add_model_statement"
    given = dict(params or {})
    text = conventions.model_line(
        name, model_type, [conventions.assignment(key, value) for key, value in given.items()]
    )
    item = classify_text(netlist, (text,), what)
    lead = len(conventions.PROBE_LINE) + len(conventions.DEFAULT_TERMINATOR)  # classify_text's
    if (
        not isinstance(item, ModelStatement)
        or item.name != name
        or item.model_type != model_type
        or item.flags
        or item.trailing_comments
        or [entry.name for entry in item.params] != list(given)
        or [
            text[entry.value.span.start - lead : entry.value.span.end - lead]
            for entry in item.params
        ]
        != list(given.values())
    ):
        raise EditError(
            f"{what}: `{text}` does not re-parse as model `{name}` of type `{model_type}` with "
            "the parameters given; pass a name, a type and each value as one field"
        )
    if found.fold(name) in found.models:
        raise EditError(
            f"{what}: model `{name}` is already defined in {found.describe()}; "
            "set_model_param edits it and remove_model_statement removes it"
        )
    if placement is None:
        models = found.lines.find_all(ModelStatement)
        if models:
            point = models[-1].span.end
        elif found.definition is not None:
            point = found.definition.ends.span.start
        else:
            point = insertion_point(Placement.BEFORE_END, netlist)
    else:
        point = insertion_point(placement, netlist, found.path)
    terminator = conventions.terminator_before(netlist.source, point)
    slot = SlotCheck((ModelStatement,), "one `.model` line")
    return [Edit(Span(point, point), text + terminator, f"{what} {name}", (slot,), own_line=True)]


def remove_model_statement(
    netlist: Document, name: str, *, scope: ScopePath = (), in_definition: bool = False
) -> list[Edit]:
    """Remove the ``.model`` statement that defines ``name`` in ``scope``, with its ``+`` lines
    and comments (decision 0040 item 5). ``EditError`` for an unknown name, a name defined
    twice in the scope and the name of an xyce set of bins."""
    found = resolve_scope(netlist, scope, in_definition)
    definitions = found.models.get(found.fold(name))
    if not definitions:
        _refuse_bin_set(netlist, found, name, "remove each bin by its full name")
        raise EditError(
            f"no model `{name}` in {found.describe()}"
            + held_in_sections(netlist, found.path, lambda other: other.fold(name) in other.models)
        )
    reason = f"remove_model_statement {name}"
    if len(definitions) > 1:
        raise EditError(
            f"{reason}: model `{name}` is defined {len(definitions)} times in "
            f"{found.describe()}; the edit has no single target"
        )
    return [Edit(definitions[0].span, "", reason)]
