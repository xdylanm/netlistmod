"""Element lines of the phase 1 letters (M3): accept and reject tests, spans and errors."""

from __future__ import annotations

import json
import re
from importlib import resources

import pytest

from netlistmod import (
    AcSpec,
    Capacitor,
    Component,
    CurrentSource,
    Dialect,
    Diode,
    ElementReference,
    End,
    Flag,
    Formula,
    Inductor,
    ModelReference,
    MutualCoupling,
    Node,
    NumericValue,
    ParamAssignment,
    ParseError,
    Resistor,
    SourceText,
    Span,
    SubcktInstance,
    SubcktReference,
    VoltageSource,
    parse,
)


def _parse(text: str, *, rkm: bool = False):
    return parse(SourceText(text), Dialect.NGSPICE, rkm=rkm)


def _element(line: str, *, rkm: bool = False) -> Component:
    text = f"title\n{line}\n.end\n"
    result = _parse(text, rkm=rkm)
    assert len(result.items) == 3
    element = result.items[1]
    assert isinstance(element, Component)
    assert element.span == Span(6, 6 + len(line) + 1)
    return element


def _reject(line: str, *, rkm: bool = False) -> ParseError:
    with pytest.raises(ParseError) as captured:
        _parse(f"title\n{line}\n.end\n", rkm=rkm)
    return captured.value


def _slice(line: str, span: Span) -> str:
    # Spans are offsets in "title\n" + line.
    return f"title\n{line}"[span.start : span.end]


def _names(element: Component) -> list[str]:
    return [node.name for node in element.nodes]


# --- R -----------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("line", "nodes", "value", "model", "params"),
    [
        ("R1 1 2 100", ["1", "2"], "100", None, []),
        ("RC1 12 17 1K", ["12", "17"], "1K", None, []),
        ("R2 5 7 1K ac=2K", ["5", "7"], "1K", None, [("ac", "2K")]),
        ("RL 1 4 2K m=2", ["1", "4"], "2K", None, [("m", "2")]),
        ("R1 /vin /vout 10k", ["/vin", "/vout"], "10k", None, []),
        ("r1 a b 10kOhm", ["a", "b"], "10kOhm", None, []),
        ("RLOAD 2 10 10K", ["2", "10"], "10K", None, []),
        ("RMOD 3 7 RMODEL L=10u W=1u", ["3", "7"], None, "RMODEL", [("L", "10u"), ("W", "1u")]),
        ("R1 a b 10k rmod tc1=2m", ["a", "b"], "10k", "rmod", [("tc1", "2m")]),
        ("RE1 1 2 800 newres dtemp=5", ["1", "2"], "800", "newres", [("dtemp", "5")]),
        ("Rmd 134 57 1.5k noisy=0", ["134", "57"], "1.5k", None, [("noisy", "0")]),
        ("R1 a b 0", ["a", "b"], "0", None, []),
        ("R1 a b -1k", ["a", "b"], "-1k", None, []),
        ("R1 dc off 1", ["dc", "off"], "1", None, []),
        ("R1 n+ n- 1 tc1 = 2m", ["n+", "n-"], "1", None, [("tc1", "2m")]),
        ("R1 x1.n gnd 1 w=2", ["x1.n", "gnd"], "1", None, [("w", "2")]),
    ],
)
def test_resistor_value_model_and_parameters(
    line: str,
    nodes: list[str],
    value: str | None,
    model: str | None,
    params: list[tuple[str, str]],
) -> None:
    element = _element(line)
    assert isinstance(element, Resistor)
    assert element.designator == line.split()[0]
    assert _names(element) == nodes
    assert (element.value.text if element.value else None) == value
    assert element.value_keyword is None
    assert (element.model.model_name if element.model else None) == model
    assert [(p.name, p.value.text) for p in element.params] == params


@pytest.mark.parametrize(
    ("line", "keyword", "value", "kind"),
    [
        ("R1 a b r=1k", "r", "1k", NumericValue),
        ("R1 a b r = 1k", "r", "1k", NumericValue),
        ("R1 a b R={5k}", "R", "5k", Formula),
        ("R1 a b resistance=1k tc1=2m", "resistance", "1k", NumericValue),
        ("R1 rr 0 r = 'V(rr) < {Vt} ? {R0} : {2*R0}' tc1=2e-03", "r", None, Formula),
        ("C1 a b c=1p", "c", "1p", NumericValue),
        ("C1 cc 0 capacitance='V(cc)*2' tc1=-1e-03", "capacitance", "V(cc)*2", Formula),
        ("L1 a b l=1u", "l", "1u", NumericValue),
        ("L1 l2 lll L = 'i(Vm) < {It} ? {Ll} : {Lh}'", "L", None, Formula),
        ("L1 a b inductance={l0}", "inductance", "l0", Formula),
    ],
)
def test_keyword_value_forms_fill_the_value_slot(
    line: str, keyword: str, value: str | None, kind: type
) -> None:
    element = _element(line)
    assert isinstance(element, Resistor | Capacitor | Inductor)
    assert element.value_keyword == keyword
    assert isinstance(element.value, kind)
    if value is not None:
        assert element.value.text == value
    assert element.model is None


@pytest.mark.parametrize(
    ("line", "kind", "text"),
    [
        ("R1 a b {Rx*2}", Formula, "Rx*2"),
        ("R1 a b 'Rx*2'", Formula, "Rx*2"),
        ("C1 a b {2*cval}", Formula, "2*cval"),
        ("L1 a b 'V(a)*1u'", Formula, "V(a)*1u"),
    ],
)
def test_expression_values_are_formulas(line: str, kind: type, text: str) -> None:
    element = _element(line)
    assert isinstance(element, Resistor | Capacitor | Inductor)
    assert isinstance(element.value, kind)
    assert element.value.text == text
    assert element.value_keyword is None


@pytest.mark.parametrize(
    ("line", "column"),
    [
        ("R1 a b", 7),  # neither value nor model (§3.3.2)
        ("R1 a", 5),
        ("R1", 3),
        ("R1 a b k=", 9),  # parameters need a value or a model first
        ("R1 a b 1k)", 10),
        ("R1 a b (1k)", 8),
        ("R1 a b l=10u", 9),  # parameters need a value or a model first
        ("R1 a b r={x} rmod", 18),  # no model after a keyword value: rmod needs "="
        ("R1 a b 1k rmod rmod2", 21),
        ("R1 a,,b 1k", 6),
        ("R1 a b 1k,", 11),
        ("R1 a b, 1k ,", 13),
        ("R1 a b r", 9),  # r is the value keyword here, so it needs "="
        ("R1 a/ b 1k", 5),
        ("R1 a b 1k m==2", 13),
        ("R1 a b 1k m=", 13),
        ("R1 a b 1k m=x", 13),
        ("R1 a b 1k m='x' n", 18),
    ],
)
def test_malformed_resistor_lines_are_rejected_with_positions(line: str, column: int) -> None:
    error = _reject(line)
    assert (error.line, error.column) == (2, column), error
    assert error.excerpt.startswith(line)


def test_parse_errors_name_the_expected_tokens() -> None:
    error = _reject("R1 a b ")
    assert "name" in error.expected
    assert "number" in error.expected
    assert "RKM value" in error.expected


@pytest.mark.parametrize(
    "line",
    ["R1 a,b 1k", "R1 a , b 1k", "R1 a, b,1k", "R1 a\t,\tb 1k", "R1,a,b,1k", "R1 a b 1k, m=2"],
)
def test_a_single_comma_separates_fields(line: str) -> None:
    element = _element(line)
    assert _names(element) == ["a", "b"]
    assert isinstance(element, Resistor) and element.value is not None
    assert element.value.text == "1k"


# --- C and L -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("line", "value", "model", "params"),
    [
        ("CBYP 13 0 1UF", "1UF", None, []),
        ("COSC 17 23 10U IC=3V", "10U", None, [("IC", "3V")]),
        ("C1 15 5 cstd", None, "cstd", []),
        ("CLOAD 2 10 10P", "10P", None, []),
        ("CMOD 3 7 CMODEL L=10u W=1u", None, "CMODEL", [("L", "10u"), ("W", "1u")]),
        ("C1 a b cmod 1p m=2", "1p", "cmod", [("m", "2")]),
    ],
)
def test_capacitor_forms(
    line: str, value: str | None, model: str | None, params: list[tuple[str, str]]
) -> None:
    element = _element(line)
    assert isinstance(element, Capacitor)
    assert (element.value.text if element.value else None) == value
    assert (element.model.model_name if element.model else None) == model
    assert [(p.name, p.value.text) for p in element.params] == params


@pytest.mark.parametrize(
    ("line", "value", "model", "params"),
    [
        ("LLINK 42 69 1UH", "1UH", None, []),
        ("LSHUNT 23 51 10U IC=15.7MA", "10U", None, [("IC", "15.7MA")]),
        ("L1 15 5 indmod1", None, "indmod1", []),
        ("L1 a b lmod 1u nt=10", "1u", "lmod", [("nt", "10")]),
    ],
)
def test_inductor_forms(
    line: str, value: str | None, model: str | None, params: list[tuple[str, str]]
) -> None:
    element = _element(line)
    assert isinstance(element, Inductor)
    assert (element.value.text if element.value else None) == value
    assert (element.model.model_name if element.model else None) == model
    assert [(p.name, p.value.text) for p in element.params] == params


@pytest.mark.parametrize(
    ("line", "value", "keyword", "params"),
    [
        ("R1 a b mod 1k", "1k", None, []),
        ("R1 a b mod {rx} l=10u w=1u", "{rx}", None, ["l", "w"]),
        ("R1 a b mod r=1k m=2", "1k", "r", ["m"]),
        ("R1 a b mod m=2 Resistance = 1k", "1k", "Resistance", ["m"]),
        ("C1 a b mod 1n", "1n", None, []),
        ("C1 a b mod '2*cx' m=2", "'2*cx'", None, ["m"]),
        ("C1 a b mod c=1n", "1n", "c", []),
        ("C1 a b mod m=2 capacitance={cx} ic=1", "{cx}", "capacitance", ["m", "ic"]),
        ("C1 a b mod ; note\n+ 1n\n+ m=2", "1n", None, ["m"]),
        ("C1 a b mod \\\\\n1n", "1n", None, []),
        ("C1 a b mod 1n, m=2", "1n", None, ["m"]),
        ("L1 a b mod 1u", "1u", None, []),
        ("L1 a b mod INDUCTANCE=1u nt=10", "1u", "INDUCTANCE", ["nt"]),
    ],
)
def test_the_model_may_stand_before_the_value(
    line: str, value: str, keyword: str | None, params: list[str]
) -> None:
    # Decision 0036 items 1 and 3: the only order ngspice 47 runs on C and L, and one of the two
    # it runs on R; a value written as its keyword fills the value slot wherever it stands.
    element = _element(line)
    assert isinstance(element, Resistor | Capacitor | Inductor)
    assert element.model is not None and element.value is not None
    assert element.model.model_name == "mod"
    assert _slice(line, element.model.span) == "mod"
    assert _slice(line, element.value.span) == value
    assert element.value_keyword == keyword
    if keyword is None:
        assert element.value_keyword_span is None
    else:
        assert element.value_keyword_span is not None
        assert _slice(line, element.value_keyword_span) == keyword
    assert [param.name for param in element.params] == params


@pytest.mark.parametrize(
    ("line", "column", "reason"),
    [
        ("C1 a b 1n mod", 11, r"`mod` after the value: ngspice stops on it; .*`\.\.\. mod 1n`"),
        ("C1 a b {cx} mod m=2", 13, r"`mod` after the value: .*`\.\.\. mod \{cx\}`"),
        ("L1 a b 1u mod", 11, r"`mod` after the value: .*`\.\.\. mod 1u`"),
        ("C1 a b 1n 2N2222", 11, r"`2N2222` after the value: .*starts with a digit.*rename the"),
        ("R1 a b {1k} 2N2222", 13, r"after a formula value: .*starts with a digit.*rename the"),
        ("R1 a b {rx} mod", 13, r"after a formula value: ngspice stops on it; .* mod \{rx\}`"),
        ("R1 a b '2*rx' mod m=2", 15, r"after a formula value: ngspice stops on it; "),
        ("C1 a,b 1n mod", 5, "^a comma before the model `mod`"),
        ("C1 a b 1n 2n", 11, "`2n` gives the value a second time"),
        ("C1 a b c=1n mod", 16, ""),
        ("C1 a b mod, 1n", 11, "^a comma right after the model `mod`"),
        ("C1 a b mod m=2 1n", 18, ""),
        ("C1 a b mod 1n mod2", 19, ""),
        ("R1 a b mod 1k mod2", 19, ""),
    ],
)
def test_a_misplaced_model_is_refused(line: str, column: int, reason: str) -> None:
    # Decision 0036 items 2 and 4: ngspice 47 stops on every one but the numeric model, which it
    # reads as the value. The manual writes the value before the model on C and L.
    error = _reject(line)
    assert (error.line, error.column) == (2, column)
    assert re.search(reason, error.reason)


# One line per letter whose ngspice line names a model or subcircuit, with its name; ``|`` stands
# where a comma may not (decision 0037 items 1 and 4).
NAMED_LINES = {
    "D": "D1|a|b|mod|m=2",
    "Q": "Q1|c|b|e|s|mod|area=2",
    "M": "M1|d|g|s|b|mod|w=1u",
    "J": "J1|d|g|s|mod|2",
    "Z": "Z1|d|g|s|mod|m=2",
    "S": "S1|a|b|c|d|mod|on",
    "W": "W1|a|b|Vs|mod|off",
    "O": "O1|a|0|b|0|mod",
    "U": "U1|a|b|0|mod|l=2",
    "Y": "Y1|a|0|b|0|mod|len=2",
    "P": "P1|a|0|b|0|mod|len=2",
    "X": "X1|a|b|mod|rr=2|m=3",
    "A": "A1|[a b]|c|mod",
    "N": "N1|a|b|mod|w=1u",
    "R": "R1|a|b|mod|1k",
    "R, no value": "R1|a|b|mod|m=2",
    "R, the value first": "R1|a|b|1k|mod|m=2",
    "C": "C1|a|b|mod|1n",
    "C, a formula": "C1|a|b|mod|{c0}",
    "L": "L1|a|b|mod|1u",
    ".model": ".model|mod|d",
    ".subckt": ".subckt|mod|a",
}


@pytest.mark.parametrize(
    "separator", [",", ", ", " ,", " , ", " ; x, y\n+ ,", ",\n+ ", " ,\n+\n+ "]
)
@pytest.mark.parametrize("line", NAMED_LINES.values(), ids=NAMED_LINES)
def test_a_comma_on_the_way_to_the_model_is_refused(line: str, separator: str) -> None:
    # Decision 0037 items 1 and 4: ngspice 47 splits the line at blanks to find the name.
    end = "\n.ends" if line.startswith(".subckt") else ""
    parse(SourceText(f"title\n{line.replace('|', ' ')}{end}\n.end\n"), Dialect.NGSPICE)
    fields = line.split("|")
    for gap in range(1, len(fields)):
        before = " ".join(fields[:gap]) + separator
        with pytest.raises(ParseError) as caught:
            text = f"title\n{before}{' '.join(fields[gap:])}{end}\n.end\n"
            parse(SourceText(text), Dialect.NGSPICE)
        comma = before.rindex(",")
        column = comma - (before.rfind("\n", 0, comma) + 1) + 1
        line_number = 2 + before[:comma].count("\n")
        assert (caught.value.line, caught.value.column) == (line_number, column)
        assert "write a blank instead" in caught.value.reason


def test_every_class_with_a_model_is_in_the_comma_cases() -> None:
    # A new ngspice letter with a model must call ``_refuse_commas_to_the_name`` too.
    letters = {name for name in NAMED_LINES if len(name) == 1}
    table = resources.files("netlistmod.grammar").joinpath("ngspice-devices.json")
    devices = json.loads(table.read_text("utf-8"))
    no_model = set("BEFGHIKTV")
    assert letters | no_model == {letter.upper() for letter in devices}


@pytest.mark.parametrize(
    ("line", "params"),
    [
        ("D1 a b mod m=2,area=3 , temp=5", ["m", "area", "temp"]),
        ("D1 a b mod off,m=2,off", ["m"]),
        ("M1 d g s b mod w=1u, l=1u,off , m=2", ["w", "l", "m"]),
        ("J1 d g s mod 2,off, m=2", ["m"]),
        ("N1 a b mod w=1u, l=1u", ["w", "l"]),
        ("Q1 c b e mod off area=2, ic=0.2, 1,temp=5", ["area", "ic", "temp"]),
        ("C1 a b mod 1n , m=2", ["m"]),
        ("X1 a b mod rr=2 ; x,\n+ m=3", ["rr", "m"]),
        ("Q1 c b e mod area=2 ; x,\n+ off", ["area"]),
        ("R1 a,b , 1k,m=2", ["m"]),
        ("C1 a b ; x, y\n+ mod 1n", []),
        ("D1 a b mod ; x, y\n+ m=2", ["m"]),
        ("R1 a b \\\\\n1k mod", []),
        ("R1 a b 1k 2N2222", []),
    ],
)
def test_the_other_commas_load(line: str, params: list[str]) -> None:
    # Between parameters and flags after the model, on a line without a model, and in comments.
    assert [param.name for param in _element(line).params] == params


@pytest.mark.parametrize(
    ("line", "column", "reason"),
    [
        ("Q1 c b e mod area=2,off", 20, "beside `off` on a Q line"),
        ("Q1 c b e mod off , area=2", 18, "beside `off` on a Q line"),
        ("Q1 c b e mod area=2 off,temp=5", 24, "beside `off` on a Q line"),
        ("X1 a b mod rr=2, m=3", 16, "before `m=` on an X line"),
        ("X1 a b mod rr=2 ,m=3", 17, "before `m=` on an X line"),
        ("X1 a b mod rr=2,\n+ m=3", 16, "before `m=` on an X line"),
        ("X1 a b mod rr=2,\n+\n+ m=3", 16, "before `m=` on an X line"),
        ("X1 a b mod rr=2 m=3,\n+ n=4", 20, "before `n=` on an X line"),
        ("X1 a,b mod rr=2,m=3", 5, "before the subcircuit `mod`"),
        ("Q1 c b e mod area=2,\n+ off", 20, "beside `off` on a Q line"),
        ("Q1 c b e mod off,\n+ area=2", 17, "beside `off` on a Q line"),
        ("E1 a b,vol={v(c)}", 7, "right before `vol=`"),
        ("G1 a b ,cur={v(c)}", 7, "right before `cur=`"),
    ],
)
def test_a_comma_that_ngspice_misreads_is_refused(line: str, column: int, reason: str) -> None:
    # Decision 0037 items 2 and 3.
    error = _reject(line)
    assert (error.line, error.column) == (2, column)
    assert reason in error.reason


def test_a_comma_before_the_first_parameter_of_a_subckt_is_refused() -> None:
    # Decision 0037 item 4. ngspice runs the commas between ports and between later parameters.
    parse(SourceText("t\n.subckt s a,b r=1, q=2\n.ends\n.end\n"), Dialect.NGSPICE)
    for gap in (",", ",\n+ "):
        with pytest.raises(ParseError, match="before `r=`, the first parameter") as caught:
            parse(SourceText(f"t\n.subckt s a b{gap}r=1\n.ends\n.end\n"), Dialect.NGSPICE)
        assert (caught.value.line, caught.value.column) == (2, 14)


@pytest.mark.parametrize(
    ("line", "column", "reason"),
    [
        ("R1 a b mod 1k r=2k", 15, "given twice, the second time as `r=`"),
        ("R1 a b mod r=1k resistance=2k", 17, "given twice, the second time as `resistance=`"),
        ("C1 a b mod 1n m=2 C=2n", 19, "given twice, the second time as `C=`"),
        ("C1 a b mod c=1n c=2n", 17, "given twice, the second time as `c=`"),
        ("L1 a b mod 1u inductance=2u", 15, "given twice, the second time as `inductance=`"),
        ("C1 a b mod cap=1n", 12, "`cap=` gives the capacitance"),
        ("C1 a b mod 1n cap=2n", 15, "`cap=` gives the capacitance, which the line already has"),
        ("C1 a b mod 1n q='1n*v(a)'", 15, "a capacitance and a charge `q=`"),
        ("C1 a b mod c=1n Q={1n*v(a)}", 17, "a capacitance and a charge `Q=`"),
        ("L1 a b mod l=1u", 12, "`l=` beside a model: ngspice stops on it"),
        ("L1 a b mod 1u L=2u", 15, "`L=` beside a model: ngspice stops on it"),
    ],
)
def test_a_second_value_beside_a_leading_model_is_refused(
    line: str, column: int, reason: str
) -> None:
    # Decision 0036 item 4: ngspice 47 silently uses one of two values, and stops on L's `l=`.
    error = _reject(line)
    assert (error.line, error.column) == (2, column)
    assert reason in error.reason


@pytest.mark.parametrize(
    ("line", "column", "reason"),
    [
        ("R1 a b 1k r=2k", 11, "given twice, positionally and as `r=`: ngspice uses the last"),
        ("R1 a b 1k tc1=0 R={2k}", 17, "positionally and as `R=`"),
        ("R1 a b 1k resistance=2k", 11, "positionally and as `resistance=`"),
        ("R1 a b r=1k r=2k", 13, "`r=` is written twice on this line: ngspice uses the last"),
        ("R1 a b resistance=1k r=2k r=3k", 22, "as `resistance=` and as `r=`"),
        ("R1 a b 1k mod r=2k", 15, "positionally and as `r=`"),
        ("C1 a b 1n c=2n", 11, "positionally and as `c=`"),
        ("C1 a b 1n cap=2n", 11, "positionally and as `cap=`"),
        ("C1 a b c=1n capacitance=2n", 13, "as `c=` and as `capacitance=`"),
        ("L1 a b 1u l=2u", 11, "positionally and as `l=`: ngspice uses the last"),
        ("L1 a b 1u inductance=2u", 11, "positionally and as `inductance=`"),
        ("L1 a b l=1u l=2u", 13, "`l=` is written twice on this line: ngspice stops on `l=`"),
        (
            "L1 a b inductance=1u inductance=2u l=3u",
            36,
            "as `inductance=` and as `l=`: ngspice stops",
        ),
        ("L1 a b inductance=1u L=2u", 22, "ngspice stops on `l=` after a keyword value"),
        ("L1 a b l=1u inductance=2u", 13, "as `l=` and as `inductance=`: ngspice uses the last"),
        ("R1 a b 1k 2k", 11, "`2k` gives the value a second time: ngspice uses the last one"),
        ("R1 a b {1k} 2", 13, "`2` gives the value a second time"),
        ("R1 a b 1k {2k}", 11, "`{2k}` gives the value a second time"),
        ("C1 a b 1n '2n'", 11, "`'2n'` gives the value a second time"),
        ("L1 a b 1u ; note\n+ 2u", 3, "`2u` gives the value a second time"),
        ("R1 a b r=1k 2k", 13, "`2k` gives the value a second time"),
        ("C1 a b c=1n {2n}", 13, "`{2n}` gives the value a second time"),
        ("R1 a b 1k mod 2k", 15, "`2k` gives the value a second time"),
        ("R1 a b 1k m=2 2k", 15, "`2k` after the parameter `m=`: ngspice stops on a value there"),
        ("C1 a b c=1n m=2 {2n}", 17, "`{2n}` after the parameter `m=`: ngspice stops"),
        ("R1 a b 1k mod m=2 2k", 19, "`2k` after the parameter `m=`: ngspice stops"),
        ("R1 a b resistance=1k 2k", 22, "`2k` after `resistance=`: ngspice stops on a value there"),
        ("L1 a b inductance=1u {2u}", 22, "`{2u}` after `inductance=`: ngspice stops"),
        ("R1 a b 1k m=2 2N2222", 15, "`2N2222` after the parameter `m=`"),
        ("C1 a b c=1n ; c\n+ 2n", 3, "`2n` gives the value a second time"),
        ("R1 a b 1k m=1 $ c\n+ 2k", 3, "`2k` after the parameter `m=`"),
        ("C1 a b c=1n 1n4148", 13, "`1n4148` gives the value a second time"),
        ("R1 a b 1k tc=0.01 0", 19, "`0` after `tc=`: ngspice reads it as the second temperature"),
    ],
)
def test_a_value_given_twice_is_refused(line: str, column: int, reason: str) -> None:
    # Issue #48: ngspice 47 uses the last value (and stops on `l=` after an L's keyword value);
    # the library read the first.
    error = _reject(line)
    assert (error.line, error.column) == (2 + line.count("\n"), column)
    assert reason in error.reason


@pytest.mark.parametrize(
    "line", ["R1 a b 1k l=2u w=1u", "C1 a b 1n l=2u", "R1 a b 1k 2N2222", "R1 a b 1k rmod"]
)
def test_a_length_or_a_model_is_not_a_second_value(line: str) -> None:
    # `l=` is a length on R and C, and a name that starts with a digit is a model (decision 0036).
    assert _element(line).value is not None


@pytest.mark.parametrize(
    ("line", "column"),
    [("C1 a b", 7), ("L1 a b", 7), ("C1 a b 1p 2p 3p", 16), ("L1 a b {x", 8)],
)
def test_malformed_capacitor_and_inductor_lines_are_rejected(line: str, column: int) -> None:
    error = _reject(line)
    assert (error.line, error.column) == (2, column)


@pytest.mark.parametrize(
    ("line", "column"),
    [
        ("C1 a b q='1u*V(a,b)'", 8),
        ("C1 a b Q = '1u*(4*atan(V(a,b)/4)*2+V(a,b))/3'", 8),
        ("C1 a b\n+ q='x' ; c", 3),
    ],
)
def test_charge_form_of_a_capacitor_loads(line: str, column: int) -> None:
    # M15 (decision 0016 item 4): the charge form loads, with its expression in charge.
    capacitor = _parse(f"title\n{line}\n.end\n").items[1]
    assert isinstance(capacitor, Capacitor)
    assert capacitor.value is None and capacitor.charge is not None
    start = f"title\n{line}".index("'", column - 1)
    assert capacitor.charge.span.start == start


@pytest.mark.parametrize(
    ("line", "params"),
    [
        ("C1 a b cmod q={1p*V(a)}", []),
        ("C1 a b q={1p*V(a)} cmod", []),
        ("C1 a b cmod Q='1n*v(a)' m=2", ["m"]),
        ("C1 a b q='1n*v(a)' cmod m=2", ["m"]),
        ("C1 a b q='1n*v(a)' m=2 cmod", ["m"]),
        ("C1 a b cmod m=2 q='1n*v(a)'", ["m"]),
        ("C1 a b cmod l=10u w=1u q='1n*v(a)'", ["l", "w"]),
        ("C1 a b cmod\n+ q='1n*v(a)' ; c", []),
    ],
)
def test_a_model_beside_the_charge_form_loads_with_it(line: str, params: list[str]) -> None:
    # Issue #43 (decision 0038 item 1): ngspice 47 runs the charge and ignores the model, so the
    # line is the charge form with its model kept, not a model-only C with a parameter `q`.
    capacitor = _parse(f"title\n{line}\n.end\n").items[1]
    assert isinstance(capacitor, Capacitor)
    assert capacitor.charge is not None and capacitor.value is None
    assert capacitor.model is not None and capacitor.model.model_name == "cmod"
    assert [param.name for param in capacitor.params] == params


@pytest.mark.parametrize(
    ("line", "column", "reason"),
    [
        ("C1 a b 1u q='1n*v(a)'", 11, "a capacitance and a charge `q=`"),
        ("C1 a b {1u} Q='1n*v(a)'", 13, "a capacitance and a charge `Q=`"),
        ("C1 a b c=1u q='1n*v(a)'", 13, "a capacitance and a charge `q=`"),
        ("C1 a b 1u cmod q='1n*v(a)'", 16, "a capacitance and a charge `q=`"),
        ("C1 a b cmod 1u q='1n*v(a)'", 16, "a capacitance and a charge `q=`"),
        ("C1 a b q='1n*v(a)' 1u", 20, "a capacitance and a charge `q=`"),
        ("C1 a b q='1n*v(a)' m=2 {1u}", 24, "a capacitance and a charge `q=`"),
        ("C1 a b q='1n*v(a)' c=1u", 20, "a capacitance and a charge `q=`"),
        ("C1 a b q='1n*v(a)' cap=1u", 20, "a capacitance and a charge `q=`"),
        ("C1 a b q='1n*v(a)' cmod 1u", 25, "a capacitance and a charge `q=`"),
        ("C1 a b cmod q='1n*v(a)' 1u", 25, "a capacitance and a charge `q=`"),
        ("C1 a b cmod q='1n*v(a)' c=1u", 25, "a capacitance and a charge `q=`"),
        ("C1 a b q=1n", 10, "`q=1n`: the charge form takes an expression in braces or quotes"),
        ("C1 a b cmod Q=2", 15, "`Q=2`: the charge form takes an expression"),
        ("C1 a b q='1n*v(a)' cmod dmod", 25, "`dmod` is a second model name"),
        ("C1 a b cmod q='1n*v(a)' dmod", 25, "`dmod` is a second model name"),
        ("C1 a b q='1n*v(a)' $ c\n+ 1n", 3, "a capacitance and a charge `q=`"),
        ("C1 a b cmod q='1n*v(a)' ; c\n+ {1n}", 3, "a capacitance and a charge `q=`"),
        ("C1 a b q='1n*v(a)' cmod ; c\n+ 1n", 3, "a capacitance and a charge `q=`"),
    ],
)
def test_a_value_beside_the_charge_form_is_refused(line: str, column: int, reason: str) -> None:
    # Issue #43 (decision 0038 item 2): ngspice 47 runs the charge and ignores a plain value or
    # runs a braced one as a constant charge, without a word; it stops on a number as the charge.
    error = _reject(line)
    assert (error.line, error.column) == (2 + line.count("\n"), column)
    assert reason in error.reason


# --- K -----------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("line", "inductors", "value"),
    [
        ("K43 LAA LBB 0.999", ["LAA", "LBB"], "0.999"),
        ("KXFRMR L1 L2 0.87", ["L1", "L2"], "0.87"),
        ("K123 L1 L2 L3 0.97", ["L1", "L2", "L3"], "0.97"),
        ("K1 l1 l2 {k}", ["l1", "l2"], "k"),
    ],
)
def test_mutual_coupling_references_inductors(line: str, inductors: list[str], value: str) -> None:
    element = _element(line)
    assert isinstance(element, MutualCoupling)
    assert element.nodes == () and element.params == ()
    assert [ref.designator for ref in element.inductors] == inductors
    assert all(_slice(line, ref.span) == ref.designator for ref in element.inductors)
    assert element.value.text == value


@pytest.mark.parametrize(
    ("line", "column"),
    [
        ("K1 L1 0.9", 7),
        ("K1 L1 R2 0.9", 7),
        ("K1 L1 L2", 9),
        ("K1 a b 0.9", 4),
        ("K1 L1 L2 0.9 0.8", 14),
        ("K1 L1 L2 k=0.9", 10),
    ],
)
def test_malformed_mutual_coupling_is_rejected(line: str, column: int) -> None:
    error = _reject(line)
    assert (error.line, error.column) == (2, column)


# --- V and I -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("line", "dc", "dc_keyword", "ac"),
    [
        ("VCC 10 0 DC 6", "6", True, None),
        ("VIN 13 2 0.001 AC 1", "0.001", False, ("1", None)),
        ("ISRC 23 21 AC 0.333 45.0", None, False, ("0.333", "45.0")),
        ("VMEAS 12 9", None, False, None),
        ("V1 /vin 0 DC 0 AC 1  ", "0", True, ("1", None)),
        ("V1 a 0 dc {vdd} ac 'amp' -90", "vdd", True, ("amp", "-90")),
        ("I1 a 0 1m", "1m", False, None),
    ],
)
def test_sources_have_dc_and_ac_slots(
    line: str, dc: str | None, dc_keyword: bool, ac: tuple[str, str | None] | None
) -> None:
    element = _element(line)
    assert isinstance(element, VoltageSource | CurrentSource)
    assert isinstance(element, CurrentSource) == line.startswith("I")
    assert (element.dc.text if element.dc else None) == dc
    assert element.dc_keyword is dc_keyword
    if ac is None:
        assert element.ac is None
    else:
        assert element.ac is not None
        assert element.ac.magnitude.text == ac[0]
        assert (element.ac.phase.text if element.ac.phase else None) == ac[1]
        assert _slice(line, element.ac.span).upper().startswith("AC")
    assert element.params == ()


@pytest.mark.parametrize(
    ("line", "column"),
    [
        ("V1 a 0 DC", 10),  # DC needs a value
        ("V1 a 0 AC", 10),  # AC needs a magnitude (§4.1)
        ("V1 a 0 DC 1 DC 2", 13),
        ("V1 a 0 1 2", 10),
        ("V1 a 0 AC 1 DC 2", 13),  # DC before AC, per the general form
        ("V1 a 0 AC 1 2 3", 15),
        ("V1 a 0 abc", 8),
        ("V1 a 0 DC 2k7", 13),
        ("V1 a", 5),
    ],
)
def test_malformed_sources_are_rejected(line: str, column: int) -> None:
    error = _reject(line)
    assert (error.line, error.column) == (2, column)


# --- D -----------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("line", "model", "params", "flags"),
    [
        ("DBRIDGE 2 10 DIODE1", "DIODE1", [], []),
        ("DCLMP aa cc DMOD AREA=3.0 IC=0.2", "DMOD", [("AREA", "3.0"), ("IC", "0.2")], []),
        ("D1 a k 1n4148 off", "1n4148", [], ["off"]),
        (
            "D1 a k dmod area=2 OFF ic=0.6 temp=27",
            "dmod",
            [("area", "2"), ("ic", "0.6"), ("temp", "27")],
            ["OFF"],
        ),
        ("D1 a k off", "off", [], []),
        (
            "D1 a k dmod pj=1 m=2 dtemp=1 lm=1u wm=1u lp=1u wp=1u",
            "dmod",
            [
                ("pj", "1"),
                ("m", "2"),
                ("dtemp", "1"),
                ("lm", "1u"),
                ("wm", "1u"),
                ("lp", "1u"),
                ("wp", "1u"),
            ],
            [],
        ),
    ],
)
def test_diode_model_parameters_and_off_flag(
    line: str, model: str, params: list[tuple[str, str]], flags: list[str]
) -> None:
    element = _element(line)
    assert isinstance(element, Diode)
    assert element.model.model_name == model
    assert [(p.name, p.value.text) for p in element.params] == params
    assert [flag.name for flag in element.flags] == flags
    assert all(_slice(line, flag.span) == flag.name for flag in element.flags)


@pytest.mark.parametrize(
    ("line", "column"),
    [
        ("D1 a b", 7),
        ("D1 a b dmod 3.0", 16),  # the area is a named parameter only
        ("D1 a b dmod off=1", 16),
        ("D1 a b {dmod}", 8),
    ],
)
def test_malformed_diode_lines_are_rejected(line: str, column: int) -> None:
    error = _reject(line)
    assert (error.line, error.column) == (2, column)


# --- X -----------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("line", "nodes", "subckt", "params"),
    [
        ("X1 2 4 17 3 1 MULTI", ["2", "4", "17", "3", "1"], "MULTI", []),
        (
            "X1 input output myfilter rval=1k cval=1n",
            ["input", "output"],
            "myfilter",
            [("rval", "1k"), ("cval", "1n")],
        ),
        ("X1 a sub", ["a"], "sub", []),
        (
            'X1 a b sub m=2 r={2*rp} s="file.txt"',
            ["a", "b"],
            "sub",
            [("m", "2"), ("r", "2*rp"), ("s", "file.txt")],
        ),
        ("X1 a b sub r = 1k", ["a", "b"], "sub", [("r", "1k")]),
        ("X1 off dc ac sub", ["off", "dc", "ac"], "sub", []),
    ],
)
def test_subcircuit_call_nodes_name_and_parameters(
    line: str, nodes: list[str], subckt: str, params: list[tuple[str, str]]
) -> None:
    element = _element(line)
    assert isinstance(element, SubcktInstance)
    assert _names(element) == nodes
    assert element.subckt == SubcktReference(subckt, element.subckt.span)
    assert _slice(line, element.subckt.span) == subckt
    assert [(p.name, p.value.text) for p in element.params] == params


@pytest.mark.parametrize(
    ("line", "column", "place"),
    [
        ("D1 a b 1n", 8, "the name after the two nodes"),
    ],
)
def test_a_number_is_never_a_model_where_no_value_can_stand(
    line: str, column: int, place: str
) -> None:
    # Decision 0024 (amending decisions 0004 item 5 and 0021 item 1): after a value, and in the
    # diode's model slot, the lexer reads a number as a name, and the transformer refuses it as
    # the model. ngspice stops on `D1 a b 1n`. A number right after
    # the value is a second value (`test_a_value_given_twice_is_refused`).
    error = _reject(line)
    assert (error.line, error.column) == (2, column)
    assert f"is in the model's place ({place}), and a model name cannot be" in error.reason


@pytest.mark.parametrize(
    ("line", "kind", "model"),
    [
        ("R1 a b 1k 1n4148", Resistor, "1n4148"),
        ("D1 a b 1N4148_OJ", Diode, "1N4148_OJ"),
    ],
)
def test_a_digit_leading_name_is_a_model_where_no_value_can_stand(
    line: str, kind: type, model: str
) -> None:
    # A digit-leading name with digits after its letters is not a number (ngspice accepts
    # 1n4148 as a model name), so it stays the model (decision 0024).
    element = _element(line)
    assert isinstance(element, kind)
    assert element.model == ModelReference(model, element.model.span)  # type: ignore[attr-defined]


def test_string_parameter_is_a_double_quoted_formula() -> None:
    element = _element('X1 a b sub s="text"')
    assert element.params[0].value == Formula("text", '"', Span(19, 25))


@pytest.mark.parametrize(
    ("line", "column", "reason"),
    [
        ("X1 a b sub params: r=1", 12, "params:"),
        ("X1", 3, ""),
        ("X1 sub", 7, ""),
        ("X1 a b sub r=1 c", 17, ""),
        ("X1 a b sub r=x", 14, ""),
    ],
)
def test_malformed_subcircuit_calls_are_rejected(line: str, column: int, reason: str) -> None:
    error = _reject(line)
    assert (error.line, error.column) == (2, column)
    assert reason in error.reason


# --- Fields, continuation, comments and spans --------------------------------------------------


@pytest.mark.parametrize(
    "lines",
    [
        "R1 a b\n+ 1k",
        "R1 a b\r\n+ 1k",
        "R1 a\n+b\n+1k",
        "R1 a b \\\\\n1k",
        "R1 a b\\\\\n  1k",
        "R1 a b \\\\\r\n1k",
        "R1 a b\n+ \\\\\n1k",
        "R1 a b\n+\n+ 1k",
        "R1 a ; first\n+ b $ second\n+ 1k // third",
        "R1 a,\n+ b 1k",
        "R1 a b ;c\n+ ,1k",
    ],
)
def test_continued_elements_are_one_item_with_exact_spans(lines: str) -> None:
    text = f"title\n{lines}\n.end\n"
    result = _parse(text)
    assert [type(item) for item in result.items[1:]] == [Resistor, End]
    element = result.items[1]
    assert isinstance(element, Resistor)
    assert element.span == Span(6, len(text) - len(".end\n"))
    assert [text[n.span.start : n.span.end] for n in element.nodes] == ["a", "b"]
    assert element.value is not None
    assert text[element.value.span.start : element.value.span.end] == "1k"


@pytest.mark.parametrize(
    ("lines", "line", "column"),
    [
        ("R1 a b\n\n+ 1k", 2, 7),
        ("R1 a b\n* c\n+ 1k", 2, 7),
        ("R1 a b \\\\\n\n", 2, 8),
        ("R1 a b \\\\\n* c\n", 2, 8),
        ("R1 a b ; c \\\\\n1k", 2, 14),
        ("R1 a b \\\\  \n1k", 2, 8),
    ],
)
def test_continuations_that_do_not_continue_are_rejected(
    lines: str, line: int, column: int
) -> None:
    with pytest.raises(ParseError) as captured:
        _parse(f"title\n{lines}\n.end\n")
    assert (captured.value.line, captured.value.column) == (line, column)


@pytest.mark.parametrize(
    ("line", "comments"),
    [
        ("R1 a b 1k ; one", ["; one"]),
        ("R1 a b 1k;one", [";one"]),
        ("R1 a b 1k $ one", ["$ one"]),
        ("R1 a b 1k // one", ["// one"]),
        ("R1 a b 1k//one", ["//one"]),
        ("R1 a b ; one\n+ 1k $ two", ["; one", "$ two"]),
        (
            "X1 a ; one\n+ b ; two\n+ sub ; three\n+ r=1 ; four",
            ["; one", "; two", "; three", "; four"],
        ),
    ],
)
def test_trailing_comments_are_recorded_in_source_order(line: str, comments: list[str]) -> None:
    text = f"title\n{line}\n.end\n"
    element = _parse(text).items[1]
    assert isinstance(element, Component)
    assert [text[s.start : s.end] for s in element.trailing_comments] == comments


def test_every_sub_span_slices_back_to_its_text() -> None:
    line = "R1 n1 n2 10k rmod tc1=2m  m = {mult} ; note"
    element = _element(line)
    assert isinstance(element, Resistor)
    assert _slice(line, element.designator_span) == "R1"
    assert [_slice(line, n.span) for n in element.nodes] == ["n1", "n2"]
    assert element.value is not None and element.model is not None
    assert _slice(line, element.value.span) == "10k"
    assert _slice(line, element.model.span) == "rmod"
    assert [_slice(line, p.name_span) for p in element.params] == ["tc1", "m"]
    assert [_slice(line, p.value.span) for p in element.params] == ["2m", "{mult}"]
    assert [_slice(line, p.span) for p in element.params] == ["tc1=2m", "m = {mult}"]
    assert [_slice(line, s) for s in element.trailing_comments] == ["; note"]


def test_element_nodes_are_typed_values() -> None:
    element = _element("D1 a k dmod off area=2")
    assert element == Diode(
        designator="D1",
        designator_span=Span(6, 8),
        nodes=(Node("a", Span(9, 10)), Node("k", Span(11, 12))),
        params=(
            ParamAssignment("area", NumericValue("2", Span(27, 28)), Span(22, 28), Span(22, 26)),
        ),
        span=Span(6, 29),
        trailing_comments=(),
        model=ModelReference("dmod", Span(13, 17)),
        flags=(Flag("off", Span(18, 21)),),
    )
    coupling = _element("K1 L1 L2 1")
    assert isinstance(coupling, MutualCoupling)
    assert coupling.inductors[0] == ElementReference("L1", Span(9, 11))
    source = _element("V1 a 0 AC 1 2")
    assert isinstance(source, VoltageSource)
    assert source.ac == AcSpec(
        NumericValue("1", Span(16, 17)), NumericValue("2", Span(18, 19)), Span(13, 19)
    )


def test_leading_whitespace_and_case_of_designators() -> None:
    text = "title\n  r1 a b 1\n\tvx a 0 dc 1\n.end\n"
    result = _parse(text)
    assert isinstance(result.items[1], Resistor)
    assert isinstance(result.items[2], VoltageSource)
    assert result.items[1].span == Span(6, 17)
    assert text[result.items[1].designator_span.start : result.items[1].designator_span.end] == (
        "r1"
    )


def test_supported_letters_after_end_are_parse_errors() -> None:
    with pytest.raises(ParseError) as captured:
        _parse("title\n.end\nR1 a b 1k\n")
    assert (captured.value.line, captured.value.column) == (3, 1)
