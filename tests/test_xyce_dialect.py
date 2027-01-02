"""The xyce dialect, ``Dialect.XYCE``: the member, its attributes and what the public loaders do
with it (decision 0035 item 1; the behaviour tests of the hidden phase, decision 0026)."""

from __future__ import annotations

import copy
import pickle

import pytest

from netlistmod import Dialect, Netlist, SourceText, UnsupportedConstruct
from netlistmod.dialects import _XYCE, fold_name, is_ground_name
from netlistmod.document.names import is_ground, net_name


def test_xyce_is_the_third_member() -> None:
    assert list(Dialect) == [Dialect.NGSPICE, Dialect.LTSPICE, Dialect.XYCE]
    assert list(Dialect.__members__) == ["NGSPICE", "LTSPICE", "XYCE"]
    assert Dialect.__members__["XYCE"] is Dialect.XYCE
    assert len(Dialect) == 3
    assert Dialect("xyce") is Dialect.XYCE


def test_the_alias_is_the_member() -> None:
    # The package's per-dialect tables keep the internal name (decision 0035 item 1).
    assert _XYCE is Dialect.XYCE


def test_xyce_is_found_by_value_and_by_name() -> None:
    assert Dialect("xyce") is Dialect.XYCE
    assert Dialect["XYCE"] is Dialect.XYCE


@pytest.mark.parametrize("name", ["xyce", "XYCE", "Xyce", " xyce "])
def test_from_name_finds_xyce(name: str) -> None:
    assert Dialect.from_name(name) is Dialect.XYCE


def test_from_name_lists_three_names() -> None:
    with pytest.raises(ValueError, match="valid names are: ngspice, ltspice, xyce$"):
        Dialect.from_name("qspice")


@pytest.mark.parametrize("protocol", range(pickle.HIGHEST_PROTOCOL + 1))
def test_xyce_pickles_by_value(protocol: int) -> None:
    assert pickle.loads(pickle.dumps(Dialect.XYCE, protocol=protocol)) is Dialect.XYCE


def test_xyce_behaves_as_a_dialect() -> None:
    xyce: Dialect = Dialect.XYCE
    assert isinstance(xyce, Dialect)
    assert isinstance(xyce, str)
    assert str(xyce) == "xyce"
    assert f"{xyce}" == "xyce"
    assert xyce == "xyce"
    assert xyce.value == "xyce"
    assert xyce.name == "XYCE"
    assert repr(xyce) == "<Dialect.XYCE: 'xyce'>"
    assert xyce.display_name == "Xyce"
    assert [dialect for dialect in Dialect if dialect == xyce] == [Dialect.XYCE]
    # Identity survives the constructor and copies, and a dict keyed by dialects finds it.
    assert Dialect(xyce) is xyce
    assert copy.copy(xyce) is xyce
    assert copy.deepcopy(xyce) is xyce
    assert {xyce: 1, Dialect.NGSPICE: 2}[xyce] == 1


def test_the_public_loaders_read_a_structure_only_netlist() -> None:
    text = "Xyce structure\n* a comment\n\n.END\n"
    for netlist in (
        Netlist.from_text(text, dialect=Dialect.XYCE),
        Netlist.from_source(SourceText(text), dialect=Dialect.XYCE),
    ):
        assert netlist.dialect is Dialect.XYCE
        assert [type(line.item).__name__ for line in netlist.lines] == [
            "Title",
            "CommentLine",
            "BlankLine",
            "End",
        ]
        assert netlist.diagnostics == ()
        assert "xyce" in repr(netlist)


def test_the_public_loaders_refuse_an_element_line() -> None:
    with pytest.raises(UnsupportedConstruct, match="YPDE device, out of scope on Xyce"):
        Netlist.from_text("t\nYPDE d1 a b\n.END\n", dialect=Dialect.XYCE)


def test_rkm_is_refused_on_xyce() -> None:
    with pytest.raises(ValueError, match="applies only to ngspice"):
        Netlist.from_text("t\n.END\n", dialect=Dialect.XYCE, rkm=True)


def test_only_zero_is_ground_on_xyce() -> None:
    # [xyce-ref] §2.3.1.1 p182; `GND` is a ground only after `.PREPROCESS REPLACEGROUND`
    # (§2.1.28 p125).
    assert is_ground_name("0", Dialect.XYCE)
    assert is_ground("0", Dialect.XYCE)
    assert net_name("0", Dialect.XYCE) == "0"
    for name in ("gnd", "GND", "00", "ground", "gnd!"):
        assert not is_ground_name(name, Dialect.XYCE)
    assert net_name("GND", Dialect.XYCE) == "gnd"
    # The other dialects keep `gnd`.
    assert is_ground_name("GND", Dialect.NGSPICE)
    assert is_ground_name("GND", Dialect.LTSPICE)


def test_xyce_names_fold_by_ascii_case() -> None:
    # Xyce ignores case ([xyce-ug] §4.1.3 p41), by ASCII lower case (names.md N5).
    assert fold_name("RaResistor", Dialect.XYCE) == "raresistor"
    assert fold_name("Ä", Dialect.XYCE) == "Ä"


def test_xyce_has_its_own_formula_grammar() -> None:
    # X-M1 B3 (decision 0027 item 11): formula_xyce.lark and its reserved words, not another
    # dialect's rules; the other dialects list no built-in functions, so the lookup fails loudly.
    from netlistmod.grammar.formula import (
        build_formula_parser,
        builtin_functions,
        constant_words,
        parse_formula,
        reserved_words,
    )

    assert build_formula_parser(Dialect.XYCE) is not build_formula_parser(Dialect.NGSPICE)
    assert "freq" in reserved_words(Dialect.XYCE)
    assert "sin" in builtin_functions(Dialect.XYCE)
    # The logical constants are xyce's alone (R1-F1; xyce scoping.md S14).
    assert constant_words(Dialect.XYCE) == {"true", "false"}
    assert constant_words(Dialect.NGSPICE) == constant_words(Dialect.LTSPICE) == frozenset()
    assert parse_formula("x1:a+1", Dialect.LTSPICE) is None
    assert [token.text for token in parse_formula("x1:a+1", Dialect.XYCE) or ()] == ["x1:a"]
    with pytest.raises(ValueError, match="No built-in functions are listed for ngspice"):
        builtin_functions(Dialect.NGSPICE)
