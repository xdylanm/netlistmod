"""What a parse error says about an incomplete line or text after `.end` (M9 H2).

The position does not change: the `*_rejects` manifests pin it. These check the words only, and
do not name the missing field for each construct, which would repeat the grammar in Python.
"""

from __future__ import annotations

from contextlib import AbstractContextManager
from random import Random
from unittest.mock import patch

import pytest

from netlistmod import Dialect, ParseError, SourceText, UnsupportedConstruct, parse

_BOTH = [Dialect.NGSPICE, Dialect.LTSPICE]
_INCOMPLETE = "this line ends too early"
_PUNCTUATION = ("separator", "continuation", "comment")
_MISSING_END = (
    "the netlist must end with `.end`, which is missing; strict=False reads it without, and "
    "Library loads a library file"
)


def _reject(text: str, dialect: Dialect) -> ParseError:
    with pytest.raises(ParseError) as captured:
        parse(SourceText(text), dialect)
    return captured.value


@pytest.mark.parametrize("dialect", _BOTH)
@pytest.mark.parametrize(
    ("line", "column"),
    [("R1 a 0", 7), ("R1 a", 5), (".model dm", 10), ("V1 a 0 AC", 10)],
)
@pytest.mark.parametrize("ending", ["\n.end\n", "\r\n.end\r\n", ""], ids=["lf", "crlf", "eof"])
def test_a_line_that_ends_too_early_says_so(
    dialect: Dialect, line: str, column: int, ending: str
) -> None:
    error = _reject(f"t\n{line}{ending}", dialect)
    assert error.reason == _INCOMPLETE
    assert (error.line, error.column) == (2, column)
    assert _INCOMPLETE in str(error)
    assert not any(word in name for name in error.expected for word in _PUNCTUATION)
    assert "end of line" not in error.expected


@pytest.mark.parametrize("ending", ["\n.end\n", ""], ids=["lf", "eof"])
def test_a_tran_with_one_value_ends_too_early_in_ngspice(ending: str) -> None:
    error = _reject(f"t\n.tran 1ns{ending}", Dialect.NGSPICE)
    assert error.reason == _INCOMPLETE
    assert error.expected == ()
    assert (error.line, error.column) == (2, 10)
    assert "Expected" not in str(error)


def test_a_tran_with_one_value_is_complete_in_ltspice() -> None:
    parse(SourceText("t\n.tran 1ns\n.end\n"), Dialect.LTSPICE)


def test_too_many_fields_read_as_a_parameter_also_end_too_early_in_ngspice() -> None:
    # The grammar reads `foo` as a parameter name waiting for `=`, so the words must not claim
    # that a field is missing.
    error = _reject("t\nR1 a 0 1k foo bar\n.end\n", Dialect.NGSPICE)
    assert error.reason == _INCOMPLETE
    assert (error.line, error.column) == (2, 18)
    assert not any(word in name for name in error.expected for word in _PUNCTUATION)


def test_what_the_grammar_still_asks_for_stays_in_the_message() -> None:
    error = _reject("t\n.tran 1ns \n.end\n", Dialect.NGSPICE)
    assert error.reason == _INCOMPLETE
    assert "number" in error.expected
    assert not any(word in name for name in error.expected for word in _PUNCTUATION)


def test_the_gain_keyword_has_a_readable_name() -> None:
    # M15b 6.3, carried to M18 C4: the expected tokens name `gain=`, not the terminal.
    error = _reject("t\nE1 out 0 vx 0 gain 2\n.end\n", Dialect.NGSPICE)
    assert "`gain=`" in error.expected
    assert "GAIN_KW" not in error.expected


@pytest.mark.parametrize("dialect", _BOTH)
def test_a_complete_line_with_no_end_is_still_a_missing_end(dialect: Dialect) -> None:
    error = _reject("t\nR1 a 0 1k\n", dialect)
    assert error.reason == _MISSING_END
    assert _INCOMPLETE not in str(error)


@pytest.mark.parametrize("dialect", _BOTH)
def test_a_complete_last_line_with_no_line_end_is_not_incomplete(dialect: Dialect) -> None:
    assert _INCOMPLETE not in str(_reject("t\nR1 a 0 1k", dialect))


@pytest.mark.parametrize("dialect", _BOTH)
def test_an_unbalanced_parenthesis_keeps_its_own_message(dialect: Dialect) -> None:
    error = _reject("t\n.model dm D (n=1\n.end\n", dialect)
    assert "unbalanced `(`" in error.reason


@pytest.mark.parametrize("dialect", _BOTH)
@pytest.mark.parametrize(
    ("after", "column"),
    [
        ("R1 a 0 1k\n", 1),
        ("  R1 a 0 1k\n", 3),
        ("R1 a 0 1k", 1),
        (".op\n", 1),
        (".end\n", 1),
        ("* comment\n", 1),
    ],
)
def test_text_after_end_says_the_netlist_ends_there(
    dialect: Dialect, after: str, column: int
) -> None:
    error = _reject(f"t\n.end\n{after}", dialect)
    assert "the netlist ends at `.end`" in error.reason
    assert (error.line, error.column) == (3, column)


@pytest.mark.parametrize("dialect", _BOTH)
def test_blank_lines_after_end_are_valid(dialect: Dialect) -> None:
    parse(SourceText("t\n.end\n\n  \n"), dialect)


# No letter is planned after M17, so these tests mark one in a mocked device matrix (decision
# 0020 item 10). "Ω" has no grammar rule in either dialect, so its line fails at its first
# character, as a planned letter's did.
_PLANNED = {"Ω": {"status": "planned", "phase": 2, "milestone": "M99"}}


def _planned_matrix() -> AbstractContextManager[object]:
    return patch("netlistmod.grammar.loader.device_matrix", return_value=_PLANNED)


@pytest.mark.parametrize("dialect", _BOTH)
@pytest.mark.parametrize("after", ["Ω1 a b c m\n", "hello world\n"])
def test_a_planned_letter_after_end_says_the_netlist_ends_there(
    dialect: Dialect, after: str
) -> None:
    with _planned_matrix():
        error = _reject(f"t\n.end\n{after}", dialect)
    assert "the netlist ends at `.end`" in error.reason
    assert (error.line, error.column) == (3, 1)


@pytest.mark.parametrize("dialect", _BOTH)
def test_a_planned_letter_before_end_stays_an_unsupported_construct(dialect: Dialect) -> None:
    with _planned_matrix(), pytest.raises(UnsupportedConstruct) as captured:
        parse(SourceText("t\nΩ1 a b c m\n.end\n"), dialect)
    assert captured.value.construct == (
        f"Ω device, not yet supported on {dialect.display_name} (planned for M99)"
    )
    assert (captured.value.line, captured.value.column) == (2, 1)


def test_end_inside_a_subcircuit_keeps_its_own_message() -> None:
    error = _reject("t\n.subckt s a\n.end\n.ends\n.end\n", Dialect.NGSPICE)
    assert "`.end` is not allowed inside a subcircuit" in error.reason


def _parentheses(name: str) -> str:
    return (
        f"the arguments of `{name}` go in parentheses; strict=False also reads them without, at "
        "the end of the line"
    )


@pytest.mark.parametrize("dialect", _BOTH)
@pytest.mark.parametrize(
    ("line", "name", "row", "column"),
    [
        ("V1 a 0 SIN 0 1 1k", "SIN", 2, 12),
        ("V1 a 0 SIN\n+ 0 1 1k", "SIN", 3, 3),
        ("V1 a 0 SIN ; c\n+ 0 1 1k", "SIN", 3, 3),
        ("V1 a 0 DC 3 PULSE 0 1 1u", "PULSE", 2, 19),
        ("V1 a 0 DC 3 AC 1 90 EXP 0 1", "EXP", 2, 25),
        ("V1 a 0 SIN {0} 1 1k", "SIN", 2, 12),
        ("V1 a 0 SIN '0' 1 1k", "SIN", 2, 12),
        ("V1 a 0 SIN -1 1 1k", "SIN", 2, 12),
    ],
)
def test_a_function_without_parentheses_says_how_to_read_it(
    dialect: Dialect, line: str, name: str, row: int, column: int
) -> None:
    error = _reject(f"t\n{line}\n.end\n", dialect)
    assert error.reason == _parentheses(name)
    assert error.expected == ("`(`",)
    assert (error.line, error.column) == (row, column)


def test_an_ngspice_pwl_says_how_to_read_it() -> None:
    error = _reject("t\nI1 a 0 pwl 0 0 1m 1\n.end\n", Dialect.NGSPICE)
    assert error.reason == _parentheses("pwl")
    assert (error.line, error.column) == (2, 12)


@pytest.mark.parametrize("name", ["AM", "TRNOISE", "TRRANDOM", "SFFM", "SINE"])
def test_the_ngspice_functions_say_how_to_read_them(name: str) -> None:
    error = _reject(f"t\nV1 a 0 {name} 1 2 3\n.end\n", Dialect.NGSPICE)
    assert error.reason == _parentheses(name)


@pytest.mark.parametrize("dialect", _BOTH)
def test_a_name_that_is_no_value_keeps_the_usual_message(dialect: Dialect) -> None:
    error = _reject("t\nV1 a 0 SIN foo 1\n.end\n", dialect)
    assert "go in parentheses" not in error.reason


# Lines that start like a function without parentheses and that non-strict mode refuses too.
_NO_PROMISE = [
    'V1 a 0 SIN "a"',
    "V1 a 0 SIN1 1 1k",
    "V1 a 0 SIN {x 1",
    "V1 a 0 SIN 'x 1",
    "V1 a 0 SIN {x",
    "V1 a 0 SIN -x",
    "V1 a 0 SIN .",
    'I1 a 0 PWL "a"',
]


@pytest.mark.parametrize("strict", [True, False], ids=["strict", "non-strict"])
@pytest.mark.parametrize("dialect", _BOTH)
@pytest.mark.parametrize("line", _NO_PROMISE)
def test_no_promise_for_what_non_strict_mode_refuses_too(
    line: str, dialect: Dialect, strict: bool
) -> None:
    with pytest.raises((ParseError, UnsupportedConstruct)) as captured:
        parse(SourceText(f"t\n{line}\n.end\n"), dialect, strict=strict)
    assert "strict=False" not in str(captured.value)


@pytest.mark.parametrize(
    ("line", "strict", "reason"),
    [
        ("V1 a 0 PWL 0", True, "the arguments of `PWL` go in parentheses"),
        ("V1 a 0 PWL 0 0 1m 1", True, "the arguments of `PWL` go in parentheses"),
        ("V1 a 0 PWL 0", False, None),
    ],
)
def test_ltspice_pwl_without_parentheses_is_promised_nothing(
    line: str, strict: bool, reason: str | None
) -> None:
    with pytest.raises(ParseError) as captured:
        parse(SourceText(f"t\n{line}\n.end\n"), Dialect.LTSPICE, strict=strict)
    assert "strict=False" not in str(captured.value)
    if reason is not None:
        assert captured.value.reason == reason


@pytest.mark.parametrize("dialect", list(Dialect))
def test_an_empty_text_is_not_promised_to_non_strict_mode(dialect: Dialect) -> None:
    for strict in (True, False):
        with pytest.raises(ParseError) as captured:
            parse(SourceText(""), dialect, strict=strict)
        assert "strict=False" not in str(captured.value)


@pytest.mark.parametrize("dialect", list(Dialect))
def test_no_non_strict_error_names_strict_false(dialect: Dialect) -> None:
    random = Random(23)
    heads = ["", "t", "t\n", "t\nV1 a 0 ", "t\nI1 a 0 ", "t\nR1 a 0 ", "t\n.subckt s a\n", "t\n"]
    words = ["SIN", "PWL", "PULSE", "0", "1k", "{x}", "{", "'", '"', "x", "(", ")", ",", "DC", "AC"]
    words += [".end", ".op", ".lib", ".ends", "=", ";", "\n", "\n+ ", "load", "Rser=1", "\\\\"]
    seen = 0
    for _ in range(1500):
        text = random.choice(heads) + " ".join(random.choices(words, k=random.randint(0, 5)))
        text += random.choice(["", "\n", "\n.end\n"])
        try:
            parse(SourceText(text), dialect, strict=False)
        except (ParseError, UnsupportedConstruct) as error:
            seen += 1
            assert "strict=False" not in str(error), text
    assert seen > 500
