"""The flag ``noiseless`` on a ``.model`` line, read with ``strict=False`` (LT-NST-003; decision
0042 item 6)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from netlistmod import Dialect, ModelStatement, Netlist, ParseError, SourceText, parse

_EXPORT = (
    Path(__file__).parents[2] / "corpus/ltspice/contributed_examples/half_rectifier_noiseless.net"
)
_STRICT = (
    "`noiseless` without a value is not in the LTspice reference's `.model` syntax; "
    "strict=False reads it on the model types LTspice takes it on"
)


def _parse(statement: str, *, strict: bool) -> Any:
    return parse(SourceText(f"title\n{statement}\n.end\n"), Dialect.LTSPICE, strict=strict)


def _model(statement: str, *, strict: bool = False) -> ModelStatement:
    model = _parse(statement, strict=strict).items[1]
    assert isinstance(model, ModelStatement)
    return model


def _error(statement: str, *, strict: bool) -> ParseError:
    with pytest.raises(ParseError) as captured:
        _parse(statement, strict=strict)
    return captured.value


def _word(statement: str) -> tuple[int, int]:
    """The line and column of the first ``noiseless`` of a statement that follows the title."""
    before = statement[: statement.lower().index("noiseless")]
    return 2 + before.count("\n"), len(before) - before.rfind("\n")


# LTspice runs these.
_RUNS = [
    ".model dm D(noiseless)",
    ".model q NPN(noiseless)",
    ".model q PNP(noiseless)",
    ".model q LPNP(noiseless)",
    ".model m VDMOS(noiseless)",
    ".model m VDMOS(pchan noiseless)",
    ".model z NIGBT(noiseless)",
    ".model z PIGBT(noiseless)",
    ".model s SW(noiseless)",
    ".model d2 ako:dm D(noiseless)",
    ".model dm D(noiseless Is=1e-14 N=2)",
    ".model dm D(Is=1e-14 noiseless N=2)",
    ".model dm D(Is=1e-14 N=2 noiseless)",
    ".model dm D noiseless Is=1e-14",
    ".model dm D Is=1e-14 noiseless",
    ".model dm D(Is=1e-14, noiseless)",
    ".model dm D(Is=1e-14 noiseless, N=2)",
    ".model dm D(Is=1e-14\n+ noiseless)",
    ".model dm D(Is=1e-14,\n* c\n+ noiseless)",
    ".model dm D(Is=1e-14,\n\n; c\n+ noiseless)",
    ".model dm D(Is=1e-14\n* c\n+ noiseless)",
    ".model dm D(NOISELESS)",
    ".model dm D(noiseless noiseless)",
    ".model dm D(noiseless noiseless=1)",
    ".model dm D(level=1 noiseless)",
    ".model q NPN(noiseless level=1)",
]


@pytest.mark.parametrize("statement", _RUNS)
def test_strict_mode_refuses_the_flag_at_the_word(statement: str) -> None:
    error = _error(statement, strict=True)
    assert (error.line, error.column) == _word(statement)
    assert str(error).splitlines()[0].endswith(_STRICT)


@pytest.mark.parametrize("statement", _RUNS)
def test_non_strict_mode_reads_the_flag(statement: str) -> None:
    model = _model(statement)
    assert "noiseless" in [flag.name.lower() for flag in model.flags]


def test_the_flag_is_written_as_it_was() -> None:
    (flag,) = _model(".model dm D(NoiseLess)").flags
    assert flag.name == "NoiseLess"


_WRONG_TYPES = ["NMOS", "PMOS", "NJF", "PJF", "NMF", "PMF", "CSW", "LTRA", "URC"]


@pytest.mark.parametrize("model_type", _WRONG_TYPES)
def test_the_flag_is_refused_on_the_types_ltspice_stops_on(model_type: str) -> None:
    statement = f".model m {model_type}(noiseless)"
    error = _error(statement, strict=False)
    assert (error.line, error.column) == _word(statement)
    assert (
        str(error)
        .splitlines()[0]
        .endswith(f"`noiseless` is not a flag of a `{model_type}` model: LTspice stops on it")
    )
    assert _error(statement, strict=True).line == 2


@pytest.mark.parametrize(
    ("model_type", "level"),
    [
        ("NPN", "2"),
        ("NPN", "2.0"),
        ("NPN", "{2}"),
        ("NPN", "'2'"),
        ("NPN", "2e0"),
        ("NPN", "4"),
        ("NPN", "9"),
        ("NPN", "504"),
        ("PNP", "2.5"),
        ("LPNP", "2k"),
        ("D", "2"),
        ("D", "2V"),
        ("D", "0"),
        ("D", "0.5"),
        ("D", "100m"),
        ("VDMOS", "0"),
        ("SW", "0"),
        ("SW", "3"),
    ],
)
def test_the_flag_is_refused_at_a_level_ltspice_stops_on(model_type: str, level: str) -> None:
    statement = f".model m {model_type}(level={level} noiseless)"
    error = _error(statement, strict=False)
    assert (error.line, error.column) == _word(statement)
    written = level.strip("{}'")
    assert (
        str(error)
        .splitlines()[0]
        .endswith(
            f"`noiseless` on a `{model_type}` model with `level={written}`: LTspice stops on "
            "the flag at this level"
        )
    )
    _model(f".model m {model_type}(level={level})")


@pytest.mark.parametrize(
    ("model_type", "level"),
    [
        ("D", "1.0"),
        ("D", "1.5"),
        ("D", "-2"),
        ("D", "-0"),
        ("D", "{1}"),
        ("D", "1V"),
        ("D", "+2"),
        ("D", "{a}"),
        ("NPN", "0"),
        ("NPN", "1m"),
        ("PNP", "0.5"),
        ("NIGBT", "2"),
        ("PIGBT", "504"),
        ("SW", "2"),
        ("SW", "2.5"),
    ],
)
def test_the_flag_is_read_at_a_level_ltspice_runs(model_type: str, level: str) -> None:
    (flag,) = _model(f".model m {model_type}(level={level} noiseless)").flags
    assert flag.name == "noiseless"


@pytest.mark.parametrize("value", ["1", "0", "{0}"])
def test_noiseless_with_a_value_is_a_parameter_in_both_modes(value: str) -> None:
    statement = f".model dm D(noiseless={value})"
    strict, relaxed = _model(statement, strict=True), _model(statement)
    assert [p.name for p in strict.params] == ["noiseless"]
    assert strict == relaxed and not relaxed.flags


@pytest.mark.parametrize(
    "statement",
    [
        ".model dm D(foo)",
        ".model dm D, noiseless",
        ".model d2 ako:dm D, noiseless",
        ".model dm D(,noiseless)",
        ".model dm D(noiseless,)",
    ],
)
def test_what_stays_refused_in_non_strict_mode(statement: str) -> None:
    _error(statement, strict=False)


def test_the_netlist_loads_and_round_trips() -> None:
    text = "t\n.model dm D(Is=1e-14 noiseless)\n.end\n"
    netlist = Netlist.from_text(text, dialect=Dialect.LTSPICE, strict=False)
    assert netlist.text == text
    assert netlist.to_bytes() == text.encode()


def test_strict_mode_refuses_the_export_at_the_flag() -> None:
    with pytest.raises(ParseError) as captured:
        Netlist.load(_EXPORT, dialect=Dialect.LTSPICE)
    assert (captured.value.line, captured.value.column) == (11, 22)


def test_the_export_loads_and_has_a_strict_form_without_the_flag() -> None:
    netlist = Netlist.load(_EXPORT, dialect=Dialect.LTSPICE, strict=False)
    assert netlist.to_bytes() == _EXPORT.read_bytes()
    strict = netlist.remove_model_param("DX", "noiseless").to_strict()
    assert strict.strict and strict.signature() == netlist.signature()
    assert Netlist.from_text(strict.text, dialect=Dialect.LTSPICE).signature() == strict.signature()
