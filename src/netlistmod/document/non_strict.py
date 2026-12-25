"""The forms a netlist holds that only non-strict mode reads.

One place finds them, so the ``NON_STRICT_SYNTAX`` diagnostics and ``Netlist.to_strict()`` cannot
disagree on what is non-strict. The typed nodes say it: no text is read again (P13).
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Literal

from netlistmod.dialects import _XYCE, Dialect
from netlistmod.document.index import Index
from netlistmod.model.nodes import CurrentSource, End, SourceSpec, VoltageSource
from netlistmod.source import SourceText, Span

# The spec entry of each form, by dialect; None where the form is strict syntax (xyce's functions).
_MISSING_END: dict[Dialect, str] = {
    Dialect.NGSPICE: "NG-NST-001",
    Dialect.LTSPICE: "LT-NST-001",
    _XYCE: "XY-NST-001",
}
_BARE_FUNCTION: dict[Dialect, str | None] = {
    Dialect.NGSPICE: "NG-NST-002",
    Dialect.LTSPICE: "LT-NST-002",
    _XYCE: None,
}


@dataclass(frozen=True, slots=True)
class NonStrictForm:
    """One non-strict form: which it is, where, the message of its diagnostic and, for a
    function, its node."""

    kind: Literal["missing_end", "bare_function"]
    span: Span
    message: str
    spec: SourceSpec | None = None


def non_strict_forms(index: Index, source: SourceText) -> Iterator[NonStrictForm]:
    """Every non-strict form of the netlist, subcircuit bodies included, in source order."""
    for line in index.lines.walk():
        item = line.item
        if isinstance(item, VoltageSource | CurrentSource):
            spec = item.stimulus
            if spec is not None and spec.non_strict:
                yield NonStrictForm(
                    "bare_function",
                    spec.span,
                    f"the arguments of `{spec.name}` are written without parentheses "
                    f"({_BARE_FUNCTION[index.dialect]}); to_strict() adds them",
                    spec,
                )
    if index.lines.find(End) is None:
        end = len(source.text)
        yield NonStrictForm(
            "missing_end",
            Span(end, end),
            f"the netlist has no `.end` ({_MISSING_END[index.dialect]}); to_strict() adds it",
        )
