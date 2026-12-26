"""Find the names a formula refers to, with the strict formula grammar (``formula.lark``).

This is the best-effort identifier scan of architecture §8, done by a grammar (P13): the
tokens come from a parse of the formula text, never from string scanning. The document layer
maps each token's offsets (relative to the formula text) to source spans.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from importlib.resources import files
from typing import Literal

from lark import Lark, Token, Tree
from lark.exceptions import LarkError

from netlistmod.dialects import _XYCE, Dialect
from netlistmod.grammar._parser_cache import load_parser

_RESERVED = "formula-reserved.json"
# The formula grammar of each dialect; a dialect without one fails loudly instead of scanning with
# another dialect's rules.
_GRAMMARS = {
    Dialect.NGSPICE: "formula.lark",
    Dialect.LTSPICE: "formula_ltspice.lark",
    _XYCE: "formula_xyce.lark",
}

FormulaTokenKind = Literal["parameter", "reserved", "function", "node", "source"]


@dataclass(frozen=True, slots=True)
class FormulaToken:
    """A name in a formula; ``start`` and ``end`` are offsets into the formula text.

    ``kind`` is ``"parameter"`` for a bare identifier that may name a parameter,
    ``"reserved"`` for a bare word of the dialect's reserved list or its constants,
    ``"function"`` for the name of a call, and ``"node"`` or ``"source"`` for the argument of
    ``v(...)`` or ``i(...)``.
    """

    kind: FormulaTokenKind
    text: str
    start: int
    end: int


@lru_cache(maxsize=None)
def build_formula_parser(dialect: Dialect) -> Lark:
    """Build or retrieve the strict LALR parser of a dialect's formula grammar."""
    grammar = _GRAMMARS.get(dialect)
    if grammar is None:
        raise ValueError(f"No formula grammar is defined for {dialect.display_name}")
    return load_parser(grammar)


@lru_cache(maxsize=None)
def reserved_words(dialect: Dialect) -> frozenset[str]:
    """The lower-case bare words a dialect's formulas read as something other than a parameter.

    In LTspice a definition of the name in scope wins over the word (``scoping.md`` S11).
    """
    resource = files("netlistmod.grammar") / _RESERVED
    parsed = json.loads(resource.read_text(encoding="utf-8"))
    if not isinstance(parsed, dict):
        raise ValueError("formula-reserved.json must contain a list of words per dialect")
    if dialect.value not in parsed:
        raise ValueError(f"No formula reserved words are defined for {dialect.display_name}")
    table = parsed[dialect.value]
    if not isinstance(table, dict) or not isinstance(table.get("words"), list):
        raise ValueError("formula-reserved.json must contain a list of words per dialect")
    return frozenset(str(word).lower() for word in table["words"])


@lru_cache(maxsize=None)
def constant_words(dialect: Dialect) -> frozenset[str]:
    """The lower-case constants a dialect's formulas read as a value, beside its reserved words,
    that a definition may not have but a function argument masks (xyce's ``TRUE`` and ``FALSE``,
    ``scoping.md`` S14); empty for a dialect that lists none."""
    resource = files("netlistmod.grammar") / _RESERVED
    parsed = json.loads(resource.read_text(encoding="utf-8"))
    table = parsed.get(dialect.value) if isinstance(parsed, dict) else None
    constants = table.get("constants", []) if isinstance(table, dict) else None
    if not isinstance(constants, list):
        raise ValueError(f"No formula constants can be read for {dialect.display_name}")
    return frozenset(str(word).lower() for word in constants)


@lru_cache(maxsize=None)
def builtin_functions(dialect: Dialect) -> frozenset[str]:
    """The lower-case names of a dialect's built-in functions, for a dialect whose formulas may
    call user-defined functions (xyce's ``.FUNC``): a call to one of these is not a reference.
    ``ValueError`` for a dialect that lists none."""
    resource = files("netlistmod.grammar") / _RESERVED
    parsed = json.loads(resource.read_text(encoding="utf-8"))
    table = parsed.get(dialect.value) if isinstance(parsed, dict) else None
    if not isinstance(table, dict) or not isinstance(table.get("functions"), list):
        raise ValueError(f"No built-in functions are listed for {dialect.display_name}")
    return frozenset(str(name).lower() for name in table["functions"])


def parse_formula(text: str, dialect: Dialect) -> tuple[FormulaToken, ...] | None:
    """Return the names in ``text`` in source order, or ``None`` if it does not parse.

    A formula the grammar does not accept is not an error here: the scan is best effort, and
    the solver is the judge of an expression (non-goal 6).
    """
    try:
        tree = build_formula_parser(dialect).parse(text)
    except LarkError:
        return None
    tokens: list[FormulaToken] = []
    reserved = reserved_words(dialect) | constant_words(dialect)
    if isinstance(tree, Token):
        tokens.extend(_leaf(tree, None, reserved))
    else:
        _collect(tree, tokens, reserved)
    return tuple(sorted(tokens, key=lambda token: token.start))


def _collect(tree: Tree[Token], tokens: list[FormulaToken], reserved: frozenset[str]) -> None:
    """Add the names under ``tree``, in no order. A long expression nests once per operator, so
    the walk keeps its own stack."""
    stack = [tree]
    while stack:
        node = stack.pop()
        for child in node.children:
            if isinstance(child, Tree):
                stack.append(child)
            else:
                tokens.extend(_leaf(child, node.data, reserved))


def _leaf(token: Token, rule: str | None, reserved: frozenset[str]) -> tuple[FormulaToken, ...]:
    """The name a token stands for in the rule that holds it, if any."""
    # An alias from an imported grammar carries its module's prefix (formula_ltspice.lark).
    rule = rule.rpartition("__")[2] if rule is not None else None
    kind: FormulaTokenKind
    if token.type == "IDENT":
        if rule == "call":
            kind = "function"
        elif str(token).lower() in reserved:
            kind = "reserved"
        else:
            kind = "parameter"
    elif token.type == "NAME":
        kind = "source" if rule == "current" else "node"
    else:
        return ()
    start = int(token.start_pos or 0)
    return (FormulaToken(kind, str(token), start, start + len(token)),)
