"""Rules for the linear dependent sources and switches, E, F, G, H, S and W (decision 0015), with
xyce's E, F, G and H (decision 0032 items 1, 2 and 5)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, NoReturn

from lark import Token

from netlistmod.dialects import _XYCE, Dialect, fold_name
from netlistmod.model._numbers import reads_as_number
from netlistmod.model._rules_base import _first_reference
from netlistmod.model._rules_elements import _EXPRESSION_TOKENS, ElementsRules
from netlistmod.model._tree import (
    _BARE_FORMULA,
    _common,
    _Element,
    _Field,
    _field_token,
    _Item,
    _span,
)
from netlistmod.model.nodes import (
    Cccs,
    Ccvs,
    CurrentSwitch,
    Node,
    Vccs,
    Vcvs,
    VoltageSwitch,
)
from netlistmod.model.values import (
    ElementReference,
    Flag,
    Formula,
    ModelReference,
    ParamAssignment,
)

# LTspice's parameters of the Laplace= form, and the keyword they follow (decision 0017 item 4).
_LAPLACE_PARAMS = frozenset({"window", "nfft", "mtol"})
# The tokens of an expression form's expression: the delimited ones, B's pieces, and on xyce a
# bare expression without blanks or a number, which is a bare expression too (decision 0032 item 2).
_FORM_EXPRESSION_TOKENS = _EXPRESSION_TOKENS | {_BARE_FORMULA, "NUMBER"}
# The dialects that refuse a `V(` or `I(` in E's and G's gain, where the solver stops; the
# expression form reads them (decision 0032 item 1).
_GAIN_READS_REFUSED: dict[Dialect, bool] = {
    Dialect.NGSPICE: False,
    Dialect.LTSPICE: False,
    _XYCE: True,
}
# The dialects that refuse a number as F's or H's controlling source, as a model's place does
# (decision 0032 item 5).
_CONTROL_NUMBER_REFUSED: dict[Dialect, bool] = {
    Dialect.NGSPICE: False,
    Dialect.LTSPICE: False,
    _XYCE: True,
}
# The dialects that refuse an instance parameter written twice on the line (Xyce runs it with one
# of the values: the repeat row).
_REPEATS_REFUSED: dict[Dialect, bool] = {
    Dialect.NGSPICE: False,
    Dialect.LTSPICE: False,
    _XYCE: True,
}
# The characters of a parameter name after its first, which is a letter or `_`.
_NAME_CHARACTERS = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_.")
# xyce's instance-parameter lists of the dependent sources (decision 0032 item 2), for the
# refusal of a name outside them: the line's form, its manual section, the names it takes, and
# the names Xyce reads there and silently ignores (`refuses/ignores`).
_XY_LISTS: dict[str, tuple[str, str, str, frozenset[str]]] = {
    "e": ("an E with a gain", "Xyce reference manual §2.3.12 p232", "none", frozenset()),
    "ev": (
        "an E with `VALUE=` or `VOL=`",
        "Xyce reference manual §2.3.12 p232–233",
        "RCCONST and SMOOTHBSRC",
        frozenset({"m"}),
    ),
    "g": (
        "a G with a gain, `VALUE=` or `CUR=`",
        "Xyce reference manual §2.3.14 p235–236",
        "M",
        frozenset({"rcconst", "smoothbsrc"}),
    ),
    "nl": (
        "a TABLE or POLY form",
        "Xyce reference manual §2.3.12 p232–233, Xyce reference manual §2.3.14 p235–236",
        "none",
        frozenset(),
    ),
}
_XY_FORMS = {"value", "vol", "cur"}
# What a `name=` after E's or G's output nodes is when it is no form of the letter.
_BAD_FORM_HINTS = {
    "cur": " (`CUR=` is G's)",
    "vol": " (`VOL=` is E's)",
    "v": " (`V=` is B's)",
    "i": " (`I=` is B's)",
    "table": " (`table=` is LTspice's; Xyce writes `TABLE {expression} = (x,y) ...`)",
}


def _assigns(text: str, at: int) -> bool:
    """Whether ``=`` follows ``text[at:]``, after blanks."""
    return text[at:].lstrip(" \t").startswith("=")


def _has_laplace(text: str) -> bool:
    """Whether ``text`` holds a ``Laplace=`` (any case, blanks allowed before the ``=``)."""
    lowered = text.lower()
    start = lowered.find("laplace")
    while start >= 0:
        if _assigns(lowered, start + len("laplace")):
            return True
        start = lowered.find("laplace", start + 1)
    return False


@dataclass(frozen=True, slots=True)
class _Form:
    """The keyword of an expression form of E, F, G or H."""

    token: Token


class ControlledRules(ElementsRules):
    """Rules for E, F, G, H, S and W lines."""

    def ctl_ref(self, children: list[Any]) -> _Field:
        return self._field(children, lambda token: ElementReference(str(token), _span(token)))

    def sw_state(self, children: list[Any]) -> _Field:
        return self.flag(children)

    def ctl_m(self, children: list[Any]) -> _Field:
        return self.param(children)

    # The gain forms a solver runs and the library refuses, each with its own message (decision
    # 0015 item 6). The column is the offending token's.

    def gain_keyword(self, children: list[Any]) -> NoReturn:
        keyword = _field_token(children)
        where = (
            "the ngspice manual §4.2"
            if self._dialect is Dialect.NGSPICE
            else "the LTspice reference"
        )
        raise self._parse_error(
            keyword,
            f"`gain=` is not a form of {where}: write the gain positionally, as the value after "
            "the nodes (`E1 out 0 in 0 2`) or after the controlling source (`F1 out 0 Vs 2`)",
        )

    def second_value(self, children: list[Any]) -> NoReturn:
        value = _field_token(children)
        raise self._parse_error(
            value, f"`{value}` is a second value: a dependent source takes one gain"
        )

    def unset_gain(self, children: list[Any]) -> NoReturn:
        word = _field_token(children)
        line_end = children[-1]
        tail = self._source.text[_span(word).end : _span(line_end).start]
        if str(word).lower() in _LAPLACE_PARAMS and _assigns(tail, 0):
            # A parameter of Laplace= in the gain's place (M15b 6.3): name the form it belongs to.
            where = (
                "before `Laplace=`: LTspice runs it, but the reference writes"
                if _has_laplace(tail)
                else "without `Laplace=`: the reference writes"
            )
            raise self._parse_error(
                word,
                f"`{word}=` {where} `window=`, `nfft=` and `mtol=` only after a `Laplace=` "
                "formula (`E1 out 0 in 0 Laplace=1/(1+s) window=1m`)",
            )
        raise self._parse_error(
            word,
            f"`{word}` is not a gain: the gain is not set. LTspice writes the symbol's name in "
            "the gain's place when a symbol's value was never set; set it to a number or a "
            "`{...}` expression",
        )

    def vcvs(self, children: list[Any]) -> _Item:
        return self._voltage_controlled(Vcvs, _Element(children), children)

    def vccs(self, children: list[Any]) -> _Item:
        return self._voltage_controlled(Vccs, _Element(children), children)

    def cccs(self, children: list[Any]) -> _Item:
        return self._current_controlled(Cccs, _Element(children), children)

    def ccvs(self, children: list[Any]) -> _Item:
        return self._current_controlled(Ccvs, _Element(children), children)

    def vswitch(self, children: list[Any]) -> _Item:
        element = _Element(children)
        model = self._model_not_number(
            element.all(ModelReference)[0], "the name after the four nodes"
        )
        return _Item(
            element.end,
            lambda span: VoltageSwitch(
                **_common(element, span), model=model, flags=element.all(Flag)
            ),
        )

    def cswitch(self, children: list[Any]) -> _Item:
        element = _Element(children)
        model = self._model_not_number(
            element.all(ModelReference)[0], "the name after the controlling source"
        )
        control = element.all(ElementReference)[:1]
        return _Item(
            element.end,
            lambda span: CurrentSwitch(
                **_common(element, span), model=model, flags=element.all(Flag), control=control
            ),
        )

    # The expression forms (decision 0016 item 3): ngspice E vol=, G cur= and value; LTspice value=.

    def e_form(self, children: list[Any]) -> _Field:
        return self._field(children, _Form)

    g_form = e_form
    value_form = e_form

    def bare_expression(self, children: list[Any]) -> NoReturn:
        piece = _field_token(children)
        raise self._parse_error(
            piece,
            f"`{piece}`: ngspice reads the expression of `vol=`, `cur=` and `value` only in "
            "quotes or braces (ngspice manual §5.2.1); write `{...}` or `'...'`",
        )

    def unclosed_expression(self, children: list[Any]) -> NoReturn:
        opening = next(child for child in children if isinstance(child, Token))
        raise self._parse_error(
            opening,
            "a braced or quoted expression must close on its line; join the lines, or write the "
            "expression bare (B only)",
        )

    def value_word(self, children: list[Any]) -> NoReturn:
        keyword = _field_token(children)
        solver = "ngspice" if self._dialect is Dialect.NGSPICE else "LTspice"
        raise self._parse_error(
            keyword,
            f"`{keyword}` here is the keyword of the expression form, and {solver} reads it so; "
            "write the expression after `value=` in braces, or give the net or source another "
            "name",
        )

    # xyce's E, F, G and H (X-M5 B2; decision 0032 items 1, 2 and 5). Only xyce.lark produces
    # these rules.

    xy_ctl = ctl_ref
    ev_param = ctl_m
    g_param = ctl_m

    def gain_bare(self, children: list[Any]) -> NoReturn:
        word = _field_token(children)
        text = str(word)
        named = (text[0].isalpha() or text[0] == "_") and set(text) <= _NAME_CHARACTERS
        what = "parameter name" if named else "expression"
        raise self._parse_error(
            word,
            f"`{word}` is a bare {what} in the gain's place: the library reads the gain as a "
            f"number or an expression in braces or quotes, so write `{{{word}}}`",
        )

    def gain_key(self, children: list[Any]) -> NoReturn:
        key = _field_token(children)
        folded = fold_name(str(key), self._dialect)
        if folded == "gain":
            reason = (
                "is not a form of the Xyce reference manual, and Xyce stops on it: write the gain "
                "positionally, as the value after the nodes (`E1 out 0 in 0 2`) or after the "
                "controlling source (`F1 out 0 Vs 2`)"
            )
        elif folded in _XY_FORMS:
            reason = (
                "follows the two output nodes (`E1 out 0 VALUE={...}`), with no control nodes; "
                "Xyce stops on it here (Xyce reference manual §2.3.12 p232, "
                "Xyce reference manual §2.3.14 p235)"
            )
        else:
            reason = "is not a gain, and Xyce stops on it; write the gain as a number or `{...}`"
        raise self._parse_error(key, f"`{key}=` in the gain's place {reason}")

    def vg_bad_form(self, children: list[Any]) -> NoReturn:
        key = _field_token(children)
        hint = _BAD_FORM_HINTS.get(fold_name(str(key), self._dialect), "")
        raise self._parse_error(
            key,
            f"`{key}=` after the output nodes is not a form of this Xyce E or G, and Xyce stops "
            f"on it{hint}: E takes control nodes and a gain, `VALUE=`, `VOL=`, TABLE or POLY(n), "
            "and G the same with `CUR=` for `VOL=` (Xyce reference manual §2.3.12 p232, "
            "Xyce reference manual §2.3.14 p235)",
        )

    def e_noeq(self, children: list[Any]) -> NoReturn:
        keyword = _field_token(children)
        raise self._parse_error(
            keyword,
            f"`{keyword}` without `=`: the reference manual writes `{keyword}={{...}}` (Xyce "
            f"reference manual §2.3.12 p232, Xyce reference manual §2.3.14 p235); write the `=`",
        )

    g_noeq = e_noeq

    def expr_blank(self, children: list[Any]) -> NoReturn:
        rest = _field_token(children)
        raise self._parse_error(
            rest,
            f"`{rest}` after the expression: a bare expression ends at a blank, so write it in "
            "braces, `VALUE={...}`; only the form's parameters follow the expression",
        )

    def keyword_node(self, children: list[Any]) -> NoReturn:
        word = _field_token(children)
        raise self._parse_error(
            word,
            f"`{word}` as the third field of an E or G is the POLY keyword to Xyce, which stops "
            "on it without its `(N)`; give the net another name",
        )

    def cc_form(self, children: list[Any]) -> NoReturn:
        key = _field_token(children)
        raise self._parse_error(
            key,
            f"`{key}=` in the controlling source's place: a Xyce F or H takes a controlling "
            "source and a gain, or POLY(n), and no expression form (Xyce reference manual "
            "§2.3.13 p234, Xyce reference manual §2.3.15 p237); Xyce stops on it. Write a B "
            "source or an E or G with `VALUE={...}` that reads `I(...)`",
        )

    def cc_tail(self, children: list[Any]) -> NoReturn:
        field = _field_token(children)
        written = f"{field}=" if field.type == "INST_KEY" else str(field)
        raise self._parse_error(
            field,
            f"`{written}` after the gain: a Xyce F or H takes nothing after its gain, and Xyce "
            "silently ignores it (Xyce reference manual §2.3.13 p234, "
            "Xyce reference manual §2.3.15 p237); remove it",
        )

    def e_unlisted(self, children: list[Any]) -> NoReturn:
        self._xy_unlisted("e", children)

    def ev_unlisted(self, children: list[Any]) -> NoReturn:
        self._xy_unlisted("ev", children)

    def g_unlisted(self, children: list[Any]) -> NoReturn:
        self._xy_unlisted("g", children)

    def nl_unlisted(self, children: list[Any]) -> NoReturn:
        self._xy_unlisted("nl", children)

    def _xy_unlisted(self, form: str, children: list[Any]) -> NoReturn:
        """Refuse a name outside the form's closed list (decision 0032 item 2)."""
        name = _field_token(children)
        folded = fold_name(str(name), self._dialect)
        line, section, names, ignored = _XY_LISTS[form]
        if form != "e" and folded in _XY_FORMS:
            raise self._parse_error(
                name,
                f"`{name}=` after the expression: the line takes one expression, and Xyce "
                "silently uses the first; write it once",
            )
        outcome = (
            "Xyce silently ignores it"
            if folded in ignored
            else 'Xyce stops on it ("Unrecognized parameter")'
        )
        raise self._parse_error(
            name,
            f"`{name}=` is not a parameter of {line}, and {outcome}. The reference guide lists "
            f"{names} ({section})",
        )

    def _voltage_controlled(
        self, kind: type[Vcvs | Vccs], element: _Element, children: list[Any]
    ) -> _Item:
        fields = self._form_fields(element, children)
        nodes = fields.pop("nodes", None) or element.all(Node)
        params = fields.pop("params", None)
        gain = fields.get("value")
        if _GAIN_READS_REFUSED[self._dialect] and isinstance(gain, Formula):
            found = _first_reference(gain.text)
            if found is not None:
                raise self._error_at(
                    gain.span.start + (1 if gain.delimiter else 0) + found,
                    f"`{gain.text[found]}(` in the gain of a {self._dialect.display_name} "
                    f"{str(element.designator)[0].upper()}: Xyce stops on a voltage or current "
                    "read there; write the expression form, `VALUE={...}`",
                )
        if _REPEATS_REFUSED[self._dialect]:
            self._refuse_repeats(element.all(ParamAssignment))
        if self._dialect is Dialect.NGSPICE:
            # ngspice replaces the word `value` with `vol=` or `cur=`, and reads `table` as the
            # keyword of TABLE, wherever either stands on an E or G line, so a net of that name
            # stops it in any node position (reviews R6, M15b decision 0017 item 5).
            for node in nodes:
                if node.name.lower() in ("value", "table"):
                    raise self._error_at(
                        node.span.start,
                        f"`{node.name}`: ngspice reads `{node.name.lower()}` on an E or G line as "
                        "the keyword of "
                        + (
                            "the expression form"
                            if node.name.lower() == "value"
                            else "the TABLE form"
                        )
                        + ", in any node position; give the net another name",
                    )
        return _Item(
            element.end,
            lambda span: kind(**_common(element, span, nodes=nodes, params=params), **fields),
        )

    def _current_controlled(
        self, kind: type[Cccs | Ccvs], element: _Element, children: list[Any]
    ) -> _Item:
        fields = self._form_fields(element, children)
        fields.setdefault("control", element.all(ElementReference))
        if _CONTROL_NUMBER_REFUSED[self._dialect]:
            for source in fields["control"]:
                if reads_as_number(source.designator, any_letter=True):
                    raise self._error_at(
                        source.span.start,
                        f"`{source.designator}` is in the controlling source's place, and a source "
                        "name cannot be a number; Xyce stops on it",
                    )
        return _Item(element.end, lambda span: kind(**_common(element, span), **fields))

    def _form_fields(self, element: _Element, children: list[Any]) -> dict[str, Any]:
        """The fields the line's form sets; the nonlinear forms override this (decision 0017)."""
        return self._gain_or_expression(element, children)

    def _gain_or_expression(self, element: _Element, children: list[Any]) -> dict[str, Any]:
        form = element.optional(_Form)
        if form is None:
            return {"value": element.values()[0]}
        keyword = str(form.token).strip().lower()
        return {"expression": self._form_expression(children), "form": keyword}

    def _form_expression(self, children: list[Any]) -> Formula:
        """The expression of an expression form: as ``_expression`` reads it, or on xyce a bare
        expression or a number, held as a formula without delimiters (decision 0032 item 2)."""
        token = next(
            c for c in children if isinstance(c, Token) and c.type in _FORM_EXPRESSION_TOKENS
        )
        if token.type in ("NUMBER", _BARE_FORMULA):
            return self._formula(token)
        return self._expression(children)

    def _formula(self, token: Token) -> Formula:
        """A formula from its token; a number written where an expression stands is a bare
        formula (xyce, decision 0032 items 2 and 3)."""
        if token.type == "NUMBER":
            return Formula(str(token), "", _span(token))
        value = self._value(token)
        assert isinstance(value, Formula)
        return value
