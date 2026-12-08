"""Independent generator oracle for xyce element lines and statements (X-M8 B4), T5 tier.

The xyce form of ``tests/grammar/ngspice/test_element_oracle.py`` (decision 0035 item 9). The
generator writes each element field by field and records what it wrote, with offsets, so the
expected kinds, designators, nodes and value texts do not come from the parser. It writes only what
Xyce reads: R, C and L write a model before the value (`[xyce-ref] §2.3.7 p201`), and a model alone
only with `L=`; K writes `CORE`-style models after its value, and a model whenever it couples one
inductor; X writes its parameters after `PARAMS:`; numbers take Xyce's scale factors and units
(``docs/grammars/xyce/numbers.md``), never `a` as atto or `µ`; parameter names come from each
letter's closed list (``XY-IPN-001``); comments are `;`, and fields are separated by blanks and
`+` continuations, never commas.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from hypothesis import given, settings
from hypothesis import strategies as st

from netlistmod import (
    Component,
    Netlist,
    ParamStatement,
    ParseError,
    SourceText,
    SubcktDefinition,
    UnknownDirective,
    UnsupportedConstruct,
    parse,
)
from netlistmod.dialects import _XYCE

NAMES = ("a", "b", "out", "0", "12", "/vin", "n+", "x1.n", "1n", "[s]")
NUMBERS = (
    "1",
    "10k",
    "-4.7",
    "2.2u",
    "1e-3",
    "3Meg",
    "2X",
    "1T",
    "4G",
    "1mil",
    "5f",
    "100ohm",
    ".5",
    "1E3",
    "7p",
    "3n",
    "2m",
)
# The expression reader takes fewer units than a device field: `.param r=100ohm` is refused, as
# Xyce refuses it (numbers.md), so `.PARAM`, `.SUBCKT` and `PARAMS:` values leave `ohm` out.
EXPRESSION_NUMBERS = tuple(number for number in NUMBERS if not number.endswith("ohm"))
FORMULAS = ("{rx}", "{2*cval}", "'a+b'", "{V(a)*2}")
MODELS = ("rmod", "dmod", "1n4148", "MODEL_A")
# Names from each letter's closed instance-parameter list (XY-IPN-001), leaving out the names that
# would write the value twice (`R=`, `C=`, `Q=`, `L=`) and those with a fixed meaning (`L=`, `W=`
# on R and C, written by the model-alone form).
PARAMS = {
    "R": ("tc1", "tc2", "temp", "m", "dtemp", "tce"),
    "C": ("ic", "m", "temp", "tc1", "tc2", "dtemp", "age"),
    "L": ("ic", "m", "temp", "tc1", "tc2", "dtemp"),
    "D": ("area", "ic", "m", "temp", "perim", "pj", "dtemp"),
}


@dataclass
class _Line:
    """One element line as written, with the offsets of each field relative to the line."""

    kind: str
    parts: list[str] = field(default_factory=list)
    fields: list[tuple[str, int, int]] = field(default_factory=list)  # (role, start, end)
    comments: int = 0

    @property
    def text(self) -> str:
        return "".join(self.parts)

    def add(self, role: str, text: str) -> None:
        start = len(self.text)
        self.parts.append(text)
        self.fields.append((role, start, start + len(text)))

    def gap(self, rng: random.Random) -> None:
        choice = rng.randrange(10)
        if choice == 0:
            self.parts.append(" ; c\n+ ")
            self.comments += 1
        elif choice == 1:
            self.parts.append("\n+ ")
        elif choice == 2:
            self.parts.append("\n+\t")
        elif choice == 3:
            self.parts.append("\t")
        else:
            self.parts.append(" ")


def _value(rng: random.Random, *, expression: bool = False) -> str:
    return rng.choice((EXPRESSION_NUMBERS if expression else NUMBERS) + FORMULAS)


def _params(line: _Line, rng: random.Random, names: tuple[str, ...], prefix: str = "") -> None:
    """Up to three parameters from ``names``; after a ``PARAMS:`` prefix, expression values."""
    chosen = rng.sample(names, rng.randrange(min(3, len(names)) + 1))
    for index, name in enumerate(chosen):
        line.gap(rng)
        if index == 0 and prefix:
            line.parts.append(prefix)
        line.add("param", name.upper() if rng.random() < 0.2 else name)
        line.parts.append(rng.choice(("=", " = ")))
        line.add("param_value", _value(rng, expression=bool(prefix)))


def _element(index: int, rng: random.Random) -> _Line:
    letter = rng.choice("RCLKVIDX")
    designator = f"{letter}{index}"
    kinds = {
        "R": "Resistor",
        "C": "Capacitor",
        "L": "Inductor",
        "K": "MutualCoupling",
        "V": "VoltageSource",
        "I": "CurrentSource",
        "D": "Diode",
        "X": "SubcktInstance",
    }
    line = _Line(kinds[letter])
    line.add("designator", designator)
    if letter == "K":
        count = rng.randrange(1, 4)
        for number in range(count):
            line.gap(rng)
            line.add("inductor", f"L{number}")
        line.gap(rng)
        line.add("value", _value(rng))
        # A K on one inductor is a core: it needs a model (CORE) after the value.
        if count == 1 or rng.random() < 0.3:
            line.gap(rng)
            line.add("model", "kcore")
        return line
    node_count = rng.randrange(1, 4) if letter == "X" else 2
    for _ in range(node_count):
        line.gap(rng)
        line.add("node", rng.choice(NAMES))
    if letter in "RCL":
        line.gap(rng)
        choice = rng.random()
        if choice < 0.6:
            line.add("value", _value(rng))
        elif choice < 0.85 or letter == "L":
            line.add("model", rng.choice(MODELS[:2]))
            line.gap(rng)
            line.add("value", _value(rng))
        else:
            # A model alone, with the geometry that gives the value.
            line.add("model", rng.choice(MODELS[:2]))
            for name in ("l", "w"):
                line.gap(rng)
                line.add("param", name)
                line.parts.append("=")
                line.add("param_value", rng.choice(NUMBERS[:5]))
            return line
        _params(line, rng, PARAMS[letter])
    elif letter in "VI":
        if rng.random() < 0.7:
            line.gap(rng)
            if rng.random() < 0.5:
                line.parts.append("DC ")
            line.add("dc", _value(rng))
        if rng.random() < 0.4:
            line.gap(rng)
            line.parts.append("AC ")
            line.add("ac", _value(rng))
    elif letter == "D":
        line.gap(rng)
        line.add("model", rng.choice(MODELS))
        _params(line, rng, PARAMS["D"])
        if rng.random() < 0.3:
            line.parts.append(" off")
    else:
        line.gap(rng)
        line.add("subckt", f"sub{index}")
        _params(line, rng, ("p0", "p1", "Gain"), prefix=rng.choice(("PARAMS: ", "params: ")))
    if rng.random() < 0.2:
        line.parts.append(" ; end")
        line.comments += 1
    return line


def _actual_fields(item: Component, text: str, start: int) -> list[tuple[str, int, int]]:
    def rel(span: object) -> tuple[int, int]:
        return span.start - start, span.end - start  # type: ignore[attr-defined]

    found: list[tuple[str, int, int]] = [("designator", *rel(item.designator_span))]
    found += [("node", *rel(node.span)) for node in item.nodes]
    found += [("inductor", *rel(ref.span)) for ref in getattr(item, "inductors", ())]
    for role in ("value", "model", "dc", "subckt"):
        slot = getattr(item, role, None)
        if slot is not None:
            found.append((role, *rel(slot.span)))
    ac = getattr(item, "ac", None)
    if ac is not None:
        found.append(("ac", *rel(ac.magnitude.span)))
    for param in item.params:
        found.append(("param", *rel(param.name_span)))
        found.append(("param_value", *rel(param.value.span)))
    return sorted(found, key=lambda entry: entry[1])


def _parse(text: str, seed: int) -> list[object]:
    try:
        result = parse(SourceText(text), _XYCE)
    except (ParseError, UnsupportedConstruct) as error:
        raise AssertionError(f"oracle parse failure for seed={seed}:\n{text}\n{error}") from error
    # Byte-exact round trip through the document layer.
    assert Netlist.from_text(text, dialect=_XYCE).to_bytes() == text.encode("utf-8")
    return list(result.items)


# No deadline: the first example may build and cache the parser.
@settings(max_examples=200, print_blob=True, deadline=None)
@given(seed=st.integers())
def test_generated_xyce_element_lines_match_the_generator(seed: int) -> None:
    rng = random.Random(seed)
    pieces = [f"oracle {rng.randrange(1_000_000)}\n"]
    expected: list[tuple[_Line, int]] = []
    for index in range(rng.randrange(1, 10)):
        if rng.random() < 0.15:
            pieces.append(rng.choice((f"* comment {index}\n", f"; comment {index}\n")))
            continue
        line = _element(index, rng)
        expected.append((line, sum(map(len, pieces))))
        pieces.append(line.text + "\n")
    pieces.append(".end\n")
    text = "".join(pieces)

    elements = [item for item in _parse(text, seed) if isinstance(item, Component)]
    assert [type(item).__name__ for item in elements] == [line.kind for line, _ in expected]
    for item, (line, start) in zip(elements, expected, strict=True):
        assert item.span.end == start + len(line.text) + 1
        assert _actual_fields(item, text, start) == sorted(line.fields, key=lambda e: e[1])
        for _, field_start, field_end in line.fields:
            assert text[start + field_start : start + field_end].strip()
        assert len(item.trailing_comments) == line.comments


# Statements, typed directives and nested subcircuit blocks with element bodies, in Xyce's forms.

DIRECTIVES = (
    (".tran 1n 1u", "TranDirective"),
    (".tran 1n 1u 0 1n uic", "TranDirective"),
    (".ac dec 10 1 1k", "AcDirective"),
    (".dc v1 0 1 0.1", "DcDirective"),
    (".op", "OpDirective"),
    (".options device temp=27", "OptionsDirective"),
    (".options timeint reltol=1e-3", "OptionsDirective"),
    (".ic v(a)=1", "IcDirective"),
    (".nodeset v(a)=0", "NodesetDirective"),
    (".print tran v(a) i(v1)", "PrintDirective"),
    (".meas tran t1 MAX v(a)", "MeasureDirective"),
    (".global_param g=1", "GlobalParamStatement"),
    (".func f(x) {x*2}", "FuncStatement"),
)

_Tree = tuple[str, str, tuple["_Tree", ...]]


def _statement(index: int, rng: random.Random, depth: int, top: bool) -> tuple[str, _Tree]:
    choice = rng.randrange(6 if top else 4)
    if choice == 0:
        line = _element(index, rng)
        return line.text + "\n", (line.kind, line.text.split(None, 1)[0], ())
    if choice == 1:
        name = f"p{index}"
        gap = rng.choice((" ", "\n+ "))
        value = _value(rng, expression=True)
        return f".param {name}={value}{gap}q{index}=1\n", ("ParamStatement", name, ())
    if choice == 2:
        name = f"m{index}"
        params = rng.choice((" is=1", "(is=1\n+ n=2)", " (is=1 n=2)", ""))
        return f".model {name} D{params}\n", ("ModelStatement", name, ())
    if choice == 3 and depth < 2:
        name = f"s{index}_{depth}"
        value = _value(rng, expression=True)
        header = rng.choice(("", f" PARAMS: r={value}", f" r={value}"))
        lines = [f".subckt {name} a b{header}\n"]
        children: list[_Tree] = []
        for child in range(rng.randrange(0, 4)):
            text, tree = _statement(index * 10 + child, rng, depth + 1, top=False)
            lines.append(text)
            children.append(tree)
        lines.append(rng.choice((".ends\n", f".ends {name}\n", ".ENDS ; done\n")))
        return "".join(lines), ("SubcktDefinition", name, tuple(children))
    if choice >= 4:
        text, kind = rng.choice(DIRECTIVES)
        # A `.GLOBAL_PARAM` is a ParamStatement, named by its first assignment.
        name = "g" if kind == "GlobalParamStatement" else text.split(None, 1)[0]
        return text + "\n", (kind, name, ())
    return rng.choice((f"* comment {index}\n", f"; comment {index}\n")), ("CommentLine", "", ())


def _actual_tree(item: object) -> _Tree:
    kind = type(item).__name__
    if isinstance(item, Component):
        return (kind, item.designator, ())
    if isinstance(item, SubcktDefinition):
        return (kind, item.name, tuple(_actual_tree(child) for child in item.body))
    name = getattr(item, "name", None)
    if isinstance(item, ParamStatement):
        name = item.assignments[0].name
    elif isinstance(item, UnknownDirective):
        name = item.name
    elif name is None:
        name = getattr(item, "keyword", "")
    return (kind, name, ())


# No deadline: the first example may build and cache the parser.
@settings(max_examples=200, print_blob=True, deadline=None)
@given(seed=st.integers())
def test_generated_xyce_statements_and_subcircuits_match_the_generator(seed: int) -> None:
    rng = random.Random(seed)
    pieces = [f"oracle {rng.randrange(1_000_000)}\n"]
    expected: list[tuple[_Tree, int, int]] = []
    for index in range(rng.randrange(1, 8)):
        text, tree = _statement(index, rng, 0, top=True)
        start = sum(map(len, pieces))
        pieces.append(text)
        expected.append((tree, start, start + len(text)))
    pieces.append(".end\n")
    text = "".join(pieces)

    items = _parse(text, seed)[1:-1]
    assert [_actual_tree(item) for item in items] == [tree for tree, _, _ in expected]
    for item, (_, start, end) in zip(items, expected, strict=True):
        span = item.span  # type: ignore[attr-defined]
        assert (span.start, span.end) == (start, end)
