"""The five xyce Y devices (X-M6 B4; decision 0033 items 7 to 11; xm6-tasks 5.1 points 46 to 77).

YTRANSLINE (a `LumpedLine`), YDELAY (`IdealDelay`), YLIN (`LinearDevice`), YACC
(`AcceleratedMass`) and YMEMRISTOR (`Memristor`): after the name every name is classified by its
place, the device's nodes and then its model where it has one; then its closed list of
parameters. Each refused form is a ParseError at its first offending character with an xyce
message. The path and logical values of the LIN and MEMRISTOR models are XY-MOD-002's, read by
`model/xyce-values.json`; the designator is XY-YDS-001's.
"""

from __future__ import annotations

from typing import Any

import pytest

from netlistmod import (
    AcceleratedMass,
    DiagnosticCode,
    Dialect,
    Formula,
    IdealDelay,
    Identifier,
    LinearDevice,
    LumpedLine,
    Memristor,
    ModelStatement,
    Netlist,
    NumericValue,
    ParseError,
    SourceText,
    TransmissionLine,
    TxlLine,
    parse,
)
from netlistmod.dialects import _XYCE
from netlistmod.model.nodes import DcDirective, StepDirective
from netlistmod.model.xyce_values import device_values, model_values


def _parse(text: str, dialect: Dialect = _XYCE) -> Any:
    return parse(SourceText(text), dialect)


def _item(line: str) -> Any:
    text = f"t\n{line}\n.END\n"
    items = _parse(text).items
    position = 0
    for item in items:
        assert item.span.start == position
        position = item.span.end
    assert position == len(text)
    return items[1]


def _error(line: str) -> ParseError:
    with pytest.raises(ParseError) as captured:
        _parse(f"t\n{line}\n.END\n")
    return captured.value


def _params(item: Any) -> list[tuple[str, str]]:
    return [(param.name, param.value.text) for param in item.params]


# --- what each device reads (decision 0033 item 7) -------------------------------------------


@pytest.mark.parametrize(
    ("line", "kind", "designator", "nodes", "model", "params"),
    [
        # The manual's examples (§2.3.26 p771, §2.3.27 p773, §2.3.24 p767, §2.3.30 p785,
        # §2.3.32 p797).
        (
            "ytransline line1 inn out testLine len=12.0 lumps=1440",
            LumpedLine,
            "ytransline!line1",
            ["inn", "out"],
            "testLine",
            [("len", "12.0"), ("lumps", "1440")],
        ),
        (
            "YDELAY delay1 2 0 1 0 TD=10N",
            IdealDelay,
            "YDELAY!delay1",
            ["2", "0", "1", "0"],
            None,
            [("TD", "10N")],
        ),
        (
            "YDELAY delay1 3 0 2 0 TD=10N LINEARINTERP=true",
            IdealDelay,
            "YDELAY!delay1",
            ["3", "0", "2", "0"],
            None,
            [("TD", "10N"), ("LINEARINTERP", "true")],
        ),
        (
            "YLIN YLIN1 1 0 2 0 YLIN_MOD1",
            LinearDevice,
            "YLIN!YLIN1",
            ["1", "0", "2", "0"],
            "YLIN_MOD1",
            [],
        ),
        (
            "YACC acc1 acc vel pos v0=10 x0=0",
            AcceleratedMass,
            "YACC!acc1",
            ["acc", "vel", "pos"],
            None,
            [("v0", "10"), ("x0", "0")],
        ),
        ("ymemristor mr1 n1 n2 mrm2", Memristor, "ymemristor!mr1", ["n1", "n2"], "mrm2", []),
        (
            "ymemristor mr2 n1 n2 mrm3 xo=0.11",
            Memristor,
            "ymemristor!mr2",
            ["n1", "n2"],
            "mrm3",
            [("xo", "0.11")],
        ),
        # LEN= alone; LUMPS= is optional (G1 point 54).
        (
            "YTRANSLINE l1 a b tm LEN=1",
            LumpedLine,
            "YTRANSLINE!l1",
            ["a", "b"],
            "tm",
            [("LEN", "1")],
        ),
        # Parameters fold, take any order, `+` lines and X-D5's values (point 47).
        (
            "YTRANSLINE l1 a b tm\n+ lumps={n} ; c\n+ Len='2*l'",
            LumpedLine,
            "YTRANSLINE!l1",
            ["a", "b"],
            "tm",
            [("lumps", "n"), ("Len", "2*l")],
        ),
        (
            "YDELAY d1 X1:o 0 c GND td=2*t",
            IdealDelay,
            "YDELAY!d1",
            ["X1:o", "0", "c", "GND"],
            None,
            [("td", "2*t")],
        ),
        # YLIN: two nodes for a one-port file, six for a three-port one (G1 point 60).
        ("YLIN yl p1 p2 lm", LinearDevice, "YLIN!yl", ["p1", "p2"], "lm", []),
        (
            "YLIN yl 1 0 2 0 3 0 lm",
            LinearDevice,
            "YLIN!yl",
            ["1", "0", "2", "0", "3", "0"],
            "lm",
            [],
        ),
        ("YACC a1 acc vel pos", AcceleratedMass, "YACC!a1", ["acc", "vel", "pos"], None, []),
        (
            "yacc a1 acc vel pos X0=1 V0=2",
            AcceleratedMass,
            "yacc!a1",
            ["acc", "vel", "pos"],
            None,
            [("X0", "1"), ("V0", "2")],
        ),
        # The union over the levels (point 70).
        (
            "YMEMRISTOR mr1 a b mm IVRELATION=1 XO=0.5",
            Memristor,
            "YMEMRISTOR!mr1",
            ["a", "b"],
            "mm",
            [("IVRELATION", "1"), ("XO", "0.5")],
        ),
    ],
)
def test_each_y_device_reads_its_form(
    line: str,
    kind: type,
    designator: str,
    nodes: list[str],
    model: str | None,
    params: list[tuple[str, str]],
) -> None:
    item = _item(line)
    assert type(item) is kind
    assert item.designator == designator
    assert [node.name for node in item.nodes] == nodes
    assert (item.model.model_name if model is not None else None) == model
    assert _params(item) == params


def test_the_typed_views_of_the_y_devices() -> None:
    line = _item("YTRANSLINE l1 a b tm LEN=1")
    assert isinstance(line, TransmissionLine)
    delay = _item("YDELAY d1 o1 o2 c1 c2 TD=1n")
    assert [n.name for n in delay.output_nodes] == ["o1", "o2"]
    assert [n.name for n in delay.control_nodes] == ["c1", "c2"]
    assert not isinstance(delay, TransmissionLine)
    linear = _item("YLIN yl a b c d lm")
    assert [(p.name, n.name) for p, n in linear.port_pairs] == [("a", "b"), ("c", "d")]
    mass = _item("YACC a1 acc vel pos")
    assert (mass.acceleration.name, mass.velocity.name, mass.position.name) == ("acc", "vel", "pos")
    memristor = _item("YMEMRISTOR mr1 p n mm")
    assert memristor.model.model_name == "mm"
    assert not isinstance(memristor, TransmissionLine)


def test_the_gap_and_the_line_keep_their_comments() -> None:
    text = "t\nYDELAY ; one\n+ d1 2 0 ; two\n+ 1 0 TD=1n ; three\n.END\n"
    item = _parse(text).items[1]
    assert [text[c.start : c.end] for c in item.trailing_comments] == ["; one", "; two", "; three"]
    assert text[item.designator_span.start : item.designator_span.end] == "YDELAY ; one\n+ d1"


# --- logical values (decision 0033 item 8; point 51) -----------------------------------------


@pytest.mark.parametrize(
    ("value", "shape"),
    [
        ("true", Identifier),
        ("FALSE", Identifier),
        ("True", Identifier),
        ("1", NumericValue),
        ("2", NumericValue),
        ("{1}", Formula),
        ("'p'", Formula),
        ("p*1", Formula),
    ],
)
def test_a_logical_value_is_true_false_a_number_or_an_expression(value: str, shape: type) -> None:
    item = _item(f"YDELAY d1 2 0 1 0 TD=1n BPENABLED={value}")
    assert type(item.params[1].value) is shape


def test_true_on_a_logical_parameter_is_no_parameter_reference() -> None:
    netlist = Netlist.from_text(
        "t\nV1 1 0 1\nR1 2 0 1\nYDELAY d1 2 0 1 0 TD=1n EXTRAPOLATION=true\n.end\n", dialect=_XYCE
    )
    assert netlist.diagnostics == ()


def test_a_bare_word_on_td_is_a_parameter() -> None:
    item = _item("YDELAY d1 2 0 1 0 TD=tdel")
    assert item.params[0].value == Formula("tdel", "", item.params[0].value.span)


@pytest.mark.parametrize(
    ("value", "reason"),
    [
        ("T", "Xyce stops on `T` and `F`, although its manual writes the logical values as T/F"),
        ("f", "Xyce stops on `T` and `F`"),
        ("yes", "a logical value is `TRUE` or `FALSE`, in any case, or a number"),
        ("p", "a logical value is `TRUE` or `FALSE`"),
    ],
)
def test_another_word_as_a_logical_value_is_refused(value: str, reason: str) -> None:
    error = _error(f"YDELAY d1 2 0 1 0 TD=1n LINEARINTERP={value}")
    assert (error.line, error.column) == (2, 38)
    assert reason in error.reason
    assert "(Xyce reference manual Table 2-156 p774)" in error.reason


def test_the_y_device_values_table() -> None:
    table = device_values("ydelay")
    assert table is not None
    assert table.reference == "Table 2-156 p774"
    assert table.kinds == {
        "bpenabled": "logical",
        "extrapolation": "logical",
        "linearinterp": "logical",
    }
    assert device_values("YTRANSLINE") is None


# --- refused forms (decision 0033 items 2 and 7; points 27, 46 to 48, 52, 54, 58, 59) --------


@pytest.mark.parametrize(
    ("line", "column", "start"),
    [
        # Node counts (point 46); a short count names the two-field rule (point 27).
        (
            "YTRANSLINE l1 a tm LEN=1",
            19,
            "`YTRANSLINE!l1` has 2 names after its name: a YTRANSLINE line takes two nodes",
        ),
        (
            "YDELAY d1 2 0 1 TD=1n",
            16,
            "`YDELAY!d1` has 3 names after its name: a YDELAY line takes four nodes",
        ),
        (
            "YACC a1 acc vel",
            16,
            "`YACC!a1` has 2 names after its name: a YACC line takes three nodes",
        ),
        ("YMEMRISTOR mr1 a mm", 20, "`YMEMRISTOR!mr1` has 2 names after its name"),
        ("YDELAY d1", 10, "`YDELAY!d1` has 0 names after its name"),
        # YLIN: an odd count, or no model (G1 point 60).
        (
            "YLIN yl 1 0 2 lm",
            17,
            "`YLIN!yl` has 4 names after its name: a YLIN line takes an even number",
        ),
        ("YLIN yl 1 0", 12, "`YLIN!yl` has 2 names after its name"),
        ("YLIN yl lm", 11, "`YLIN!yl` has 1 name after its name"),
    ],
)
def test_a_wrong_node_count_is_refused(line: str, column: int, start: str) -> None:
    error = _error(line)
    assert (error.line, error.column) == (2, column)
    assert error.reason.startswith(start)
    name = line.split()[1]
    assert error.reason.endswith(
        f"; a Y line writes the type and then the name as two fields, so `{name}` is the name of "
        f"`{line.split()[0]}!{name}`"
    )


def test_a_missing_name_is_refused_by_the_node_count() -> None:
    # Point 27 (probed again in X-M6 B4): Xyce reads `YDELAY 2 0 1 0 TD=1n` as `YDELAY!2` with
    # three nodes, and stops.
    error = _error("YDELAY 2 0 1 0 TD=1n")
    assert (error.line, error.column) == (2, 15)
    assert error.reason == (
        "`YDELAY!2` has 3 names after its name: a YDELAY line takes four nodes, the output pair "
        "and then the control pair (Xyce reference manual §2.3.27 p773), and Xyce stops on it; a "
        "Y line writes the type and then the name as two fields, so `2` is the name of `YDELAY!2`"
    )


@pytest.mark.parametrize(
    ("line", "column", "reason"),
    [
        # A name between the nodes and the model, which Xyce drops (point 46).
        (
            "YTRANSLINE l1 a b c tm LEN=1",
            21,
            "`tm` after the model `c`: a YTRANSLINE line takes two nodes, the input and the output "
            "port, then its TRANSLINE model, then only `LEN=` and `LUMPS=` (Xyce reference manual "
            "§2.3.26 p771); Xyce takes the first name after the nodes that names a model and "
            "silently drops any name before it",
        ),
        (
            "YMEMRISTOR mr1 a b c mm",
            22,
            "`mm` after the model `c`: a YMEMRISTOR line takes two nodes, (+) and then (-), then "
            "its MEMRISTOR model, then only `IVRELATION=` and `XO=` (Xyce reference manual §2.3.32 "
            "p797); Xyce takes the first name after the nodes that names a model and silently "
            "drops any name before it",
        ),
        # YDELAY's undocumented DELAY model (point 59), and a fifth node.
        (
            "YDELAY d1 2 0 1 0 dm TD=10n",
            19,
            "`dm` after the YDELAY nodes: a YDELAY line takes four nodes, the output pair and then "
            "the control pair, then only `TD=`, `EXTRAPOLATION=`, `BPENABLED=` and `LINEARINTERP=` "
            "(Xyce reference manual §2.3.27 p773); Xyce stops on a fifth node or a positional "
            "value, and reads a model there, of a DELAY type its manual does not give",
        ),
        # A model on YACC (point 66).
        (
            "YACC a1 acc vel pos am",
            21,
            "`am` after the YACC nodes: a YACC line takes three nodes, the acceleration, the "
            "velocity and the position, then only `V0=` and `X0=` (Xyce reference manual §2.3.30 "
            "p785); Xyce stops on a fourth node, a model or a positional value",
        ),
    ],
)
def test_a_name_after_the_nodes_and_the_model_is_refused(
    line: str, column: int, reason: str
) -> None:
    error = _error(line)
    assert (error.line, error.column) == (2, column)
    assert error.reason == reason


_RUNS = "Xyce runs it, reading the next field as the value"
_STOPS = "Xyce stops on a parameter name that no value follows"


@pytest.mark.parametrize(
    ("line", "column", "word", "section", "why"),
    [
        # Xyce runs a listed name with a value after it (point 47): `refuses/runs`, `manual`.
        ("YDELAY d1 2 0 1 0 TD 10n", 19, "TD", "§2.3.27 p773", _RUNS),
        ("YTRANSLINE l1 a b tm LEN 1", 22, "LEN", "§2.3.26 p771", _RUNS),
        ("YTRANSLINE l1 a b tm LEN {1}", 22, "LEN", "§2.3.26 p771", _RUNS),
        ("YACC a1 acc vel pos v0 1", 21, "v0", "§2.3.30 p785", _RUNS),
        ("YMEMRISTOR mr1 a b mm xo 0.1", 23, "xo", "§2.3.32 p797", _RUNS),
        # Xyce stops on one that no value follows: a trailing name, or a `name=` next (X-M6 R1;
        # probed): `refuses/stops`, no row.
        ("YDELAY d1 2 0 1 0 TD", 19, "TD", "§2.3.27 p773", _STOPS),
        ("YDELAY d1 2 0 1 0 TD EXTRAPOLATION=TRUE", 19, "TD", "§2.3.27 p773", _STOPS),
        ("YTRANSLINE l1 a b tm LUMPS LEN=1", 22, "LUMPS", "§2.3.26 p771", _STOPS),
        ("YTRANSLINE l1 a b tm LEN", 22, "LEN", "§2.3.26 p771", _STOPS),
        ("YTRANSLINE l1 a b tm LEN M=1", 22, "LEN", "§2.3.26 p771", _STOPS),
        ("YACC a1 acc vel pos v0 ; c", 21, "v0", "§2.3.30 p785", _STOPS),
    ],
)
def test_a_parameter_without_equals_is_refused(
    line: str, column: int, word: str, section: str, why: str
) -> None:
    error = _error(line)
    assert (error.line, error.column) == (2, column)
    kind = line.split()[0]
    assert error.reason == (
        f"`{word}` without `=`: write `{word}=` and its value; {why}, and its manual writes each "
        f"parameter of {kind} as `name=<value>` (Xyce reference manual {section})"
    )


@pytest.mark.parametrize(
    ("line", "column", "key", "listed"),
    [
        (
            "YDELAY d1 2 0 1 0 TD=1n M=2",
            25,
            "M",
            "`TD=`, `EXTRAPOLATION=`, `BPENABLED=` and `LINEARINTERP=` (Xyce reference manual "
            "Table 2-156 p774)",
        ),
        ("YDELAY d1 2 0 1 0 LEN=1", 19, "LEN", "`TD=`, `EXTRAPOLATION=`"),
        (
            "YTRANSLINE l1 a b tm LEN=1 TEMP=27",
            28,
            "TEMP",
            "`LEN=` and `LUMPS=` (Xyce reference manual Table 2-154 p771)",
        ),
        ("YTRANSLINE l1 a b tm R=1 LEN=1", 22, "R", "`LEN=` and `LUMPS=`"),
        (
            "YACC a1 acc vel pos IC=1",
            21,
            "IC",
            "`V0=` and `X0=` (Xyce reference manual §2.3.30 p785)",
        ),
        (
            "YMEMRISTOR mr1 a b mm level=2",
            23,
            "level",
            "`IVRELATION=` and `XO=` (Xyce reference manual Tables 2-168, 2-170 and 2-172 "
            "p799–801)",
        ),
    ],
)
def test_a_name_outside_the_list_is_refused(line: str, column: int, key: str, listed: str) -> None:
    error = _error(line)
    assert (error.line, error.column) == (2, column)
    kind = line.split()[0]
    assert error.reason.startswith(f"`{key}=`: a {kind} line takes only {listed}")
    assert error.reason.endswith("and Xyce stops on any other parameter")


@pytest.mark.parametrize(
    ("line", "xyce"),
    [
        ("YLIN yl 1 0 2 0 lm TSTONEFILE=y.s2p", "Xyce stops on one here"),
        (
            "YLIN yl 1 0 2 0 lm m=2",
            "Xyce takes an undocumented `M=` here and ignores it (`M=0` stops)",
        ),
        (
            "YLIN yl 1 0 2 0 lm M=0",
            "Xyce takes an undocumented `M=` here and ignores it (`M=0` stops)",
        ),
    ],
)
def test_ylin_takes_no_instance_parameter(line: str, xyce: str) -> None:
    # Point 61: a closed empty list; the file is the model's. `M=` is refused too, but Xyce
    # ignores it there (observed at X-M6 B6), so its message says so.
    error = _error(line)
    assert (error.line, error.column) == (2, 20)
    assert error.reason.endswith(
        "a YLIN line takes no instance parameters (Xyce reference manual §2.3.24 p767); its "
        "parameters, its Touchstone file among them, are on its LIN `.MODEL` line, and " + xyce
    )


@pytest.mark.parametrize(
    ("line", "column", "reason"),
    [
        # A positional field after the parameters, or a braced one (point 47).
        (
            "YDELAY d1 2 0 1 0 TD=1n 5",
            25,
            "`5` after `TD=`: a YDELAY line takes its names first, then only `name=value` "
            "parameters, and Xyce stops on a positional field",
        ),
        (
            "YACC a1 acc vel pos {1}",
            21,
            "`{1}` after the YACC names: a YACC line takes only `name=value` parameters after its "
            "names, and Xyce stops on a positional value",
        ),
        ("YDELAY d1 2 0 1 0 TD=1n '2n'", 25, "`'2n'` after `TD=`"),
        # A repeat runs with the last value (the repeat row).
        ("YDELAY d1 2 0 1 0 TD=1n td=2n", 25, "`td=` is written twice on this line"),
        ("YMEMRISTOR mr1 a b mm XO=1 xo=2", 28, "`xo=` is written twice on this line"),
        # The required parameters (G1 point 54, point 58).
        (
            "YDELAY d1 2 0 1 0",
            18,
            "`TD=` must be given on a YDELAY line: the delay, and Xyce stops without it (Xyce "
            "reference manual Table 2-156 p774)",
        ),
        (
            "YTRANSLINE l1 a b tm LUMPS=2",
            29,
            "`LEN=` must be given on a YTRANSLINE line: the line's length, and Xyce fails at the "
            "operating point without it (Xyce reference manual Table 2-154 p771)",
        ),
        # A numeric model name (across (ii)), and a model name with `:`.
        (
            "YTRANSLINE l1 a b 5 LEN=1",
            19,
            "`5` is in the model's place (the name after the YTRANSLINE nodes), and a model name "
            "cannot be a number",
        ),
        ("YLIN yl 1 0 2 0 2e3", 17, "`2e3` is in the model's place"),
        ("YMEMRISTOR mr1 a b X1:mm", 20, "`X1:mm` is in the model's place"),
    ],
)
def test_other_refused_y_forms_name_the_rule(line: str, column: int, reason: str) -> None:
    error = _error(line)
    assert (error.line, error.column) == (2, column)
    assert error.reason.startswith(reason)


@pytest.mark.parametrize(
    "line",
    [
        "YDELAY d1 2 0 1 0 TD=1n, BPENABLED=1",
        "YDELAY d1 2 0 1 0 TD=",
        "YDELAY d1 2 0 1 0 TD=1n BPENABLED=a b",
        "YACC a1 acc vel pos v0=1 v0",
    ],
)
def test_malformed_y_lines_are_refused(line: str) -> None:
    error = _error(line)
    assert error.line == 2


# --- the LIN and MEMRISTOR models (decision 0033 items 8 and 9; points 50, 63, 64, 71) -------


@pytest.mark.parametrize(
    ("line", "name", "shape", "text"),
    [
        # The manual's own examples (p767, p797).
        (".MODEL YLIN_MOD1 LIN TSTONEFILE=yparams.y2p", "TSTONEFILE", Identifier, "yparams.y2p"),
        (
            ".model mrm4 memristor level=4 fxpdata=fxp_table.csv",
            "fxpdata",
            Identifier,
            "fxp_table.csv",
        ),
        # A path in double quotes may hold blanks; any characters but blanks, quotes,
        # parentheses, braces, `=`, `,` and `;` bare (probed in X-M6 B4).
        ('.model lm lin tstonefile="my y2.y2p"', "tstonefile", Formula, "my y2.y2p"),
        (".model lm LIN TSTONEFILE=./y2.y2p", "TSTONEFILE", Identifier, "./y2.y2p"),
        (".model lm LIN TSTONEFILE=sub/../y2.y2p", "TSTONEFILE", Identifier, "sub/../y2.y2p"),
        (".model lm LIN TSTONEFILE=C:/data/y2.y2p", "TSTONEFILE", Identifier, "C:/data/y2.y2p"),
        (".model lm LIN TSTONEFILE=sub\\y.y2p", "TSTONEFILE", Identifier, "sub\\y.y2p"),
        (".model lm LIN (TSTONEFILE=2port.s2p)", "TSTONEFILE", Identifier, "2port.s2p"),
        # A number is the path it spells: Xyce opens a file named `10` (probed in X-M6 B4).
        (".model lm LIN TSTONEFILE=10", "TSTONEFILE", Identifier, "10"),
        ('.model mm MEMRISTOR level=4 FXMDATA="m.csv"', "FXMDATA", Formula, "m.csv"),
        # The logical parameters (Table 2-152, Table 2-171).
        (".model lm LIN TSTONEFILE=y.s2p ISC_FD=true", "ISC_FD", Identifier, "true"),
        (".model mm MEMRISTOR level=3 RESNOISE=FALSE", "RESNOISE", Identifier, "FALSE"),
        (".model mm MEMRISTOR level=3 XNOISE=1", "XNOISE", NumericValue, "1"),
    ],
)
def test_a_path_or_logical_model_value_is_read(
    line: str, name: str, shape: type, text: str
) -> None:
    item = _item(line)
    assert isinstance(item, ModelStatement)
    (param,) = [p for p in item.params if p.name == name]
    assert type(param.value) is shape
    assert param.value.text == text


def test_the_path_and_logical_parameters_of_lin_and_memristor() -> None:
    lin = model_values("lin")
    assert lin is not None
    assert lin.reference == "Table 2-152 p767"
    assert lin.kinds == {"isc_fd": "logical", "tstonefile": "path"}
    memristor = model_values("MEMRISTOR")
    assert memristor is not None
    assert memristor.kinds == {
        "resnoise": "logical",
        "xnoise": "logical",
        "fxmdata": "path",
        "fxpdata": "path",
    }
    assert model_values("transline") is None


@pytest.mark.parametrize(
    ("line", "column", "reason"),
    [
        # An expression as a path stops Xyce (points 50 and 64).
        (
            ".model lm LIN TSTONEFILE={f}",
            26,
            "`{f}` for `TSTONEFILE=`: a file's path is written bare, without blanks, or in double "
            "quotes, and Xyce stops on a path in braces or single quotes (Xyce reference manual "
            'Table 2-152 p767); write `"f"`',
        ),
        (".model mm MEMRISTOR level=4 fxpdata='p.csv'", 37, "`'p.csv'` for `fxpdata=`"),
        # T and F, and other words, on a logical parameter (decision 0033 item 8).
        (
            ".model lm LIN TSTONEFILE=y.s2p ISC_FD=F",
            39,
            "`F` for `ISC_FD=`: Xyce stops on `T` and `F`",
        ),
        (".model mm MEMRISTOR XNOISE=yes", 28, "`yes` for `XNOISE=`: a logical value is"),
        # A word or a string in a numeric parameter.
        (
            ".model mm MEMRISTOR level=4 VP=y.csv",
            32,
            "`y.csv` for `VP=`: a `.MODEL` value is a number",
        ),
        (
            '.model tm TRANSLINE R="1"',
            23,
            '`"1"` for `R=`: a `.MODEL` value is a number or an expression in braces or quotes, '
            "and only a file's path is written in double quotes",
        ),
        (".model rm r r=./x", 15, "`./x` for `r=`"),
        # Only the listed model type takes a path there.
        (".model lm r TSTONEFILE=y.s2p", 24, "`y.s2p` for `TSTONEFILE=`"),
    ],
)
def test_other_model_values_are_refused(line: str, column: int, reason: str) -> None:
    error = _error(line)
    assert (error.line, error.column) == (2, column)
    assert error.reason.startswith(reason)


# --- the document layer: models, references, uniqueness (decision 0033 items 2 and 11) -------

_CIRCUIT = "V1 1 0 1\nR1 2 0 1\n"


def _netlist(body: str) -> Netlist:
    return Netlist.from_text(f"t\n{_CIRCUIT}{body}.end\n", dialect=_XYCE)


def _findings(netlist: Netlist) -> list[tuple[DiagnosticCode, str, str]]:
    return [(d.code, d.severity, d.message) for d in netlist.diagnostics]


def test_a_netlist_of_the_five_reads_without_findings() -> None:
    netlist = _netlist(
        "YTRANSLINE l1 1 2 tm LEN=1 LUMPS=10\n.model tm transline r=1 l=1n c=1p\n"
        "YDELAY d1 3 0 1 0 TD=1n BPENABLED=false\nR3 3 0 1\n"
        "YLIN yl 1 0 4 0 lm\n.model lm LIN TSTONEFILE=y2.y2p\nR4 4 0 1\n"
        "YACC a1 1 vel pos v0=1\n"
        "YMEMRISTOR mr1 1 5 mm\n.model mm MEMRISTOR level=2 ron=50\nR5 5 0 1\n"
    )
    assert _findings(netlist) == []
    (reference,) = [r for r in netlist.references if r.name == "lm"]
    assert isinstance(reference.owner, LinearDevice)
    assert isinstance(reference.target, ModelStatement)


@pytest.mark.parametrize(
    ("line", "model", "kind", "takes"),
    [
        # Point 75: a TXL model on YTRANSLINE is a mismatch.
        ("YTRANSLINE l1 1 2 tm LEN=1", ".model tm txl", "a lumped transmission line", "TRANSLINE"),
        ("YLIN yl 1 0 2 0 tm", ".model tm transline", "a linear device", "LIN"),
        ("YMEMRISTOR mr1 1 2 tm", ".model tm lin TSTONEFILE=y.s2p", "a memristor", "MEMRISTOR"),
    ],
)
def test_another_model_type_is_a_mismatch_that_stops_xyce(
    line: str, model: str, kind: str, takes: str
) -> None:
    netlist = _netlist(f"{line}\n{model}\n")
    (finding,) = [f for f in _findings(netlist) if f[0] is DiagnosticCode.MODEL_TYPE_MISMATCH]
    designator = line.split()[0] + "!" + line.split()[1]
    assert finding[1] == "warning"
    assert finding[2].startswith(f"`{designator}` refers to model `tm` of type")
    assert f"but {kind} takes a model of type `{takes}`" in finding[2]
    assert finding[2].endswith("; Xyce 7.10 stops on the line (it finds no valid model card)")


def test_an_undefined_model_is_unresolved() -> None:
    codes = [code for code, _, _ in _findings(_netlist("YMEMRISTOR mr1 1 2 mm\n"))]
    assert codes == [DiagnosticCode.UNRESOLVED_MODEL]


def test_the_y_model_types_are_xyces() -> None:
    from netlistmod.model.model_types import model_type_table

    table = model_type_table(_XYCE)
    assert table["LumpedLine"] == {"transline"}
    assert table["LinearDevice"] == {"lin"}
    assert table["Memristor"] == {"memristor"}
    assert "IdealDelay" not in table
    assert "AcceleratedMass" not in table
    assert "delay" not in {kind for kinds in table.values() for kind in kinds}


def test_the_same_type_and_name_twice_is_a_duplicate() -> None:
    netlist = _netlist("YDELAY d1 2 0 1 0 TD=1n\nydelay D1 3 0 1 0 TD=1n\n")
    codes = [(code, severity) for code, severity, _ in _findings(netlist)]
    assert (DiagnosticCode.DUPLICATE_ELEMENT, "warning") in codes


def test_a_name_under_two_types_or_beside_another_letter_is_distinct() -> None:
    # Point 29: Xyce keys a Y name with its type.
    netlist = _netlist(
        "YDELAY d1 2 0 1 0 TD=1n\nYMEMRISTOR d1 1 2 mm\n.model mm memristor level=2\n"
        "YDELAY R1 3 0 1 0 TD=1n\nR3 3 0 1\n"
    )
    assert not [f for f in _findings(netlist) if f[0] is DiagnosticCode.DUPLICATE_ELEMENT]
    assert type(netlist.element("YDELAY!R1")) is IdealDelay
    assert netlist.element("R1").designator == "R1"


@pytest.mark.parametrize("designator", ["YDELAY!d1", "ydelay!D1", "YDelay!d1"])
def test_a_y_device_is_found_by_its_bang_form_in_any_case(designator: str) -> None:
    netlist = _netlist("YDELAY d1 2 0 1 0 TD=1n\n")
    element = netlist.element(designator)
    assert type(element) is IdealDelay
    assert element.designator == "YDELAY!d1"
    assert [c.node.name for c in netlist.topology.connections(designator)] == ["2", "0", "1", "0"]


_SUB = ".subckt sub a b\nYDELAY d1 a 0 b 0 TD=1n\nR1 a 0 1\n.ends\nX1 1 2 sub\n"


@pytest.mark.parametrize(
    ("directive", "name", "kind"),
    [
        (".step YDELAY!d1:TD 1n 2n 1n", "YDELAY!d1", "element"),
        (".step ydelay!D1:td LIST 1n 2n", "ydelay!D1", "element"),
        (".step X1:YDELAY!d1:TD 1n 2n 1n", "X1:YDELAY!d1", "element"),
        (".dc YDELAY!d1:TD 1n 2n 1n", "YDELAY!d1", "element"),
    ],
)
def test_a_sweep_of_a_y_parameter_resolves(directive: str, name: str, kind: str) -> None:
    netlist = _netlist(f"{_SUB}YDELAY d1 2 0 1 0 TD=1n\n{directive}\n.tran 1n 2n\n")
    (reference,) = [
        r for r in netlist.references if isinstance(r.owner, StepDirective | DcDirective)
    ]
    assert (reference.kind, reference.name) == (kind, name)
    assert isinstance(reference.target, IdealDelay)
    assert not [d for d in netlist.diagnostics if d.code.name.startswith("UNRESOLVED")]


def test_a_step_of_a_y_device_alone_has_no_default_parameter() -> None:
    # G1 point 37: a row only; the library is silent, as on `.STEP D1`.
    netlist = _netlist("YDELAY d1 2 0 1 0 TD=1n\n.step YDELAY!d1 1n 2n 1n\n.tran 1n 2n\n")
    (step,) = [item for item in netlist.parse_result.items if isinstance(item, StepDirective)]
    assert (step.kind, step.name) == ("name", "YDELAY!d1")
    assert not [d for d in netlist.diagnostics if d.code.name.startswith("UNRESOLVED")]


@pytest.mark.parametrize(
    "line",
    [
        "YTRANSLINE l1 1 2 tm LEN=1 LUMPS=0.5\n.model tm transline r=1 l=1n c=1p",
        "YTRANSLINE l1 1 2 tm LEN=1 LUMPS=0\n.model tm transline r=1 l=1n c=1p",
        "YDELAY d1 3 0 1 0 TD=0\nR3 3 0 1",
    ],
    ids=["lumps-fraction", "lumps-zero", "td-zero"],
)
def test_a_value_out_of_xyces_range_is_read_without_findings(line: str) -> None:
    # The range row (`reads/stops`, `library-limit`; point 52): values are not range-checked.
    netlist = _netlist(f"{line}\n")
    assert netlist.diagnostics == ()


@pytest.mark.parametrize(
    ("device", "line"),
    [
        ("YDELAY!d1", "YDELAY d1 2 0 1 0 TD=1n"),
        ("YMEMRISTOR!mr1", "YMEMRISTOR mr1 1 2 mm\n.model mm memristor level=2"),
        ("YACC!a1", "YACC a1 1 vel pos"),
        # Also O, YTRANSLINE and YLIN (X-M6 R1; probed: "Illegal use of lead current").
        ("O1", "O1 1 0 2 0 lm\n.model lm ltra R=0.1 L=1n C=1p LEN=1"),
        ("YTRANSLINE!y", "YTRANSLINE y 1 2 tm LEN=1\n.model tm transline R=0.1 L=1n C=1p"),
        ("YLIN!yl", "YLIN yl 1 0 2 0 lm\n.model lm lin TSTONEFILE=s.s2p"),
    ],
)
def test_the_current_of_a_y_device_stops_xyce(device: str, line: str) -> None:
    # Decision 0033 item 11 (point 35): `I()` and F, H and W controls of these devices.
    for reader in (
        f"B1 7 0 V={{I({device})}}",
        f"H1 7 0 {device} 2",
        f"F1 7 0 {device} 2",
        f"W1 7 0 {device} sw\n.model sw iswitch",
    ):
        netlist = _netlist(f"{line}\nR7 7 0 1\n{reader}\n")
        found = [f for f in _findings(netlist) if f[0] is DiagnosticCode.CONTROL_SOURCE_MISMATCH]
        assert len(found) == 1, reader
        assert found[0][1] == "warning"
        assert (
            "stops on it" in found[0][2]
            or 'and stops on it ("Illegal use of lead current")' in found[0][2]
        )
        (reference,) = [r for r in netlist.references if r.kind == "element"]
        assert reference.name == device
        assert reference.target is netlist.element(device)


def test_a_control_path_into_an_instance_reaches_a_y_device() -> None:
    netlist = _netlist(f"{_SUB}H1 7 0 X1:YDELAY!d1 2\nR7 7 0 1\n")
    codes = [code for code, _, _ in _findings(netlist)]
    assert DiagnosticCode.CONTROL_SOURCE_MISMATCH in codes


# --- other dialects ---------------------------------------------------------------------------


def test_ngspice_keeps_its_txl_line_and_reads_no_y_device() -> None:
    item = _parse("t\nY1 a 0 b 0 ymod len=1\n.model ymod txl\n.end\n", Dialect.NGSPICE).items[1]
    assert type(item) is TxlLine
    with pytest.raises(ParseError):
        _parse("t\nYDELAY d1 2 0 1 0 TD=1n\n.end\n", Dialect.NGSPICE)
