"""The read-only netlist document (architecture §3 layer [3], decision 0006).

A :class:`Netlist` holds the source text and its parse (P1). Its lines, scopes, symbol tables,
references, topology and diagnostics are views over that parse; nothing is copied or edited.
Editing and ``save()`` are added by :class:`netlistmod.edit.Netlist`, which extends this class
(decision 0007); ``document/`` does not import ``edit/``.
"""

from __future__ import annotations

import os
from collections.abc import Mapping, Sequence
from typing import ClassVar, Self

from netlistmod.dialects import Dialect
from netlistmod.document.diagnostics import Diagnostic, collect_diagnostics
from netlistmod.document.index import Index, Reference, Scope
from netlistmod.document.lines import Lines, ScopePath
from netlistmod.document.topology import (
    Connection,
    ExpressionRead,
    Net,
    TopologySignature,
    TopologyView,
)
from netlistmod.grammar.mode import ReadMode
from netlistmod.model.nodes import (
    Component,
    ModelStatement,
    ParseResult,
    StepDirective,
    SubcktDefinition,
)
from netlistmod.model.transform import parse_as
from netlistmod.model.values import ParamAssignment
from netlistmod.source import DEFAULT_FALLBACKS, SourceText, Span


class Document:
    """The read-only queries that a netlist, a library and a section of a library share."""

    __slots__ = ("_diagnostics", "_index", "_mode", "_source", "_topology")

    _source: SourceText
    _mode: ReadMode
    _index: Index
    _topology: TopologyView
    _diagnostics: tuple[Diagnostic, ...]

    @property
    def _bounds(self) -> Span | None:
        """Where the lines stand in the source; ``None`` for the whole of it."""
        section = self._index.section
        if section is None:
            return None
        return Span(section.header_span.end, section.end_span.start)

    @property
    def dialect(self) -> Dialect:
        """The dialect the netlist was parsed with."""
        return self._mode.dialect

    @property
    def rkm(self) -> bool:
        """Whether RKM values were accepted."""
        return self._mode.rkm

    @property
    def strict(self) -> bool:
        """Whether the netlist was read, and is edited, in strict mode."""
        return self._mode.strict

    @property
    def source(self) -> SourceText:
        """The source text exactly as read (P1), which every span refers to."""
        return self._source

    def slice(self, span: Span) -> str:
        """The source text of ``span``."""
        return self._source.text[span.start : span.end]

    # Lines and scopes.

    @property
    def lines(self) -> Lines:
        """The top-level logical lines (decision 0006 item 2)."""
        return self._index.lines

    @property
    def scopes(self) -> tuple[Scope, ...]:
        """Every definition scope, depth first in source order, starting with the top level."""
        return self._index.scopes

    def scope(self, path: ScopePath = ()) -> Scope:
        """The scope at ``path``; ``KeyError`` if there is no such definition."""
        return self._index.scope(path)

    # Symbol tables (of the top level; other scopes through ``scope(path)``).

    @property
    def params(self) -> Mapping[str, tuple[ParamAssignment, ...]]:
        """Top-level parameters by folded name, every assignment in source order."""
        return self._index.root.params

    @property
    def models(self) -> Mapping[str, tuple[ModelStatement, ...]]:
        """Top-level models by folded name."""
        return self._index.root.models

    @property
    def subckts(self) -> Mapping[str, tuple[SubcktDefinition, ...]]:
        """Top-level subcircuit definitions by folded name."""
        return self._index.root.subckts

    def element(self, designator: str, *, scope: ScopePath = ()) -> Component:
        """The element with this designator in a scope (the first one if it is repeated).

        ``KeyError`` if there is none; elements of enclosing or nested scopes are not searched.
        """
        found = self._index.scope(scope)
        elements = found.elements.get(found.fold(designator))
        if not elements:
            raise KeyError(
                f"no element {designator!r} in {found.describe()}"
                f"{found._designator_hint(designator)}"
            )
        return elements[0]

    def elements(self, *, scope: ScopePath = (), recursive: bool = False) -> tuple[Component, ...]:
        """The elements of a scope in source order; ``recursive`` adds nested definitions."""
        found = self._index.scope(scope)
        lines = found.lines.walk() if recursive else iter(found.lines)
        return tuple(line.item for line in lines if isinstance(line.item, Component))

    # References.

    @property
    def references(self) -> tuple[Reference, ...]:
        """Every reference in the netlist, in source order, each resolved or not."""
        return self._index.references

    def references_to_param(self, name: str, *, scope: ScopePath = ()) -> tuple[Reference, ...]:
        """The references that resolve to the parameter ``name`` defined in ``scope``.

        A reference from a nested definition is included unless that definition masks the
        name with its own default or ``.param``. At the top level, an LTspice ``.step param`` of
        the name also defines it (``scoping.md`` S12).
        """
        found = self._index.scope(scope)
        definitions = found.params.get(found.fold(name), ())
        return tuple(
            reference
            for reference in self._index.references
            if reference.kind == "param"
            and (
                any(reference.target is definition for definition in definitions)
                or (
                    not scope
                    and isinstance(reference.target, StepDirective)
                    and found.fold(reference.name) == found.fold(name)
                )
            )
        )

    def resolve(self, reference: Reference) -> object | None:
        """The definition a reference resolves to, or ``None`` (``reference.target``)."""
        if not any(reference is known for known in self._index.references):
            raise ValueError("the reference does not belong to this netlist")
        return reference.target

    # Topology.

    @property
    def topology(self) -> TopologyView:
        """The read-only topology view."""
        return self._topology

    def nets(self, *, scope: ScopePath = ()) -> tuple[Net, ...]:
        """The nets used in a scope (see :meth:`TopologyView.nets`)."""
        return self._topology.nets(scope=scope)

    def elements_on_net(self, net: Net | str, *, scope: ScopePath = ()) -> tuple[Component, ...]:
        """The elements of a scope connected to ``net``."""
        return self._topology.elements_on_net(net, scope=scope)

    def connections(self, designator: str, *, scope: ScopePath = ()) -> tuple[Connection, ...]:
        """The terminals of one element and their nets."""
        return self._topology.connections(designator, scope=scope)

    def expression_reads(
        self, designator: str, *, scope: ScopePath = ()
    ) -> tuple[ExpressionRead, ...]:
        """The nets and sources an element's expressions read (``V(a)``, ``I(Vx)``), which its
        node list does not show; see :class:`ExpressionRead` (decision 0016 item 6)."""
        return self._topology.expression_reads(designator, scope=scope)

    def ports(self, subckt: str, *, scope: ScopePath = ()) -> tuple[Net, ...]:
        """The port nets of a subcircuit definition visible from ``scope``."""
        return self._topology.ports(subckt, scope=scope)

    def signature(self) -> TopologySignature:
        """The topology signature (§7.7).

        ``verify()`` and ``save()`` compare it with the one taken at load.
        """
        return self._topology.signature()

    # Diagnostics.

    @property
    def diagnostics(self) -> tuple[Diagnostic, ...]:
        """Every diagnostic, in source order; computed once at load, never raised (§8)."""
        return self._diagnostics


class Netlist(Document):
    """A parsed netlist with read-only queries; build it with ``load``, ``from_text`` or
    ``from_source``.

    The dialect is always explicit (no default, no detection). ``rkm=True`` accepts RKM values
    (decision 0004; ngspice only). ``strict=False`` also reads the dialect's documented
    non-strict forms, each of which has a ``NON_STRICT_SYNTAX`` diagnostic. Parsing errors raise
    ``ParseError`` or ``UnsupportedConstruct``; every other finding is a :class:`Diagnostic` in
    :attr:`diagnostics`. Name comparison follows the dialect (``names.md``).

    Scopes are definition scopes (decision 0006 item 5): ``scope=()`` is the top level and
    ``scope=("amp",)`` the body of ``.subckt amp``, shared by every instance. Names compare
    case-insensitively (``names.md``). Opaque ``.if`` blocks and ``.include``/``.lib`` files
    are not read: their elements, models and parameters are not seen (§7.8).
    """

    _library: ClassVar[bool] = False
    __slots__ = ("_result",)

    def __init__(
        self,
        source: SourceText,
        result: ParseResult,
        *,
        dialect: Dialect,
        rkm: bool,
        strict: bool = True,
    ) -> None:
        """Wrap a source and its parse; use the class constructors instead."""
        self._source = source
        self._result = result
        self._mode = ReadMode(dialect, rkm, strict, self._library)
        self._index = Index(result.items, source, result.dialect, library=self._library)
        self._topology = TopologyView(self._index)
        self._diagnostics = collect_diagnostics(
            self._index, source, indented=result.indented_comments
        )

    @classmethod
    def load(
        cls,
        path: str | os.PathLike[str],
        *,
        dialect: Dialect,
        rkm: bool = False,
        strict: bool = True,
        fallback_encodings: Sequence[str] = DEFAULT_FALLBACKS,
    ) -> Self:
        """Read and parse a file (bytes, no newline translation; decision 0001)."""
        source = SourceText.read(path, fallback_encodings=fallback_encodings)
        return cls.from_source(source, dialect=dialect, rkm=rkm, strict=strict)

    @classmethod
    def from_text(
        cls, text: str, *, dialect: Dialect, rkm: bool = False, strict: bool = True
    ) -> Self:
        """Parse decoded text; it is saved as UTF-8 without a BOM."""
        return cls.from_source(SourceText(text), dialect=dialect, rkm=rkm, strict=strict)

    @classmethod
    def from_source(
        cls, source: SourceText, *, dialect: Dialect, rkm: bool = False, strict: bool = True
    ) -> Self:
        """Parse a :class:`SourceText`."""
        result = parse_as(source, ReadMode(dialect, rkm, strict, cls._library))
        return cls(source, result, dialect=dialect, rkm=rkm, strict=strict)

    @property
    def text(self) -> str:
        """The decoded source text."""
        return self._source.text

    @property
    def parse_result(self) -> ParseResult:
        """The typed top-level items, whose spans tile the source."""
        return self._result

    def to_bytes(self) -> bytes:
        """The original bytes: encoding, BOM and line endings unchanged (P3)."""
        return self._source.to_bytes()

    def __repr__(self) -> str:
        """Show the dialect and size."""
        return f"{type(self).__name__}({self.dialect.value}, {len(self.lines)} lines)"
