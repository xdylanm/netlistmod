"""Immutable structural and element nodes produced by the dialect parsers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, TypeAlias

from netlistmod.dialects import Dialect
from netlistmod.model.values import (
    AcSpec,
    ElementReference,
    Flag,
    Formula,
    FunctionDefinition,
    Identifier,
    ModelReference,
    NumericValue,
    ParamAssignment,
    SubcktReference,
    Value,
)
from netlistmod.source import Span


@dataclass(frozen=True, slots=True)
class Title:
    """The first line of the netlist: an implicit title or an explicit ``.title`` statement.

    ``;``, ``$`` and ``//`` do not start a comment in it. ``command_span`` is the dot-command an
    implicit title starts with, as in ``.model D1 D``: the file may be a library, which has no
    title. ``None`` for any other title.
    """

    text: str
    explicit: bool
    span: Span
    command_span: Span | None = None


@dataclass(frozen=True, slots=True)
class TitleDirective:
    """A ``.title`` statement after the first line; it replaces the displayed title."""

    text: str
    span: Span


@dataclass(frozen=True, slots=True)
class BlankLine:
    """A whitespace-only physical line."""

    span: Span


@dataclass(frozen=True, slots=True)
class CommentLine:
    """A full-line comment, retained verbatim through its source span."""

    text: str
    span: Span


@dataclass(frozen=True, slots=True)
class UnknownDirective:
    """An untyped dot-command whose exact statement text is preserved.

    ``raw`` runs from the name to the end of the last non-comment text, so it excludes comments
    after that text but includes those on earlier lines of a continued statement.
    ``trailing_comments`` holds every end-of-line comment of the statement in source order.
    ``name_span`` covers the name (the parser always sets it; diagnostics are placed there).
    """

    name: str
    raw: str
    span: Span
    trailing_comments: tuple[Span, ...] = ()
    name_span: Span | None = None


@dataclass(frozen=True, slots=True)
class OpaqueBlock:
    """A preserved ``.control``, conditional or ``.lib`` … ``.endl`` block, or an xyce
    ``.DATA`` … ``.ENDDATA`` table (``kind`` ``data``, a :class:`DataTable`)."""

    kind: Literal["control", "if", "lib", "data"]
    span: Span


@dataclass(frozen=True, slots=True, kw_only=True)
class DataTable(OpaqueBlock):
    """An xyce ``.DATA name col... value... .ENDDATA`` table ([xyce-ref] §2.1.2 p26), an opaque
    block (``kind`` is ``data``) that ``DATA=`` on ``.AC``, ``.DC`` and ``.STEP`` names.

    ``keyword`` and ``keyword_span`` are the ``.DATA`` keyword as written; ``name`` is the table's
    name; ``columns`` its column names in order; ``rows`` the number of rows (the values divided by
    the columns). ``body_text`` is the source slice of ``body_span``, which runs from the first
    column to the last value, across ``+``, comment and blank lines; ``end_span`` covers the
    ``.ENDDATA`` keyword. The values are not typed. xyce only.
    """

    keyword: str
    keyword_span: Span
    name: Identifier
    columns: tuple[Identifier, ...]
    rows: int
    body_text: str
    body_span: Span
    end_span: Span


@dataclass(frozen=True, slots=True)
class OpaqueStatement:
    """An opaque ``.include`` or ``.lib`` statement; ``raw`` and comments as in UnknownDirective."""

    kind: Literal["include", "lib"]
    raw: str
    span: Span
    trailing_comments: tuple[Span, ...] = ()


@dataclass(frozen=True, slots=True)
class LibCall(OpaqueStatement):
    """An xyce ``.LIB`` call: an opaque ``lib`` statement whose ``entries`` are the names after
    the file, as written (``[xyce-ref]`` §2.1.16.1 p50). Xyce loads only the first of several."""

    entries: tuple[Identifier, ...] = ()


@dataclass(frozen=True, slots=True)
class End:
    """The required ``.end`` statement, including its terminator."""

    span: Span


@dataclass(frozen=True, slots=True)
class Node:
    """An element terminal as written.

    Net identity (ground aliases, case) is the document layer's: see the dialect's ``names.md``
    and ``Netlist.nets``.
    """

    name: str
    span: Span


@dataclass(frozen=True, slots=True)
class SourceSpec:
    """A source function of a V or I line (decision 0013), such as ``PULSE(0 1 1u)``.

    ``name`` is as written. ``args`` holds the values of its list in order, and ``params`` what it
    writes by name: a PWL's ``r=``, ``td=``, scale factors, ``file=`` and repeat count (``for``), a
    wave file's ``wavefile=`` and ``chan=``, and EXTERNAL's ``m=``. A file's path is an
    :class:`Identifier` or a quoted :class:`Formula`, and is never read. ``forever`` marks ``PWL
    REPEAT FOREVER``. ``span`` runs from the name to the end of the last part. ``non_strict``
    marks arguments written without the parentheses that strict mode wants, which only
    ``strict=False`` reads; it is never set on xyce, for ``EXTERNAL`` or for ``PWL file=``.

    On xyce (decision 0030 items 4 and 5) an argument may also be an :class:`Identifier`: PAT's
    DATA bit string (``b0101``), in the seventh place; PAT's ``R=`` and PWL's ``TD=`` and ``R=``
    are in ``params``, and so is PWL's ``FILE name``, as a parameter named ``FILE`` as written
    whose value is the path (written without ``=``).
    """

    name: str
    name_span: Span
    args: tuple[Value | Identifier, ...]
    params: tuple[ParamAssignment, ...]
    span: Span
    forever: bool = False
    non_strict: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class Component:
    """Base of every element line; only its subclasses are produced by the parser.

    ``span`` is the item span (it tiles the source like every top-level item). The designator,
    each node and each value have their own spans, which slice back to exactly their text. Two
    designators are not their slice, both on xyce and both Xyce's own name for the device. A Y
    device's line writes its type and its name as two fields, and its designator is the two joined
    by ``!`` as written (``"YDELAY!d1"`` for ``YDELAY d1``); ``designator_span`` runs from the
    type's first character to the name's last, so it slices to the two fields and the gap between
    them (decision 0033 item 2). A U's line writes its name, its type and, on some, ``(N)``, and
    its designator is ``U<type>!<name>``, with ``!<N>`` when N is written, each as written and
    without blanks (``"UINV!1"`` for ``U1 INV``, ``"UAND!1!2"`` for ``U1 AND ( 2 )``);
    ``designator_span`` runs from the name's first character to the type's last, or to the ``)`` of
    a written ``(N)`` (decision 0034 item 3). ``trailing_comments`` holds every end-of-line comment
    of the element in source order, those of these gaps among them.
    """

    designator: str
    designator_span: Span
    nodes: tuple[Node, ...]
    params: tuple[ParamAssignment, ...]
    span: Span
    trailing_comments: tuple[Span, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class _TwoTerminal(Component):
    """Fields shared by R, C and L: a value, a model, or both (architecture §5.3).

    ``value_keyword`` is the keyword as written when the value is given as ``r=1k``,
    ``capacitance={c0}`` and similar; it is ``None`` for a positional value. ``flags`` holds an
    LTspice ``noiseless``. ``value_keyword_span`` covers that keyword on xyce (decision 0027 item
    5) and ngspice (decision 0036), where an edit removes the keyword with its value; it is
    ``None`` for a positional value and on LTspice.
    """

    value: Value | None
    value_keyword: str | None
    model: ModelReference | None
    flags: tuple[Flag, ...] = ()
    value_keyword_span: Span | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class Resistor(_TwoTerminal):
    """An ``R`` line."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Capacitor(_TwoTerminal):
    """A ``C`` line. ``charge`` is the expression of the charge form (ngspice ``q=``, LTspice
    ``Q=``; decision 0016), and ``value`` is then ``None``. ``charge_keyword_span`` covers its
    keyword (``q``), so that an edit next to the charge keeps it (decision 0038); ``None`` without
    a charge."""

    charge: Formula | None = None
    charge_keyword_span: Span | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class Inductor(_TwoTerminal):
    """An ``L`` line. ``flux`` is the expression of LTspice's ``Flux=`` form (decision 0016), and
    ``value`` is then ``None``; LTspice's hysteretic core has no value and its parameters."""

    flux: Formula | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class MutualCoupling(Component):
    """A ``K`` line; its inductor references are topology but not nets, so ``nodes`` is empty.

    ``model`` is the CORE model an xyce K may name after the coupling (decision 0027 item 6),
    which makes it a nonlinear magnetic core; ``None`` otherwise, and always on ngspice and
    LTspice.
    """

    inductors: tuple[ElementReference, ...]
    value: Value
    model: ModelReference | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class _IndependentSource(Component):
    """Fields shared by V and I.

    ``dc_keyword`` records whether ``DC`` was written before the value. ``flags`` holds an
    LTspice current source's ``load``. ``stimulus`` is the source function, and ``distortion``
    holds ngspice's ``DISTOF1`` and ``DISTOF2``.
    """

    dc: Value | None
    dc_keyword: bool
    ac: AcSpec | None
    flags: tuple[Flag, ...] = ()
    stimulus: SourceSpec | None = None
    distortion: tuple[SourceSpec, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class VoltageSource(_IndependentSource):
    """A ``V`` line."""


@dataclass(frozen=True, slots=True, kw_only=True)
class CurrentSource(_IndependentSource):
    """An ``I`` line."""


@dataclass(frozen=True, slots=True, kw_only=True)
class PortSource(_IndependentSource):
    """An xyce ``P`` line, a port ([xyce-ref] §2.3.11 p231; decision 0030 item 6): a V source in
    series with ``Z0`` outside ``.LIN``. Its ``dc``, ``ac`` and ``stimulus`` are V's; ``port=``
    and ``Z0=`` are in ``params``, as written. xyce only. It is not a :class:`VoltageSource`, so
    an F or H that names it does not name a voltage source.
    """


@dataclass(frozen=True, slots=True, kw_only=True)
class Diode(Component):
    """A ``D`` line; the model is mandatory and ``flags`` holds ``off``.

    ``area`` is the positional area of an LTspice diode (``D1 a b dm 2``).
    """

    model: ModelReference
    flags: tuple[Flag, ...]
    area: Value | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class Transistor(Component):
    """Fields shared by Q, M, J and Z (decision 0014).

    ``nodes`` are the nodes as written: a 3-node Q's substrate is not added, although ngspice
    grounds it (§7.8). ``area`` is a positional area (J and Z, and an LTspice or xyce Q); a named
    ``area=`` is a parameter. ``flags`` holds ``off`` and, on an ngspice VDMOS, ``thermal``.
    """

    model: ModelReference
    flags: tuple[Flag, ...]
    area: Value | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class BipolarTransistor(Transistor):
    """A ``Q`` line."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Mosfet(Transistor):
    """An ``M`` line, a MOSFET or a VDMOS."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Jfet(Transistor):
    """A ``J`` line."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Mesfet(Transistor):
    """A ``Z`` line: a MESFET, or on LTspice an IGBT."""


@dataclass(frozen=True, slots=True)
class TablePoint:
    """One point of a :class:`Table`: two values ``(x, y)``, or three for FREQ ``(f, mag, phase)``.

    ``span`` runs from the first value to the last, parentheses excluded.
    """

    values: tuple[Value, ...]
    span: Span


@dataclass(frozen=True, slots=True)
class Table:
    """The points of a TABLE, ``table=``, FREQ or gate line (decision 0017 item 1).

    ``layout`` is ``"pairs"`` when each point is in its own parentheses and ``"flat"`` when one
    parenthesised list holds every value. ``format`` is FREQ's words as written (``DB``, ``MAG``,
    ``DEG``, ``RAD``, ``R_I``), empty for the other forms. ``span`` runs over the points, from the
    first opening parenthesis to the last closing one.
    """

    points: tuple[TablePoint, ...]
    layout: Literal["pairs", "flat"]
    format: tuple[str, ...]
    span: Span


@dataclass(frozen=True, slots=True, kw_only=True)
class ControlledSource(Component):
    """Fields shared by the dependent sources E, F, G and H (decisions 0015, 0016 and 0017).

    A linear line has ``value``, the gain: a voltage gain, transconductance, current gain or
    transresistance. Every other form has ``value`` ``None`` and ``form``, its keyword in lower
    case: ``"vol"``, ``"cur"`` or ``"value"`` (an ``expression``), ``"table"``, ``"poly"``,
    ``"laplace"``, ``"freq"``, ``"and"``, ``"or"``, ``"nand"`` or ``"nor"``.

    ``expression`` is the formula the line writes: the expression forms', ngspice's ``TABLE`` and
    ``FREQ`` input, and LTspice's ``Laplace=`` transfer function. ``table`` holds the points of
    TABLE, ``table=``, FREQ and the gates. ``dimension`` is POLY's or a gate's ``N`` as written,
    and ``coefficients`` POLY's coefficients. ``params`` holds ``m=`` (ngspice G, and F and G
    POLY) and LTspice's ``window=``, ``nfft=`` and ``mtol=``.
    """

    value: Value | None = None
    expression: Formula | None = None
    form: (
        Literal[
            "vol", "cur", "value", "table", "poly", "laplace", "freq", "and", "or", "nand", "nor"
        ]
        | None
    ) = None
    table: Table | None = None
    dimension: int | None = None
    coefficients: tuple[Value, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class Vcvs(ControlledSource):
    """An ``E`` line. ``nodes`` are the output pair, then the control pair."""

    @property
    def control_nodes(self) -> tuple[Node, ...]:
        """The positive and negative control nodes."""
        return self.nodes[2:]


@dataclass(frozen=True, slots=True, kw_only=True)
class Vccs(ControlledSource):
    """A ``G`` line. ``nodes`` are the output pair, then the control pair."""

    @property
    def control_nodes(self) -> tuple[Node, ...]:
        """The positive and negative control nodes."""
        return self.nodes[2:]


@dataclass(frozen=True, slots=True, kw_only=True)
class Cccs(ControlledSource):
    """An ``F`` line. ``control`` names the sources whose currents control it: one for the
    linear form, ``N`` in line order for POLY, and none for an LTspice ``value=`` line (its
    expression reads the currents)."""

    control: tuple[ElementReference, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class Ccvs(ControlledSource):
    """An ``H`` line. ``control`` names the sources whose currents control it: one for the
    linear form, ``N`` in line order for POLY, and none for an LTspice ``value=`` line (its
    expression reads the currents)."""

    control: tuple[ElementReference, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class Switch(Component):
    """Fields shared by S and W (decision 0015): the model and the initial state in ``flags``."""

    model: ModelReference
    flags: tuple[Flag, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class VoltageSwitch(Switch):
    """An ``S`` line. ``nodes`` are the switch pair, then the control pair."""

    @property
    def control_nodes(self) -> tuple[Node, ...]:
        """The positive and negative control nodes."""
        return self.nodes[2:]


@dataclass(frozen=True, slots=True, kw_only=True)
class CurrentSwitch(Switch):
    """A ``W`` line. ``control`` holds the one source whose current controls it."""

    control: tuple[ElementReference, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class ExpressionSwitch(Switch):
    """An xyce ``S`` line of the generic form (decision 0032 item 11): ``nodes`` are the switch
    pair, and ``expression`` is the ``CONTROL=`` formula that controls it, which a ``Formula``
    with delimiter ``""`` holds when it is bare. Only an xyce parse produces it."""

    expression: Formula


@dataclass(frozen=True, slots=True, kw_only=True)
class TransmissionLine(Component):
    """Base of the transmission lines T, O, U, Y and P (decision 0019) and xyce's YTRANSLINE
    (``LumpedLine``, decision 0033 item 10), for ``isinstance``.

    ``nodes`` are every node as written; every one is topology. The named parameters are in
    ``params``.
    """


@dataclass(frozen=True, slots=True, kw_only=True)
class _TwoPortLine(TransmissionLine):
    """A line with two ports, each a set of nodes and then its reference node."""

    @property
    def port1(self) -> tuple[Node, ...]:
        """Port 1's nodes: its signal node or nodes, then its reference node."""
        return self.nodes[: len(self.nodes) // 2]

    @property
    def port2(self) -> tuple[Node, ...]:
        """Port 2's nodes: its signal node or nodes, then its reference node."""
        return self.nodes[len(self.nodes) // 2 :]


@dataclass(frozen=True, slots=True, kw_only=True)
class LosslessLine(_TwoPortLine):
    """A ``T`` line: four nodes and no model. ``params`` holds ``Z0=`` (or ``Zo=``), then ``TD=``,
    or ``F=`` with an optional ``NL=``, and on ngspice ``IC=``, whose value is a
    :class:`~netlistmod.model.values.ValueList` of four values (V1, I1, V2, I2)."""


@dataclass(frozen=True, slots=True, kw_only=True)
class LossyLine(_TwoPortLine):
    """An ``O`` line: four nodes and an ``LTRA`` model, and nothing after it."""

    model: ModelReference


@dataclass(frozen=True, slots=True, kw_only=True)
class RcLine(TransmissionLine):
    """A ``U`` line read as a uniform RC line (URC): three nodes (the two ends and the capacitance
    node), a ``URC`` model, then ``l=`` and an optional ``n=`` in ``params``. It has no ports."""

    model: ModelReference


@dataclass(frozen=True, slots=True, kw_only=True)
class TxlLine(_TwoPortLine):
    """An ngspice ``Y`` line: four nodes, whose second and fourth are ground (ngspice ignores
    them), a ``TXL`` model and an optional ``len=`` in ``params``."""

    model: ModelReference


@dataclass(frozen=True, slots=True, kw_only=True)
class CoupledLine(_TwoPortLine):
    """An ngspice ``P`` line: ``2X+2`` nodes for ``X`` coupled lines, a ``CPL`` model and an
    optional ``len=`` in ``params``. Each port is its ``X`` nodes and then its reference node,
    which is ground (ngspice ignores it)."""

    model: ModelReference

    @property
    def conductors(self) -> int:
        """The number of coupled lines, ``X``."""
        return len(self.nodes) // 2 - 1


@dataclass(frozen=True, slots=True, kw_only=True)
class LumpedLine(TransmissionLine):
    """An xyce ``YTRANSLINE`` line (decision 0033 items 7 and 10): two nodes, the input and the
    output port, each referred to ground, a ``TRANSLINE`` model, and ``LEN=`` (required) and
    ``LUMPS=`` in ``params``. Only an xyce parse produces it."""

    model: ModelReference


@dataclass(frozen=True, slots=True, kw_only=True)
class IdealDelay(Component):
    """An xyce ``YDELAY`` line (decision 0033 items 7 and 10): four nodes, the output pair and
    then the control pair, as on an ``E`` line, and no model; ``TD=`` (required),
    ``EXTRAPOLATION=``, ``BPENABLED=`` and ``LINEARINTERP=`` are in ``params``, the last three a
    number, an expression, or ``TRUE`` or ``FALSE`` as an
    :class:`~netlistmod.model.values.Identifier`. Only an xyce parse produces it."""

    @property
    def output_nodes(self) -> tuple[Node, ...]:
        """The positive and the negative output node."""
        return self.nodes[:2]

    @property
    def control_nodes(self) -> tuple[Node, ...]:
        """The positive and the negative control node."""
        return self.nodes[2:]


@dataclass(frozen=True, slots=True, kw_only=True)
class LinearDevice(Component):
    """An xyce ``YLIN`` line (decision 0033 items 7 and 10): an even number of nodes, at least
    two, a ``(+, -)`` pair for each port of its Touchstone file, then a ``LIN`` model; it takes no
    instance parameters. Only an xyce parse produces it."""

    model: ModelReference

    @property
    def port_pairs(self) -> tuple[tuple[Node, Node], ...]:
        """Each port's positive and negative node, in order."""
        return tuple(zip(self.nodes[::2], self.nodes[1::2], strict=True))


@dataclass(frozen=True, slots=True, kw_only=True)
class AcceleratedMass(Component):
    """An xyce ``YACC`` line (decision 0033 items 7 and 10): three nodes, the acceleration, the
    velocity and the position, and no model; ``V0=`` and ``X0=`` are in ``params``. Only an xyce
    parse produces it."""

    @property
    def acceleration(self) -> Node:
        """The node whose voltage is the acceleration."""
        return self.nodes[0]

    @property
    def velocity(self) -> Node:
        """The node whose voltage is the velocity."""
        return self.nodes[1]

    @property
    def position(self) -> Node:
        """The node whose voltage is the position."""
        return self.nodes[2]


@dataclass(frozen=True, slots=True, kw_only=True)
class Memristor(Component):
    """An xyce ``YMEMRISTOR`` line (decision 0033 items 7 and 10): two nodes, ``(+)`` then
    ``(-)``, a ``MEMRISTOR`` model, and ``IVRELATION=`` and ``XO=`` in ``params``. Only an xyce
    parse produces it."""

    model: ModelReference


# The xyce digital types, folded: their input count (``None``: the ``(N)`` of the line) and their
# output count ([xyce-ref] §2.3.28 p775; decision 0034 item 2).
DIGITAL_GATES: dict[str, tuple[int | None, int]] = {
    "inv": (1, 1),
    "buf": (1, 1),
    "not": (1, 1),
    "and": (None, 1),
    "nand": (None, 1),
    "or": (None, 1),
    "nor": (None, 1),
    "xor": (2, 1),
    "nxor": (2, 1),
    "add": (3, 2),
    "dff": (4, 2),
    "dltch": (4, 2),
    "tff": (2, 2),
    "jkff": (5, 2),
}


@dataclass(frozen=True, slots=True, kw_only=True)
class DigitalDevice(Component):
    """An xyce ``U`` line, a behavioral digital device (decision 0034 items 2 to 6): the power and
    the ground node, the inputs, the outputs, a ``DIG`` model, and ``IC1=``, ``IC2=`` and ``IC=``
    in ``params``, whose values are a number, an expression, or ``TRUE`` or ``FALSE`` as an
    :class:`~netlistmod.model.values.Identifier`; an ``IC=`` with two values is a
    :class:`~netlistmod.model.values.ValueList`.

    ``gate`` is the type as written (``INV``, ``AND``, ``DFF`` …) and ``input_count`` the N of
    ``(N)`` as written, ``None`` when the line writes none; both lie inside ``designator_span``, and
    each has its own span. Only an xyce parse produces it."""

    gate: Identifier
    input_count: NumericValue | None
    model: ModelReference

    @property
    def power(self) -> Node:
        """Node 1, the digital power node."""
        return self.nodes[0]

    @property
    def ground(self) -> Node:
        """Node 2, the digital ground node."""
        return self.nodes[1]

    @property
    def inputs(self) -> tuple[Node, ...]:
        """The input nodes, after power and ground."""
        return self.nodes[2 : len(self.nodes) - self._output_count]

    @property
    def outputs(self) -> tuple[Node, ...]:
        """The output nodes, the last one, or two on ``ADD`` and the flip-flops and latches."""
        return self.nodes[len(self.nodes) - self._output_count :]

    @property
    def _output_count(self) -> int:
        return DIGITAL_GATES[self.gate.name.lower()][1]


@dataclass(frozen=True, slots=True, kw_only=True)
class BehavioralSource(Component):
    """A ``B`` line (decision 0016).

    ``quantity`` is the keyword in lower case: ``"v"`` or ``"i"``, and on LTspice also ``"r"`` or
    ``"p"``. ``expression`` is the formula, with ``delimiter`` ``""`` when it is written bare; a
    bare expression's text runs across its continuation lines as written. ``params`` holds the
    trailing parameters (ngspice ``tc1=`` …, LTspice ``ic=`` …).
    """

    quantity: Literal["v", "i", "r", "p"]
    expression: Formula


@dataclass(frozen=True, slots=True)
class CodeModelConnection:
    """One connection of an ngspice code-model port (decision 0020 item 4).

    ``port_type`` is the type as written (``%v``, ``%vd``, ``%vnam`` …), or ``None``. ``nodes``
    holds its node, or two for a differential type, without ``~``: ``inverted`` records a ``~``.
    ``null`` marks an unconnected port, and ``source`` names the source of a ``%vnam``; both have
    no nodes. ``span`` runs from the type (or ``~``, or the node) to the end of the connection.
    """

    port_type: str | None
    nodes: tuple[Node, ...]
    inverted: bool
    null: bool
    source: ElementReference | None
    span: Span


@dataclass(frozen=True, slots=True)
class CodeModelPort:
    """One port of an ngspice code-model line: a connection, or a vector ``[ … ]`` of them.

    ``vector`` is ``True`` for a vector, whose ``span`` includes its brackets. ``port_type`` is a
    type written before the vector (``%v[a b]``), which applies to each of its connections that
    has none of its own; it is ``None`` for a scalar port, whose type is on its connection.
    """

    vector: bool
    connections: tuple[CodeModelConnection, ...]
    span: Span
    port_type: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class CodeModelDevice(Component):
    """An ngspice ``A`` line, a code model instance (decision 0020 items 2 and 4).

    ``ports`` holds the ports in order, and ``model`` the model, the last name on the line.
    ``nodes`` is every node of every port in order, without ``null`` and without ``%vnam``
    sources, so the topology queries see it as any other element. The line takes no parameters;
    a code model's values are on its ``.model``.
    """

    model: ModelReference
    ports: tuple[CodeModelPort, ...]

    @property
    def control(self) -> tuple[ElementReference, ...]:
        """The sources of the ``%vnam`` connections, in line order: controlling references, like
        those of F and H (decision 0015 item 3)."""
        return tuple(
            connection.source
            for port in self.ports
            for connection in port.connections
            if connection.source is not None
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class OsdiDevice(Component):
    """An ngspice ``N`` line, an OSDI (Verilog-A) device: nodes, the model, then the named
    instance parameters in ``params`` (decision 0020 item 6). The module defines the node count,
    which the library does not check."""

    model: ModelReference


@dataclass(frozen=True, slots=True, kw_only=True)
class SpecialFunction(Component):
    """An LTspice ``A`` line, a special function (decision 0020 items 2, 3 and 7): eight nodes,
    the ``function`` as written (``BUF``, ``OTA`` …), then the named parameters in ``params``."""

    function: Identifier

    @property
    def inputs(self) -> tuple[Node, ...]:
        """Nodes 1 to 5, the inputs."""
        return self.nodes[:5]

    @property
    def outputs(self) -> tuple[Node, ...]:
        """Nodes 6 and 7, the inverted and the true output."""
        return self.nodes[5:7]

    @property
    def common(self) -> Node:
        """Node 8, the common node the outputs refer to."""
        return self.nodes[7]


@dataclass(frozen=True, slots=True, kw_only=True)
class FrequencyAnalyzer(Component):
    """An LTspice ``@`` line, the frequency response analyzer (decision 0020 items 2 and 7).

    ``nodes`` are its two terminals. ``impedance`` is the ``zm`` flag, or ``None``. ``params``
    holds the named parameters in order; ``flist=``, ``pp=``, ``nmax=`` and ``ac=`` may hold a
    :class:`~netlistmod.model.values.ValueList`. ``refnode=`` and ``intnode=`` are parameters
    whose value is a net name, an :class:`~netlistmod.model.values.Identifier`; the nets they
    name are ``reference_net`` and ``intermediate_net``, which the analyzer measures. They are
    node references, not terminals: they are not in ``nodes`` or the signature.
    """

    impedance: Flag | None
    reference_net: Node | None = None
    intermediate_net: Node | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class FraProbe(Component):
    """An LTspice ``&`` line, a frequency response probe (decision 0020 items 2 and 8): four nodes,
    the output pair and then the input pair.

    ``analyzer`` names the ``@`` with the probe's suffix (``&1`` measures with ``@1``). It is not
    written on the line, so its span is the probe's designator. It is resolved in the probe's
    scope; it is not topology.
    """

    analyzer: ElementReference

    @property
    def output_pair(self) -> tuple[Node, ...]:
        """Nodes 1 and 2."""
        return self.nodes[:2]

    @property
    def input_pair(self) -> tuple[Node, ...]:
        """Nodes 3 and 4."""
        return self.nodes[2:]


@dataclass(frozen=True, slots=True, kw_only=True)
class SubcktInstance(Component):
    """An ``X`` line: its nodes, the subcircuit name and the parameter overrides."""

    subckt: SubcktReference
    params_keyword_span: Span | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class _DotCommand:
    """Fields shared by every typed dot-command (decision 0005).

    ``keyword`` is the keyword as written (``.TRAN``); ``span`` is the item span, which tiles
    the source like every item, and ``trailing_comments`` holds every end-of-line comment of
    the statement in source order. Sub-spans cover exactly their text, never a separator.
    """

    keyword: str
    keyword_span: Span
    span: Span
    trailing_comments: tuple[Span, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class ParamStatement(_DotCommand):
    """A ``.param`` line: one or more ``name=value`` assignments.

    ``functions`` holds the function assignments of an xyce ``.PARAM`` (``f(x)={x*2}``), in source
    order; it is empty on every other dialect.
    """

    assignments: tuple[ParamAssignment, ...]
    functions: tuple[FunctionDefinition, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class GlobalParamStatement(ParamStatement):
    """An xyce ``.GLOBAL_PARAM`` line ([xyce-ref] §2.1.12 p45): a top-level ``.PARAM`` of its own
    keyword, without functions. A ``.PARAM`` of the same name wins over it (``scoping.md``). xyce
    only.

    It subclasses :class:`ParamStatement` so that every reader of parameters (the scope tables,
    the formula scan, ``params.set``) takes it as one without a branch of its own; the places
    where it differs test for this class first (the scope lists its assignments after the
    ``.PARAM`` ones, and ``directives`` refuses to add one). ``functions`` is always empty.
    """


@dataclass(frozen=True, slots=True, kw_only=True)
class FuncStatement(_DotCommand):
    """An xyce ``.FUNC`` line ([xyce-ref] §2.1.10 p42): one user-defined function. xyce only."""

    function: FunctionDefinition


@dataclass(frozen=True, slots=True, kw_only=True)
class ModelStatement(_DotCommand):
    """A ``.model`` line; ``parenthesized`` records whether the parameters are in ``( … )``.

    ``model_type`` is the type as written (``D``, ``npn``, an XSPICE type); it is not checked.
    ``open_paren_span`` and ``close_paren_span`` cover the ``(`` and ``)`` tokens of a
    parenthesized line (``None`` otherwise), so a parameter can be added to ``d()`` (by
    ``set_model_param``).
    ``ako`` is the base model of an LTspice ``.model slow ako:fast d(...)``. ``flags`` holds the
    bare flags in source order: ``pchan`` or ``nchan`` (decision 0014) and, on an ngspice
    ``LTRA`` model, LTRA's flags (``nosteplimit``, ``steplimit``, ``nocontrol``, ``lininterp``,
    ``mixedinterp``, ``truncnr``, ``truncdontcut``; decision 0019 item 8).
    """

    name: str
    name_span: Span
    model_type: str
    model_type_span: Span
    params: tuple[ParamAssignment, ...]
    parenthesized: bool
    open_paren_span: Span | None = None
    close_paren_span: Span | None = None
    ako: ModelReference | None = None
    flags: tuple[Flag, ...] = ()


@dataclass(frozen=True, slots=True)
class EndsLine:
    """The ``.ends`` line closing a subcircuit definition.

    ``name`` is the optional name as written; it is not checked against the definition.
    """

    name: str | None
    name_span: Span | None
    span: Span
    trailing_comments: tuple[Span, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class SubcktDefinition(_DotCommand):
    """A ``.subckt`` … ``.ends`` block, which contains its body.

    ``header_span`` covers the ``.subckt`` line (with its continuations), the ``body`` items
    tile the text between the header and the ``.ends`` line, and ``ends`` covers that line.
    ``params`` holds the default parameter values; ``trailing_comments`` those of the header.
    """

    name: str
    name_span: Span
    ports: tuple[Node, ...]
    params: tuple[ParamAssignment, ...]
    body: tuple[BodyItem, ...]
    ends: EndsLine
    header_span: Span


@dataclass(frozen=True, slots=True, kw_only=True)
class LibSection:
    """A section of a library file, ``.lib name`` … ``.endl [name]``, which contains its lines
    (:class:`netlistmod.Library` only; a netlist holds such a block as an :class:`OpaqueBlock`).

    ``name`` is the name as written, without the quotes that ngspice drops. ``header_span`` covers
    the ``.lib`` line, the ``body`` items tile the text up to the ``.endl`` line, and ``end_span``
    covers that line. ``end_name`` is the name on it, if any.
    """

    name: str
    name_span: Span
    end_name: Identifier | None
    body: tuple[TopLevelItem, ...]
    header_span: Span
    end_span: Span
    span: Span


@dataclass(frozen=True, slots=True, kw_only=True)
class Directive(_DotCommand):
    """Base of the typed analysis, option and output directives (top level only, except xyce's
    ``.IC``, ``.DCVOLT`` and ``.NODESET``, which may stand in a subcircuit body)."""


@dataclass(frozen=True, slots=True, kw_only=True)
class TranDirective(Directive):
    """``.tran tstep tstop [tstart [tmax]] [uic]``.

    In LTspice ``tstep`` may be left out (``.tran 1m``), and ``modifiers`` holds the other
    keywords (``startup``, ``steady``, ``savestate=...``). Xyce also has ``NOOP`` (``noop``), a
    synonym of ``UIC`` that may stand beside it, and a ``{schedule(...)}`` expression after the
    flags (``schedule``, whose text is ``schedule(...)``); both are ``None`` on the other dialects.
    """

    tstep: Value | None
    tstop: Value
    tstart: Value | None
    tmax: Value | None
    uic: Flag | None
    modifiers: tuple[OptionItem, ...] = ()
    noop: Flag | None = None
    schedule: Formula | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class AcDirective(Directive):
    """``.ac dec|oct|lin points fstart fstop``; ``variation`` is the keyword as written.

    LTspice also has ``.ac list f1 f2 ...`` (``frequencies``, the range fields ``None``) and
    ``.ac file=name`` (``file``, ``variation`` is ``file``). Xyce has ``.AC DATA=table``
    (``data``, the table's name; ``variation`` is ``data`` as written, the range fields ``None``).
    """

    variation: str
    variation_span: Span
    points: Value | None
    fstart: Value | None
    fstop: Value | None
    frequencies: tuple[Value, ...] = ()
    file: Identifier | None = None
    data: Identifier | None = None


@dataclass(frozen=True, slots=True)
class DcSweep:
    """One ``.dc`` sweep: the swept name and its range; ``span`` runs from source to increment.

    An LTspice sweep may name a ``variation`` before the source, or hold a ``values`` list or a
    ``file`` in place of the range (``span`` then ends with the last of them).

    An Xyce sweep (decision 0028 item 3) may name a ``variation`` (``LIN``, ``DEC`` or ``OCT``, as
    written) or hold a ``LIST`` of at least two ``values`` in place of the range; its ``source``
    is any sweep target, which may hold ``:`` (``R2:R``, ``dm:IS``, ``X1:R5:R``), ``TEMP`` or a
    parameter, and its range fields may be expressions in braces or quotes.
    """

    source: str
    source_span: Span
    start: Value | None
    stop: Value | None
    increment: Value | None
    span: Span
    variation: str | None = None
    values: tuple[Value, ...] = ()
    file: Identifier | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class DcDirective(Directive):
    """``.dc`` with one or two sweeps (up to three in LTspice, any number in Xyce, the first
    innermost).

    Xyce's ``.DC DATA=table`` has no sweeps: ``data`` is the table's name, ``None`` otherwise.
    """

    sweeps: tuple[DcSweep, ...]
    data: Identifier | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class OpDirective(Directive):
    """``.op``."""


@dataclass(frozen=True, slots=True)
class OptionItem:
    """One ``.options`` item, ``name`` or ``name=value``; ``span`` covers both.

    Xyce also has a comma list (``OUTPUTTIMEPOINTS=1n,2n``): ``values`` holds its two or more
    values in order and ``value`` is ``None``; and the ``INITIAL_INTERVAL=i t1 i1 ...`` of the
    OUTPUT and RESTART packages: ``value`` is the interval and ``pairs`` the ``(t, i)`` pairs after
    it, which ``span`` covers. Both are empty on the other dialects and for a single value.
    """

    name: str
    name_span: Span
    value: Value | Identifier | None
    span: Span
    values: tuple[Value | Identifier, ...] = ()
    pairs: tuple[tuple[Value, Value], ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class OptionsDirective(Directive):
    """``.options`` or ``.option`` with one or more items.

    ``package`` is an xyce ``.OPTIONS`` package as written (``TIMEINT``, ``DEVICE``, ...); it is
    ``None`` for xyce's ``.OPTION SCALE=v`` and on the other dialects, which have no packages.
    """

    options: tuple[OptionItem, ...]
    package: Identifier | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class TempDirective(Directive):
    """``.temp value``; LTspice allows more values (``others``)."""

    value: Value
    others: tuple[Value, ...] = ()


@dataclass(frozen=True, slots=True)
class NodeCondition:
    """``v(node)=value``, ``all=value`` (``node is None``, ngspice ``.nodeset`` only), or an
    inductor current ``i(L1)=value`` (``current`` is set, LTspice ``.ic`` only).

    ``span`` runs from ``v(`` (or ``all``, or ``i(``) to the end of the value. ``form`` is ``v``
    for those; xyce also writes a condition as a ``node value`` pair (``form`` ``pair``), whose
    ``span`` runs from the node to the end of the value.
    """

    node: Node | None
    value: Value
    span: Span
    current: ElementReference | None = None
    form: Literal["v", "pair"] = "v"


@dataclass(frozen=True, slots=True, kw_only=True)
class IcDirective(Directive):
    """``.ic v(node)=value …``; also xyce's ``.DCVOLT``, a synonym (``keyword`` as written)."""

    conditions: tuple[NodeCondition, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class NodesetDirective(Directive):
    """``.nodeset v(node)=value …`` or ``.nodeset all=value``."""

    conditions: tuple[NodeCondition, ...]


@dataclass(frozen=True, slots=True)
class OutputVector:
    """One ``.save`` vector; ``text`` is the source slice of ``span`` (blanks included).

    For the standard forms ``v(n)``, ``v(n1, n2)``, their AC variants (``vr``, ``vi``, ``vm``,
    ``vp``, ``vdb``) and ``i(src)``, ``function`` is the function name as written and
    ``nodes`` (voltages) or ``source`` (current) hold the arguments with their spans. Only
    ``source`` is resolved: it is an element reference (``Netlist.references``). A plain name (a
    node, ``src#branch`` or ``all``) and ``@dev[param]`` have ``function=None``; they are kept
    as ``text`` and are not resolved.
    """

    text: str
    span: Span
    function: str | None = None
    nodes: tuple[Node, ...] = ()
    source: ElementReference | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class SaveDirective(Directive):
    """``.save`` with one or more output vectors."""

    vectors: tuple[OutputVector, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class MeasureDirective(Directive):
    """``.meas`` or ``.measure``, typed shallowly.

    ``analysis`` (``dc``, ``ac``, ``tran``, ``sp``; in LTspice also ``noise`` and ``op``, or
    ``None`` when it is left out; in Xyce one of ``tran``, ``dc``, ``ac``, ``noise``, ``fft``,
    ``tran_cont``, ``dc_cont``, ``ac_cont`` and ``noise_cont``, required; as written) and
    ``result`` are fields; the
    rest of the statement is ``body_text``, the source slice of ``body_span``, which runs from
    the first to the last text token (comments on earlier lines of a continued statement are
    inside it; those are also listed in ``trailing_comments``).
    """

    analysis: str | None
    analysis_span: Span | None
    result: str
    result_span: Span
    body_text: str
    body_span: Span


@dataclass(frozen=True, slots=True, kw_only=True)
class PrintDirective(Directive):
    """An xyce ``.PRINT`` line ([xyce-ref] §2.1.31 p128; decision 0029 item 5), typed shallowly as
    :class:`MeasureDirective` is.

    ``print_type`` is the print type as written, one of the manual's closed list (``AC``,
    ``AC_IC``, ``DC``, ``ES``, ``HB``, ``HB_FD``, ``HB_IC``, ``HB_STARTUP``, ``HB_TD``, ``NOISE``,
    ``PCE``, ``TRAN``, ``HOMOTOPY``, ``SENS`` and ``TRANADJOINT``, in any case), and
    ``print_type_span`` covers it. The rest of the statement, its options and output variables, is
    ``body_text``, the source slice of ``body_span``, which runs from the first to the last field
    (comments on earlier lines of a continued statement are inside it; those are also listed in
    ``trailing_comments``). xyce only.
    """

    print_type: str
    print_type_span: Span
    body_text: str
    body_span: Span


@dataclass(frozen=True, slots=True, kw_only=True)
class StepDirective(Directive):
    """An LTspice or Xyce ``.step`` (decisions 0009 and 0028): one nested sweep of one quantity.

    ``kind`` says what ``name`` is: a parameter (``.step param x``), a source (``.step V1``), the
    temperature (``.step temp``) or a model parameter (``.step NPN 2N2222(VAF)``; ``model_type``
    is then ``NPN``, ``name`` is ``2N2222(VAF)`` and ``model`` refers to ``2N2222``).
    ``variation`` is ``oct``, ``dec`` or ``lin``
    as written, if any. The sweep is a range (``start``, ``stop``, ``increment``), a ``values``
    list or a ``file``.

    An Xyce target has no keyword, and its form does not tell a device from a parameter: ``kind``
    is ``name`` for a plain name (``R1``, ``p``), ``qualified`` for a name with ``:``
    (``R2:R``, ``dm:IS``, ``X1:R5:R``; ``parameter`` is the part after the last ``:``), ``temp``
    for ``TEMP``, and ``data`` for ``DATA=table`` (``data`` and ``name`` are the table's name, the
    sweep fields ``None`` and empty). ``parameter`` and ``data`` are ``None`` on LTspice.
    ``parameter`` is read from the form alone, which cannot tell ``R2:R`` from a path to a device
    without its parameter, ``X1:R5``: there it is ``R5``, a device name, and the document layer
    reports the target as an unresolved element, since Xyce stops on it.
    """

    kind: Literal["param", "source", "temp", "model", "name", "qualified", "data"]
    name: str
    name_span: Span
    model_type: Identifier | None
    model: ModelReference | None
    variation: str | None
    variation_span: Span | None
    start: Value | None
    stop: Value | None
    increment: Value | None
    values: tuple[Value, ...]
    file: Identifier | None
    parameter: str | None = None
    data: Identifier | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class GlobalDirective(_DotCommand):
    """``.global node …`` (top level only): nodes shared by every subcircuit definition.

    It changes connectivity, so it is topology (decision 0006), not a :class:`Directive`.
    """

    nodes: tuple[Node, ...]


@dataclass(frozen=True, slots=True)
class IndentedLine:
    """An xyce line that begins with blanks and is not a ``*``, ``;`` or ``+`` line.

    Xyce reads such a line as a comment and ignores it ([xyce-ug] §4.1.3.1 p43), so the library
    reads it the same way, as a node of its own kind (decision 0027 item 1), and reports it with
    ``INDENTED_LINE_IGNORED``. ``text`` is the line as written, its leading blanks included and
    its line end left out. xyce only.
    """

    text: str
    span: Span


@dataclass(frozen=True, slots=True, kw_only=True)
class PreprocessDirective(_DotCommand):
    """An xyce ``.PREPROCESS REPLACEGROUND TRUE|FALSE`` ([xyce-ref] §2.1.28 p125).

    ``option`` and ``value`` are the two words as written; ``enabled`` is ``True`` for ``TRUE``.
    When it is, ``GND``, ``GND!`` and ``GROUND`` in any case are the ground net across the whole
    netlist, wherever the line stands (decision 0027 item 3). It changes net identity, so it is
    topology (P4), not a :class:`Directive`. xyce only.
    """

    option: Identifier
    value: Identifier
    enabled: bool


BodyItem: TypeAlias = (
    BlankLine
    | CommentLine
    | IndentedLine
    | PreprocessDirective
    | FuncStatement
    | IcDirective
    | NodesetDirective
    | UnknownDirective
    | OpaqueBlock
    | OpaqueStatement
    | ParamStatement
    | ModelStatement
    | SubcktDefinition
    | Resistor
    | Capacitor
    | Inductor
    | MutualCoupling
    | VoltageSource
    | CurrentSource
    | PortSource
    | Diode
    | BipolarTransistor
    | Mosfet
    | Jfet
    | Mesfet
    | Vcvs
    | Vccs
    | Cccs
    | Ccvs
    | VoltageSwitch
    | CurrentSwitch
    | ExpressionSwitch
    | BehavioralSource
    | LosslessLine
    | LossyLine
    | RcLine
    | TxlLine
    | CoupledLine
    | LumpedLine
    | IdealDelay
    | LinearDevice
    | AcceleratedMass
    | Memristor
    | DigitalDevice
    | CodeModelDevice
    | OsdiDevice
    | SpecialFunction
    | FrequencyAnalyzer
    | FraProbe
    | SubcktInstance
)
"""An item allowed in a subcircuit body (decision 0005); ``OpaqueBlock`` is an ``.if`` block.
``IcDirective`` and ``NodesetDirective`` stand in a body on xyce only (decision 0028 item 2)."""

TopLevelItem: TypeAlias = (
    BodyItem
    | Title
    | TitleDirective
    | End
    | TranDirective
    | AcDirective
    | DcDirective
    | OpDirective
    | OptionsDirective
    | TempDirective
    | IcDirective
    | NodesetDirective
    | SaveDirective
    | MeasureDirective
    | StepDirective
    | GlobalDirective
    | GlobalParamStatement
    | PrintDirective
    | LibSection
)


@dataclass(frozen=True, slots=True)
class ParseResult:
    """Top-level items whose spans tile the source, ending with :class:`End` and blank lines.

    ``dialect`` is the dialect the source was parsed with, so the document layer's name rules
    follow it.

    ``indented_comments`` holds the spans of the indented lines that stand inside continued
    statements (xyce, decision 0027 item 1), in source order. Each such line is also one of its
    statement's trailing comments; the document layer reports it as it reports an
    :class:`IndentedLine`. It is empty on ngspice and LTspice, and on an xyce parse without such a
    line (decision 0035 item 5; a best-effort addition, decision 0024 item 11).
    """

    items: tuple[TopLevelItem, ...]
    dialect: Dialect
    indented_comments: tuple[Span, ...] = ()


# What messages call each element (review R3): the edit errors and MODEL_TYPE_MISMATCH.
ELEMENT_NAMES: dict[type[Component], str] = {
    Resistor: "resistor",
    Capacitor: "capacitor",
    Inductor: "inductor",
    MutualCoupling: "coupling",
    VoltageSource: "voltage source",
    CurrentSource: "current source",
    PortSource: "port",
    Diode: "diode",
    BipolarTransistor: "bipolar transistor",
    Mosfet: "MOSFET",
    Jfet: "JFET",
    Mesfet: "MESFET",
    Vcvs: "voltage-controlled voltage source",
    Vccs: "voltage-controlled current source",
    Cccs: "current-controlled current source",
    Ccvs: "current-controlled voltage source",
    VoltageSwitch: "voltage-controlled switch",
    CurrentSwitch: "current-controlled switch",
    ExpressionSwitch: "expression-controlled switch",
    BehavioralSource: "behavioral source",
    LosslessLine: "lossless transmission line",
    LossyLine: "lossy transmission line",
    RcLine: "uniform RC line",
    TxlLine: "TXL transmission line",
    CoupledLine: "coupled transmission line",
    LumpedLine: "lumped transmission line",
    IdealDelay: "ideal delay",
    LinearDevice: "linear device",
    AcceleratedMass: "accelerated mass",
    Memristor: "memristor",
    DigitalDevice: "digital device",
    CodeModelDevice: "code model",
    OsdiDevice: "OSDI device",
    SpecialFunction: "special function",
    FrequencyAnalyzer: "frequency response analyzer",
    FraProbe: "frequency response probe",
    SubcktInstance: "subcircuit call",
}


def element_name(element: Component) -> str:
    """The name messages use for ``element``'s kind, such as ``"bipolar transistor"``."""
    return ELEMENT_NAMES.get(type(element), type(element).__name__)


def element_phrase(element: Component) -> str:
    """:func:`element_name` with its article: ``"an inductor"``, ``"a MOSFET"``."""
    name = element_name(element)
    vowel_sound = name.startswith("OSDI") or (name[0] in "aeiou" and not name.startswith("uni"))
    return f"{'an' if vowel_sound else 'a'} {name}"
