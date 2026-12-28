"""Where an added line goes (architecture §7.2, decision 0007 item 6).

A :class:`Placement` resolves to a zero-width insertion point at a physical-line boundary of
the netlist it is applied to. Placements never resolve after ``.end``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar, Literal

from netlistmod.document import Line, Lines, ScopePath
from netlistmod.document.document import Document
from netlistmod.edit._ops_common import section_hint
from netlistmod.errors import EditError
from netlistmod.model.nodes import End, ParamStatement, SubcktDefinition, Title

PlacementKind = Literal["after_title", "after_last_param", "before_end", "before", "after"]

_FIXED_KINDS = frozenset({"after_title", "after_last_param", "before_end"})
_ANCHORED_KINDS = frozenset({"before", "after"})


@dataclass(frozen=True, slots=True, eq=False)
class Placement:
    """An insertion strategy: one of the constants, or ``before(line)`` / ``after(line)``.

    - ``AFTER_TITLE``: right after the title line. A library has no title: the start of the file.
    - ``AFTER_LAST_PARAM``: after the last top-level ``.param`` line, or after the title when
      there is none. In a subcircuit definition: after the body's last ``.param``, or at the
      start of the body.
    - ``BEFORE_END``: right before the ``.end`` line, or the end of the file when there is none
      (non-strict mode, or a library).
    In a section of a library, the first is the start of the section, right after its ``.lib``
    line, and the last its end, right before its ``.endl`` line.

    - ``before(line)`` / ``after(line)``: next to a line of the netlist being edited (a line
      from another netlist is an ``EditError``).
    """

    kind: PlacementKind
    anchor: Line | None = None

    AFTER_TITLE: ClassVar[Placement]
    AFTER_LAST_PARAM: ClassVar[Placement]
    BEFORE_END: ClassVar[Placement]

    def __post_init__(self) -> None:
        """Refuse an unknown kind, an anchored kind without a line and a fixed kind with one."""
        if self.kind in _ANCHORED_KINDS:
            if not isinstance(self.anchor, Line):
                raise ValueError(
                    f"Placement({self.kind!r}) needs an anchor line; write "
                    f"Placement.{self.kind}(line) with a Line of the netlist being edited"
                )
        elif self.kind in _FIXED_KINDS:
            if self.anchor is not None:
                raise ValueError(
                    f"Placement({self.kind!r}) takes no anchor line; use "
                    f"Placement.{self.kind.upper()}"
                )
        else:
            raise ValueError(
                f"unknown placement kind {self.kind!r}; use Placement.AFTER_TITLE, "
                "Placement.AFTER_LAST_PARAM, Placement.BEFORE_END, Placement.before(line) or "
                "Placement.after(line)"
            )

    @classmethod
    def before(cls, line: Line) -> Placement:
        """Insert right before ``line`` (at the start of its first physical line)."""
        return cls("before", line)

    @classmethod
    def after(cls, line: Line) -> Placement:
        """Insert right after ``line`` (after its terminator)."""
        return cls("after", line)

    def __repr__(self) -> str:
        """Show the kind and, for an anchor, its physical line."""
        if self.anchor is None:
            return f"Placement.{self.kind.upper()}"
        return f"Placement.{self.kind}(line {self.anchor.first_line})"


Placement.AFTER_TITLE = Placement("after_title")
Placement.AFTER_LAST_PARAM = Placement("after_last_param")
Placement.BEFORE_END = Placement("before_end")


def insertion_point(placement: Placement, netlist: Document, scope: ScopePath = ()) -> int:
    """Resolve ``placement`` to an offset in ``netlist``'s text for a line of ``scope``.

    Directives and ``.include`` lines go to the top level (``scope=()``); a ``.param`` may go
    into a definition's body, where only ``AFTER_LAST_PARAM`` and anchors of that body apply.
    """
    if scope:
        definition_scope = netlist.scope(scope)
        definition = definition_scope.definition
        assert definition is not None
        return _in_body(placement, definition, definition_scope.lines, scope)
    lines, bounds = netlist.lines, netlist._bounds
    first = _after_title(lines) if bounds is None else bounds.start
    if placement.kind == "after_title":
        return first
    if placement.kind == "after_last_param":
        params = lines.find_all(ParamStatement)
        return params[-1].span.end if params else first
    if placement.kind == "before_end":
        if bounds is not None:
            return bounds.end
        end = lines.find(End)
        # Non-strict mode reads a netlist without `.end`, which ends with its text.
        return end.span.start if end is not None else len(netlist.source.text)
    anchor = _top_level_anchor(placement, netlist)
    if placement.kind == "before":
        if isinstance(anchor.item, Title):
            raise EditError("cannot insert before the title: the first line is always the title")
        return anchor.span.start
    if isinstance(anchor.item, End):
        raise EditError(f"cannot insert after `.end`: the {netlist._mode.noun} ends there")
    return anchor.span.end


def _in_body(
    placement: Placement, definition: SubcktDefinition, body: Lines, scope: ScopePath
) -> int:
    if placement.kind == "after_last_param":
        params = body.find_all(ParamStatement)
        return params[-1].span.end if params else definition.header_span.end
    if placement.anchor is None:
        raise EditError(
            f"{placement!r} does not apply inside subcircuit `{definition.name}`; use "
            "AFTER_LAST_PARAM or a line of its body"
        )
    anchor = _anchor(placement, body, f"the body of subcircuit `{definition.name}`")
    return anchor.span.start if placement.kind == "before" else anchor.span.end


def _top_level_anchor(placement: Placement, netlist: Document) -> Line:
    anchor = placement.anchor
    assert anchor is not None
    if anchor.scope and any(line is anchor for line in netlist.lines.walk()):
        raise EditError(
            f"the anchor line (line {anchor.first_line}) is inside "
            f"{netlist.scope(anchor.scope).describe()}, and directives and other top-level lines "
            "go to the top level; use a line of the top level"
        )
    where = f"the {netlist._index.root.describe()}"
    return _anchor(placement, netlist.lines, where, section_hint(netlist, anchor))


def _anchor(placement: Placement, lines: Lines, where: str, part_hint: str = "") -> Line:
    anchor = placement.anchor
    assert anchor is not None
    if not any(line is anchor for line in lines):
        raise EditError(
            f"the anchor line (line {anchor.first_line}) is not a line of {where} of this "
            "netlist; look the line up again in the netlist being edited" + part_hint
        )
    return anchor


def _after_title(lines: Lines) -> int:
    """The end of the title line, or the start of a library, which has none."""
    first = lines[0] if len(lines) else None
    return first.span.end if first is not None and isinstance(first.item, Title) else 0
