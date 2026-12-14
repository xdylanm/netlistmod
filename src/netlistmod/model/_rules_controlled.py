"""Rules for the linear dependent sources and switches, E, F, G, H, S and W (decision 0015), with
xyce's E, F, G and H (decision 0032 items 1, 2 and 5) and S and W (items 8 and 11)."""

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
    _comment_spans,
    _common,
    _Element,
    _Field,
    _field_token,
    _field_tokens,
    _Item,
    _span,
)
from netlistmod.model.nodes import (
    Cccs,
    Ccvs,
    CurrentSwitch,
    ExpressionSwitch,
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


# xyce's S and W (decision 0032 item 8): where the manual writes each form.
_XY_SW_REF = "Xyce reference manual §2.3.22 p762"
_XY_SWG_REF = "Xyce reference manual §2.3.23 p766"
_XY_SW_FORMS = (
    "an S line takes four nodes and a model, or two nodes, a model and `CONTROL=` "
    f"({_XY_SW_REF}, {_XY_SWG_REF}), each then an optional `ON` or `OFF`"
)
_XY_SW_STATES = frozenset({"on", "off"})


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


def _has_control(text: str) -> bool:
    """Whether ``text`` holds the keyword ``CONTROL`` (any case) before a ``=``, ``{`` or ``'``."""
    lowered = text.lower()
    start = lowered.find("control")
    while start >= 0:
        if lowered[start + len("control") :].lstrip(" \t")[:1] in ("=", "{", "'"):
            return True
        start = lowered.find("control", start + 1)
    return False


@dataclass(frozen=True, slots=True)
class _SwWord:
    """A name after the two nodes of an xyce S or W line, classified by its place."""

    token: Token


@dataclass(frozen=True, slots=True)
class _SwControl:
    """The ``CONTROL=`` of an xyce S line: its keyword and its expression, if any."""

    keyword: Token
    expression: Token | None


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
        if self._dialect is _XYCE:
            return self._xy_switch(children, current=False)
        element = _Element(children)
        model = self._model_not_number(
            element.all(ModelReference)[0], "the name after the four nodes"
        )
        self._refuse_commas_to_the_name(element, model.span, "the model")
        return _Item(
            element.end,
            lambda span: VoltageSwitch(
                **_common(element, span), model=model, flags=element.all(Flag)
            ),
        )

    def cswitch(self, children: list[Any]) -> _Item:
        if self._dialect is _XYCE:
            return self._xy_switch(children, current=True)
        element = _Element(children)
        model = self._model_not_number(
            element.all(ModelReference)[0], "the name after the controlling source"
        )
        self._refuse_commas_to_the_name(element, model.span, "the model")
        control = element.all(ElementReference)[:1]
        return _Item(
            element.end,
            lambda span: CurrentSwitch(
                **_common(element, span), model=model, flags=element.all(Flag), control=control
            ),
        )

    # The expression forms (decision 0016 item 3): ngspice E vol=, G cur= and value; LTspice value=.

    def value_form(self, children: list[Any]) -> _Field:
        return self._field(children, _Form)

    def e_form(self, children: list[Any]) -> _Field:
        # ngspice 47 does not see `vol=` or `cur=` when a comma touches it (decision 0037 item 3).
        gap = children[0]
        if isinstance(gap, Token) and gap.type == "CSEP" and gap.endswith(","):
            keyword = _field_token(children)
            # A `+` line after the comma separates them, and ngspice runs it.
            if keyword.lower() in ("vol", "cur") and keyword.start_pos == gap.end_pos:
                raise self._parse_error(
                    gap,
                    f"a comma right before `{keyword}=`: ngspice stops on it; write a blank "
                    "instead",
                )
        return self.value_form(children)

    g_form = e_form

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

    def e_word_node(self, children: list[Any]) -> NoReturn:
        self._form_word_node(children, "an E")

    def g_word_node(self, children: list[Any]) -> NoReturn:
        self._form_word_node(children, "a G")

    def _form_word_node(self, children: list[Any], letter: str) -> NoReturn:
        word = _field_token(children)
        raise self._parse_error(
            word,
            f"`{word}` as the third field of {letter} is the `{str(word).upper()}` keyword to "
            "Xyce, which reads it without its `=` and joins the fields after it into the "
            "expression (`E1 out 0 value 0 3` is `VALUE={03}`); give the net another name",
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

    # xyce's S and W (X-M5 B4; decision 0032 items 8 and 11). Only xyce.lark produces these rules.

    def sw_word(self, children: list[Any]) -> _Field:
        return self._field(children, _SwWord)

    def sw_control(self, children: list[Any]) -> _Field:
        if isinstance(children[-1], _Field):
            # A gap, then the nested sw_control: _field keeps its node and adds the comments.
            return self._field(children, lambda token: token)
        tokens = _field_tokens(children)
        expression = tokens[1] if len(tokens) > 1 else None
        return _Field(_SwControl(tokens[0], expression), _comment_spans(children))

    def sw_noeq(self, children: list[Any]) -> NoReturn:
        keyword = _field_token(children)
        raise self._parse_error(
            keyword,
            f"`{keyword}` without `=`: the reference manual writes `{keyword}={{...}}` "
            f"({_XY_SWG_REF}); Xyce runs it, but write the `=`",
        )

    def sw_key(self, children: list[Any]) -> NoReturn:
        key = _field_token(children)
        if fold_name(str(key), self._dialect) in _XY_SW_STATES:
            raise self._parse_error(
                key,
                f"`{key}=`: the state of a switch is a bare keyword, and Xyce reads `{key}=` as "
                f"`{key}` whatever its value ({_XY_SW_REF}); write `ON` or `OFF`",
            )
        raise self._parse_error(key, f"`{key}=` after the model: {self._sw_rest(children, key)}")

    def sw_extra(self, children: list[Any]) -> NoReturn:
        field = _field_token(children)
        raise self._parse_error(
            field, f"`{field}` after the model: {self._sw_rest(children, field)}"
        )

    def _sw_rest(self, children: list[Any], field: Token) -> str:
        """Why a field that ends a switch line is refused, with what Xyce does: it ignores what
        follows the model, the state or `CONTROL=`, but stops on a field before `CONTROL=`."""
        rest = self._source.text[_span(field).start : _span(children[-1]).start]
        outcome = (
            "Xyce stops on a field before `CONTROL=`"
            if _has_control(rest)
            else "Xyce silently ignores it"
        )
        return (
            f"a Xyce switch takes no instance parameters ({_XY_SW_REF}), and {outcome}; its "
            "parameters are on its `.model` line"
        )

    def _xy_switch(self, children: list[Any], *, current: bool) -> _Item:
        """xyce's S and W (decision 0032 item 8): the names after the two nodes, classified by
        place; the node count, the model, the state and `CONTROL=` are checked here."""
        element = _Element(children)
        nodes = element.all(Node)
        fields = [f for f in element.fields if isinstance(f, _SwWord | _SwControl)]
        controls = [f for f in fields if isinstance(f, _SwControl)]
        if len(controls) > 1:
            raise self._parse_error(
                controls[1].keyword,
                f"`{controls[1].keyword}=` is written twice: a switch takes one, and Xyce runs "
                "the line and silently uses the last; write it once",
            )
        control = controls[0] if controls else None
        if control is not None and current:
            raise self._parse_error(
                control.keyword,
                f"`{control.keyword}=` on a W line: a Xyce W is controlled by the current through "
                f"its source ({_XY_SW_REF}), and Xyce stops on it; for an expression, write an S "
                "with two nodes, a model and `CONTROL={...}`",
            )
        split = fields.index(control) if control is not None else len(fields)
        words = [f.token for f in fields[:split] if isinstance(f, _SwWord)]
        after = [f.token for f in fields[split + 1 :] if isinstance(f, _SwWord)]
        at_end = _span(words[-1]).end if words else nodes[-1].span.end
        extra: tuple[Node, ...] = ()
        source: ElementReference | None = None
        if current:
            if len(words) < 2:
                raise self._error_at(
                    at_end,
                    "a W line takes a controlling source and a model after its two nodes "
                    f"({_XY_SW_REF}), and Xyce stops without them",
                )
            source = ElementReference(str(words[0]), _span(words[0]))
            if reads_as_number(source.designator, any_letter=True):
                raise self._error_at(
                    source.span.start,
                    f"`{source.designator}` is in the controlling source's place, and a source "
                    "name cannot be a number; Xyce stops on it",
                )
            model_token, tail = words[1], words[2:]
        elif control is None:
            if len(words) < 3:
                raise self._error_at(at_end, f"{_XY_SW_FORMS}; Xyce stops on this one")
            extra = tuple(Node(str(word), _span(word)) for word in words[:2])
            model_token, tail = words[2], words[3:]
        else:
            if not words:
                raise self._parse_error(
                    control.keyword,
                    f"`{control.keyword}=` needs the model before it: an S line with "
                    f"`CONTROL=` takes two nodes and a model ({_XY_SWG_REF}), and Xyce stops on "
                    "it",
                )
            model_token, tail = words[0], words[1:]
            names = 0
            while names < len(tail) and not self._is_state(tail[names]):
                names += 1
            if names == 2:
                raise self._parse_error(
                    control.keyword,
                    f"`{control.keyword}=` on an S line with four nodes: the four-node form reads "
                    f"its control nodes and takes no `CONTROL=` ({_XY_SW_REF}), and Xyce stops "
                    "on it; an S with `CONTROL=` takes two nodes and a model",
                )
            if names:
                raise self._parse_error(control.keyword, f"{_XY_SW_FORMS}; Xyce stops on this one")
        model = self._xy_switch_model(model_token)
        flags = self._xy_switch_state(tail, before_control=control is not None)
        if control is None:
            if source is not None:
                sources = (source,)
                return _Item(
                    element.end,
                    lambda span: CurrentSwitch(
                        **_common(element, span), model=model, flags=flags, control=sources
                    ),
                )
            four = (*nodes, *extra)
            return _Item(
                element.end,
                lambda span: VoltageSwitch(
                    **_common(element, span, nodes=four), model=model, flags=flags
                ),
            )
        if control.expression is None:
            raise self._error_at(
                _span(control.keyword).end,
                f"`{control.keyword}=` has no expression, and Xyce stops on it; write "
                f"`{control.keyword}={{...}}`",
            )
        expression = self._formula(control.expression)
        if after:
            self._sw_after_control(after[0], expression)
        return _Item(
            element.end,
            lambda span: ExpressionSwitch(
                **_common(element, span), model=model, flags=flags, expression=expression
            ),
        )

    def _sw_after_control(self, word: Token, expression: Formula) -> NoReturn:
        """Refuse a name after `CONTROL=` and its expression (decision 0032 item 8)."""
        if self._is_state(word):
            reason = (
                f"after `CONTROL=`: the reference manual writes the state before `CONTROL=` "
                f"({_XY_SWG_REF}); Xyce runs it, but move it there"
            )
        elif not expression.delimiter:
            reason = (
                "after the expression: a bare expression ends at a blank, and Xyce silently "
                "drops the rest, so write it in braces, `CONTROL={...}`"
            )
        else:
            reason = (
                f"after `CONTROL=`: a Xyce switch takes nothing after it ({_XY_SWG_REF}), and "
                "Xyce silently ignores it; remove it"
            )
        raise self._parse_error(word, f"`{word}` {reason}")

    def _is_state(self, word: Token) -> bool:
        return fold_name(str(word), self._dialect) in _XY_SW_STATES

    def _xy_switch_model(self, token: Token) -> ModelReference:
        """The model of an xyce switch: a name in a fixed place, not a number and without `:`."""
        model = self._model_not_number(
            ModelReference(str(token), _span(token)), "the name after the switch's nodes"
        )
        if ":" in model.model_name:
            raise self._parse_error(
                token,
                f"`{token}` is in the model's place (the name after the switch's nodes), and a "
                "model name cannot hold `:`",
            )
        return model

    def _xy_switch_state(self, tail: list[Token], *, before_control: bool) -> tuple[Flag, ...]:
        """The state after the model: one ``ON`` or ``OFF``, then nothing (decision 0032 item
        8)."""
        flags: list[Flag] = []
        for word in tail:
            if not self._is_state(word):
                outcome = (
                    "Xyce stops on a field between the state and `CONTROL=`"
                    if before_control
                    else "Xyce silently ignores it"
                )
                raise self._parse_error(
                    word,
                    f"`{word}` after the model: a Xyce switch takes no instance parameters "
                    f"({_XY_SW_REF}), and {outcome}; remove it",
                )
            if flags:
                first = flags[0].name
                if fold_name(first, self._dialect) == fold_name(str(word), self._dialect):
                    reason = "is written twice: Xyce runs the line, but write the state once"
                else:
                    reason = (
                        f"after `{first}`: a switch starts either on or off, and Xyce stops on both"
                    )
                raise self._parse_error(word, f"`{word}` {reason}")
            flags.append(Flag(str(word), _span(word)))
        return tuple(flags)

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
