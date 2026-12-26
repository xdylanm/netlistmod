"""Source functions without parentheses, read with ``strict=False`` (NG-NST-002, LT-NST-002).

Each accepted form is compared with its parenthesised form, which the solvers run the same (the
non-strict solver tests); the two differ only in offsets and in ``SourceSpec.non_strict``.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from netlistmod import Dialect, ParseError, SourceText, UnsupportedConstruct, parse
from netlistmod.model.nodes import CurrentSource, ParseResult, VoltageSource
from tests.support.corpus import accept_files

_NG = (Dialect.NGSPICE,)
_LT = (Dialect.LTSPICE,)
_BOTH = (Dialect.NGSPICE, Dialect.LTSPICE)
_VI = ("V", "I")

# (id, without parentheses, with them, dialects, letters)
_ACCEPTED: list[tuple[str, str, str, tuple[Dialect, ...], tuple[str, ...]]] = [
    ("pulse", "PULSE 0 1 0 1u 1u 0.5m 1m", "PULSE(0 1 0 1u 1u 0.5m 1m)", _BOTH, _VI),
    ("sin", "SIN 0 1 1k", "SIN(0 1 1k)", _BOTH, _VI),
    ("sine", "SINE 0 1 1k", "SINE(0 1 1k)", _BOTH, _VI),
    ("exp", "EXP 0 1 0.1m 0.1m 1m 0.1m", "EXP(0 1 0.1m 0.1m 1m 0.1m)", _BOTH, _VI),
    ("sffm", "SFFM 0 1 10k 2 1k", "SFFM(0 1 10k 2 1k)", _BOTH, _VI),
    ("pwl", "PWL 0 0 1m 1 2m 0", "PWL(0 0 1m 1 2m 0)", _BOTH, _VI),
    ("pwl two", "PWL 0 1", "PWL(0 1)", _BOTH, _VI),
    ("pwl three", "PWL 0 0 1m", "PWL(0 0 1m)", _BOTH, _VI),
    ("one-value pwl", "PWL 0", "PWL(0)", _NG, _VI),
    ("am", "AM 1 0 1k 10k", "AM(1 0 1k 10k)", _NG, _VI),
    ("trnoise", "TRNOISE 1m 10u 0 0", "TRNOISE(1m 10u 0 0)", _NG, _VI),
    ("trrandom", "TRRANDOM 1 10u 0 1", "TRRANDOM(1 10u 0 1)", _NG, _VI),
    ("one argument", "SIN 1", "SIN(1)", _BOTH, _VI),
    ("commas", "SIN 0,1,1k", "SIN(0,1,1k)", _BOTH, _VI),
    ("spaced commas", "SIN 0 , 1 , 1k", "SIN(0 , 1 , 1k)", _BOTH, _VI),
    ("braces", "SIN {0} {x} 1k", "SIN({0} {x} 1k)", _BOTH, _VI),
    ("quotes", "SIN 0 'x*2' 1k", "SIN(0 'x*2' 1k)", _BOTH, _VI),
    ("signs", "PULSE -1 +1 0 1u 1u 0.5m 1m", "PULSE(-1 +1 0 1u 1u 0.5m 1m)", _BOTH, _VI),
    ("lower case", "sin 0 1 1k", "sin(0 1 1k)", _BOTH, _VI),
    ("scale inside", "SIN 0 1k5 1k", "SIN(0 1k5 1k)", _LT, _VI),
    ("plus after the name", "SIN\n+ 0 1 1k", "SIN\n+ (0 1 1k)", _BOTH, _VI),
    ("plus between", "SIN 0 1\n+ 1k", "SIN(0 1\n+ 1k)", _BOTH, _VI),
    ("plus before the name", "\n+ SIN 0 1 1k", "\n+ SIN(0 1 1k)", _BOTH, _VI),
    ("comment between", "SIN 0 1 ; c\n+ 1k", "SIN(0 1 ; c\n+ 1k)", _BOTH, _VI),
    ("comment after the name", "SIN ; c\n+ 0 1 1k", "SIN ; c\n+ (0 1 1k)", _BOTH, _VI),
    ("comment at the end", "SIN 0 1 1k ; c", "SIN(0 1 1k) ; c", _BOTH, _VI),
    ("backslash between", "SIN 0 1 \\\\\n1k", "SIN(0 1 \\\\\n1k)", _NG, _VI),
    ("backslash after the name", "SIN \\\\\n0 1 1k", "SIN \\\\\n(0 1 1k)", _NG, _VI),
    ("value before", "3 SIN 0 1 1k", "3 SIN(0 1 1k)", _BOTH, _VI),
    ("dc before", "DC 3 SIN 0 1 1k", "DC 3 SIN(0 1 1k)", _BOTH, _VI),
    ("ac before", "AC 1 SIN 0 1 1k", "AC 1 SIN(0 1 1k)", _BOTH, _VI),
    ("dc and ac before", "DC 3 AC 1 SIN 0 1 1k", "DC 3 AC 1 SIN(0 1 1k)", _BOTH, _VI),
    ("ac with a phase", "DC 3 AC 1 90 SIN 0 1 1k", "DC 3 AC 1 90 SIN(0 1 1k)", _BOTH, _VI),
    ("value and ac", "3 AC 1 90 SIN 0 1 1k", "3 AC 1 90 SIN(0 1 1k)", _BOTH, _VI),
    ("pwl r", "PWL 0 0 1m 1 r=0", "PWL(0 0 1m 1) r=0", _NG, _VI),
    ("pwl spaced r", "PWL 0 0 1m 1 r = 0", "PWL(0 0 1m 1) r = 0", _NG, _VI),
    ("pwl td", "PWL 0 0 1m 1 td=1u", "PWL(0 0 1m 1) td=1u", _NG, _VI),
    ("pwl r td", "PWL 0 0 1m 1 r=0 td=1u", "PWL(0 0 1m 1) r=0 td=1u", _NG, _VI),
    ("rser after", "SIN 0 1 1k Rser=1", "SIN(0 1 1k) Rser=1", _LT, ("V",)),
    ("cpar after", "SIN 0 1 1k Rser=1 Cpar=1n", "SIN(0 1 1k) Rser=1 Cpar=1n", _LT, ("V",)),
    ("rser before", "Rser=1 SIN 0 1 1k", "Rser=1 SIN(0 1 1k)", _LT, ("V",)),
    (
        "trigger after",
        "PULSE 0 1 0 1u 1u 0.1m 1 Trigger=V(c)>0.5 tripdv=1m tripdt=1u",
        "PULSE(0 1 0 1u 1u 0.1m 1) Trigger=V(c)>0.5 tripdv=1m tripdt=1u",
        _LT,
        ("V",),
    ),
    ("load after", "SIN 0 1 1k load", "SIN(0 1 1k) load", _LT, ("I",)),
    (
        "current trigger",
        "PULSE 0 1 0 1u 1u 0.1m 1 Trigger=V(c)>0.5",
        "PULSE(0 1 0 1u 1u 0.1m 1) Trigger=V(c)>0.5",
        _LT,
        ("I",),
    ),
]


def _source(result: ParseResult) -> VoltageSource | CurrentSource:
    (found,) = [i for i in result.items if isinstance(i, VoltageSource | CurrentSource)]
    return found


def _without_offsets(value: object) -> str:
    return re.sub(r"Span\(start=\d+, end=\d+\)", "Span", repr(value))


@pytest.mark.parametrize(
    ("bare", "parenthesised", "dialect", "letter"),
    [
        pytest.param(bare, paren, dialect, letter, id=f"{dialect.value}-{letter}-{name}")
        for name, bare, paren, dialects, letters in _ACCEPTED
        for dialect in dialects
        for letter in letters
    ],
)
def test_a_function_without_parentheses_is_read(
    bare: str, parenthesised: str, dialect: Dialect, letter: str
) -> None:
    text = f"t\n{letter}1 a 0 {bare}\n.end\n"
    found = _source(parse(SourceText(text), dialect, strict=False))
    wanted = _source(parse(SourceText(f"t\n{letter}1 a 0 {parenthesised}\n.end\n"), dialect))
    spec, strict_spec = found.stimulus, wanted.stimulus
    assert spec is not None and strict_spec is not None
    assert spec.non_strict and not strict_spec.non_strict
    assert spec.name == strict_spec.name
    assert _without_offsets(spec.args) == _without_offsets(strict_spec.args)
    assert _without_offsets(spec.params) == _without_offsets(strict_spec.params)
    assert [text[c.start : c.end] for c in found.trailing_comments] == [
        "; c" for _ in wanted.trailing_comments
    ]
    # The span runs from the name to the end of the last argument or parameter.
    assert text[spec.span.start : spec.span.end].startswith(spec.name)
    assert spec.span.end == max(part.span.end for part in (*spec.args, *spec.params))
    for arg in spec.args:
        assert arg.span.start >= spec.span.start and arg.span.end <= spec.span.end
    # And the line without parentheses is refused in strict mode.
    with pytest.raises(ParseError):
        parse(SourceText(text), dialect)


_REFUSED: list[tuple[str, str, tuple[Dialect, ...]]] = [
    ("comma after the name", "SIN, 0 1 1k", _BOTH),
    ("trailing comma", "SIN 0 1 1k,", _BOTH),
    ("a name as an argument", "SIN 0 x 1k", _BOTH),
    ("dc after", "SIN 0 1 1k DC 1", _BOTH),
    ("ac after", "SIN 0 1 1k AC 1", _BOTH),
    ("portnum after", "SIN 0 1 1k portnum 1 z0 100", _NG),
    ("distof after", "SIN 0 1 1k DISTOF1 0.1", _NG),
    ("pwl scale factors", "PWL TIME_SCALE_FACTOR=2 0 0 1m 1", _LT),
    ("pwl repeat", "PWL REPEAT FOR 2 0 0 1m 1 ENDREPEAT", _LT),
    # LTspice runs these and stops on `PWL(0)`, so they have no strict form there.
    ("one-value pwl", "PWL 0", _LT),
    ("one-value pwl and a comment", "PWL 0 ; c", _LT),
    ("one-value pwl before a parameter", "PWL 0 Rser=1", _LT),
    ("one-value pwl before load", "PWL 0 load", _LT),
    ("no arguments", "SIN", _BOTH),
    ("a parenthesis later", "SIN 0 (1)", _BOTH),
    ("a closing parenthesis", "SIN 0 1 1k)", _BOTH),
    ("two functions", "SIN 0 1 PULSE 0 1", _BOTH),
    ("r on a pulse", "PULSE 0 1 r=0", _BOTH),
    ("another parameter", "PWL 0 0 1 1 m=2", _BOTH),
    ("an ltspice parameter", "SIN 0 1 1k Rser=1", _NG),
    ("an ngspice parameter", "PWL 0 0 1m 1 r=0", _LT),
]


@pytest.mark.parametrize("strict", [True, False], ids=["strict", "non-strict"])
@pytest.mark.parametrize("letter", _VI)
@pytest.mark.parametrize(
    ("line", "dialect"),
    [
        pytest.param(line, dialect, id=f"{dialect.value}-{name}")
        for name, line, dialects in _REFUSED
        for dialect in dialects
    ],
)
def test_what_is_not_on_the_list_is_refused(
    line: str, dialect: Dialect, letter: str, strict: bool
) -> None:
    text = f"t\n{letter}1 a 0 {line}\n.end\n"
    with pytest.raises((ParseError, UnsupportedConstruct)):
        parse(SourceText(text), dialect, strict=strict)


CORPUS = Path(__file__).parents[1] / "corpus"


@pytest.mark.parametrize("dialect", list(Dialect), ids=lambda dialect: dialect.value)
def test_non_strict_mode_reads_the_corpus_as_strict_mode_does(dialect: Dialect) -> None:
    files = accept_files(CORPUS / dialect.value, (".cir", ".net"))
    assert files
    rkm = dialect is Dialect.NGSPICE
    read = 0
    for path in files:
        source = SourceText.read(path)
        try:
            strict = parse(source, dialect, rkm=rkm)
        except (ParseError, UnsupportedConstruct):
            continue
        read += 1
        assert parse(source, dialect, rkm=rkm, strict=False) == strict, path
    assert read > 20
