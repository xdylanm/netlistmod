"""``Netlist.to_strict()`` (M23; decision 0041 item 6).

The tests run on ngspice and LTspice, and those marked ``ngspice_only`` that name a dialect cover
it themselves (xyce).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from netlistmod import (
    DiagnosticCode,
    Dialect,
    EditError,
    Netlist,
    ParseError,
    UnsupportedConstruct,
)
from netlistmod.edit import _ops_strict
from netlistmod.model.nodes import BlankLine, End
from tests.support.dialects import current_dialect

CORPUS = Path(__file__).parents[1] / "corpus"


def _netlist(text: str) -> Netlist:
    return Netlist.from_text(text, dialect=current_dialect(), strict=False)


# (id, text after the title, the strict text after the title)
_ALL: list[tuple[str, str, str]] = [
    ("no end", "R1 a 0 1k", "R1 a 0 1k\n.end\n"),
    ("no end after a line end", "R1 a 0 1k\n", "R1 a 0 1k\n.end\n"),
    ("an open plus", "R1 a 0 1k\n+", "R1 a 0 1k\n+\n.end\n"),
    ("title only", "", ".end\n"),
]
_BARE: list[tuple[str, str, str]] = [
    ("dc", "V1 a 0 DC 3 SIN 0 1 1k\n.end\n", "V1 a 0 DC 3 SIN(0 1 1k)\n.end\n"),
    (
        "value, ac and commas",
        "V1 a 0 3 AC 1 90 SIN 0,1 , 1k\n.end\n",
        "V1 a 0 3 AC 1 90 SIN(0,1 , 1k)\n.end\n",
    ),
    ("tabs", "V1 a 0 SIN \t 0 1 1k\n.end\n", "V1 a 0 SIN(0 1 1k)\n.end\n"),
    (
        "over plus lines",
        "V1 a 0 SIN\n+ 0 1 ; c\n+ {x} ; d\n.param x=1k\n.end\n",
        "V1 a 0 SIN\n+ (0 1 ; c\n+ {x}) ; d\n.param x=1k\n.end\n",
    ),
    (
        "a comment after the name",
        "V1 a 0 SIN ; c\n+ 0 1 1k\n.end\n",
        "V1 a 0 SIN ; c\n+ (0 1 1k)\n.end\n",
    ),
    ("both forms at the end", "V1 a 0 SIN 0 1 1k", "V1 a 0 SIN(0 1 1k)\n.end\n"),
]
_NGSPICE_BARE: list[tuple[str, str, str]] = [
    (
        "pwl parameters",
        "V1 a 0 PWL 0 0 1m 1 r=0 td=1u\n.end\n",
        "V1 a 0 PWL(0 0 1m 1) r=0 td=1u\n.end\n",
    ),
    ("backslash", "V1 a 0 SIN \\\\\n0 1 1k\n.end\n", "V1 a 0 SIN \\\\\n(0 1 1k)\n.end\n"),
]
_LTSPICE_BARE: list[tuple[str, str, str]] = [
    ("rser", "V1 a 0 SIN 0 1k5 Rser=1\n.end\n", "V1 a 0 SIN(0 1k5) Rser=1\n.end\n"),
]


def _check(text: str, expected: str, newline: str, dialect: Dialect) -> None:
    before = f"t\n{text}".replace("\n", newline) if text else "t"
    netlist = Netlist.from_text(before, dialect=dialect, strict=False)
    strict = netlist.to_strict()
    assert strict.text == f"t\n{expected}".replace("\n", newline if text else "\n")
    assert strict.strict and not netlist.strict
    assert netlist.text == before
    assert strict.signature() == netlist.signature()
    assert strict.to_strict() is strict
    assert not [d for d in strict.diagnostics if d.code is DiagnosticCode.NON_STRICT_SYNTAX]
    Netlist.from_text(strict.text, dialect=dialect)
    strict.verify()


@pytest.mark.parametrize("newline", ["\n", "\r\n"], ids=["lf", "crlf"])
@pytest.mark.parametrize(("text", "expected"), [c[1:] for c in _ALL], ids=[c[0] for c in _ALL])
def test_the_missing_end_is_added(text: str, expected: str, newline: str) -> None:
    _check(text, expected, newline, current_dialect())


@pytest.mark.ngspice_only
@pytest.mark.parametrize(("text", "expected"), [c[1:] for c in _ALL], ids=[c[0] for c in _ALL])
def test_the_missing_end_is_added_on_xyce(text: str, expected: str) -> None:
    _check(text, expected, "\n", Dialect.XYCE)


@pytest.mark.parametrize("newline", ["\n", "\r\n"], ids=["lf", "crlf"])
@pytest.mark.parametrize(("text", "expected"), [c[1:] for c in _BARE], ids=[c[0] for c in _BARE])
def test_parentheses_are_added(text: str, expected: str, newline: str) -> None:
    _check(text, expected, newline, current_dialect())


@pytest.mark.ngspice_only
@pytest.mark.parametrize(
    ("text", "expected"), [c[1:] for c in _NGSPICE_BARE], ids=[c[0] for c in _NGSPICE_BARE]
)
def test_parentheses_are_added_on_ngspice(text: str, expected: str) -> None:
    _check(text, expected, "\n", Dialect.NGSPICE)


@pytest.mark.ltspice_only
@pytest.mark.parametrize(
    ("text", "expected"), [c[1:] for c in _LTSPICE_BARE], ids=[c[0] for c in _LTSPICE_BARE]
)
def test_parentheses_are_added_on_ltspice(text: str, expected: str) -> None:
    _check(text, expected, "\n", Dialect.LTSPICE)


def test_a_strict_netlist_returns_itself() -> None:
    netlist = Netlist.from_text("t\nR1 a 0 1k\n.end\n", dialect=current_dialect())
    assert netlist.to_strict() is netlist


def test_a_non_strict_netlist_without_a_form_becomes_strict_unchanged() -> None:
    netlist = _netlist("t\nR1 a 0 1k\n.end\n")
    strict = netlist.to_strict()
    assert strict.strict and strict.text == netlist.text


def test_path_encoding_and_bom_stay(tmp_path: Path) -> None:
    path = tmp_path / "x.cir"
    path.write_bytes(b"\xef\xbb\xbft\nV1 a 0 SIN 0 1 1k\n")
    netlist = Netlist.load(path, dialect=current_dialect(), strict=False)
    strict = netlist.to_strict()
    assert (strict.path, strict.source.encoding, strict.source.bom) == (
        path,
        netlist.source.encoding,
        True,
    )
    assert strict.baseline == netlist.baseline
    strict.save()
    assert path.read_bytes() == b"\xef\xbb\xbft\nV1 a 0 SIN(0 1 1k)\n.end\n"


def test_an_undefined_model_stays_with_its_diagnostic() -> None:
    strict = _netlist("t\nD1 a 0 nothing").to_strict()
    assert "D1 a 0 nothing\n.end\n" in strict.text
    assert DiagnosticCode.UNRESOLVED_MODEL in [d.code for d in strict.diagnostics]


def test_forms_without_a_strict_form_are_all_listed(monkeypatch: pytest.MonkeyPatch) -> None:
    netlist = _netlist("t\nR1 a 0 1k\nV1 a 0 SIN 0 1 1k\n* x\nV2 b 0 SIN 0 1 1k\n.end\n")
    monkeypatch.setattr(
        _ops_strict, "_strict_edits", lambda netlist, form: f"no way for {form.spec.name}"
    )
    with pytest.raises(EditError) as captured:
        netlist.to_strict()
    assert str(captured.value) == (
        "the netlist has no strict form: line 3: no way for SIN; line 5: no way for SIN"
    )


def test_a_batch_has_no_to_strict() -> None:
    with _netlist("t\nR1 a 0 1k").batch() as batch:
        assert not hasattr(batch, "to_strict")


def _items(netlist: Netlist) -> list[str]:
    return [
        type(item).__name__
        for item in netlist.parse_result.items
        if not isinstance(item, End | BlankLine)
    ]


@pytest.mark.ngspice_only
@pytest.mark.parametrize("dialect", list(Dialect), ids=lambda dialect: dialect.value)
def test_every_corpus_netlist_without_its_end_has_a_strict_form(dialect: Dialect) -> None:
    rkm = dialect is Dialect.NGSPICE
    count = 0
    for path in sorted((CORPUS / dialect.value).rglob("*")):
        if path.suffix not in (".cir", ".net"):
            continue
        try:
            netlist = Netlist.load(path, dialect=dialect, rkm=rkm)
        except (ParseError, UnsupportedConstruct):
            continue
        (end,) = [item for item in netlist.parse_result.items if isinstance(item, End)]
        cut = netlist.text[: end.span.start]
        for text in (cut, cut.removesuffix("\n").removesuffix("\r")):
            source = netlist.source.with_text(text)
            open_ = Netlist.from_source(source, dialect=dialect, rkm=rkm, strict=False)
            strict = open_.to_strict()
            assert strict.strict and strict.signature() == netlist.signature(), path
            assert _items(strict) == _items(netlist), path
        count += 1
    assert count > 20
