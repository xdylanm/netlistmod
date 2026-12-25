"""Subcircuit parameters that have no default and come from the ``X`` lines (decision 0040 item 1).

On LTspice and Xyce a parameter that a definition's body reads, with no default and no definition
in an enclosing scope, takes the value an instance passes. Both solvers look a name up where the
definition stands, never where it is called (``scoping.md`` of each). So a read is supplied when
every instance of its definition passes the name, or every instance of an enclosing definition
does; otherwise each ``X`` line that leaves the name out is reported. A name that an instance's
parameter cannot define (xyce's multiplier ``m``) stays unresolved, and no line is reported for it.
ngspice 47 stops on a passed parameter without a default, so there a read is unresolved whatever
the instances pass.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from netlistmod.dialects import _XYCE, Dialect
from netlistmod.document.index import Index, Reference, Scope, definition_scope
from netlistmod.model.nodes import SubcktInstance

# Whether an instance's parameter defines a name that its definition gives no default.
_INSTANCES_DEFINE: dict[Dialect, bool] = {
    Dialect.NGSPICE: False,
    Dialect.LTSPICE: True,
    _XYCE: True,
}
# Whether the solver leaves a default's expression unread when the instance passes that parameter
# (`q={p}` with `q=` passed and no `p`): Xyce 7.10 does, LTspice 26.1.1 stops on `p`.
_PASSED_DEFAULT_UNREAD: dict[Dialect, bool] = {
    Dialect.NGSPICE: False,
    Dialect.LTSPICE: False,
    _XYCE: True,
}
# The names that an instance's parameter does not define in the body: on xyce `m=` is the
# instance's multiplier, and Xyce 7.10 stops on a body that reads `m`. LTspice 26.1.1 reads it.
_DEFINE_NOTHING: dict[Dialect, frozenset[str]] = {
    Dialect.NGSPICE: frozenset(),
    Dialect.LTSPICE: frozenset(),
    _XYCE: frozenset({"m"}),
}


@dataclass(frozen=True, slots=True, eq=False)
class MissingParam:
    """A parameter that ``instance`` leaves out, although ``definition`` (the scope of its
    subcircuit) reads it and nothing else defines it; ``name`` is the first read's spelling."""

    instance: SubcktInstance
    definition: Scope
    name: str


def instance_params(index: Index) -> tuple[frozenset[Reference], tuple[MissingParam, ...]]:
    """The unresolved parameter reads that the instances supply, and the parameters that ``X``
    lines leave out, in source order of the lines and then of the first reads."""
    if not _INSTANCES_DEFINE[index.dialect]:
        return frozenset(), ()
    reads = {scope: _open_reads(index, scope) for scope in index.scopes}
    if not any(reads.values()):
        return frozenset(), ()
    instances: dict[Scope, list[SubcktInstance]] = {}
    for scope in index.scopes:
        for elements in scope.elements.values():
            for element in elements:
                if isinstance(element, SubcktInstance):
                    called = definition_scope(scope, element.subckt.name)
                    if called is not None:
                        instances.setdefault(called, []).append(element)
    # Each line's names are folded once, and the lines that lack a name are sought once for each
    # definition and name, so the work does not grow as lines times reads.
    nothing = _DEFINE_NOTHING[index.dialect]
    passed = {
        call.span.start: _passed_names(definition, call, nothing)
        for definition, calls in instances.items()
        for call in calls
    }
    lacked: dict[tuple[Scope, frozenset[str]], list[SubcktInstance]] = {}
    enclosing: dict[tuple[Scope, str], bool] = {}
    reported: set[tuple[Scope, str, frozenset[str]]] = set()
    supplied: set[Reference] = set()
    missing: dict[tuple[int, str], MissingParam] = {}
    for scope, found in reads.items():
        for read in found:
            key = scope.fold(read.name)
            if (scope, key) not in enclosing:
                enclosing[scope, key] = _from_enclosing(scope.parent, key, instances, passed)
            if enclosing[scope, key]:
                supplied.add(read)
                continue
            accepted = _accepted(scope, read)
            calls = instances.get(scope, [])
            if (scope, accepted) not in lacked:
                lacked[scope, accepted] = _lacking(calls, accepted, passed)
            lacking = lacked[scope, accepted]
            if calls and not lacking:
                supplied.add(read)
            if key in nothing or (scope, key, accepted) in reported:
                continue
            reported.add((scope, key, accepted))
            for call in lacking:
                missing.setdefault((call.span.start, key), MissingParam(call, scope, read.name))
    ordered = sorted(missing.values(), key=lambda entry: entry.instance.span.start)
    return frozenset(supplied), tuple(ordered)


def _open_reads(index: Index, scope: Scope) -> list[Reference]:
    """The parameter reads of a definition that nothing resolves; a device accessor (``R1:R``)
    and a sweep target are no parameters an instance could pass."""
    if scope.definition is None:
        return []
    return [
        reference
        for reference in index.scope_references[scope]
        if reference.kind == "param"
        and reference.target is None
        and ":" not in reference.name
        and reference not in index.sweep_targets
    ]


def _accepted(scope: Scope, read: Reference) -> frozenset[str]:
    """The folded names of which an instance must pass one for ``read`` to be defined or unread:
    its own and, on xyce, that of the default whose expression holds it."""
    names = {scope.fold(read.name)}
    assert scope.definition is not None
    if _PASSED_DEFAULT_UNREAD[scope.dialect] and read.owner is scope.definition:
        names.update(
            scope.fold(default.name)
            for default in scope.definition.params
            if default.span.start <= read.span.start < default.span.end
        )
    return frozenset(names)


def _passed_names(
    definition: Scope, instance: SubcktInstance, nothing: frozenset[str]
) -> frozenset[str]:
    """The folded names that an instance's parameters define in its definition."""
    return frozenset(definition.fold(param.name) for param in instance.params) - nothing


def _lacking(
    calls: list[SubcktInstance],
    names: frozenset[str],
    passed: Mapping[int, frozenset[str]],
) -> list[SubcktInstance]:
    """The instances that pass none of ``names``."""
    return [call for call in calls if passed[call.span.start].isdisjoint(names)]


def _from_enclosing(
    scope: Scope | None,
    key: str,
    instances: Mapping[Scope, list[SubcktInstance]],
    passed: Mapping[int, frozenset[str]],
) -> bool:
    """Whether every instance of an enclosing definition passes the folded name ``key``."""
    while scope is not None:
        calls = instances.get(scope, [])
        if calls and all(key in passed[call.span.start] for call in calls):
            return True
        scope = scope.parent
    return False
