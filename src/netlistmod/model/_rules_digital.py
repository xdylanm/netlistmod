"""Rules for the xyce digital device U (decision 0034 items 2 to 6; XY-DIG-001): the designator
`U<type>!<name>[!<N>]`, the node count from the type and `(N)`, and `IC1=`, `IC2=` and `IC=`.

A U line writes its name, its type and, on some, `(N)`; everywhere else Xyce names the device
`U<type>!<name>`, with `!<N>` when N is written, so the designator is that, each part as written,
and its span runs from the name's first character to the type's last or to the `)`. After them
every name is one field (``dig_word``), classified here by its place: the type and N give the exact
node count, the model follows, and then only the closed list of parameters.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal, NoReturn

from lark import Token

from netlistmod.model._rules_elements import ElementsRules, noeq_refusal
from netlistmod.model._rules_xyce_sources import _whole_decimal
from netlistmod.model._tree import (
    _common,
    _Element,
    _Field,
    _field_token,
    _field_tokens,
    _Item,
    _RParen,
    _span,
)
from netlistmod.model.nodes import DIGITAL_GATES, DigitalDevice, Node
from netlistmod.model.values import (
    Identifier,
    ModelReference,
    NumericValue,
    ParamAssignment,
    Value,
    ValueList,
)
from netlistmod.model.xyce_values import LOGICAL_WORDS, device_values, logical_refusal
from netlistmod.source import Span

_FORM = "Xyce reference manual §2.3.28 p775"
_TABLE = "Xyce reference manual Table 2-157 p776"
# The grammar's terminals for a value that is one bare word, a bare expression and a quoted word.
_WORD = "DIG_WORD"
_BARE = "BARE_FORMULA"
_STRING = "STRING_VALUE"
_PARAMS = ("ic", "ic1", "ic2")
_SHORT = "`IC1=`, `IC2=` and `IC=`"
# What a word that is no Xyce type suggests (decision 0034 item 2).
_TYPE_HINTS = {"xnor": "Xyce's name is `NXOR`"}
# The types that take `(N)`.
_COUNTED = tuple(name for name, (inputs, _) in DIGITAL_GATES.items() if inputs is None)


@dataclass(frozen=True, slots=True)
class _DigType:
    token: Token


@dataclass(frozen=True, slots=True)
class _DigOpen:
    token: Token


@dataclass(frozen=True, slots=True)
class _DigCount:
    token: Token


@dataclass(frozen=True, slots=True)
class _DigWord:
    """A name after the type: a node or the model, by its place."""

    token: Token


@dataclass(frozen=True, slots=True)
class _DigParam:
    """``IC1=``, ``IC2=`` or ``IC=`` with its value tokens, read once the line is known."""

    name: Token
    values: tuple[Token, ...]


@dataclass(frozen=True, slots=True)
class _DigRefused:
    """A field that ends a U line only to be refused; ``token`` is its position. ``comma`` is a
    comma after a word (``word``), after `IC1=` or `IC2=`, or first on a `+` line; ``ic_end`` a
    comma of `IC=` with only a comment, or nothing, after it on its line (``more``: the line
    goes on after the comment)."""

    token: Token
    kind: Literal["unlisted", "extra", "comma", "ic_end", "glued"]
    word: Token | None = None
    more: bool = False


def _first_word(text: str) -> str:
    """The rest of a line up to its first blank, for a message."""
    return text.split()[0]


def _integer(text: str) -> int | None:
    """The integer that Xyce reads in ``text``, or ``None``: `2`, `02`, `+2`, `2.0` or `-1`."""
    digits = text.lstrip("+-").partition(".")[0]
    whole = text.removeprefix("+").removeprefix("-")
    if not (digits.isascii() and digits.isdigit() and len(digits) <= 18):
        return None
    if not (whole == digits or (whole.startswith(digits) and _whole_decimal(whole))):
        return None
    return -int(digits) if text.startswith("-") else int(digits)


def _plural(count: int, what: str) -> str:
    return f"{count} {what}" + ("" if count == 1 else "s")


class DigitalRules(ElementsRules):
    """Rules for the xyce U line."""

    def dig_type(self, children: list[Any]) -> _Field:
        return self._field(children, _DigType)

    def dig_open(self, children: list[Any]) -> _Field:
        return self._field(children, _DigOpen)

    def dig_count(self, children: list[Any]) -> _Field:
        return self._field(children, _DigCount)

    def dig_close(self, children: list[Any]) -> _Field:
        return self._field(children, lambda token: _RParen(_span(token)))

    def dig_word(self, children: list[Any]) -> _Field:
        return self._field(children, _DigWord)

    def dig_param(self, children: list[Any]) -> _Field:
        return self._field(
            children, lambda name: _DigParam(name, tuple(_field_tokens(children)[1:]))
        )

    dig_ic = dig_param

    def dig_unlisted(self, children: list[Any]) -> _Field:
        return self._dig_refused_field(children, "unlisted")

    def dig_extra(self, children: list[Any]) -> _Field:
        return self._dig_refused_field(children, "extra")

    def dig_glued(self, children: list[Any]) -> _Field:
        return _Field(_DigRefused(children[0], "glued"), ())

    def dig_comma(self, children: list[Any]) -> _Field:
        if isinstance(children[-1], _Field):
            return children[-1]
        tokens = _field_tokens(children)
        comma = next(c for c in children if isinstance(c, Token) and c.type == "CSEP")
        word = tokens[0] if tokens[0].type == "NODE_WORD" else None
        return _Field(_DigRefused(comma, "comma", word), ())

    def dig_ic_comment(self, children: list[Any]) -> _Field:
        if isinstance(children[-1], _Field):
            return children[-1]
        comma = [c for c in children if isinstance(c, Token) and c.type == "CSEP"][-1]
        more = any(isinstance(c, Token) and c.type == "REST_TEXT" for c in children)
        return _Field(_DigRefused(comma, "ic_end", more=more), ())

    def dig_bad_type(self, children: list[Any]) -> NoReturn:
        token = _field_token(children)
        raise self._parse_error(token, self._dig_bad_type(str(token)))

    def dig_bad_name(self, children: list[Any]) -> NoReturn:
        text = _first_word(str(children[0]))
        first = text[0]
        if first == '"':
            why = "Xyce runs it, with the quotes in the name"
        elif not first.isascii():
            why = "Xyce runs it, but a name is printable ASCII"
        else:
            why = "Xyce stops on it"
        raise self._parse_error(
            children[0],
            f"`{text}` in a U line's name: the name holds no `{first}`, and a blank and the type "
            f"follow it (`U<name> <type>[(N)] ...`; {_FORM}); {why}",
        )

    def _dig_refused_field(self, children: list[Any], kind: Literal["unlisted", "extra"]) -> _Field:
        if isinstance(children[-1], _Field):
            return children[-1]
        return _Field(_DigRefused(_field_token(children), kind), ())

    def _dig_bad_type(self, word: str) -> str:
        lead = f"`{word}` is not an Xyce digital device type"
        listed = ", ".join(name.upper() for name in DIGITAL_GATES)
        folded = word.lower()
        hint = _TYPE_HINTS.get(folded)
        stem = folded.rstrip("0123456789")
        if hint is None and stem in _COUNTED and stem != folded:
            # `AND2` suggests `AND(2)`; a suffix that `(N)` would refuse (`AND1`, `AND0`, `AND02`)
            # suggests no count.
            digits = folded[len(stem) :]
            if digits == str(int(digits)) and int(digits) >= 2:
                hint = f"write `{stem.upper()}({digits})`"
            else:
                hint = (
                    f"write `{stem.upper()}(N)`, where N is the number of its inputs, an integer "
                    "literal of at least 2"
                )
        if hint is None:
            hint = (
                "an Xyce U is a behavioral digital device, not ngspice's RC line (URC) or a PSpice "
                "digital primitive, and the type follows the name"
            )
        return f"{lead} ({listed}); {hint} ({_FORM}); Xyce stops on it"

    def digital_device(self, children: list[Any]) -> _Item:
        element = _Element(children)
        fields = element.fields
        if not fields:
            raise self._error_at(
                _span(element.designator).end,
                f"`{element.designator}` has no type: an Xyce U line is `U<name> <type>[(N)] "
                f"<power> <ground> <inputs> <outputs> <model>` ({_FORM}); Xyce stops on it",
            )
        kind = fields[0]
        assert isinstance(kind, _DigType)
        gate = Identifier(str(kind.token), _span(kind.token))
        open_ = element.optional(_DigOpen)
        close = element.optional(_RParen)
        count = element.optional(_DigCount)
        number = self._dig_count(gate, open_, count)
        glued = next((f for f in fields if isinstance(f, _DigRefused) and f.kind == "glued"), None)
        if glued is not None:
            self._dig_glued(glued.token)
        inputs, outputs = DIGITAL_GATES[gate.name.lower()]
        nodes_in = int(number.text) if number is not None and inputs is None else inputs
        assert nodes_in is not None
        name = element.designator
        end = close.span.end if close is not None else gate.span.end
        designator = f"{str(name)[0]}{gate.name}!{str(name)[1:]}"
        if number is not None:
            designator += f"!{number.text}"
        element.designator = Token(
            "U_DESIGNATOR",
            designator,
            start_pos=name.start_pos,
            line=name.line,
            column=name.column,
            end_pos=end,
        )
        words, params, refused = self._dig_gather(fields)
        form = (
            f"the power and the ground node, {_plural(nodes_in, 'input')}, "
            f"{_plural(outputs, 'output')}, then its DIG model"
        )
        wanted = 2 + nodes_in + outputs + 1
        written = gate.name if number is None else f"{gate.name}({number.text})"
        nodes, model = self._dig_names(written, form, wanted, words, refused, end)
        if refused is not None:
            self._dig_refuse(refused, params, words, wanted, written, form)
        read = tuple(self._dig_param(param, gate.name, outputs) for param in params)
        self._refuse_repeats(read)
        return _Item(
            element.end,
            lambda span: DigitalDevice(
                **_common(element, span, nodes=nodes, params=read),
                gate=gate,
                input_count=number,
                model=model,
            ),
        )

    def _dig_count(
        self, gate: Identifier, open_: _DigOpen | None, count: _DigCount | None
    ) -> NumericValue | None:
        """The N of ``(N)``: an unsigned integer literal, at least 2 on a gate that needs it, and
        the true input count on a fixed type (decision 0034 item 2)."""
        fixed, _ = DIGITAL_GATES[gate.name.lower()]
        takes = (
            f"`{gate.name}(N)` takes the number of its inputs, an integer literal of at least 2"
            if fixed is None
            else f"`{gate.name}` has {_plural(fixed, 'input')}, so `(N)` is left out or is "
            f"`({fixed})`"
        )
        if open_ is None:
            if fixed is None:
                raise self._error_at(
                    gate.span.end,
                    f"`{gate.name}` without `(N)`: {takes}, because N decides how many inputs "
                    f"follow ({_FORM}); Xyce stops on it",
                )
            return None
        if count is None:
            raise self._parse_error(
                open_.token,
                f"`{gate.name}()`: {takes} ({_FORM}); Xyce stops on an empty `()`",
            )
        text = str(count.token)
        value = _integer(text)
        plain = value is not None and text == str(value)
        if plain and value is not None and (value >= 2 if fixed is None else value == fixed):
            return NumericValue(text, _span(count.token))
        if value is None:
            outcome = "Xyce stops on it"
        elif fixed is not None:
            outcome = (
                f"Xyce runs it as `{value}`, but the manual takes an integer literal"
                if value == fixed
                else f"Xyce ignores it and takes {_plural(fixed, 'input')}"
            )
        elif value == 0:
            outcome = (
                "Xyce runs it on a gate with no input, a constant output, and stops where "
                "inputs follow"
            )
        elif value == 1 or value < 0:
            outcome = "Xyce stops on it"
        else:
            outcome = f"Xyce runs it as `{value}`, but the manual takes an integer literal"
        raise self._parse_error(count.token, f"`{gate.name}({text})`: {takes} ({_FORM}); {outcome}")

    def _dig_glued(self, token: Token) -> NoReturn:
        text = _first_word(str(token))
        # How Xyce reads it, without promising a run: it stops where the node count is then wrong.
        if text[0] in "\"'{":
            why = (
                "Xyce reads it as the power node, under an odd name that no other line names, and "
                "stops where the node count is then wrong"
            )
        elif text[0] in "(),:=":
            why = "Xyce stops on it"
        else:
            why = (
                f"Xyce reads `{text}` as the power node, and stops where the node count is then "
                "wrong"
            )
        raise self._parse_error(
            token, f"`{text}` right after `)`: a blank follows `(N)` ({_FORM}); {why}"
        )

    def _dig_gather(
        self, fields: list[object]
    ) -> tuple[list[Token], list[_DigParam], _DigRefused | None]:
        """The names, the parameters and the refused last field, in order; a name after a
        parameter is refused here."""
        words: list[Token] = []
        params: list[_DigParam] = []
        refused: _DigRefused | None = None
        for index, field in enumerate(fields):
            if isinstance(field, _DigWord):
                if params:
                    self._dig_late_word(field.token, params[-1], fields[index + 1 :])
                words.append(field.token)
            elif isinstance(field, _DigParam):
                params.append(field)
            elif isinstance(field, _DigRefused):
                refused = field
                if field.kind == "comma" and field.word is not None:
                    if params:
                        self._dig_late_word(field.word, params[-1], [field])
                    words.append(field.word)
        return words, params, refused

    def _dig_late_word(self, word: Token, last: _DigParam, after: list[object]) -> NoReturn:
        valued = bool(after) and (
            isinstance(after[0], _DigWord)
            or (
                isinstance(after[0], _DigRefused)
                and after[0].kind in ("extra", "comma")
                and after[0].word is not word
            )
        )
        if str(word).lower() in _PARAMS:
            raise self._parse_error(word, noeq_refusal(str(word), valued, "U", _TABLE))
        raise self._parse_error(
            word,
            f"`{word}` after `{last.name}=`: a U line takes its nodes and its model first, then "
            f"only {_SHORT}, and Xyce stops on any other field there",
        )

    def _dig_names(
        self,
        written: str,
        form: str,
        wanted: int,
        words: list[Token],
        refused: _DigRefused | None,
        end: int,
    ) -> tuple[tuple[Node, ...], ModelReference]:
        """The nodes and the model of a U line from the names after its type, by place."""
        if len(words) > wanted:
            word = words[wanted]
            follows = len(words) > wanted + 1 or (refused is not None and refused.kind == "extra")
            if str(word).lower() in _PARAMS:
                raise self._parse_error(word, noeq_refusal(str(word), follows, "U", _TABLE))
            raise self._parse_error(
                word,
                f"`{word}` after the model `{words[wanted - 1]}`: `{written}` takes {form}, "
                f"{wanted} names in all, and then only {_SHORT} ({_FORM}); Xyce stops on it",
            )
        if refused is not None and refused.kind in ("comma", "extra") and len(words) <= wanted:
            # A comma or a braced or quoted field in the names' places comes before the count.
            if refused.kind == "comma" and refused.word is not None:
                self._dig_comma(refused)
            if len(words) < wanted:
                self._dig_refuse(refused, [], words, wanted, written, form)
        if len(words) < wanted:
            raise self._error_at(
                _span(words[-1]).end if words else end,
                f"{_plural(len(words), 'name')} after `{written}`: it takes {form}, {wanted} "
                f"names in all ({_FORM}); Xyce stops on any other count",
            )
        model_word = words[-1]
        place = "the name after the U nodes"
        model = self._model_not_number(ModelReference(str(model_word), _span(model_word)), place)
        if ":" in model.model_name:
            raise self._parse_error(
                model_word,
                f"`{model_word}` is in the model's place ({place}), and a model name cannot hold "
                "`:`",
            )
        return tuple(Node(str(word), _span(word)) for word in words[:-1]), model

    def _dig_comma(self, refused: _DigRefused, *, ic: bool = False) -> NoReturn:
        if ic:
            raise self._parse_error(
                refused.token,
                "a comma first on a `+` line: the comma between the values of `IC=` stands on "
                "the first value's line, and a `+` line may follow it; Xyce runs it when a value "
                "follows",
            )
        raise self._parse_error(
            refused.token,
            f"a comma on a U line: only the two values of `IC=` are written with one ({_TABLE}), "
            "and Xyce stops on a comma anywhere else",
        )

    def _dig_refuse(
        self,
        refused: _DigRefused,
        params: list[_DigParam],
        words: list[Token],
        wanted: int,
        written: str,
        form: str,
    ) -> NoReturn:
        token = refused.token
        if refused.kind == "unlisted":
            raise self._parse_error(
                token,
                f"`{token}=`: a U line takes only {_SHORT} ({_TABLE}), and Xyce stops on any "
                "other parameter",
            )
        if refused.kind == "comma":
            last = params[-1] if params else None
            self._dig_comma(refused, ic=last is not None and last.name.lower() == "ic")
        if refused.kind == "ic_end":
            if refused.more:
                raise self._parse_error(
                    token,
                    "a comment or an indented line after the comma in `IC=`: Xyce runs it, but "
                    "the value follows its comma, or starts a `+` line after it",
                )
            raise self._parse_error(
                token, "a comma after the last value of `IC=`: Xyce stops on it"
            )
        if len(words) == wanted:
            after = f"after `{params[-1].name}=`" if params else f"after the model `{words[-1]}`"
            raise self._parse_error(
                token,
                f"`{token}` {after}: a U line takes only {_SHORT} there, and Xyce stops on a "
                "positional value",
            )
        if len(words) == wanted - 1:
            raise self._parse_error(
                token,
                f"`{token}` in the model's place: `{written}` takes {form} ({_FORM}), and Xyce "
                "stops on it",
            )
        raise self._parse_error(
            token,
            f"`{token}` in a node's place: a node is a name, not a braced or quoted field; Xyce "
            "runs it as an odd node name that no other line names",
        )

    def _dig_param(self, param: _DigParam, gate: str, outputs: int) -> ParamAssignment:
        """One parameter with its values read (decision 0034 item 4)."""
        name = param.name
        folded = str(name).lower()
        if len(param.values) > 2:
            raise self._parse_error(
                param.values[2],
                f"`{name}=` takes one value or two, one for each output ({_TABLE}); Xyce stops on "
                "a third",
            )
        values = tuple(self._dig_logical(name, token) for token in param.values)
        extra = (
            values[1].span.start
            if len(values) == 2
            else _span(name).start
            if folded == "ic2"
            else None
        )
        if outputs == 1 and extra is not None:
            what = f"a second value of `{name}=`" if len(values) == 2 else f"`{name}=`"
            raise self._error_at(
                extra,
                f"{what} on `{gate}`, which has one output: it belongs to a type with two "
                f"outputs ({_TABLE}); Xyce ignores it",
            )
        name_span = _span(name)
        whole = Span(name_span.start, values[-1].span.end)
        if len(values) == 1:
            return ParamAssignment(str(name), values[0], whole, name_span)
        span = Span(values[0].span.start, values[-1].span.end)
        text = self._source.text[span.start : span.end]
        return ParamAssignment(str(name), ValueList(text, values, span), whole, name_span)

    def _dig_logical(self, name: Token, token: Token) -> Value | Identifier:
        """One value of a U parameter: ``TRUE`` or ``FALSE`` as a name, or a number or an
        expression; a bare one only in ``IC1=`` and ``IC2=``."""
        table = device_values("U")
        assert table is not None
        is_list = str(name).lower() == "ic"
        if token.type == _STRING:
            raise self._parse_error(
                token,
                f"`{token}` for `{name}=`: write `TRUE` or `FALSE` without quotes, or a number or "
                f"an expression in braces or single quotes ({_TABLE}); Xyce runs "
                '`"TRUE"`, `"FALSE"` and a quoted number, and stops on any other quoted word',
            )
        if token.type == _BARE and is_list:
            raise self._parse_error(
                token,
                f"`{token}` for `{name}=`: write an expression in braces (`{{{token}}}`); Xyce "
                "stops on a bare one in `IC=`",
            )
        if token.type != _WORD:
            return self._value(token)
        word = str(token)
        if word.lower() in LOGICAL_WORDS:
            return Identifier(word, _span(token))
        if is_list and word.lower() in ("t", "f"):
            raise self._parse_error(
                token,
                f"`{word}` for `{name}=`: write `TRUE` or `FALSE`, or `1` or `0`; Xyce stops on it "
                f"unless a `.PARAM` has that name (write `{{{word}}}` for one), although its "
                f"manual writes the logical values as T/F ({_TABLE})",
            )
        if word.lower() in ("t", "f"):
            raise self._parse_error(
                token,
                f"`{word}` for `{name}=`: Xyce stops on `T` and `F`, which {_TABLE} lists, though "
                "the text above it asks for TRUE and FALSE; write `TRUE` or `FALSE`, or `1` or `0`",
            )
        raise self._parse_error(
            token, logical_refusal(word, str(name), table.reference, reads_names=is_list)
        )
