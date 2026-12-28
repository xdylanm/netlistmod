"""The base of the transformer's rule mixins (architecture P13 (b))."""

from __future__ import annotations

import string
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from lark import Token

from netlistmod.dialects import Dialect
from netlistmod.errors import ParseError, UnsupportedConstruct
from netlistmod.model._tree import (
    _BARE_FORMULA,
    _EMBEDDED,
    _FORMULA_DELIMITERS,
    _MODEL_BARE,
    _RKM_SOLVER_MISMATCH,
    _RKM_TERMINALS,
    _TEXT_VALUES,
    _comment_spans,
    _Element,
    _Field,
    _field_token,
    _Item,
    _span,
)
from netlistmod.model.nodes import LibSection, TopLevelItem
from netlistmod.model.values import (
    Formula,
    Identifier,
    NumericValue,
    Value,
)
from netlistmod.source import SourceText, Span

_NAME_CHARACTERS = frozenset(string.ascii_letters + string.digits + "_.")


def _first_reference(text: str) -> int | None:
    """Where a ``V(`` or ``I(`` starts in a formula, for LTspice's ``Laplace=`` and ``laplace=``:
    it stops on a voltage or current reference there ("Voltage reference not allowed here")."""
    for index, character in enumerate(text):
        if character not in "VvIi" or (index and text[index - 1] in _NAME_CHARACTERS):
            continue
        after = index + 1
        while after < len(text) and text[after] in " \t":
            after += 1
        if text[after : after + 1] == "(":
            return index
    return None


_SECTION_IN_SECTION = "a section cannot stand in another section; close the first one before it"
_SECTION_IN_SUBCKT = "a section cannot stand in a subcircuit definition (`.subckt` ... `.ends`)"


@dataclass(frozen=True, slots=True)
class _SectionLine:
    """The opening or closing line of a section: its name, if any, and where the line ends."""

    name: Identifier | None
    end: int


class _Rules:
    """The parse a rule mixin works on, and the helpers every family uses."""

    _source: SourceText
    _dialect: Dialect
    _rkm: bool

    def _source_fields(self, element: _Element) -> _Element:
        """A dialect's hook on a source line's fields before they are read: nothing here; xyce
        gathers its transient function (``XyceSourcesRules``), which only xyce.lark produces.
        Defined on the base so that a dialect's override wins whatever the mixin order."""
        return element

    def _refuse_references(self, formula: Formula, written: str) -> None:
        """Refuse a ``V(`` or ``I(`` in the transfer function ``written`` (``Laplace=`` or
        ``laplace=``), where LTspice stops (decision 0017 item 4)."""
        found = _first_reference(formula.text)
        if found is not None:
            raise self._error_at(
                formula.span.start + (1 if formula.delimiter else 0) + found,
                f"`{formula.text[found]}(` in a `{written}` formula: LTspice stops on a "
                'voltage or current reference there ("Voltage reference not allowed '
                'here"); the formula takes `s` and the parameters only',
            )

    def _comma_after(self, offset: int, comments: tuple[Span, ...]) -> int | None:
        """The comma that separates the field ending at ``offset`` from the next one, if any: past
        blanks, continuations and the line's ``comments``."""
        text = self._source.text
        ends = {comment.start: comment.end for comment in comments}
        while offset < len(text) and (offset in ends or text[offset] in " \t\r\n+\\"):
            offset = ends.get(offset, offset + 1)
        return offset if text.startswith(",", offset) else None

    def _refuse_commas_to_the_name(self, element: _Element, named: Span, what: str) -> None:
        """Refuse a comma between the fields of an ngspice line, from its first field through to
        just after the name at ``named``: ``what``, the model or subcircuit of an element line
        (decision 0037 item 1) or the name a ``.model`` or ``.subckt`` defines (item 4).

        ngspice 47 looks for that name in the line split at blanks, not at commas. Every rule of
        an element line with a model or subcircuit calls this.
        """
        if self._dialect is not Dialect.NGSPICE:
            return
        text = self._source.text
        ends = {comment.start: comment.end for comment in element.comments}
        offset = _span(element.designator).end
        while offset < named.start and text[offset] != ",":
            offset = ends.get(offset, offset + 1)
        found = offset if offset < named.start else self._comma_after(named.end, element.comments)
        if found is None:
            return
        place = "before" if found < named.start else "right after"
        raise self._error_at(
            found,
            f"a comma {place} {what} `{text[named.start : named.end]}`: ngspice looks for {what} "
            "in the line split at blanks, not at commas; write a blank instead",
        )

    def _field(self, children: list[Any], build: Callable[[Token], object]) -> _Field:
        if len(children) == 2 and isinstance(children[1], Token):
            # The common case: one separator, then the field token.
            return _Field(build(children[1]), ())
        comments = _comment_spans(children)
        inner = children[-1]
        if isinstance(inner, _Field):
            return _Field(inner.node, (*comments, *inner.comments))
        return _Field(build(_field_token(children)), comments)

    def _value(self, token: Token) -> Value:
        if token.type in _FORMULA_DELIMITERS:
            span = _span(token)
            # The grammar guarantees exactly one delimiter character at each end of the token.
            text = self._source.text[span.start + 1 : span.end - 1]
            return Formula(text, _FORMULA_DELIMITERS[token.type], span)
        if token.type == _BARE_FORMULA:
            return Formula(str(token), "", _span(token))
        if token.type in (_EMBEDDED, "FIELD_EMBEDDED"):
            return NumericValue(str(token), _span(token), "rkm")
        if token.type in _RKM_TERMINALS:
            return self._rkm_value(token)
        return NumericValue(str(token), _span(token))

    def _param_value(self, token: Token) -> Value | Identifier:
        """A parameter value; an LTspice bare word stays a name, never a formula (review R8)."""
        if token.type in _TEXT_VALUES:
            return Identifier(str(token), _span(token))
        if token.type == _MODEL_BARE:
            raise self._parse_error(
                token,
                f"`{token}`: LTspice reads a bare word in this `.model` parameter as a parameter "
                f"reference; write `{{{token}}}`. Only `mfg` and `type` take a bare word",
            )
        return self._value(token)

    def _rkm_value(self, token: Token) -> NumericValue:
        if token.type == "RKM_R_MILLI":
            raise self._parse_error(
                token,
                f"`{token}`: lowercase `m` is not an RKM code for a resistor; write `L` for "
                "milli (for example `4L7`) or use standard notation",
            )
        if not self._rkm:
            raise self._parse_error(
                token,
                f"`{token}` is RKM notation, which is accepted only with parse(..., rkm=True); "
                "ngspice reads it only in LT compatibility mode",
            )
        return NumericValue(str(token), _span(token), "rkm", token.type in _RKM_SOLVER_MISMATCH)

    def _parse_error(self, token: Token, reason: str) -> ParseError:
        return self._error_at(_span(token).start, reason)

    def _error_at(self, offset: int, reason: str) -> ParseError:
        source = self._source
        line, column = source.position(offset)
        return ParseError(line, column, source.excerpt(offset), (), reason)

    def _unsupported(self, token: Token, construct: str) -> UnsupportedConstruct:
        source = self._source
        offset = _span(token).start
        line, column = source.position(offset)
        return UnsupportedConstruct(construct, line, column, source.excerpt(offset))

    def _statement(self, children: list[Any]) -> tuple[str, str, tuple[Span, ...]]:
        name, rest = children[0], children[1]
        raw = self._source.text[name.start_pos : rest.text_end or name.end_pos]
        return str(name), raw, rest.comments

    def _section_item(
        self, name: Identifier, header_end: int, items: list[_Item], closed: _SectionLine
    ) -> _Item:
        def build(span: Span) -> LibSection:
            body: list[TopLevelItem] = []
            cursor = header_end
            for item in items:
                built = item.build(Span(cursor, item.end))
                if isinstance(built, LibSection):
                    raise self._error_at(built.name_span.start, _SECTION_IN_SECTION)
                body.append(built)
                cursor = item.end
            return LibSection(
                name=name.name,
                name_span=name.span,
                end_name=closed.name,
                body=tuple(body),
                header_span=Span(span.start, header_end),
                end_span=Span(cursor, closed.end),
                span=span,
            )

        return _Item(closed.end, build)
