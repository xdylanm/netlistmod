"""Rules for element fields and the element lines of every letter but V and I."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import pairwise
from typing import Any, NoReturn

from lark import Token

from netlistmod.dialects import _XYCE, Dialect, fold_name
from netlistmod.model._numbers import is_scaled_number, reads_as_number
from netlistmod.model._rules_base import _Rules
from netlistmod.model._tree import (
    _comment_spans,
    _common,
    _Element,
    _end,
    _Eol,
    _Field,
    _field_token,
    _field_tokens,
    _Item,
    _KeywordValue,
    _Name,
    _ParamsMarker,
    _span,
    _XRest,
)
from netlistmod.model.nodes import (
    BipolarTransistor,
    Capacitor,
    Diode,
    Inductor,
    Jfet,
    Mesfet,
    Mosfet,
    MutualCoupling,
    Node,
    Resistor,
    SubcktInstance,
)
from netlistmod.model.values import (
    ElementReference,
    Flag,
    Formula,
    ModelReference,
    NumericValue,
    ParamAssignment,
    SubcktReference,
    Value,
    ValueList,
)
from netlistmod.source import Span

# The tokens an expression is written with: a brace or quoted formula, or the pieces of a bare
# expression, one per physical line (decision 0016 item 2).
_EXPRESSION_TOKENS = frozenset({"BRACE_FORMULA", "QUOTE_FORMULA", "B_PIECE"})
# The tokens of a transistor's name field that are numbers: ngspice's FIELD_NUMBER (t_number) and
# xyce's NUMBER (xt_number). LTspice reads its positional area as t_area, never as a name.
_NUMBER_NAMES = frozenset({"FIELD_NUMBER", "NUMBER"})
# Whether a number after a Q's model is its positional area: on xyce it is (decision 0031 item 3);
# an ngspice Q writes `area=` only, so the number is refused (decision 0014 item 5).
_POSITIONAL_Q_AREA: dict[Dialect, bool] = {
    Dialect.NGSPICE: False,
    Dialect.LTSPICE: False,
    _XYCE: True,
}


def _value_and_charge(keyword: str) -> str:
    """Why a charge ``q=`` beside a value on an ngspice C is refused (decision 0038 item 2)."""
    return (
        f"a capacitance and a charge `{keyword}=` on one line; ngspice silently uses one of them, "
        "so write only one"
    )


@dataclass(frozen=True, slots=True)
class _Twice:
    """A second positional value on an ngspice R, C or L (#48): where it starts, and its field."""

    start: int
    text: str


# The keywords an ngspice R, C or L takes its value with; `l=` on R and C is a length (#48).
_VALUE_KEYWORDS: dict[type, frozenset[str]] = {
    Resistor: frozenset({"r", "resistance"}),
    Capacitor: frozenset({"c", "capacitance", "cap"}),
    Inductor: frozenset({"l", "inductance"}),
}
# The keywords a transistor's model name cannot be, by dialect and kind; a kind not listed takes
# `off` only (decision 0014 item 4; decision 0031 item 2: `tnodeout` on a Xyce M).
_OFF = frozenset({"off"})
_MODEL_KEYWORDS: dict[Dialect, dict[type, frozenset[str]]] = {
    Dialect.NGSPICE: {Mosfet: frozenset({"off", "thermal"})},
    Dialect.LTSPICE: {Mosfet: frozenset({"off", "thermal"})},
    _XYCE: {Mosfet: frozenset({"off", "tnodeout"})},
}


@dataclass(frozen=True, slots=True)
class _Charge:
    """The keyword of a C charge form (q=, Q=) or of LTspice's L Flux=."""

    token: Token


def noeq_refusal(name: str, valued: bool, kind: str, reference: str) -> str:
    """Why the listed parameter ``name`` (as written) without `=` is refused on an xyce ``kind``
    line (T, a Y device or U; decision 0033 items 4 and 7, decision 0034 item 4): Xyce 7.10 runs it
    when a value follows (``valued``: `TD 1n`), and stops when none does (`TD=1n f`, `TD F=1g`;
    X-M6 R1)."""
    if valued:
        why = "Xyce runs it, reading the next field as the value"
    else:
        why = "Xyce stops on a parameter name that no value follows"
    return (
        f"`{name}` without `=`: write `{name}=` and its value; {why}, and its manual writes each "
        f"parameter of {kind} as `name=<value>` ({reference})"
    )


class ElementsRules(_Rules):
    """Rules for element fields and the element lines of every letter but V and I."""

    def node(self, children: list[Any]) -> _Field:
        return self._field(children, lambda token: Node(str(token), _span(token)))

    def r_value(self, children: list[Any]) -> _Field:
        return self._field(children, self._value)

    c_value = r_value

    value = r_value

    r_model_value = r_value

    c_model_value = r_value

    l_model_value = r_value

    def param(self, children: list[Any]) -> _Field:
        def build(name: Token) -> ParamAssignment:
            # [gap] WORD EQ value: the value is the last token.
            value = self._param_value(children[-1])
            name_span = _span(name)
            return ParamAssignment(
                str(name), value, Span(name_span.start, value.span.end), name_span
            )

        return self._field(children, build)

    x_param = param

    params_first = param

    r_param = param

    c_param = param

    l_param = param

    v_param = param

    port_param = param

    trigger_param = param

    d_param = param

    resistive_load = param

    def tc_param(self, children: list[Any]) -> _Field:
        def build(name: Token) -> ParamAssignment:
            # [gap] TC_KW EQ value (CSEP value)*: every token after the name is a value.
            values = tuple(self._value(token) for token in _field_tokens(children)[1:])
            name_span = _span(name)
            span = Span(values[0].span.start, values[-1].span.end)
            return ParamAssignment(
                str(name),
                ValueList(self._source.text[span.start : span.end], values, span),
                Span(name_span.start, span.end),
                name_span,
            )

        return self._field(children, build)

    def params_marker(self, children: list[Any]) -> _Field:
        return self._field(children, lambda token: _ParamsMarker(_span(token)))

    def load_flag(self, children: list[Any]) -> _Field:
        return self.flag(children)

    noiseless_flag = load_flag

    def model(self, children: list[Any]) -> _Field:
        return self._field(children, lambda token: ModelReference(str(token), _span(token)))

    def flag(self, children: list[Any]) -> _Field:
        def build(name: Token) -> Flag:
            # [gap] keyword, or (LTspice) [gap] keyword EQ value.
            tokens = _field_tokens(children)
            if len(tokens) == 1:
                return Flag(str(name), _span(name))
            value = self._value(tokens[-1])
            return Flag(str(name), Span(_span(name).start, value.span.end), value)

        return self._field(children, build)

    def inductor_ref(self, children: list[Any]) -> _Field:
        return self._field(children, lambda token: ElementReference(str(token), _span(token)))

    def x_name(self, children: list[Any]) -> _Field:
        return self._field(children, lambda token: token)

    def r_keyword_value(self, children: list[Any]) -> _Field:
        def build(keyword: Token) -> _KeywordValue:
            return _KeywordValue(str(keyword), self._value(children[-1]), _span(keyword))

        return self._field(children, build)

    c_keyword_value = r_keyword_value

    l_keyword_value = r_keyword_value

    def eol(self, children: list[Any]) -> _Eol:
        inner = children[-1]
        if isinstance(inner, _Eol):
            return _Eol(inner.end, (*_comment_spans(children), *inner.comments))
        return _Eol(_end(children), _comment_spans(children))

    def c_charge(self, children: list[Any]) -> _Field:
        return self._field(children, _Charge)

    def l_flux(self, children: list[Any]) -> _Field:
        return self._field(children, _Charge)

    def hysteretic_param(self, children: list[Any]) -> _Field:
        return self.param(children)

    def params_keyword(self, children: list[Any]) -> NoReturn:
        raise self._parse_error(
            _field_token(children),
            "`params:` is not ngspice syntax for subcircuit parameters; write them as "
            "name=value without `params:`",
        )

    def bare_name(self, children: list[Any]) -> NoReturn:
        name = _field_token(children)
        raise self._parse_error(
            name,
            f"`{name}` is not an LTspice value: LTspice reads a bare name as a model, and R, C "
            "and L take no model. Write a number or a brace expression (`{...}`)",
        )

    def resistor(self, children: list[Any]) -> _Item:
        return self._two_terminal(Resistor, _Element(children))

    def capacitor(self, children: list[Any]) -> _Item:
        element = _Element(children)
        if self._dialect is Dialect.NGSPICE:
            self._refuse_a_value_beside_the_charge(element, children)
        charge = element.optional(_Charge)
        if charge is None:
            return self._two_terminal(Capacitor, element)
        return self._two_terminal(
            Capacitor,
            element,
            charge=self._expression(children),
            charge_keyword_span=_span(charge.token),
        )

    def _refuse_a_value_beside_the_charge(self, element: _Element, children: list[Any]) -> None:
        """Refuse an ngspice C whose charge form ``q=`` stands beside a value, a number as the
        charge, or two models (decision 0038 item 2). ngspice 47 runs the charge and ignores a
        plain value, runs a braced one as a constant charge, and stops on a number; a model it
        ignores, which loads with a warning (item 1)."""
        charge = element.optional(_Charge)
        if charge is None:
            charges = [p for p in element.all(ParamAssignment) if p.name.lower() == "q"]
            if charges and (bool(element.values()) or bool(element.all(_KeywordValue))):
                raise self._error_at(charges[0].name_span.start, _value_and_charge(charges[0].name))
            return
        number = next(
            (c for c in children if isinstance(c, Token) and c.type in _NUMBER_NAMES), None
        )
        if number is not None:
            raise self._parse_error(
                number,
                f"`{charge.token}={number}`: the charge form takes an expression in braces or "
                f"quotes (`{charge.token}={{...}}`), and ngspice stops on a number",
            )
        given = [
            *(value.span.start for value in element.values()),
            *(found.keyword_span.start for found in element.all(_KeywordValue)),
            *(
                param.name_span.start
                for param in element.all(ParamAssignment)
                if param.name.lower() == "cap"
            ),
            *(twice.start for twice in element.all(_Twice)),
        ]
        if given:
            # At whichever of the two comes second, as for a `q=` after a value.
            raise self._error_at(
                max(min(given), _span(charge.token).start), _value_and_charge(str(charge.token))
            )
        models = element.all(ModelReference)
        if len(models) > 1:
            raise self._error_at(
                models[1].span.start,
                f"`{models[1].model_name}` is a second model name; write at most one, which "
                "ngspice ignores beside a charge",
            )

    def inductor(self, children: list[Any]) -> _Item:
        element = _Element(children)
        if element.optional(_Charge) is None:
            return self._two_terminal(Inductor, element)
        return self._two_terminal(Inductor, element, flux=self._expression(children))

    def mutual_coupling(self, children: list[Any]) -> _Item:
        element = _Element(children)
        value = element.values()[0]
        inductors = element.all(ElementReference)
        # Only an xyce K has a model, after the coupling, and only it may name one inductor
        # ([xyce-ref] §2.3.6 p194; decision 0027 item 6).
        model = element.optional(ModelReference)
        if model is not None:
            model = self._model_not_number(model, "the name after the coupling")
        elif len(inductors) == 1:
            raise self._error_at(
                inductors[0].span.start,
                "a K line with one inductor needs a CORE model after the coupling (Xyce "
                "reference manual §2.3.6 p194); without one there is nothing to couple",
            )
        return _Item(
            element.end,
            lambda span: MutualCoupling(
                **_common(element, span, nodes=()),
                inductors=inductors,
                value=value,
                model=model,
            ),
        )

    def diode(self, children: list[Any]) -> _Item:
        element = _Element(children)
        model = self._model_not_number(
            element.all(ModelReference)[0], "the name after the two nodes"
        )
        self._refuse_commas_to_the_name(element, model.span, "the model")
        area = next(iter(element.values()), None)
        return _Item(
            element.end,
            lambda span: Diode(
                **_common(element, span), model=model, flags=element.all(Flag), area=area
            ),
        )

    # Transistors (decision 0014).

    def t_name(self, children: list[Any]) -> _Field:
        return self._field(children, _Name)

    t_number = t_name

    def t_area(self, children: list[Any]) -> _Field:
        return self._field(children, self._value)

    def ic_param(self, children: list[Any]) -> _Field:
        # IC_COMMA carries the blanks around the comma, so it is a separator, not a value.
        return self.tc_param(
            [c for c in children if not (isinstance(c, Token) and c.type == "IC_COMMA")]
        )

    def q_param(self, children: list[Any]) -> _Field:
        return self.param(children)

    m_param = q_param
    j_param = q_param
    z_param = q_param

    def thermal_flag(self, children: list[Any]) -> _Field:
        return self.flag(children)

    def bjt(self, children: list[Any]) -> _Item:
        return self._transistor(BipolarTransistor, _Element(children))

    def mosfet(self, children: list[Any]) -> _Item:
        return self._transistor(Mosfet, _Element(children))

    def jfet(self, children: list[Any]) -> _Item:
        return self._transistor(Jfet, _Element(children))

    def mesfet(self, children: list[Any]) -> _Item:
        return self._transistor(Mesfet, _Element(children))

    def _transistor(
        self, kind: type[BipolarTransistor | Mosfet | Jfet | Mesfet], element: _Element
    ) -> _Item:
        names = list(element.all(_Name))
        area = next(iter(element.values()), None)
        last = names[-1].token
        if last.type in _NUMBER_NAMES:
            # Only a Q has a number after its model in the tree (review R2): an ngspice Q writes
            # its area `area=` only; on xyce the number is the positional area (decision 0031).
            if not _POSITIONAL_Q_AREA[self._dialect]:
                raise self._parse_error(
                    last,
                    f"`{last}` after the model is a positional area, and an ngspice Q writes its "
                    f"area as `area={last}`",
                )
            area = self._value(last)
            names.pop()
            last = names[-1].token
        if (
            kind is BipolarTransistor
            and self._dialect is Dialect.NGSPICE
            and len(names) > 1
            and reads_as_number(str(last), any_letter=True)
        ):
            # A number with a letter outside ngspice's NUMBER (1μ, 2Ω): ngspice 47 runs it as an
            # area and ignores the letters, so it is the area message, not the model's (M18 A1-4).
            raise self._parse_error(
                last,
                f"`{last}` after the model is a positional area, and an ngspice Q writes its "
                "area as `area=` and a number; ngspice ignores the letters after a number that "
                "are not its scale factors, such as `μ` (U+03BC) and `Ω`",
            )
        self._check_model_name(kind, last)
        nodes = (
            *element.all(Node),
            *(Node(str(name.token), _span(name.token)) for name in names[:-1]),
        )
        model = ModelReference(str(last), _span(last))
        self._refuse_commas_to_the_name(element, model.span, "the model")
        if kind is BipolarTransistor and self._dialect is Dialect.NGSPICE:
            self._refuse_commas_beside_a_flag(element, model)
        return _Item(
            element.end,
            lambda span: kind(
                **_common(element, span, nodes=nodes),
                model=model,
                flags=element.all(Flag),
                area=area,
            ),
        )

    def _refuse_commas_beside_a_flag(self, element: _Element, model: ModelReference) -> None:
        """Refuse a comma on either side of the ``off`` of an ngspice Q: ngspice 47 then loses the
        model (decision 0037 item 2). D, M, J and Z run it."""
        after_model = [node for node in element.fields if isinstance(node, Flag | ParamAssignment)]
        for before, field in pairwise((model, *after_model)):
            flag = field if isinstance(field, Flag) else before
            if not isinstance(flag, Flag):
                continue
            comma = self._comma_after(before.span.end, element.comments)
            if comma is not None:
                raise self._error_at(
                    comma,
                    f"a comma beside `{flag.name}` on a Q line: ngspice can then stop on the line, "
                    "without finding the model; write a blank instead",
                )

    def _check_model_name(self, kind: type, token: Token) -> None:
        """Refuse a model name the grammar could only lex as a name (decision 0014, items 1 and 4;
        decision 0031 item 2).

        Where only a name may follow, the lexer reads ``2`` or ``off`` as a name, so the grammar
        cannot refuse them as the model; the solvers would look the name up instead.
        """
        text = str(token)
        if reads_as_number(text, any_letter=True):
            raise self._parse_error(
                token,
                f"`{text}` is in the model's place (the last name before any area, flag or "
                "parameter), and a model name cannot be a number",
            )
        if token.type == "NODE_WORD" and ":" in text:
            # On xyce every name of a transistor line is a node field until the last (X-D2).
            raise self._parse_error(
                token,
                f"`{text}` is in the model's place (the last name before any area, flag or "
                "parameter), and a model name cannot hold `:`",
            )
        keywords = _MODEL_KEYWORDS[self._dialect].get(kind, _OFF)
        if text.lower() in keywords:
            raise self._parse_error(
                token,
                f"`{text}` is in the model's place (the last name before any area, flag or "
                f"parameter), and a model name cannot be the keyword `{text.lower()}`",
            )

    def _model_not_number(self, model: ModelReference, place: str) -> ModelReference:
        """Refuse a number as the model of a D, S, W, or ngspice R, C or L line (decision 0021
        item 1, decision 0024).

        Where only a name may follow, the lexer reads ``2`` or ``4093`` as a name, so the grammar
        cannot refuse it as the model (as for Q, decision 0014 item 1). A field that reads as a
        number (digits, then letters only) is never a model name; ``1n4148`` and ``2N2222`` are.
        """
        if reads_as_number(model.model_name, any_letter=True):
            raise self._error_at(
                model.span.start,
                f"`{model.model_name}` is in the model's place ({place}), and a model name "
                "cannot be a number",
            )
        return model

    def _refuse_repeats(self, params: tuple[ParamAssignment, ...]) -> None:
        """Refuse an instance parameter written twice: Xyce 7.10 runs the line and silently uses
        one of the values (the last on R, the first on X; R1 review)."""
        seen: set[str] = set()
        for param in params:
            folded = fold_name(param.name, self._dialect)
            if folded in seen:
                raise self._error_at(
                    param.name_span.start,
                    f"`{param.name}=` is written twice on this line; "
                    f"{self._dialect.display_name} silently uses one of the values, so write it "
                    "once",
                )
            seen.add(folded)

    def _expression(self, children: list[Any]) -> Formula:
        """An expression written directly in a rule: a delimited formula, or a bare one over
        its pieces, whose text runs across their continuation lines as written."""
        tokens = [c for c in children if isinstance(c, Token) and c.type in _EXPRESSION_TOKENS]
        if tokens[0].type != "B_PIECE":
            value = self._value(tokens[0])
            assert isinstance(value, Formula)
            return value
        span = Span(_span(tokens[0]).start, _span(tokens[-1]).end)
        return Formula(self._source.text[span.start : span.end], "", span)

    def subckt_instance(self, children: list[Any]) -> _Item:
        element = _Element(children)
        rest = element.all(_XRest)[0]
        nodes = (*element.all(Node), *rest.nodes)
        self._refuse_commas_to_the_name(element, rest.subckt.span, "the subcircuit")
        if self._dialect is Dialect.NGSPICE:
            end = rest.subckt.span.end
            for param in rest.params:
                comma = self._comma_after(end, element.comments)
                end = param.span.end
                if comma is not None:
                    raise self._error_at(
                        comma,
                        f"a comma before `{param.name}=` on an X line: ngspice stops on it, or "
                        "ignores the parameter without a word; write a blank instead",
                    )
        return _Item(
            element.end,
            lambda span: SubcktInstance(
                **_common(element, span, nodes=nodes, params=rest.params),
                subckt=rest.subckt,
                params_keyword_span=rest.params_keyword_span,
            ),
        )

    def x_node(self, children: list[Any]) -> _XRest:
        name: _Field = children[0]
        assert isinstance(name.node, Token)
        rest: _XRest = children[-1]
        return _XRest(
            (Node(str(name.node), _span(name.node)), *rest.nodes),
            rest.subckt,
            rest.params,
            rest.params_keyword_span,
            (*name.comments, *rest.comments),
            rest.end,
        )

    def x_last(self, children: list[Any]) -> _XRest:
        element = _Element([None, *children])
        name = element.fields[0]
        assert isinstance(name, Token)
        if name.type == "NODE_WORD" and ":" in name:
            # On xyce every name of an X line is a node field until the last (decision X-D2).
            raise self._parse_error(
                name,
                f"`{name}` is in the subcircuit's place (the last name before the parameters), "
                "and a subcircuit name cannot hold `:`",
            )
        subckt = SubcktReference(str(name), _span(name))
        marker = element.optional(_ParamsMarker)
        return _XRest(
            (),
            subckt,
            element.all(ParamAssignment),
            marker.span if marker is not None else None,
            element.comments,
            element.end,
        )

    model_param_first = param

    uic = flag

    step_value = r_value

    def _two_terminal(
        self, kind: type[Resistor | Capacitor | Inductor], element: _Element, **extra: Any
    ) -> _Item:
        keyword_value = next(iter(element.all(_KeywordValue)), None)
        for twice in element.all(_Twice):
            before = element.fields[element.fields.index(twice) - 1]
            short = isinstance(before, _KeywordValue) and before.keyword.lower() in ("r", "c", "l")
            if isinstance(before, NumericValue | Formula | ModelReference) or short:
                self._refuse_a_value_given_twice(twice.start, twice.text)
            self._refuse_a_value_after_the_parameters(element, twice)
        positional = next(iter(element.values()), None)
        value = keyword_value.value if keyword_value is not None else positional
        model = element.optional(ModelReference)
        if model is not None:
            # Only an ngspice R, C or L has a model (decision 0024).
            after_value = positional is not None and positional.span.end <= model.span.start
            place = "the name after the value" if after_value else "the name after the nodes"
            if after_value and is_scaled_number(model.model_name):
                self._refuse_a_value_given_twice(model.span.start, model.model_name)
            model = self._model_not_number(model, place)
            self._refuse_commas_to_the_name(element, model.span, "the model")
            if positional is not None and after_value:
                self._refuse_a_model_after_the_value(kind, model, positional)
            else:
                self._refuse_a_second_value(kind, element, positional)
        if self._dialect is Dialect.NGSPICE and (model is None or positional is not None):
            self._refuse_a_keyword_value_twice(kind, element, keyword_value, positional)
        return _Item(
            element.end,
            lambda span: kind(
                **_common(element, span),
                value=value,
                value_keyword=keyword_value.keyword if keyword_value is not None else None,
                value_keyword_span=(
                    keyword_value.keyword_span if keyword_value is not None else None
                ),
                model=model,
                flags=element.all(Flag),
                **extra,
            ),
        )

    def twice_value(self, children: list[Any]) -> _Field:
        # The line's rule says what stands before it, and so what ngspice does (#48).
        inner = children[-1]
        if isinstance(inner, _Field):
            return inner  # the gap before the field, a comment and a `+` line say, around it
        start = _span(_field_token(children)).start
        text = self._source.text
        end = start
        while end < len(text) and text[end] not in " \t\r\n;$":
            end += 1
        return _Field(_Twice(start, text[start:end]), ())

    twice_formula = twice_value

    def _refuse_a_value_given_twice(self, offset: int, written: str) -> NoReturn:
        """Refuse a second positional value on an ngspice R, C or L where ngspice 47 uses the last
        one (#48): right after the value, or after an R's value and model, or after `r=`, `c=` or
        `l=`. The grammar reads a formula there; a number stands in the model's place."""
        raise self._error_at(
            offset,
            f"`{written}` gives the value a second time: ngspice uses the last one, so write only "
            "one",
        )

    def _refuse_a_value_after_the_parameters(self, element: _Element, twice: _Twice) -> NoReturn:
        """Refuse a positional value after a parameter or a long keyword value of an ngspice R, C
        or L: ngspice 47 stops on it, except after `tc=`, whose list it reads it into (#48)."""
        before = element.fields[element.fields.index(twice) - 1]
        if isinstance(before, ParamAssignment) and before.name.lower() == "tc":
            raise self._error_at(
                twice.start,
                f"`{twice.text}` after `{before.name}=`: ngspice reads it as the second "
                "temperature coefficient, a list the library does not read; write `tc1=` and "
                "`tc2=`",
            )
        written = (
            f"`{before.keyword}=`"
            if isinstance(before, _KeywordValue)
            else f"the parameter `{before.name}=`"
            if isinstance(before, ParamAssignment)
            else "a parameter"
        )
        raise self._error_at(
            twice.start,
            f"`{twice.text}` after {written}: ngspice stops on a value there; write the value "
            "once, before the parameters",
        )

    def _refuse_a_keyword_value_twice(
        self,
        kind: type[Resistor | Capacitor | Inductor],
        element: _Element,
        keyword_value: _KeywordValue | None,
        positional: Value | None,
    ) -> None:
        """Refuse an ngspice R, C or L without a leading model whose value is given again as a
        keyword among its parameters (`1k r=2k`, `c=1n cap=2n`). ngspice 47 uses the last one, or
        on an L stops on `l=` after a keyword value; the library read the first (#48). With the
        model first, `_refuse_a_second_value` refuses it."""
        if keyword_value is None and positional is None:
            return
        keywords = _VALUE_KEYWORDS[kind]
        again = [p for p in element.all(ParamAssignment) if p.name.lower() in keywords]
        if not again:
            return
        cited = again[0]
        outcome = "ngspice uses the last one"
        if kind is Inductor and keyword_value is not None:
            stops = [param for param in again if param.name.lower() == "l"]
            if stops:
                cited, outcome = stops[0], "ngspice stops on `l=` after a keyword value"
        if keyword_value is not None and keyword_value.keyword.lower() == cited.name.lower():
            given = f"`{cited.name}=` is written twice on this line"
        else:
            first = "positionally" if keyword_value is None else f"as `{keyword_value.keyword}=`"
            given = f"the value is given twice, {first} and as `{cited.name}=`"
        raise self._error_at(cited.name_span.start, f"{given}: {outcome}, so write only one")

    def _refuse_a_model_after_the_value(
        self, kind: type[Resistor | Capacitor | Inductor], model: ModelReference, before: Value
    ) -> None:
        """Refuse an ngspice C or L with its model after the value ``before``, and an R whose
        value is a formula: ngspice 47 looks for the model right after the nodes, or on an R also
        after a plain number (decision 0036 item 2)."""
        if kind is Resistor and isinstance(before, NumericValue):
            return
        name = model.model_name
        if name[0].isdigit():
            reason = (
                "ngspice does not use a model whose name starts with a digit there, nor before "
                "the value; rename the model"
            )
        else:
            written = self._source.text[before.span.start : before.span.end]
            reason = (
                "ngspice stops on it; write the model before the value, right after the nodes "
                f"(`... {name} {written}`)"
            )
        place = "a formula value" if kind is Resistor else "the value"
        raise self._error_at(model.span.start, f"`{name}` after {place}: {reason}")

    def _refuse_a_second_value(
        self,
        kind: type[Resistor | Capacitor | Inductor],
        element: _Element,
        positional: Value | None,
    ) -> None:
        """Refuse an ngspice R, C or L with its model first that gives its value in a way the
        library would misread (decision 0036 item 4): twice, beside a charge ``q=``, as ``cap=``,
        or as ``l=`` on an L, on which ngspice 47 stops."""
        keywords = element.all(_KeywordValue)
        if kind is Inductor:
            for found in keywords:
                if found.keyword.lower() == "l":
                    raise self._error_at(
                        found.keyword_span.start,
                        f"`{found.keyword}=` beside a model: ngspice stops on it; write the "
                        "inductance right after the model, without its keyword",
                    )
        if len(keywords) > (0 if positional is not None else 1):
            raise self._error_at(
                keywords[-1].keyword_span.start,
                f"the value is given twice, the second time as `{keywords[-1].keyword}=`; ngspice "
                "silently uses one of them, so write only one",
            )
        if kind is not Capacitor:
            return
        for param in element.all(ParamAssignment):
            name = param.name.lower()
            if name == "cap":
                raise self._error_at(
                    param.name_span.start,
                    f"`{param.name}=` gives the capacitance, "
                    + (
                        "which the line already has; write only one"
                        if positional is not None or keywords
                        else "so write it right after the model, or as `c=`"
                    ),
                )
            if name == "q" and (positional is not None or keywords):
                raise self._error_at(param.name_span.start, _value_and_charge(param.name))
