"""Write-time verification (architecture §7.6, decision 0007 item 8).

Every plan is applied and verified in five steps, and a failure raises before anything is
returned or written:

1. the splice (§7.5 rules, :func:`~netlistmod.edit.plan.apply_edits`), and a check that no
   edit cuts into an opaque item of the original (``.control`` and ``.if`` blocks,
   ``.include`` and ``.lib`` statements): such an item is added, removed or replaced whole,
   never edited (§7.3; ``TopologyViolation``). The signature does not cover opaque content, so
   without this a plan could edit inside a block unnoticed. It runs before the re-parse, so a
   cut block is reported as such even when the remains do not parse;
2. a re-parse with the same dialect and ``rkm`` (a failure is an ``EditError`` carrying the
   ``ParseError``);
3. the topology signature compared with the one taken when the original file was loaded
   (``TopologyViolation``, naming the first differing entry);
4. a check that every character outside the edited spans is unchanged (always on);
5. the slot check: each :class:`~netlistmod.edit.plan.SlotCheck` of an edit names a part of
   its text that must re-parse as a node of the expected kind with exactly that span.

The re-parse makes the verifier independent of the splice logic (§3).
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import fields, is_dataclass
from typing import TypeVar

from netlistmod.dialects import _XYCE
from netlistmod.document import TopologySignature, TopologyView
from netlistmod.document.document import Netlist
from netlistmod.document.index import Index
from netlistmod.edit.plan import Edit, EditPlan, apply_edits, end_last_line
from netlistmod.errors import EditError, ParseError, TopologyViolation, UnsupportedConstruct
from netlistmod.grammar.mode import ReadMode
from netlistmod.model.nodes import (
    GlobalParamStatement,
    LibSection,
    OpaqueBlock,
    OpaqueStatement,
    ParseResult,
)
from netlistmod.model.transform import parse_as
from netlistmod.source import SourceText, Span

_N = TypeVar("_N", bound=Netlist)


def apply_plan(
    source: SourceText,
    original: ParseResult,
    plan: EditPlan,
    *,
    mode: ReadMode,
    baseline: TopologySignature,
    build: Callable[[SourceText, ParseResult], _N],
    sections: tuple[Index, ...] = (),
) -> _N:
    """Apply ``plan`` to ``source`` (whose parse is ``original``), verify the result and return
    it built by ``build``. ``sections`` are those of the library that ``original`` is."""
    plan = end_last_line(source, plan)
    text = apply_edits(source.text, plan)
    check_opaque(source.text, original, plan)
    edited = source.with_text(text)
    try:
        result = parse_as(edited, mode)
    except (ParseError, UnsupportedConstruct) as error:
        reasons = "; ".join(sorted({edit.reason for edit in plan if edit.reason}))
        context = f" ({reasons})" if reasons else ""
        hint = ""
        if (
            len(
                {
                    edit.reason
                    for edit in plan
                    if edit.reason.startswith(("remove_param", "remove_model_param"))
                }
            )
            > 1
        ):
            # `params:,` is one such: each removal of a batch is computed on the unedited line.
            hint = "\nIf the removals were in one batch, use a separate call for each removal."
        raise EditError(f"the edited {mode.noun} does not parse{context}: {error}{hint}") from error
    netlist = build(edited, result)
    check_signature(baseline, netlist.signature())
    check_sections(sections, netlist._index.sections, plan)
    if mode.dialect is _XYCE:
        check_shadowed(sections, netlist._index, plan, source.text, edited)
    check_outside(source.text, text, plan)
    check_slots(text, result, plan)
    return netlist


def check_signature(baseline: TopologySignature, signature: TopologySignature) -> None:
    """``TopologyViolation`` unless ``signature`` equals the load ``baseline`` (§7.7)."""
    if signature == baseline:
        return
    for position, (expected, found) in enumerate(zip(baseline.entries, signature.entries)):
        if expected != found:
            raise TopologyViolation(
                f"the edit changes the topology at signature entry {position}: expected "
                f"{expected!r}, found {found!r}; nothing was written"
            )
    count, new_count = len(baseline.entries), len(signature.entries)
    extra = signature.entries[count] if new_count > count else baseline.entries[new_count]
    change = "adds" if new_count > count else "removes"
    raise TopologyViolation(
        f"the edit {change} topology: signature entry {min(count, new_count)} {extra!r}; "
        "nothing was written"
    )


def check_sections(before: tuple[Index, ...], after: tuple[Index, ...], plan: EditPlan) -> None:
    """``TopologyViolation`` unless each section of a library that no edit covers whole is still
    there, with its name and topology, and every other section comes whole from an edit's text.

    A section is added, replaced or removed as one item, whatever it holds."""
    found = {part.section.span.start: part for part in after if part.section is not None}
    for part in before:
        section = part.section
        assert section is not None
        if any(
            edit.span.start <= section.span.start and section.span.end <= edit.span.end
            for edit in plan
        ):
            continue
        start = section.span.start + sum(
            len(edit.text) - edit.span.length
            for edit in plan
            if edit.span.end <= section.span.start
        )
        kept = found.pop(start, None)
        if kept is None or kept.section is None or kept.section.name != section.name:
            raise TopologyViolation(
                f"the edit breaks up section `{section.name}`; nothing was written"
            )
        check_signature(TopologyView(part).signature(), TopologyView(kept).signature())
    shift = 0
    for edit in plan.ordered():
        start = edit.span.start + shift
        for at, part in list(found.items()):
            assert part.section is not None
            if start <= at and part.section.span.end <= start + len(edit.text):
                del found[at]
        shift += len(edit.text) - edit.span.length
    for part in found.values():
        assert part.section is not None
        raise TopologyViolation(
            f"the edit makes section `{part.section.name}` of lines that were not one; "
            "nothing was written"
        )


def check_shadowed(
    before: tuple[Index, ...], after: Index, plan: EditPlan, was: str, now: SourceText
) -> None:
    """``EditError`` if ``plan`` writes a parameter into a section of a xyce library that Xyce
    would not read, since it reads a definition outside the sections in its place (decision 0044
    item 12): a ``.param`` there before the section, or for a ``.global_param`` of the section a
    ``.param`` anywhere outside or a ``.global_param`` before it. ``before`` are the sections of
    the unedited library, whose text is ``was``; ``after`` is the edited one, of the source
    ``now``."""
    written = _written(plan)
    outside = _global_assignments(after)
    old = {part.section.name: part for part in before if part.section is not None}
    for part in after.sections:
        section = part.section
        assert section is not None
        own = _global_assignments(part)
        for name, assignments in part.root.params.items():
            new = assignments[0]
            if not any(start <= new.value.span.start < end for start, end in written):
                continue
            if _same_assignment(old.get(section.name), name, part, own, was, now.text):
                continue
            is_global = id(new) in own
            for other in after.root.params.get(name, ()):
                earlier = other.value.span.start < section.span.start
                if id(other) in outside and not (is_global and earlier):
                    continue
                if id(other) not in outside and not (is_global or earlier):
                    continue
                line = now.position(other.value.span.start)[0]
                raise EditError(
                    f"section `{section.name}`: the edit of `{new.name}` would have no effect: "
                    f"Xyce reads the definition outside the sections, on line {line}, in its "
                    f"place; library.params.set({new.name!r}, ...) sets that one; nothing was "
                    "written"
                )


def _written(plan: EditPlan) -> list[tuple[int, int]]:
    """Where the text of each edit of ``plan`` stands in the edited text."""
    spans, shift = [], 0
    for edit in plan.ordered():
        start = edit.span.start + shift
        spans.append((start, start + len(edit.text)))
        shift += len(edit.text) - (edit.span.end - edit.span.start)
    return spans


def _global_assignments(index: Index) -> set[int]:
    """The identities of the assignments of the ``.global_param`` lines of ``index``."""
    return {
        id(assignment)
        for line in index.lines
        if isinstance(line.item, GlobalParamStatement)
        for assignment in line.item.assignments
    }


def _same_assignment(
    old: Index | None, name: str, new: Index, new_global: set[int], was: str, now: str
) -> bool:
    """Whether ``name`` had the same first definition, keyword and value, before the edit."""
    if old is None or name not in old.root.params:
        return False
    first, second = old.root.params[name][0], new.root.params[name][0]
    return was[first.value.span.start : first.value.span.end] == now[
        second.value.span.start : second.value.span.end
    ] and (id(first) in _global_assignments(old)) == (id(second) in new_global)


def check_opaque(original_text: str, original: ParseResult, plan: EditPlan) -> None:
    """``TopologyViolation`` if an edit cuts into an opaque item of the original text.

    A ``.control``, ``.if`` or ``.lib`` block or an ``.include``/``.lib`` statement is a black box
    (architecture §6.6, §7.3): an edit may leave it alone, remove or replace it whole, or insert
    next to it, but may not touch part of it (review round 1).
    """
    for node, span in _spanned(original.items):
        if isinstance(node, LibSection):
            _check_section_lines(original_text, node, plan)
        if not isinstance(node, OpaqueBlock | OpaqueStatement):
            continue
        for edit in plan:
            whole = edit.span.start <= span.start and span.end <= edit.span.end
            if edit.span.overlaps(span) and not whole:
                text = original_text[span.start : span.end].strip().splitlines()[0]
                raise TopologyViolation(
                    f"{edit.reason or 'an edit'} changes part of the opaque `.{node.kind}` item "
                    f"{text!r}; opaque items are added or removed whole, never edited "
                    "; nothing was written"
                )


def _check_section_lines(original_text: str, section: LibSection, plan: EditPlan) -> None:
    """The ``.lib`` and ``.endl`` lines of a section are never edited alone."""
    for edit in plan:
        whole = edit.span.start <= section.span.start and section.span.end <= edit.span.end
        for line in (section.header_span, section.end_span):
            if edit.span.overlaps(line) and not whole:
                text = original_text[line.start : line.end].strip().splitlines()[0]
                raise TopologyViolation(
                    f"{edit.reason or 'an edit'} changes the line {text!r} of section "
                    f"`{section.name}`; a section is added, replaced or removed whole; nothing "
                    "was written"
                )


def check_outside(original: str, text: str, plan: EditPlan) -> None:
    """``TopologyViolation`` unless every character outside the edited spans is unchanged.

    The positions are recomputed from the plan, independently of the splice.
    """
    shift = 0
    previous = 0
    for edit in plan.ordered():
        _same(original, text, previous, edit.span.start, shift)
        shift += len(edit.text) - edit.span.length
        previous = edit.span.end
    _same(original, text, previous, len(original), shift)
    if len(text) != len(original) + shift:
        raise TopologyViolation("the edited text has an unexpected length; nothing was written")


def _same(original: str, text: str, start: int, end: int, shift: int) -> None:
    if original[start:end] != text[start + shift : end + shift]:
        raise TopologyViolation(
            f"text outside the edited spans changed in [{start}, {end}) of the original; "
            "nothing was written"
        )


def check_slots(text: str, result: ParseResult, plan: EditPlan) -> None:
    """``EditError`` unless each slot of each edit re-parses as a node of its kind."""
    nodes: dict[Span, list[object]] = {}
    for node, span in _spanned(result.items):
        nodes.setdefault(span, []).append(node)
    shift = 0
    for edit in plan.ordered():
        start = edit.span.start + shift
        for slot in edit.slots:
            end = len(edit.text) if slot.end is None else slot.end
            span = Span(start + slot.start, start + end)
            found = [node for node in nodes.get(span, ()) if isinstance(node, slot.kinds)]
            written = text[span.start : span.end]
            if not found:
                raise EditError(_slot_message(edit, written, slot.description))
            if slot.delimiter is not None and all(
                getattr(node, "delimiter", None) != slot.delimiter for node in found
            ):
                raise EditError(_delimiter_message(edit, written, slot.delimiter))
        shift += len(edit.text) - edit.span.length


def _slot_message(edit: Edit, written: str, description: str) -> str:
    reason = f"{edit.reason}: " if edit.reason else ""
    return (
        f"{reason}`{written}` does not re-parse as {description}; the text would change more "
        "than the intended slot"
    )


def _delimiter_message(edit: Edit, written: str, delimiter: str) -> str:
    reason = f"{edit.reason}: " if edit.reason else ""
    if delimiter:
        why = f"the new text closes the `{delimiter}` early, so the expression would end there"
    else:
        why = (
            "the new text is a whole `{...}` or `'...'`, which would make the bare expression a "
            "delimited one"
        )
    return f"{reason}`{written}` does not keep the expression's delimiter: {why}"


def _spanned(node: object) -> Iterator[tuple[object, Span]]:
    """Every node with a ``span`` field inside ``node``, depth first."""
    if isinstance(node, tuple):
        for element in node:
            yield from _spanned(element)
    elif is_dataclass(node) and not isinstance(node, type | Span):
        span = getattr(node, "span", None)
        if isinstance(span, Span):
            yield node, span
        for field in fields(node):
            yield from _spanned(getattr(node, field.name))
