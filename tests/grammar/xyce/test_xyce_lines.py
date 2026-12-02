"""xyce transmission lines T and O, and the `.MODEL` words they bring (X-M6 B2; decision 0033
items 4 to 6, 8 and 11; xm6-tasks 5.1 points 1 to 24).

T takes four nodes and the closed list Z0, ZO, TD, F and NL; O four nodes and a required LTRA
model, then nothing. On a `.MODEL` line a bare word is refused, and a word as a value is read only
as a logical `TRUE` or `FALSE` of a listed parameter. A refused form is a ParseError at its first
offending character, with an xyce message; ngspice and LTspice keep their own.
"""

from __future__ import annotations

from typing import Any

import pytest

from netlistmod import (
    DiagnosticCode,
    Dialect,
    Formula,
    Identifier,
    LosslessLine,
    LossyLine,
    ModelStatement,
    Netlist,
    NumericValue,
    ParseError,
    SourceText,
    TransmissionLine,
    parse,
)
from netlistmod.dialects import _XYCE
from netlistmod.model import xyce_values
from netlistmod.model.xyce_values import model_values


def _parse(text: str, dialect: Dialect = _XYCE) -> Any:
    return parse(SourceText(text), dialect)


def _item(line: str, dialect: Dialect = _XYCE) -> Any:
    text = f"t\n{line}\n.END\n"
    items = _parse(text, dialect).items
    position = 0
    for item in items:
        assert item.span.start == position
        position = item.span.end
    assert position == len(text)
    return items[1]


def _error(line: str, dialect: Dialect = _XYCE) -> ParseError:
    with pytest.raises(ParseError) as captured:
        _parse(f"t\n{line}\n.END\n", dialect)
    return captured.value


def _params(item: Any) -> list[tuple[str, str]]:
    return [(param.name, param.value.text) for param in item.params]


# --- T ([xyce-ref] §2.3.25 p769–770; decision 0033 item 4) -----------------------------------


@pytest.mark.parametrize(
    ("line", "params"),
    [
        ("T1 a 0 b 0 Z0=50 TD=1n", [("Z0", "50"), ("TD", "1n")]),
        ("t1 a 0 b 0 td=1NS zo=50", [("td", "1NS"), ("zo", "50")]),
        ("T1 a 0 b 0 Z0 = 50 TD = 1n", [("Z0", "50"), ("TD", "1n")]),
        ("T1 a 0 b 0 Z0={z} TD='1n*2'", [("Z0", "z"), ("TD", "1n*2")]),
        # X-D5's bare instance value (5.1 point 3).
        ("T1 a 0 b 0 Z0=z TD=2*td", [("Z0", "z"), ("TD", "2*td")]),
        ("T1 a 0\n+ b 0 Z0=50 ; c\n+ TD=1n", [("Z0", "50"), ("TD", "1n")]),
        ("T1 a 0 b 0 Z0=50 F=100meg NL=0.1", [("Z0", "50"), ("F", "100meg"), ("NL", "0.1")]),
        ("T1 a 0 b 0 NL=0.1 F=100meg ZO=50", [("NL", "0.1"), ("F", "100meg"), ("ZO", "50")]),
        ("T1 a 0 b 0 Z0=50 F=100meg", [("Z0", "50"), ("F", "100meg")]),
        ("T1 X1:a 0 b GND Z0=50 TD=1n", [("Z0", "50"), ("TD", "1n")]),
    ],
)
def test_t_takes_its_closed_parameter_list(line: str, params: list[tuple[str, str]]) -> None:
    item = _item(line)
    assert type(item) is LosslessLine and isinstance(item, TransmissionLine)
    assert len(item.nodes) == 4
    assert [node.name for node in item.port1] == [node.name for node in item.nodes[:2]]
    assert _params(item) == params


def test_t_values_are_numbers_or_expressions() -> None:
    item = _item("T1 a 0 b 0 Z0=50 F={f} NL=z")
    assert [type(param.value) for param in item.params] == [NumericValue, Formula, Formula]
    assert [param.value.delimiter for param in item.params[1:]] == ["{", ""]


@pytest.mark.parametrize(
    ("line", "column", "reason"),
    [
        # Xyce stops on these three, and the messages say so (5.1 point 9).
        ("T1 a 0 b 0 Z0=50", 17, "as `TD=`, or `F=` (Xyce stops without it)"),
        ("T1 a 0 b 0 Z0=50 TD=1n F=1meg", 24, "(Xyce stops on a line that gives both)"),
        ("T1 a 0 b 0 Z0=50 F=1meg TD=1n", 25, "(Xyce stops on a line that gives both)"),
        ("T1 a 0 b 0 Z0=50 NL=0.5", 18, "`NL=` without `F=`"),
        # Xyce runs NL= beside TD= and ignores it (5.1 point 10).
        ("T1 a 0 b 0 Z0=50 TD=1n NL=0.5", 24, "`NL=` without `F=`"),
        ("T1 a 0 b 0 TD=1n", 17, "`Z0=` (or `Zo=`) must be given"),
        # Both spellings: Xyce uses Z0= (5.1 point 6).
        ("T1 a 0 b 0 Z0=50 ZO=75 TD=1n", 18, "Xyce silently uses `Z0=` and ignores `ZO=`"),
        ("T1 a 0 b 0 zo=75 z0=50 TD=1n", 18, "Xyce silently uses `Z0=` and ignores `ZO=`"),
        # A repeat of one name: the repeat row (5.1 points 7 and 11).
        ("T1 a 0 b 0 Z0=50 z0=75 TD=1n", 18, "`z0=` is written twice"),
        ("T1 a 0 b 0 Z0=50 TD=1n TD=2n", 24, "`TD=` is written twice"),
        ("T1 a 0 b 0 Z0=50 F=1meg NL=1 nl=2", 30, "`nl=` is written twice"),
    ],
)
def test_refused_t_lines_name_the_rule(line: str, column: int, reason: str) -> None:
    error = _error(line)
    assert (error.line, error.column) == (2, column)
    assert reason in error.reason


@pytest.mark.parametrize(
    "line",
    [
        "T1 a 0 b 0 Z0=50 TD=1n IC=0,0,0,0",
        "T1 a 0 b 0 Z0=50 TD=1n rel=1",
        "T1 a 0 b 0 Z0=50 TD=1n abs=1",
        "T1 a 0 b 0 Z0=50 TD=1n M=2",
        "T1 a 0 b 0 Z0=50 TD=1n LEN=2",
        "T1 a 0 b 0 Z0=50 TD=1n temp=27",
    ],
)
def test_a_name_outside_the_list_is_refused_at_the_name(line: str) -> None:
    # Xyce stops on each (5.1 point 2).
    error = _error(line)
    assert (error.line, error.column) == (2, 24)
    name = line.split()[-1].split("=")[0]
    assert error.reason.startswith(f"`{name}=`: Xyce stops on it: a T line takes only `Z0=`")
    assert "§2.3.25 p769, Table 2-153 p770" in error.reason
    assert ("no initial condition" in error.reason) == (name == "IC")


@pytest.mark.parametrize(
    ("line", "column", "reason"),
    [
        # Xyce runs `Z0 100 TD 2n` (5.1 point 4).
        ("T1 a 0 b 0 Z0 100 TD 2n", 12, "`Z0` without `=`: write `Z0=` and its value"),
        ("T1 a 0 b 0 Z0=50 td 1n", 18, "`td` without `=`"),
        ("T1 a 0 b 0 Z0=50 TD {1n}", 18, "Xyce runs it, reading the next field as the value"),
        # Xyce stops on a listed name that no value follows (X-M6 R1; probed).
        ("T1 a 0 b 0 Z0=50 TD=1n f", 24, "Xyce stops on a parameter name that no value follows"),
        ("T1 a 0 b 0 Z0=50 F=1g NL", 23, "Xyce stops on a parameter name that no value follows"),
        ("T1 a 0 b 0 Z0=50 TD F=1g", 18, "Xyce stops on a parameter name that no value follows"),
        ("T1 a 0 b 0 Z0=50 TD=1n f ; c", 24, "Xyce stops on a parameter name that no value"),
        # Xyce stops on a fifth node, a model or a positional value (5.1 point 2; probed).
        ("T1 a 0 b 0 e Z0=50 TD=1n", 12, "`e`: a T line takes four nodes"),
        ("T1 a 0 b 0 Z0=50 TD=1n tmod", 24, "Xyce stops on a fifth node, a model or a"),
        ("T1 a 0 b 0 Z0=50 TD=1n 5", 24, "`5`: a T line takes four nodes"),
        ("T1 a 0 b 0 Z0=50 TD=1n {5}", 24, "`{5}`: a T line takes four nodes"),
    ],
)
def test_other_t_forms_are_refused_with_their_own_message(
    line: str, column: int, reason: str
) -> None:
    error = _error(line)
    assert (error.line, error.column) == (2, column)
    assert reason in error.reason


def test_a_listed_name_without_equals_gives_the_full_message() -> None:
    # Xyce runs the paired form (5.1 point 4) and stops on a name alone (X-M6 R1).
    manual = "its manual writes each parameter of T as `name=<value>` (Xyce reference manual "
    assert _error("T1 a 0 b 0 Z0 100 TD 2n").reason == (
        "`Z0` without `=`: write `Z0=` and its value; Xyce runs it, reading the next field as "
        f"the value, and {manual}§2.3.25 p769)"
    )
    assert _error("T1 a 0 b 0 Z0=50 TD=1n f").reason == (
        "`f` without `=`: write `f=` and its value; Xyce stops on a parameter name that no value "
        f"follows, and {manual}§2.3.25 p769)"
    )


@pytest.mark.parametrize(
    ("line", "column"),
    [
        ("T1 a 0 b Z0=50 TD=1n", 12),
        ("T1 a 0 b 0 Z0= TD=1n", 18),
        ("T1 a 0 b 0 Z0=50, TD=1n", 17),
        ("T1 a 0 b 0 Z0=50 TD=1n ; c\n+ ,", 3),
    ],
)
def test_malformed_t_lines_are_refused(line: str, column: int) -> None:
    error = _error(line)
    assert error.column == column


def test_ngspice_and_ltspice_keep_their_t_messages() -> None:
    # The length messages are per dialect (decision 0033 item 4); ngspice and LTspice unchanged.
    no_length = _error("T1 a 0 b 0 z0=50", Dialect.NGSPICE).reason
    assert no_length == (
        "the line's length must be given, as `TD=`, or `F=` (the solvers would use a default delay)"
    )
    both = _error("T1 a 0 b 0 z0=50 td=1n f=1meg", Dialect.NGSPICE).reason
    assert both.endswith("(the solvers use `TD=` and ignore the other)")
    two = _error("T1 a 0 b 0 z0=50 zo=75 td=1n", Dialect.NGSPICE).reason
    assert two.endswith("are one parameter, so the line would have two impedances")
    assert "Xyce" not in no_length + both + two
    lt_no_length = _error("T1 a 0 b 0 Z0=50", Dialect.LTSPICE).reason
    assert lt_no_length == (
        "the line's length must be given, as `Td=` (the solvers would use a default delay)"
    )
    assert _error("T1 a 0 b 0 Z0=50 Td=1n F=1", Dialect.LTSPICE).reason.startswith(
        "`F=`: LTspice runs it"
    )
    assert _error("T1 a 0 b 0 z0=50 td=1n rel=1", Dialect.NGSPICE).reason.startswith(
        "`rel=`: ngspice runs it"
    )
    # ngspice still reads a repeat of one spelling as two impedances, not as the xyce repeat.
    repeat = _error("T1 a 0 b 0 Z0=50 Z0=75 td=1n", Dialect.NGSPICE).reason
    assert "repeats the impedance" in repeat


# --- O ([xyce-ref] §2.3.21 p760–761; decision 0033 item 5) -----------------------------------


@pytest.mark.parametrize(
    "line",
    ["O1 a 0 b 0 lm", "o1 a 0 b 0 LM ; note", "O1 a 0\n+ b 0\n+ lm", "O1 X1:a 0 b GND lm"],
)
def test_o_takes_four_nodes_and_a_model(line: str) -> None:
    item = _item(line)
    assert type(item) is LossyLine and isinstance(item, TransmissionLine)
    assert len(item.nodes) == 4
    assert item.model.model_name.lower() == "lm"
    assert item.params == ()


@pytest.mark.parametrize(
    ("line", "column", "reason"),
    [
        ("O1 a 0 b 0 lm len=2", 15, "`len=` after the model"),
        ("O1 a 0 b 0 lm M=2", 15, "`M=` after the model"),
        ("O1 a 0 b 0 lm 5", 15, "`5` after the model"),
        ("O1 a 0 b 0 lm {5}", 15, "`{5}` after the model"),
        # Xyce runs five or six nodes before the model, dropping one (5.1 point 17; probed).
        ("O1 a 0 b 0 e lm", 14, "`lm` after the model"),
        ("O1 a 0 b 0 e f lm", 14, "silently drops a fifth or sixth node"),
        ("O1 a 0 b 0 5", 12, "cannot be a number"),
    ],
)
def test_refused_o_lines(line: str, column: int, reason: str) -> None:
    error = _error(line)
    assert (error.line, error.column) == (2, column)
    assert reason in error.reason
    assert "number" in reason or "Xyce stops on a field after the model" in error.reason


def test_o_refuses_ic_with_the_manual_hint() -> None:
    # Xyce stops on IC= although Table 6-2 p850 says the lossy line takes one (5.1 point 18).
    error = _error("O1 a 0 b 0 lm IC=0,0,0,0")
    assert (error.line, error.column) == (2, 15)
    assert error.reason.startswith("`IC=` after the model")
    assert "Table 6-2 p850 says the lossy line does" in error.reason


@pytest.mark.parametrize("line", ["O1 a 0 b 0", "O1 a 0 b lm"])
def test_o_requires_its_model(line: str) -> None:
    # The model is required (Table 2-35; 5.1 point 16), though §2.3.21 brackets it.
    error = _error(line)
    assert error.line == 2


def test_ngspice_keeps_its_o_message() -> None:
    reason = _error("O1 a 0 b 0 lmod len=2", Dialect.NGSPICE).reason
    assert reason == (
        "`len` after the model: an O line takes four nodes and its LTRA model, and nothing after it"
    )


def _netlist(body: str, dialect: Dialect = _XYCE) -> Netlist:
    return Netlist.from_text(f"t\nV1 a 0 1\nR1 b 0 50\n{body}.END\n", dialect=dialect)


@pytest.mark.parametrize("kind", ["LTRA", "ltra"])
def test_o_takes_an_ltra_model(kind: str) -> None:
    netlist = _netlist(f"O1 a 0 b 0 lm\n.model lm {kind} R=1 L=1n C=1p LEN=1\n")
    assert netlist.diagnostics == ()


@pytest.mark.parametrize("kind", ["TRANSLINE", "R", "URC"])
def test_another_model_type_on_o_stops_xyce(kind: str) -> None:
    # MODEL_TYPE_MISMATCH says Xyce stops (decision 0033 item 11; 5.1 point 19).
    netlist = _netlist(f"O1 a 0 b 0 lm\n.model lm {kind}\n")
    (finding,) = netlist.diagnostics
    assert finding.code is DiagnosticCode.MODEL_TYPE_MISMATCH
    assert finding.message == (
        f"`O1` refers to model `lm` of type `{kind}`, but a lossy transmission line takes a model "
        "of type `LTRA`; Xyce 7.10 stops on the line (it finds no valid model card)"
    )


def test_t_and_o_read_in_a_netlist() -> None:
    netlist = _netlist("T1 a 0 b 0 Z0=50 TD=1n\nO1 a 0 b 0 lm\n.model lm ltra R=1 LEN=1\n")
    assert netlist.diagnostics == ()


# --- the LTRA model (Table 2-150 p760; decision 0033 items 6 and 8) --------------------------


@pytest.mark.parametrize(
    ("line", "values"),
    [
        (
            ".model lm LTRA R=1 L=1n C=1p LEN=1 NOSTEPLIMIT=1 TRUNCDONTCUT=1",
            ["1", "1n", "1p", "1", "1", "1"],
        ),
        (".model lm ltra (nosteplimit=true steplimit=FALSE)", ["true", "FALSE"]),
        (".model lm ltra LININTERP=True MIXEDINTERP={1} QUADINTERP='0'", ["True", "1", "0"]),
        (".model lm ltra COMPLEXSTEPCONTROL=false TRUNCNR=2", ["false", "2"]),
        # Model parameter names are not checked (decision 0033 item 6).
        (".model lm ltra foo=1 LEVEL=2", ["1", "2"]),
    ],
)
def test_ltra_options_are_name_value_and_take_true_or_false(line: str, values: list[str]) -> None:
    model = _item(line)
    assert isinstance(model, ModelStatement)
    assert [param.value.text for param in model.params] == values
    for param in model.params:
        is_word = param.value.text.lower() in ("true", "false")
        assert isinstance(param.value, Identifier) is is_word
    assert model.flags == ()


def test_the_logical_parameters_of_ltra_are_those_of_table_2_150() -> None:
    table = model_values("LTRA")
    assert table is not None
    assert table.reference == "Table 2-150 p760"
    assert set(table.kinds) == {
        "complexstepcontrol",
        "lininterp",
        "mixedinterp",
        "nosteplimit",
        "quadinterp",
        "steplimit",
        "truncdontcut",
        "truncnr",
    }
    assert set(table.kinds.values()) == {"logical"}
    assert model_values("r") is None


@pytest.mark.parametrize(
    ("parsed", "message"),
    [
        ({}, "under `models`"),
        ({"models": {"LTRA": {"logical": []}}}, "manual `reference`"),
        ({"models": {"LTRA": {"reference": "x", "words": []}}}, "a kind is one of"),
        ({"models": {}, "devices": []}, "under `devices`"),
        ({"models": {"LTRA": {"reference": "x", "logical": "R"}}}, "a kind is one of"),
    ],
)
def test_the_values_table_is_checked(parsed: dict[str, Any], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        xyce_values._read(parsed)


@pytest.mark.parametrize(
    ("line", "column", "reason"),
    [
        # Xyce stops on T and F although the manual writes "logical (T/F)" (5.1 point 23).
        (".model lm ltra NOSTEPLIMIT=T", 28, "Xyce stops on `T` and `F`, although its manual"),
        (".model lm ltra steplimit=f", 26, "Table 2-150 p760"),
        (".model lm ltra (TRUNCNR=yes)", 25, "`yes` for `TRUNCNR=`: a logical value is"),
        # A word in a parameter that is not logical (Xyce stops: "Cannot convert"; probed).
        (".model lm ltra R=abc", 18, "`abc` for `R=`: a `.MODEL` value is a number"),
        (".model rm r r=true", 15, "(`{true}` for a parameter)"),
        (".model dm d IS=a+b", 16, "`a+b` for `IS=`"),
    ],
)
def test_a_word_as_a_model_value_is_refused_unless_logical(
    line: str, column: int, reason: str
) -> None:
    error = _error(line)
    assert (error.line, error.column) == (2, column)
    assert reason in error.reason


@pytest.mark.parametrize(
    ("line", "column", "reason"),
    [
        # Xyce reads a `.param` name as a `.MODEL` value, and stops on any other word (X-M6 R1;
        # probed): `refuses/runs`, `imprecise`.
        (
            ".model dm D IS=p",
            16,
            "`p` for `IS=`: a `.MODEL` value is a number or an expression in braces or quotes "
            "(`{p}` for a parameter); Xyce reads a parameter name there and stops on any other "
            "word; only a logical parameter takes a word, `TRUE` or `FALSE`, and a path parameter "
            "a path",
        ),
        (
            ".model lm ltra STEPLIMIT=p",
            26,
            "`p` for `STEPLIMIT=`: a logical value is `TRUE` or `FALSE`, in any case, or a "
            "number; Xyce reads a parameter name there (write `{p}` for one) and stops on any "
            "other word (Xyce reference manual Table 2-150 p760); write `TRUE` or `FALSE`, or "
            "`1` or `0`",
        ),
    ],
)
def test_a_parameter_name_as_a_model_value_is_refused(line: str, column: int, reason: str) -> None:
    error = _error(f".param p=0\n{line}")
    assert (error.line, error.column) == (3, column)
    assert error.reason == reason


@pytest.mark.parametrize(
    ("line", "position", "word", "what"),
    [
        (".model lm ltra R=1 nosteplimit", (2, 20), "nosteplimit", "an ngspice LTRA flag"),
        (".model lm ltra R=1\n+ TRUNCDONTCUT", (3, 3), "TRUNCDONTCUT", "an ngspice LTRA flag"),
        (".model lm ltra nosteplimit R=1", (2, 16), "nosteplimit", "an ngspice LTRA flag"),
        (".model lm ltra (nosteplimit R=1)", (2, 17), "nosteplimit", "an ngspice LTRA flag"),
        (".model lm ltra (R=1 steplimit)", (2, 21), "steplimit", "an ngspice LTRA flag"),
        (".model lm ltra ( mixedinterp)", (2, 18), "mixedinterp", "an ngspice LTRA flag"),
        # Any bare word on any model type (5.1 point 21; probed on R).
        (".model rm r r=2 foo", (2, 17), "foo", "a bare word"),
        (".model rm r foo r=2", (2, 13), "foo", "a bare word"),
        (".model qm npn nocontrol", (2, 15), "nocontrol", "an ngspice LTRA flag"),
    ],
)
def test_a_bare_word_on_a_model_line_is_refused(
    line: str, position: tuple[int, int], word: str, what: str
) -> None:
    error = _error(line)
    assert (error.line, error.column) == position
    assert error.reason == (
        f"`{word}` is {what}: Xyce does not read a bare word on a `.MODEL` line as a parameter "
        "(after the parameters it silently ignores one); write each parameter as `name=value`, "
        "as `NOSTEPLIMIT=1`"
    )


def test_ngspice_and_ltspice_keep_their_ltra_flags() -> None:
    model = _item(".model lm ltra r=1 l=1n c=1p len=1 nosteplimit", Dialect.NGSPICE)
    assert [flag.name for flag in model.flags] == ["nosteplimit"]
    error = _error(".model lm ltra r=1 l=1n c=1p len=1 nosteplimit", Dialect.LTSPICE)
    assert error.reason == (
        "`nosteplimit` is an ngspice LTRA flag: the LTspice reference lists only R, L, G, C and "
        "Len for LTRA"
    )
