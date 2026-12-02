"""Rules for the xyce Y devices: the designator `Y<type>!<name>` (decision 0033 items 2 and 3,
decision X-D4) and the five devices YTRANSLINE, YDELAY, YLIN, YACC and YMEMRISTOR (decision 0033
item 7).

A Y line writes its type and its name as two fields; everywhere else Xyce names the device
`Y<type>!<name>`, so the designator joins the two as written (`YDELAY d1` is `"YDELAY!d1"`) and its
span runs from the type's first character to the name's last: its slice is the two fields as
written, with the gap between them (decision 0033 item 2). The device rules build their element
with :meth:`YDeviceRules._y_element`, which also keeps the comments of that gap.

After the name every name is one field (``y_word``), classified here by its place, as on xyce's S
and W: each device's nodes, an exact count (YLIN's an even one of at least two), then its model
where it has one; then the device's closed list of parameters (the grammar's), which must follow
the names. The per-device facts are the ``_SHAPES`` table.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal, NoReturn

from lark import Token

from netlistmod.dialects import fold_name
from netlistmod.model._rules_elements import ElementsRules, noeq_refusal
from netlistmod.model._tree import _common, _Element, _Field, _field_token, _Item, _span
from netlistmod.model.nodes import (
    AcceleratedMass,
    IdealDelay,
    LinearDevice,
    LumpedLine,
    Memristor,
    Node,
)
from netlistmod.model.values import Formula, Identifier, ModelReference, ParamAssignment
from netlistmod.model.xyce_values import LOGICAL_WORDS, device_values, logical_refusal
from netlistmod.source import Span

# The grammar's terminal for a YDELAY value that is one bare word (decision 0033 item 8).
_WORD = "YDL_WORD"


@dataclass(frozen=True, slots=True)
class _YWord:
    """A name after a Y line's name: a node or the model, by its place."""

    token: Token


@dataclass(frozen=True, slots=True)
class _YRefused:
    """A field that ends a Y line only to be refused: a `name=` outside the device's list
    (``unlisted``) or a braced or quoted field (``extra``)."""

    token: Token
    kind: Literal["unlisted", "extra"]


@dataclass(frozen=True, slots=True)
class _YShape:
    """What one Y device takes (decision 0033 item 7): its node count (``None``: an even count of
    at least two), the nodes as its message names them, its model type (``None``: none), its
    parameters as written in the manual and those it requires, the manual's section for its
    form and the table of its parameters, and what Xyce does with a name after its fields."""

    nodes: int | None
    form: str
    model: str | None
    params: tuple[str, ...]
    required: dict[str, str]
    section: str
    table: str
    extra: str


# What Xyce does with a refused parameter where it does not stop (X-M6 B6, probed): on YLIN it
# takes an undocumented `M=` and ignores it (`M=0` stops, "must be non-negative").
_XYCE_IGNORES: dict[tuple[str, str], str] = {
    ("YLIN", "M"): "Xyce takes an undocumented `M=` here and ignores it (`M=0` stops)",
}


_SHAPES: dict[str, _YShape] = {
    "YTRANSLINE": _YShape(
        nodes=2,
        form="two nodes, the input and the output port",
        model="TRANSLINE",
        params=("LEN", "LUMPS"),
        required={"LEN": "the line's length, and Xyce fails at the operating point without it"},
        section="Xyce reference manual §2.3.26 p771",
        table="Xyce reference manual Table 2-154 p771",
        extra=(
            "Xyce takes the first name after the nodes that names a model and silently drops any "
            "name before it"
        ),
    ),
    "YDELAY": _YShape(
        nodes=4,
        form="four nodes, the output pair and then the control pair",
        model=None,
        params=("TD", "EXTRAPOLATION", "BPENABLED", "LINEARINTERP"),
        required={"TD": "the delay, and Xyce stops without it"},
        section="Xyce reference manual §2.3.27 p773",
        table="Xyce reference manual Table 2-156 p774",
        extra=(
            "Xyce stops on a fifth node or a positional value, and reads a model there, of a "
            "DELAY type its manual does not give"
        ),
    ),
    "YLIN": _YShape(
        nodes=None,
        form="an even number of nodes, at least two, a `(+, -)` pair for each port",
        model="LIN",
        params=(),
        required={},
        section="Xyce reference manual §2.3.24 p767",
        table="Xyce reference manual §2.3.24 p767",
        extra="",
    ),
    "YACC": _YShape(
        nodes=3,
        form="three nodes, the acceleration, the velocity and the position",
        model=None,
        params=("V0", "X0"),
        required={},
        section="Xyce reference manual §2.3.30 p785",
        table="Xyce reference manual §2.3.30 p785",
        extra="Xyce stops on a fourth node, a model or a positional value",
    ),
    "YMEMRISTOR": _YShape(
        nodes=2,
        form="two nodes, (+) and then (-)",
        model="MEMRISTOR",
        params=("IVRELATION", "XO"),
        required={},
        section="Xyce reference manual §2.3.32 p797",
        table="Xyce reference manual Tables 2-168, 2-170 and 2-172 p799–801",
        extra=(
            "Xyce takes the first name after the nodes that names a model and silently drops any "
            "name before it"
        ),
    ),
}


def y_designator(kind: Token, name: Token) -> Token:
    """The designator of a Y line: its type and its name as written, joined by `!`, as one token
    whose positions run from the type's first character to the name's last."""
    return Token(
        "Y_DESIGNATOR",
        f"{kind}!{name}",
        start_pos=kind.start_pos,
        line=kind.line,
        column=kind.column,
        end_line=name.end_line,
        end_column=name.end_column,
        end_pos=name.end_pos,
    )


def _listed(names: tuple[str, ...]) -> str:
    written = [f"`{name}=`" for name in names]
    return written[0] if len(written) == 1 else f"{', '.join(written[:-1])} and {written[-1]}"


class YDeviceRules(ElementsRules):
    """Rules for the Y line's designator and the five Y devices X-M6 reads."""

    def y_name(self, children: list[Any]) -> _Field:
        return self._field(children, lambda token: token)

    def y_word(self, children: list[Any]) -> _Field:
        return self._field(children, _YWord)

    def y_unlisted(self, children: list[Any]) -> _Field:
        return _Field(_YRefused(_field_token(children), "unlisted"), ())

    def y_extra(self, children: list[Any]) -> _Field:
        return _Field(_YRefused(_field_token(children), "extra"), ())

    def ytl_param(self, children: list[Any]) -> _Field:
        return self.param(children)

    def ydl_param(self, children: list[Any]) -> _Field:
        # A bare word is kept as a name until _y_values reads it by the parameter's kind.
        token = children[-1]
        if not (isinstance(token, Token) and token.type == _WORD):
            return self.param(children)

        def build(name: Token) -> ParamAssignment:
            value = Identifier(str(token), _span(token))
            name_span = _span(name)
            return ParamAssignment(
                str(name), value, Span(name_span.start, value.span.end), name_span
            )

        return self._field(children, build)

    yac_param = ytl_param

    ymr_param = ytl_param

    def _y_element(self, children: list[Any]) -> _Element:
        """The element of a Y line, whose first two children are its type and its ``y_name``: the
        designator is joined, and the comments of the gap between them come first."""
        kind, name = children[0], children[1]
        assert isinstance(kind, Token) and isinstance(name, _Field)
        assert isinstance(name.node, Token)
        element = _Element([y_designator(kind, name.node), *children[2:]])
        element.comments = (*name.comments, *element.comments)
        return element

    def ytransline(self, children: list[Any]) -> _Item:
        element, nodes, model, params = self._y_device(children)
        assert model is not None
        return _Item(
            element.end,
            lambda span: LumpedLine(
                **_common(element, span, nodes=nodes, params=params), model=model
            ),
        )

    def ydelay(self, children: list[Any]) -> _Item:
        element, nodes, _, params = self._y_device(children)
        return _Item(
            element.end,
            lambda span: IdealDelay(**_common(element, span, nodes=nodes, params=params)),
        )

    def ylin(self, children: list[Any]) -> _Item:
        element, nodes, model, params = self._y_device(children)
        assert model is not None
        return _Item(
            element.end,
            lambda span: LinearDevice(
                **_common(element, span, nodes=nodes, params=params), model=model
            ),
        )

    def yacc(self, children: list[Any]) -> _Item:
        element, nodes, _, params = self._y_device(children)
        return _Item(
            element.end,
            lambda span: AcceleratedMass(**_common(element, span, nodes=nodes, params=params)),
        )

    def ymemristor(self, children: list[Any]) -> _Item:
        element, nodes, model, params = self._y_device(children)
        assert model is not None
        return _Item(
            element.end,
            lambda span: Memristor(
                **_common(element, span, nodes=nodes, params=params), model=model
            ),
        )

    def _y_device(
        self, children: list[Any]
    ) -> tuple[_Element, tuple[Node, ...], ModelReference | None, tuple[ParamAssignment, ...]]:
        """Read a Y device's fields by its shape (decision 0033 item 7): the names, then its
        parameters; refused, in source order: a name after a parameter, a wrong node count, a
        name after the nodes and the model, a field that ends the line only to be refused, a
        parameter written twice, a required parameter left out, and a logical value that is
        another word."""
        kind = str(children[0]).upper()
        shape = _SHAPES[kind]
        element = self._y_element(children)
        designator = str(element.designator)
        params: list[ParamAssignment] = []
        words: list[Token] = []
        refused: _YRefused | None = None
        for field in element.fields:
            if isinstance(field, _YWord):
                if params:
                    self._y_late_word(kind, field.token, params[-1])
                words.append(field.token)
            elif isinstance(field, ParamAssignment):
                params.append(field)
            elif isinstance(field, _YRefused):
                refused = field
        # A value follows the last name when another name or a braced or quoted field does
        # (`LEN 1`, `LEN {1}`), not a `name=`, which comes after every name (X-M6 R1).
        valued = not params and refused is not None and refused.kind == "extra"
        nodes, model = self._y_names(
            kind, shape, designator, words, _span(element.designator), valued
        )
        if refused is not None:
            self._y_refused(kind, shape, refused, params)
        self._refuse_repeats(tuple(params))
        written = {fold_name(param.name, self._dialect) for param in params}
        for name, why in shape.required.items():
            if name.lower() not in written:
                end = max(
                    (_span(words[-1]).end if words else 0),
                    (params[-1].span.end if params else 0),
                )
                raise self._error_at(
                    end,
                    f"`{name}=` must be given on a {kind} line: {why} ({shape.table})",
                )
        return element, nodes, model, self._y_values(kind, tuple(params))

    def _y_names(
        self,
        kind: str,
        shape: _YShape,
        designator: str,
        words: list[Token],
        name_span: Span,
        valued: bool,
    ) -> tuple[tuple[Node, ...], ModelReference | None]:
        """The nodes and the model of a Y line from the names after its name, by place;
        ``valued``: a braced or quoted field follows the last name."""
        takes = f"{shape.form}" + (f", then its {shape.model} model" if shape.model else "")
        name = designator.split("!", 1)[1]
        hint = (
            f"; a Y line writes the type and then the name as two fields, so `{name}` is the name "
            f"of `{designator}`"
        )
        count_names = f"{len(words)} name" + ("" if len(words) == 1 else "s")
        if shape.nodes is None:
            count = len(words) - 1
            if count < 2 or count % 2:
                end = _span(words[-1]).end if words else name_span.end
                raise self._error_at(
                    end,
                    f"`{designator}` has {count_names} after its name: a {kind} line takes "
                    f"{takes} ({shape.section}), and Xyce stops on any other "
                    f"count{hint}",
                )
            node_words = words[:-1]
            model_word: Token | None = words[-1]
        else:
            wanted = shape.nodes + (1 if shape.model else 0)
            if len(words) < wanted:
                end = _span(words[-1]).end if words else name_span.end
                raise self._error_at(
                    end,
                    f"`{designator}` has {count_names} after its name: a {kind} line takes "
                    f"{takes} ({shape.section}), and Xyce stops on it{hint}",
                )
            if len(words) > wanted:
                self._y_extra_word(
                    kind, shape, words[wanted], words[wanted - 1], valued or len(words) > wanted + 1
                )
            node_words = words[: shape.nodes]
            model_word = words[shape.nodes] if shape.model else None
        nodes = tuple(Node(str(word), _span(word)) for word in node_words)
        if model_word is None:
            return nodes, None
        model = self._model_not_number(
            ModelReference(str(model_word), _span(model_word)), f"the name after the {kind} nodes"
        )
        if ":" in model.model_name:
            raise self._parse_error(
                model_word,
                f"`{model_word}` is in the model's place (the name after the {kind} nodes), and a "
                "model name cannot hold `:`",
            )
        return nodes, model

    def _y_extra_word(
        self, kind: str, shape: _YShape, word: Token, before: Token, valued: bool
    ) -> NoReturn:
        """Refuse the first name after a Y device's nodes and model: a listed parameter without
        `=`, which Xyce runs when a value follows (``valued``) and stops on otherwise, or any
        other name."""
        listed = {name.lower(): name for name in shape.params}
        if str(word).lower() in listed:
            raise self._parse_error(word, noeq_refusal(str(word), valued, kind, shape.section))
        place = f"after the model `{before}`" if shape.model else f"after the {kind} nodes"
        takes = f"{shape.form}" + (f", then its {shape.model} model" if shape.model else "")
        raise self._parse_error(
            word,
            f"`{word}` {place}: a {kind} line takes {takes}, then only {_listed(shape.params)} "
            f"({shape.section}); {shape.extra}",
        )

    def _y_late_word(self, kind: str, word: Token, last: ParamAssignment) -> NoReturn:
        raise self._parse_error(
            word,
            f"`{word}` after `{last.name}=`: a {kind} line takes its names first, then only "
            "`name=value` parameters, and Xyce stops on a positional field",
        )

    def _y_refused(
        self, kind: str, shape: _YShape, refused: _YRefused, params: list[ParamAssignment]
    ) -> NoReturn:
        token = refused.token
        if refused.kind == "extra":
            after = f"after `{params[-1].name}=`" if params else f"after the {kind} names"
            raise self._parse_error(
                token,
                f"`{token}` {after}: a {kind} line takes only `name=value` parameters after its "
                "names, and Xyce stops on a positional value",
            )
        if not shape.params:
            raise self._parse_error(
                token,
                f"`{token}=`: a {kind} line takes no instance parameters ("
                f"{shape.section}); its parameters, its Touchstone file among them, are on its "
                f"{shape.model} `.MODEL` line, and "
                + _XYCE_IGNORES.get((kind, str(token).upper()), "Xyce stops on one here"),
            )
        raise self._parse_error(
            token,
            f"`{token}=`: a {kind} line takes only {_listed(shape.params)} ("
            f"{shape.table}), and Xyce stops on any other parameter",
        )

    def _y_values(
        self, kind: str, params: tuple[ParamAssignment, ...]
    ) -> tuple[ParamAssignment, ...]:
        """A Y device's parameters with each bare word read (decision 0033 item 8): on a logical
        parameter `TRUE` or `FALSE`, in any case, is a name, not a parameter reference, and any
        other word is refused; on another parameter it is a bare expression (decision X-D5).
        Numbers and other expressions are as written."""
        table = device_values(kind)
        read: list[ParamAssignment] = []
        for param in params:
            value = param.value
            if isinstance(value, Identifier):
                logical = table is not None and table.kinds.get(param.name.lower()) == "logical"
                if not logical:
                    formula = Formula(value.name, "", value.span)
                    param = ParamAssignment(param.name, formula, param.span, param.name_span)
                elif value.name.lower() not in LOGICAL_WORDS:
                    assert table is not None
                    raise self._error_at(
                        value.span.start, logical_refusal(value.name, param.name, table.reference)
                    )
            read.append(param)
        return tuple(read)
