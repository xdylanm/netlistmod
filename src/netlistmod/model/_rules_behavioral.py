"""Rules for the behavioural forms: B lines and their expressions (decision 0016), with xyce's B
(decision 0032 item 6)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal, NoReturn, cast

from lark import Token

from netlistmod.dialects import _XYCE, Dialect, fold_name
from netlistmod.model._rules_elements import ElementsRules
from netlistmod.model._tree import (
    _common,
    _Element,
    _Field,
    _field_token,
    _Item,
    _Laplace,
    _span,
)
from netlistmod.model.nodes import BehavioralSource, Node
from netlistmod.model.values import Formula, ParamAssignment
from netlistmod.source import Span

# How each dialect's manual writes the B line, for the refusal of LTspice's `R=` and `P=`.
_B_FORMS: dict[Dialect, str] = {
    Dialect.NGSPICE: "an ngspice B source takes `v=` or `i=` (ngspice manual §5.1)",
    Dialect.LTSPICE: "",
    _XYCE: "a Xyce B source takes `V=` or `I=` (Xyce reference manual §2.3.16 p238), and Xyce "
    "stops on it",
}
# xyce's B (decision 0032 item 6): the tokens of its expression, its parameters (Table 2-66 p240)
# and the quantity of each parameter that belongs to one; Xyce reads the other quantity's and
# silently ignores it.
_XY_B_TOKENS = frozenset({"B_BRACE_FORMULA", "QUOTE_FORMULA", "B_BARE_FORMULA", "NUMBER"})
_XY_B_PARAMS = "M, RCCONST, SMOOTHBSRC and TEMP (Xyce reference manual §2.3.16 p240)"
_XY_B_NAMES = frozenset({"m", "rcconst", "smoothbsrc", "temp"})
_XY_B_QUANTITY_OF = {"m": "i", "rcconst": "v", "smoothbsrc": "v"}
_XY_B_REFERENCE = "Xyce reference manual §2.3.16 p238"


@dataclass(frozen=True, slots=True)
class _Quantity:
    """The quantity keyword of a B line (``V``, ``I``, and on LTspice ``R`` or ``P``)."""

    token: Token


@dataclass(frozen=True, slots=True)
class _Again:
    """A second ``V=`` or ``I=`` on an xyce B line, refused once the first is known."""

    token: Token


class BehavioralRules(ElementsRules):
    """Rules for B lines."""

    def b_quantity(self, children: list[Any]) -> _Field:
        return self._field(children, _Quantity)

    def b_param(self, children: list[Any]) -> _Field:
        return self.param(children)

    def b_second_quantity(self, children: list[Any]) -> NoReturn:
        keyword = _field_token(children)
        raise self._parse_error(
            keyword, f"`{keyword}=` is a second quantity: a B source takes one, with one expression"
        )

    def b_lt_quantity(self, children: list[Any]) -> NoReturn:
        keyword = _field_token(children)
        raise self._parse_error(
            keyword, f"`{keyword}=` is an LTspice form: {_B_FORMS[self._dialect]}"
        )

    # xyce's B (X-M5 B3; decision 0032 item 6). Only xyce.lark produces these rules.

    def b_again(self, children: list[Any]) -> _Again:
        return _Again(_field_token(children))

    def b_early(self, children: list[Any]) -> NoReturn:
        key = _field_token(children)
        folded = fold_name(str(key), self._dialect)
        if folded in _XY_B_NAMES:
            reason = (
                "is a parameter before the quantity: Xyce runs it, but the reference manual "
                f"writes the parameters after the expression ({_XY_B_REFERENCE}); move it after "
                "`V=` or `I=` and its expression"
            )
        elif folded == "value":
            reason = (
                "is E's and G's form, not B's: a Xyce B source takes `V=` or `I=` "
                f"({_XY_B_REFERENCE}), and Xyce stops on it; write `V={{...}}` or `I={{...}}`"
            )
        else:
            reason = (
                f"stands where a Xyce B source takes `V=` or `I=` ({_XY_B_REFERENCE}), and "
                "Xyce stops on it"
            )
        raise self._parse_error(key, f"`{key}=` after the nodes of a B source {reason}")

    def b_no_quantity(self, children: list[Any]) -> NoReturn:
        rest = _field_token(children)
        raise self._parse_error(
            rest,
            f"`{rest}` after the two nodes of a B source: Xyce takes exactly two nodes, then "
            f"`V=` or `I=`, with its `=`, and an expression ({_XY_B_REFERENCE}); Xyce stops on "
            "it",
        )

    def b_blank(self, children: list[Any]) -> NoReturn:
        rest = _field_token(children)
        raise self._parse_error(
            rest,
            f"`{rest}` after the expression: a bare expression ends at a blank, so write it in "
            f"braces, `V={{...}}`; only the parameters {_XY_B_PARAMS} follow the expression",
        )

    def b_unlisted(self, children: list[Any]) -> NoReturn:
        name = _field_token(children)
        raise self._parse_error(
            name,
            f"`{name}=` is not a parameter of a Xyce B source, and Xyce stops on it "
            f'("Unrecognized parameter"). The reference guide lists {_XY_B_PARAMS}',
        )

    def behavioral(self, children: list[Any]) -> _Item:
        element = _Element(children)
        if self._dialect is _XYCE:
            return self._xy_behavioral(element, children)
        quantity = element.all(_Quantity)[0]
        expression = self._expression(children)
        # B_QUANTITY_KW is one of `v`, `i` (and on LTspice `r`, `p`), so the cast holds.
        kind = cast(Literal["v", "i", "r", "p"], str(quantity.token).lower())
        for param in element.all(ParamAssignment):
            if param.name.lower() == "rpar" and kind in ("v", "p"):
                # LTspice stops on it: "only allowed for behavioral current sources".
                raise self._error_at(
                    (param.name_span or param.span).start,
                    f"`Rpar=` is a parameter of a current B source (`I=` or `R=`), "
                    f"not of `{quantity.token}=`",
                )
        params = element.all(ParamAssignment)
        laplace = element.optional(_Laplace)
        if laplace is not None:
            if kind not in ("v", "i"):
                # LTspice runs it on R= and P=, but its reference shows it on V= and I= only.
                raise self._parse_error(
                    laplace.keyword,
                    f"`laplace=` follows `V=` or `I=` in the LTspice reference; LTspice runs it "
                    f"after `{quantity.token}=` but the library refuses what the reference "
                    "does not show",
                )
            self._refuse_references(laplace.formula, "laplace=")
            keyword = laplace.keyword
            name_span = _span(keyword)
            name = str(keyword).strip().rstrip("=").strip()
            params = (
                *params,
                ParamAssignment(
                    name,
                    laplace.formula,
                    Span(name_span.start, laplace.formula.span.end),
                    Span(name_span.start, name_span.start + len(name)),
                ),
                *laplace.params,
            )
        return _Item(
            element.end,
            lambda span: BehavioralSource(
                **_common(element, span, params=params),
                quantity=kind,
                expression=expression,
            ),
        )

    def _xy_behavioral(self, element: _Element, children: list[Any]) -> _Item:
        """xyce's B (decision 0032 item 6): one quantity and its expression, then the closed
        list, each parameter of its own quantity, none written twice."""
        quantities = element.all(_Quantity)
        if not quantities:
            raise self._error_at(
                element.all(Node)[-1].span.end,
                "a B source takes `V=` or `I=` and an expression after its two nodes "
                f"({_XY_B_REFERENCE}); Xyce stops without one",
            )
        quantity = quantities[0].token
        token = next((c for c in children if isinstance(c, Token) and c.type in _XY_B_TOKENS), None)
        if token is None:
            raise self._error_at(
                _span(quantity).end,
                f"`{quantity}=` has no expression, and Xyce stops on it; write "
                f"`{quantity}={{...}}`",
            )
        again = next((c for c in children if isinstance(c, _Again)), None)
        if again is not None:
            fold = self._dialect
            same = fold_name(str(again.token), fold) == fold_name(str(quantity), fold)
            outcome = (
                "Xyce runs the line and silently uses the last; write it once"
                if same
                else "Xyce stops on a second quantity"
            )
            raise self._parse_error(
                again.token,
                f"`{again.token}=` is a second quantity: a B source takes one, with one "
                f"expression, and {outcome}",
            )
        # B_QUANTITY_KW is `v` or `i`, so the cast holds.
        kind = cast(Literal["v", "i"], str(quantity).lower())
        params = element.all(ParamAssignment)
        for param in params:
            owner = _XY_B_QUANTITY_OF.get(fold_name(param.name, self._dialect))
            if owner is not None and owner != kind:
                raise self._error_at(
                    param.name_span.start,
                    f"`{param.name}=` is a parameter of a B source with `{owner.upper()}=`, not "
                    f"of `{quantity}=`, and Xyce silently ignores it here (Xyce reference "
                    "manual §2.3.16 p239); remove it",
                )
        self._refuse_repeats(params)
        expression = self._b_formula(token)
        return _Item(
            element.end,
            lambda span: BehavioralSource(
                **_common(element, span, params=params),
                quantity=kind,
                expression=expression,
            ),
        )

    def _b_formula(self, token: Token) -> Formula:
        """The expression of an xyce B: braced (one level of nested braces), quoted, or bare,
        a number included, which is held without delimiters (decision 0032 items 2 and 6)."""
        span = _span(token)
        if token.type == "B_BRACE_FORMULA":
            return Formula(self._source.text[span.start + 1 : span.end - 1], "{", span)
        if token.type in ("B_BARE_FORMULA", "NUMBER"):
            return Formula(str(token), "", span)
        value = self._value(token)
        assert isinstance(value, Formula)
        return value
