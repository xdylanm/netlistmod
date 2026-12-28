"""Rules for typed statements and dot-commands (decision 0005)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal, NoReturn

from lark import Token, v_args
from lark.tree import Meta

from netlistmod.dialects import _XYCE, Dialect, fold_name
from netlistmod.model._numbers import reads_as_number, scaled_value
from netlistmod.model._rules_base import _SECTION_IN_SUBCKT
from netlistmod.model._rules_elements import ElementsRules
from netlistmod.model._tree import (
    _BARE_EXPRESSION,
    _RESERVED_PARAMS,
    _STEP_VARIATIONS,
    _Bare,
    _CodeParam,
    _comment_spans,
    _dot,
    _Element,
    _Ends,
    _Field,
    _field_tokens,
    _FileArgument,
    _Header,
    _Item,
    _ListKeyword,
    _MeasBody,
    _ModelParams,
    _Rest,
    _RParen,
    _span,
    _statement_end,
    _StepItem,
    _StepModelRef,
    _StepSweep,
    _Tail,
)
from netlistmod.model.model_types import builtin_model_types
from netlistmod.model.nodes import (
    AcDirective,
    BodyItem,
    DcDirective,
    DcSweep,
    End,
    EndsLine,
    GlobalDirective,
    IcDirective,
    LibSection,
    MeasureDirective,
    ModelStatement,
    Node,
    NodeCondition,
    NodesetDirective,
    OpDirective,
    OptionItem,
    OptionsDirective,
    OutputVector,
    ParamStatement,
    SaveDirective,
    StepDirective,
    SubcktDefinition,
    TempDirective,
    Title,
    TitleDirective,
    TranDirective,
)
from netlistmod.model.values import (
    ElementReference,
    Flag,
    Formula,
    FunctionDefinition,
    Identifier,
    ModelReference,
    NumericValue,
    ParamAssignment,
    Value,
    ValueList,
)
from netlistmod.model.xyce_values import LOGICAL_WORDS, logical_refusal, model_values
from netlistmod.source import Span

_CPL_MATRICES = frozenset({"r", "l", "g", "c"})
_LTRA_FLAGS = frozenset(
    {"nosteplimit", "steplimit", "nocontrol", "lininterp", "mixedinterp", "truncnr", "truncdontcut"}
)
_LTRA_FLAG_TERMINALS = frozenset(f"{flag.upper()}_KW" for flag in _LTRA_FLAGS)
# Whether a `.model` parameter written twice is refused: Xyce stops on it ("Duplicate specification
# of parameter"; xm1-tasks 5.1 point 18), while ngspice and LTspice read the line.
_MODEL_REPEAT_REFUSED: dict[Dialect, bool] = {
    Dialect.NGSPICE: False,
    Dialect.LTSPICE: False,
    _XYCE: True,
}
# The keywords of the statements that the solver silently ignores in a subcircuit body, which the
# refusal there says (xyce: the analyses, `.STEP`, `.OPTIONS`, `.MEAS`, `.DATA` and the closed
# list's untyped dot-commands, DOT_NAME and XY_SAVE_KW, decision 0028 item 2, and `.PRINT`,
# XY_PRINT_KW, decision 0029 item 5). Empty on ngspice and LTspice, whose message is unchanged.
_IGNORED_IN_BODY: dict[Dialect, frozenset[str]] = {
    Dialect.NGSPICE: frozenset(),
    Dialect.LTSPICE: frozenset(),
    _XYCE: frozenset(
        {
            "TRAN_KW",
            "DOT_AC_KW",
            "DOT_DC_KW",
            "OP_KW",
            "STEP_KW",
            "OPTIONS_KW",
            "OPTION_KW",
            "MEAS_KW",
            "MEASURE_KW",
            "DATA_BLOCK_KW",
            "DOT_NAME",
            "XY_SAVE_KW",
            "XY_PRINT_KW",
        }
    ),
}
_CODE_FORMS = {"vector": "a vector", "boolean": "a boolean", "string": "a quoted string"}
# The LTspice special function names (decision 0020 item 3) and DIGITAL: LTspice 26.1.1 stops on a
# `.model` line of one of these types on its own ("Expected model definition", M18 D2), since an
# A line names its function directly.
_LT_FUNCTION_TYPES = frozenset(
    {
        "buf",
        "and",
        "or",
        "xor",
        "schmitt",
        "dflop",
        "srflop",
        "varistor",
        "modulator",
        "ota",
        "phasedet",
        "counter",
        "samplehold",
        "digital",
    }
)
# The `.model` types a dialect refuses on a line of their own, keyed by dialect so that a missing
# entry fails loudly (decision 0026 item 6; xm2-tasks 5.1 point 6): LTspice's function types. On
# ngspice and xyce every type the grammar reads stands on its own line (xyce's model types are
# `model_types.py`'s).
_REFUSED_MODEL_TYPES: dict[Dialect, frozenset[str]] = {
    Dialect.NGSPICE: frozenset(),
    Dialect.LTSPICE: _LT_FUNCTION_TYPES,
    _XYCE: frozenset(),
}
# Why a dialect refuses ngspice's LTRA flags on a `.model` line, or None where it reads them; keyed
# by dialect as above. xyce's grammar offers any bare word there (model_flag), and every one is
# refused with this message, on every model type: Xyce silently ignores a bare word after the
# parameters, and its LTRA options are `name=value` (decision 0033 item 6; xm6-tasks 5.1 point 21).
_LTRA_FLAG_REFUSALS: dict[Dialect, str | None] = {
    Dialect.NGSPICE: None,
    Dialect.LTSPICE: "the LTspice reference lists only R, L, G, C and Len for LTRA",
    _XYCE: (
        "Xyce does not read a bare word on a `.MODEL` line as a parameter (after the parameters "
        "it silently ignores one); write each parameter as `name=value`, as `NOSTEPLIMIT=1`"
    ),
}
# Whether a `.model` value may be a word or a string, read through the per-type table of logical
# and path parameters (xyce: `model/xyce-values.json`, decision 0033 items 8 and 9). On ngspice and
# LTspice a word value is one of their own forms (a dotted value, a code model's boolean or
# string), checked elsewhere.
_WORD_VALUES: dict[Dialect, bool] = {
    Dialect.NGSPICE: False,
    Dialect.LTSPICE: False,
    _XYCE: True,
}


@dataclass(frozen=True, slots=True)
class _ModelValue:
    """A value after a ``.model`` parameter's value: the next value of a CPL matrix."""

    value: Value


def _function_type_reason(model_type: str) -> str:
    if model_type.lower() == "digital":
        return (
            f"`{model_type}` is not an LTspice model type: LTspice stops on this `.model` line, "
            "with or without parameters"
        )
    return (
        f"`{model_type}` is a special function, not a model type: LTspice stops on this `.model` "
        'line ("Expected model definition"); an A line names its function itself, '
        f"`A1 ... {model_type.upper()} Vhigh=5`"
    )


_NOISELESS_TYPES = frozenset({"d", "npn", "pnp", "lpnp", "vdmos", "nigbt", "pigbt", "sw"})
# The levels at which LTspice stops on the flag (decision 0042): 2 and up (on SW 3 and up), on D,
# VDMOS and SW also below 1; an IGBT takes any level.
_NOISELESS_ANY_LEVEL = frozenset({"nigbt", "pigbt"})
_NOISELESS_LEVEL_FROM_ONE = frozenset({"d", "vdmos", "sw"})


class StatementsRules(ElementsRules):
    """Rules for typed statements and dot-commands (decision 0005)."""

    def param_stmt(self, children: list[Any]) -> _Item:
        element = _Element(children)
        assignments = element.all(ParamAssignment)
        bare = element.optional(_Bare)
        if bare is not None:
            raise self._error_at(assignments[-1].value.span.start, _BARE_EXPRESSION)
        # An xyce `.PARAM` may also define functions (decision 0027 item 9).
        functions = element.all(FunctionDefinition)
        return _Item(
            element.end,
            lambda span: ParamStatement(
                **_dot(element, span), assignments=assignments, functions=functions
            ),
        )

    def param_def(self, children: list[Any]) -> _Field:
        def build(name: Token) -> ParamAssignment:
            if name.type in _RESERVED_PARAMS:
                raise self._parse_error(
                    name,
                    f"`{name}` is a reserved name (time, temper, hertz) and cannot be a parameter",
                )
            value = children[-1]
            if isinstance(value, _Bare):
                raise self._error_at(value.span.start, _BARE_EXPRESSION)
            built = self._value(value)
            name_span = _span(name)
            return ParamAssignment(
                str(name), built, Span(name_span.start, built.span.end), name_span
            )

        return self._field(children, build)

    param_comma = param_def

    def bare_value(self, children: list[Token]) -> _Bare:
        return _Bare(Span(_span(children[0]).start, _span(children[-1]).end))

    def bare_tail(self, children: list[Any]) -> _Field:
        return self._field(children, lambda token: _Bare(_span(token)))

    def model_ako(self, children: list[Any]) -> _Field:
        def build(token: Token) -> ModelReference:
            # AKO_REF is "ako:" and the base model name, one token.
            prefix = len("ako:")
            start = _span(token).start + prefix
            return ModelReference(str(token)[prefix:], Span(start, _span(token).end))

        return self._field(children, build)

    def model_stmt(self, children: list[Any]) -> _Item:
        element = _Element(children)
        name, model_type = element.all(Token)[:2]
        self._refuse_commas_to_the_name(element, _span(name), "the model name")
        if str(model_type).lower() in _REFUSED_MODEL_TYPES[self._dialect]:
            raise self._parse_error(model_type, _function_type_reason(str(model_type)))
        ako = element.optional(ModelReference)
        paren = element.optional(_ModelParams)
        fields = paren.fields if paren is not None else tuple(element.fields)
        params, flags = self._model_fields(str(model_type), fields)
        if _WORD_VALUES[self._dialect]:
            params = self._check_model_values(str(model_type), params)
        if _MODEL_REPEAT_REFUSED[self._dialect]:
            seen: set[str] = set()
            for param in params:
                folded = fold_name(param.name, self._dialect)
                if folded in seen:
                    raise self._error_at(
                        param.name_span.start,
                        f"`{param.name}=` is written twice on this `.model` line; "
                        f"{self._dialect.display_name} stops on a repeated model parameter",
                    )
                seen.add(folded)
        return _Item(
            element.end,
            lambda span: ModelStatement(
                **_dot(element, span),
                name=str(name),
                name_span=_span(name),
                model_type=str(model_type),
                model_type_span=_span(model_type),
                params=params,
                parenthesized=paren is not None,
                open_paren_span=paren.open_span if paren is not None else None,
                close_paren_span=paren.close_span if paren is not None else None,
                ako=ako,
                flags=flags,
            ),
        )

    def _model_fields(
        self, model_type: str, fields: tuple[object, ...]
    ) -> tuple[tuple[ParamAssignment, ...], tuple[Flag, ...]]:
        """The parameters and flags of a ``.model`` line, in order. The values after a CPL
        matrix's first one join it in a :class:`ValueList`, and LTRA's flags stay on an LTRA
        model (decision 0019)."""
        kind = model_type.lower()
        params: list[ParamAssignment] = []
        flags: list[Flag] = []
        extra: list[Value] = []
        previous: object = None
        for node in (*fields, None):
            if isinstance(node, _ModelValue):
                last = previous if isinstance(previous, ParamAssignment) else None
                if last is None:
                    raise self._error_at(
                        node.value.span.start,
                        "a value without a name: a `.model` value follows `name=`",
                    )
                if kind != "cpl" or last.name.lower() not in _CPL_MATRICES:
                    raise self._error_at(
                        node.value.span.start,
                        f"a second value for `{last.name}=`: only the R, L, G and C matrices of a "
                        "CPL model take a list of values (ngspice reads the first and ignores "
                        "the rest)",
                    )
                extra.append(node.value)
                continue
            previous = node
            if extra:
                last = params[-1]
                assert not isinstance(last.value, ValueList | Identifier)
                values = (last.value, *extra)
                span = Span(values[0].span.start, values[-1].span.end)
                params[-1] = ParamAssignment(
                    last.name,
                    ValueList(self._source.text[span.start : span.end], values, span),
                    Span(last.span.start, span.end),
                    last.name_span,
                )
                extra = []
            if isinstance(node, ParamAssignment):
                params.append(node)
            elif isinstance(node, _CodeParam):
                if kind in builtin_model_types(self._dialect):
                    raise self._error_at(
                        node.param.value.span.start,
                        f"{_CODE_FORMS[node.form]} for `{node.param.name}=` on a `{model_type}` "
                        "model: only a code model or an OSDI model (a type that is not a built-in "
                        "SPICE type) takes one (ngspice manual §8.1)",
                    )
                params.append(node.param)
            elif isinstance(node, Flag):
                if node.name.lower() in _LTRA_FLAGS and kind != "ltra":
                    raise self._error_at(
                        node.span.start,
                        f"`{node.name}` is a flag of an LTRA model (ngspice manual §6.2.1); "
                        f"ngspice ignores it on a `{model_type}` model",
                    )
                flags.append(node)
        self._check_noiseless(model_type, params, flags)
        return tuple(params), tuple(flags)

    def _check_noiseless(
        self, model_type: str, params: list[ParamAssignment], flags: list[Flag]
    ) -> None:
        flag = next((flag for flag in flags if flag.name.lower() == "noiseless"), None)
        if flag is None:
            return
        if model_type.lower() not in _NOISELESS_TYPES:
            raise self._error_at(
                flag.span.start,
                f"`{flag.name}` is not a flag of a `{model_type}` model: LTspice stops on it",
            )
        kind = model_type.lower()
        if kind in _NOISELESS_ANY_LEVEL:
            return
        for param in params:
            if param.name.lower() != "level":
                continue
            value = param.value
            # A number, also in braces or quotes. An expression is not evaluated (non-goal 6),
            # and LTspice reads a "+2" as no level at all.
            if not isinstance(value, NumericValue | Formula) or value.text.startswith("+"):
                continue
            text = value.text.strip()
            if isinstance(value, Formula) and not reads_as_number(text):
                continue
            level = scaled_value(text)
            if level is None:
                continue
            below_one = not text.startswith("-") and level < 1
            # An SW of level 2 runs, with a negative `vh`; without one LTspice stops anyway.
            too_high = level >= (3 if kind == "sw" else 2)
            if too_high or (below_one and kind in _NOISELESS_LEVEL_FROM_ONE):
                raise self._error_at(
                    flag.span.start,
                    f"`{flag.name}` on a `{model_type}` model with `level={value.text}`: "
                    "LTspice stops on the flag at this level",
                )

    def _check_model_values(
        self, model_type: str, params: tuple[ParamAssignment, ...]
    ) -> tuple[ParamAssignment, ...]:
        """Read an xyce `.MODEL` value that is a word or a string by the model type's table
        (decision 0033 items 8 and 9): a logical parameter takes `TRUE` or `FALSE`, in any case;
        a path parameter takes a word or a string, and a number there is a path as written, kept
        as text; any other word or string, and an expression as a path, are refused. Xyce 7.10
        reads a `.param` name as a value and stops on any other word, `T` and `F` among them; the
        library refuses both (`{p}` for a parameter; X-M6 R1). Returns the parameters, a path
        written as a number read as text."""
        table = model_values(model_type)
        checked: list[ParamAssignment] = []
        for param in params:
            value = param.value
            kind = table.kinds.get(param.name.lower()) if table is not None else None
            if kind == "path":
                assert table is not None
                checked.append(self._model_path(param, table.reference))
                continue
            checked.append(param)
            if isinstance(value, Formula) and value.delimiter == '"':
                raise self._error_at(
                    value.span.start,
                    f'`"{value.text}"` for `{param.name}=`: a `.MODEL` value is a number or an '
                    "expression in braces or quotes, and only a file's path is written in double "
                    "quotes",
                )
            if not isinstance(value, Identifier):
                continue
            word = value.name
            if kind == "logical" and word.lower() in LOGICAL_WORDS:
                continue
            if table is not None and kind == "logical":
                raise self._error_at(
                    value.span.start,
                    logical_refusal(word, param.name, table.reference, reads_names=True),
                )
            raise self._error_at(
                value.span.start,
                f"`{word}` for `{param.name}=`: a `.MODEL` value is a number or an expression in "
                f"braces or quotes (`{{{word}}}` for a parameter); Xyce reads a parameter name "
                f"there and stops on any other word; only a logical parameter takes a word, "
                f"`TRUE` or `FALSE`, and a path parameter a path",
            )
        return tuple(checked)

    def _model_path(self, param: ParamAssignment, reference: str) -> ParamAssignment:
        """A path parameter's value: a word or a double-quoted string as written, and a number
        as the path it spells (Xyce opens a file named `10`; probed in X-M6 B4); never an
        expression, which Xyce stops on (decision 0033 items 8 and 9)."""
        value = param.value
        if isinstance(value, NumericValue):
            text = Identifier(value.text, value.span)
            return ParamAssignment(param.name, text, param.span, param.name_span)
        if isinstance(value, Formula) and value.delimiter in ("{", "'"):
            written = self._source.text[value.span.start : value.span.end]
            raise self._error_at(
                value.span.start,
                f"`{written}` for `{param.name}=`: a file's path is written bare, without blanks, "
                f"or in double quotes, and Xyce stops on a path in braces or single quotes (Xyce "
                f'reference manual {reference}); write `"{value.text}"`',
            )
        return param

    def model_paren(self, children: list[Any]) -> _Field:
        fields = [child for child in children if isinstance(child, _Field)]
        comments = (*_comment_spans(children), *(c for f in fields for c in f.comments))
        inner = fields[-1].node
        if isinstance(inner, _ModelParams):
            # A gap before the parenthesis: the list is the nested field.
            return _Field(inner, comments)
        nodes = tuple(f.node for f in fields if not isinstance(f.node, _RParen))
        assert isinstance(inner, _RParen)  # the grammar ends the list with rparen
        open_paren = next(c for c in children if isinstance(c, Token) and c.type == "LPAR")
        return _Field(_ModelParams(nodes, _span(open_paren), inner.span), comments)

    def model_flag(self, children: list[Any]) -> _Field:
        def build(token: Token) -> Flag:
            refusal = _LTRA_FLAG_REFUSALS[self._dialect]
            # A WORD is xyce's bare word, which may be any word (its grammar has no flag terminal).
            if refusal is not None and (token.type in _LTRA_FLAG_TERMINALS or token.type == "WORD"):
                what = "an ngspice LTRA flag" if token.lower() in _LTRA_FLAGS else "a bare word"
                raise self._parse_error(token, f"`{token}` is {what}: {refusal}")
            return Flag(str(token), _span(token))

        return self._field(children, build)

    model_flag_first = model_flag

    def model_more(self, children: list[Any]) -> _Field:
        return self._field(children, lambda token: _ModelValue(self._value(token)))

    def model_text(self, children: list[Any]) -> _Field:
        return self.param(children)

    def rparen(self, children: list[Any]) -> _Field:
        return self._field(children, lambda token: _RParen(_span(token)))

    def subckt_def(self, children: list[Any]) -> _Item:
        header: _Header = children[0]
        items: list[_Item] = children[1:-1]
        ends: _Ends = children[-1]
        element = header.element
        name = element.all(Token)[0]

        def build(span: Span) -> SubcktDefinition:
            body: list[BodyItem] = []
            cursor = element.end
            for item in items:
                built = item.build(Span(cursor, item.end))
                if isinstance(built, LibSection):
                    raise self._error_at(built.name_span.start, _SECTION_IN_SUBCKT)
                assert not isinstance(built, Title | TitleDirective | End)
                body.append(built)  # type: ignore[arg-type]
                cursor = item.end
            ends_name = ends.name
            return SubcktDefinition(
                **_dot(element, span),
                name=str(name),
                name_span=_span(name),
                ports=element.all(Node),
                params=element.all(ParamAssignment),
                body=tuple(body),
                ends=EndsLine(
                    str(ends_name) if ends_name is not None else None,
                    _span(ends_name) if ends_name is not None else None,
                    Span(cursor, ends.end),
                    ends.comments,
                ),
                header_span=Span(span.start, element.end),
            )

        return _Item(ends.end, build)

    def subckt_header(self, children: list[Any]) -> _Header:
        element = _Element(children)
        self._refuse_commas_to_the_name(
            element, _span(element.all(Token)[0]), "the subcircuit name"
        )
        ports, params = element.all(Node), element.all(ParamAssignment)
        before = ports[-1].span if ports else _span(element.all(Token)[0])
        comma = self._comma_after(before.end, element.comments) if params else None
        if comma is not None and self._dialect is Dialect.NGSPICE:
            raise self._error_at(
                comma,
                f"a comma before `{params[0].name}=`, the first parameter of a `.subckt` line: "
                "ngspice can read it as part of the last port; write a blank instead",
            )
        return _Header(element)

    def subckt_port(self, children: list[Any]) -> _Field:
        def build(token: Token) -> Node:
            if token.type == "ZERO_PORT":
                raise self._parse_error(
                    token, "a subcircuit port cannot be `0` (ground); ports are external nodes"
                )
            return Node(str(token), _span(token))

        return self._field(children, build)

    @v_args(meta=True)
    def not_in_subckt(self, meta: Meta, children: list[Any]) -> NoReturn:
        keyword = str(children[0]) if isinstance(children[0], Token) else ".control"
        reason = (
            f"`{keyword}` is not allowed inside a subcircuit definition (`.subckt` ... `.ends`)"
        )
        ignored = _IGNORED_IN_BODY[self._dialect]
        if isinstance(children[0], Token) and children[0].type in ignored:
            reason += (
                f": {self._dialect.display_name} silently ignores it there, so write it at the "
                "top level"
            )
        raise self._error_at(meta.start_pos, reason)

    def ends_line(self, children: list[Any]) -> _Ends:
        element = _Element(children)
        return _Ends(element.optional(Token), element.comments, element.end)

    def tran_stmt(self, children: list[Any]) -> _Item:
        element = _Element(children)
        values = element.values()
        # LTspice's `.tran 1m` holds only tstop; the grammar requires both otherwise.
        tstep, tstop = (None, values[0]) if len(values) == 1 else (values[0], values[1])
        return _Item(
            element.end,
            lambda span: TranDirective(
                **_dot(element, span),
                tstep=tstep,
                tstop=tstop,
                tstart=values[2] if len(values) > 2 else None,
                tmax=values[3] if len(values) > 3 else None,
                uic=element.optional(Flag),
                modifiers=element.all(OptionItem),
            ),
        )

    def tran_modifier(self, children: list[Any]) -> _Field:
        def build(name: Token) -> OptionItem:
            tokens = _field_tokens(children)
            value = self._value(tokens[-1]) if len(tokens) > 1 else None
            name_span = _span(name)
            end = value.span.end if value is not None else name_span.end
            return OptionItem(str(name), name_span, value, Span(name_span.start, end))

        return self._field(children, build)

    def ac_stmt(self, children: list[Any]) -> _Item:
        element = _Element(children)
        file = element.optional(_FileArgument)
        listed = element.optional(_ListKeyword)
        values = element.values()
        if file is not None:
            variation_span = _span(file.keyword)
        elif listed is not None:
            variation_span = listed.span
        else:
            variation_span = _span(element.all(Token)[0])
        variation = self._source.text[variation_span.start : variation_span.end]
        ranged = file is None and listed is None
        return _Item(
            element.end,
            lambda span: AcDirective(
                **_dot(element, span),
                variation=variation,
                variation_span=variation_span,
                points=values[0] if ranged else None,
                fstart=values[1] if ranged else None,
                fstop=values[2] if ranged else None,
                frequencies=values if listed is not None else (),
                file=file.name if file is not None else None,
            ),
        )

    def ac_variation(self, children: list[Any]) -> _Field:
        return self._field(children, lambda token: token)

    def list_keyword(self, children: list[Any]) -> _Field:
        return self._field(children, lambda token: _ListKeyword(_span(token)))

    def file_argument(self, children: list[Any]) -> _Field:
        def build(keyword: Token) -> _FileArgument:
            name: Token = children[-1]
            return _FileArgument(keyword, Identifier(str(name), _span(name)))

        return self._field(children, build)

    meas_analysis = ac_variation

    def dc_stmt(self, children: list[Any]) -> _Item:
        element = _Element(children)
        sweeps = element.all(DcSweep)
        return _Item(element.end, lambda span: DcDirective(**_dot(element, span), sweeps=sweeps))

    def dc_sweep(self, children: list[_Field]) -> _Field:
        tokens = [child.node for child in children if isinstance(child.node, Token)]
        variation = tokens[0] if len(tokens) == 2 else None
        source = tokens[-1]
        assert isinstance(source, Token)
        values = tuple(
            child.node for child in children if isinstance(child.node, NumericValue | Formula)
        )
        listed = any(isinstance(child.node, _ListKeyword) for child in children)
        file = next((c.node.name for c in children if isinstance(c.node, _FileArgument)), None)
        ranged = not listed and file is None
        last = file if file is not None else values[-1]
        sweep = DcSweep(
            str(source),
            _span(source),
            values[0] if ranged else None,
            values[1] if ranged else None,
            values[2] if ranged else None,
            Span(_span(source).start, last.span.end),
            str(variation) if variation is not None else None,
            values if listed else (),
            file,
        )
        return _Field(sweep, tuple(c for child in children for c in child.comments))

    def dc_list_sweep(self, children: list[Any]) -> _Tail:
        # The statement's end is part of this rule: a value list is not delimited (LALR).
        return _Tail(self.dc_sweep(children[:-1]), *_statement_end(children[-1]))

    def op_stmt(self, children: list[Any]) -> _Item:
        element = _Element(children)
        return _Item(element.end, lambda span: OpDirective(**_dot(element, span)))

    def options_stmt(self, children: list[Any]) -> _Item:
        element = _Element(children)
        options = element.all(OptionItem)
        return _Item(
            element.end, lambda span: OptionsDirective(**_dot(element, span), options=options)
        )

    def option_item(self, children: list[Any]) -> _Field:
        def build(name: Token) -> OptionItem:
            tokens = _field_tokens(children)
            value: Value | Identifier | None = None
            if len(tokens) > 1:
                token = tokens[-1]
                value = (
                    Identifier(str(token), _span(token))
                    if token.type == "WORD"
                    else self._value(token)
                )
            name_span = _span(name)
            end = value.span.end if value is not None else name_span.end
            return OptionItem(str(name), name_span, value, Span(name_span.start, end))

        return self._field(children, build)

    def temp_stmt(self, children: list[Any]) -> _Item:
        element = _Element(children)
        values = element.values()
        return _Item(
            element.end,
            lambda span: TempDirective(**_dot(element, span), value=values[0], others=values[1:]),
        )

    def ic_stmt(self, children: list[Any]) -> _Item:
        element = _Element(children)
        conditions = element.all(NodeCondition)
        return _Item(
            element.end, lambda span: IcDirective(**_dot(element, span), conditions=conditions)
        )

    def nodeset_stmt(self, children: list[Any]) -> _Item:
        element = _Element(children)
        conditions = element.all(NodeCondition)
        return _Item(
            element.end,
            lambda span: NodesetDirective(**_dot(element, span), conditions=conditions),
        )

    def node_condition(self, children: list[Any]) -> _Field:
        def build(opener: Token) -> NodeCondition:
            # v( node ) = value: the node is the second field token, the value the last.
            tokens = _field_tokens(children)
            value = self._value(tokens[-1])
            node = Node(str(tokens[1]), _span(tokens[1])) if opener.type == "V_OPEN" else None
            return NodeCondition(node, value, Span(_span(opener).start, value.span.end))

        return self._field(children, build)

    nodeset_all = node_condition

    def current_condition(self, children: list[Any]) -> _Field:
        def build(opener: Token) -> NodeCondition:
            # i( L_REF ) = value: the inductor is the second field token, the value the last.
            tokens = _field_tokens(children)
            value = self._value(tokens[-1])
            current = ElementReference(str(tokens[1]), _span(tokens[1]))
            span = Span(_span(opener).start, value.span.end)
            return NodeCondition(None, value, span, current)

        return self._field(children, build)

    def save_stmt(self, children: list[Any]) -> _Item:
        element = _Element(children)
        vectors = element.all(OutputVector)
        return _Item(
            element.end, lambda span: SaveDirective(**_dot(element, span), vectors=vectors)
        )

    def output_vector(self, children: list[Any]) -> _Field:
        inner = children[-1]
        if isinstance(inner, OutputVector):
            # [gap] voltage_vector or current_vector; a comment line after a comma is in the gap.
            return _Field(inner, _comment_spans(children))
        return self._field(children, lambda token: OutputVector(str(token), _span(token)))

    def voltage_vector(self, children: list[Token]) -> OutputVector:
        opener, *names = _field_tokens(children)[:-1]
        span = Span(_span(opener).start, _span(children[-1]).end)
        return OutputVector(
            self._source.text[span.start : span.end],
            span,
            function=str(opener)[:-1],
            nodes=tuple(Node(str(name), _span(name)) for name in names),
        )

    def current_vector(self, children: list[Token]) -> OutputVector:
        opener, *names = _field_tokens(children)[:-1]
        function = str(opener)[:-1]
        if names[0].type == "SAVE_PATTERN":
            # A wildcard or hierarchical name (LTspice) refers to no single element.
            span = Span(_span(opener).start, _span(children[-1]).end)
            return OutputVector(self._source.text[span.start : span.end], span, function=function)
        if opener.type == "CURRENT_VARIANT_OPEN":
            raise self._parse_error(
                opener,
                f"`{function}(...)` is not implemented in ngspice (ngspice manual §11.6.2); "
                "save `i(...)` instead",
            )
        if len(names) > 1:
            raise self._parse_error(names[1], "`i(...)` takes one source name")
        span = Span(_span(opener).start, _span(children[-1]).end)
        return OutputVector(
            self._source.text[span.start : span.end],
            span,
            function=function,
            source=ElementReference(str(names[0]), _span(names[0])),
        )

    def meas_stmt(self, children: list[Any]) -> _Item:
        element = _Element(children)
        tokens = element.all(Token)
        analysis, result = (None, tokens[0]) if len(tokens) == 1 else tokens[:2]
        body = element.all(_MeasBody)[0]
        return _Item(
            element.end,
            lambda span: MeasureDirective(
                **_dot(element, span),
                analysis=str(analysis) if analysis is not None else None,
                analysis_span=_span(analysis) if analysis is not None else None,
                result=str(result),
                result_span=_span(result),
                body_text=body.text,
                body_span=body.span,
            ),
        )

    def meas_body(self, children: list[Any]) -> _Field:
        inner = children[-1]
        comments = _comment_spans(children)
        if isinstance(inner, _Field):
            return _Field(inner.node, (*comments, *inner.comments))
        # [gap] first text token, then the statement text.
        first: Token = children[-2]
        rest: _Rest = inner
        span = Span(_span(first).start, rest.text_end or _span(first).end)
        body = _MeasBody(self._source.text[span.start : span.end], span)
        return _Field(body, (*comments, *rest.comments))

    def global_stmt(self, children: list[Any]) -> _Item:
        element = _Element(children)
        nodes = element.all(Node)
        return _Item(element.end, lambda span: GlobalDirective(**_dot(element, span), nodes=nodes))

    def global_node(self, children: list[Any]) -> _Field:
        # xyce's `.GLOBAL` names, which take no `:` (decision 0027 item 3).
        return self.node(children)

    def step_stmt(self, children: list[Any]) -> _Item:
        element = _Element(children)
        tokens = element.all(Token)
        variation = next((t for t in tokens if t.type in _STEP_VARIATIONS), None)
        item = element.optional(_StepItem)
        source = next((t for t in tokens if t.type not in _STEP_VARIATIONS), None)
        model_ref = element.optional(_StepModelRef)
        sweep = element.all(_StepSweep)[0]
        if sweep.listed and variation is not None:
            raise self._parse_error(
                variation, f"`{variation}` cannot be combined with `list` in `.step` (reference)"
            )
        name = item.token if item is not None else source
        assert name is not None
        kind: Literal["param", "source", "temp", "model"]
        if item is not None:
            kind = item.kind
        else:
            kind = "model" if model_ref is not None else "source"
        ranged = not sweep.listed and sweep.file is None
        return _Item(
            element.end,
            lambda span: StepDirective(
                **_dot(element, span),
                kind=kind,
                name=str(model_ref.name) if model_ref is not None else str(name),
                name_span=model_ref.span if model_ref is not None else _span(name),
                model_type=(Identifier(str(name), _span(name)) if model_ref is not None else None),
                model=model_ref.model if model_ref is not None else None,
                variation=str(variation) if variation is not None else None,
                variation_span=_span(variation) if variation is not None else None,
                start=sweep.values[0] if ranged else None,
                stop=sweep.values[1] if ranged else None,
                increment=sweep.values[2] if ranged else None,
                values=sweep.values if sweep.listed else (),
                file=sweep.file,
            ),
        )

    def step_param(self, children: list[Any]) -> _Field:
        comments = _comment_spans(children)
        inner: _Field = children[-1]
        if isinstance(inner.node, _StepItem):
            return _Field(inner.node, (*comments, *inner.comments))
        assert isinstance(inner.node, Token)
        return _Field(_StepItem("param", inner.node), (*comments, *inner.comments))

    def step_temp(self, children: list[Any]) -> _Field:
        return self._field(children, lambda token: _StepItem("temp", token))

    def step_model_ref(self, children: list[Any]) -> _Field:
        def build(token: Token) -> _StepModelRef:
            # STEP_MODEL_REF is name(parameter), one token, so the model name is its head.
            span = _span(token)
            head = str(token).partition("(")[0]
            model = ModelReference(head, Span(span.start, span.start + len(head)))
            return _StepModelRef(str(token), span, model)

        return self._field(children, build)

    def step_sweep(self, children: list[Any]) -> _Tail:
        # The statement's end is part of this rule: a value list is not delimited (LALR).
        fields: list[_Field] = children[:-1]
        values = tuple(c.node for c in fields if isinstance(c.node, NumericValue | Formula))
        listed = any(isinstance(c.node, _ListKeyword) for c in fields)
        file = next((c.node.name for c in fields if isinstance(c.node, _FileArgument)), None)
        comments = tuple(comment for child in fields for comment in child.comments)
        sweep = _Field(_StepSweep(values, listed, file), comments)
        return _Tail(sweep, *_statement_end(children[-1]))
