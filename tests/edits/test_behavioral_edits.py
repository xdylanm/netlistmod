"""Expression edits (M15 T8, decision 0016 item 7)."""

from __future__ import annotations

from collections.abc import Callable

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from netlistmod import Dialect, EditError, Netlist
from tests.support.dialects import current_dialect

_NGSPICE = (
    "t\nV1 a 0 1\nVs a b 0\nR1 b 0 1k\n"
    "B1 o 0 V = 2 * v(a) tc1=0\nB2 p 0 v={2*v(a)}\nE1 q 0 vol='2*v(a)'\n"
    "G1 0 r value {1m*v(a)} m=2\nC1 a 0 q='1n*v(a)'\nR2 a 0 R='1k*(1+v(a))'\n"
    "R3 o 0 1k\nR4 p 0 1k\nR5 q 0 1k\nR6 r 0 1k\nE2 s 0 a 0 2\nR7 s 0 1k\n.op\n.end\n"
)
_LTSPICE = (
    "t\nV1 a 0 1\nVs a b 0\nR1 b 0 1k\n"
    "B1 o 0 V=2*V(a) ic=0\nB2 p 0 V={2*V(a)}\nE1 q 0 value={2*V(a)}\n"
    "F1 0 r value={2*I(Vs)}\nC1 a 0 Q=1n*x\nL1 a n Flux=1m*tanh(5*x)\nR2 n 0 1k\n"
    "R3 o 0 1k\nR4 p 0 1k\nR5 q 0 1k\nR6 r 0 1k\nE2 s 0 a 0 2\nR7 s 0 1k\n.op\n.end\n"
)


def _netlist() -> Netlist:
    dialect = current_dialect()
    return Netlist.from_text(_NGSPICE if dialect is Dialect.NGSPICE else _LTSPICE, dialect=dialect)


def _line(netlist: Netlist, designator: str) -> str:
    return next(line for line in netlist.text.splitlines() if line.startswith(designator + " "))


@pytest.mark.ngspice_only
@pytest.mark.parametrize(
    ("designator", "line"),
    [
        ("B1", "B1 o 0 V = 3*v(a) tc1=0"),
        ("B2", "B2 p 0 v={3*v(a)}"),
        ("E1", "E1 q 0 vol='3*v(a)'"),
        ("G1", "G1 0 r value {3*v(a)} m=2"),
        ("C1", "C1 a 0 q='3*v(a)'"),
        ("R2", "R2 a 0 R='3*v(a)'"),
    ],
)
def test_set_expression_on_ngspice(designator: str, line: str) -> None:
    assert _line(_netlist().set_expression(designator, "3*v(a)"), designator) == line


@pytest.mark.ngspice_only
@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("B1 o 0 i={2*v(a)}, tc1=0", "B1 o 0 i={3*v(a)}, tc1=0"),
        ("B1 o 0 i='2*v(a)' ,tc1=0", "B1 o 0 i='3*v(a)' ,tc1=0"),
        ("B1 o 0 i={2*v(a)},\n+ tc1=0", "B1 o 0 i={3*v(a)},\n+ tc1=0"),
        ("B1 o 0 i=max(v(a), 2) , tc1=0", "B1 o 0 i=3*v(a) , tc1=0"),
    ],
)
def test_set_expression_keeps_the_comma_after_it(line: str, expected: str) -> None:
    netlist = Netlist.from_text(f"t\n{line}\n.end\n", dialect=Dialect.NGSPICE)
    assert netlist.set_expression("B1", "3*v(a)").text == f"t\n{expected}\n.end\n"


@pytest.mark.ltspice_only
@pytest.mark.parametrize(
    ("designator", "line"),
    [
        ("B1", "B1 o 0 V=3*V(a) ic=0"),
        ("B2", "B2 p 0 V={3*V(a)}"),
        ("E1", "E1 q 0 value={3*V(a)}"),
        ("F1", "F1 0 r value={3*V(a)}"),
        ("C1", "C1 a 0 Q=3*V(a)"),
        ("L1", "L1 a n Flux=3*V(a)"),
    ],
)
def test_set_expression_on_ltspice(designator: str, line: str) -> None:
    assert _line(_netlist().set_expression(designator, "3*V(a)"), designator) == line


@pytest.mark.parametrize(
    ("designator", "message"),
    [
        ("E2", "has a gain, not an expression; use set_value"),
        ("R1", "its value is not a formula; use set_formula"),
        ("V1", "is a voltage source line and has no expression"),
    ],
)
def test_set_expression_refuses_lines_without_one(designator: str, message: str) -> None:
    with pytest.raises(EditError, match=message):
        _netlist().set_expression(designator, "1")


@pytest.mark.ngspice_only
@pytest.mark.parametrize(
    ("line", "model"),
    [
        ("C1 a 0 q='1n*v(a)'", "cmod"),
        ("C1 a 0 q={1p*V(a)}", "cmod"),
        ("C1 a 0 q={1p*V(a)} m=2", "cmod"),
        ("C1 a 0 q={1p*V(a)}", "nowhere"),
    ],
)
def test_set_model_on_the_charge_form_is_refused(line: str, model: str) -> None:
    # Issue #28: ngspice 47 runs the charge form as a behavioural source and ignores a model
    # written before or after `q=` (test_ngspice_behavioral_probes.py); no model is inserted.
    netlist = Netlist.from_text(
        f"t\nV1 a 0 1\n{line}\n.model cmod C\n.end\n", dialect=Dialect.NGSPICE
    )
    with pytest.raises(EditError, match=r"writes its charge as `q=`.*takes no model"):
        netlist.set_model("C1", model)


_VALUE_ON_THE_CHARGE = (
    r"`C1` writes its charge as `q=`, a form that takes no capacitance.*use set_expression"
)
_SECOND_CHARGE = r"names the charge of `C1` \(`q=…`\), not a parameter.*use set_expression"
_CHARGE_ON_A_PLAIN_C = r"names the charge form of an ngspice C .*`C1` has no charge"


@pytest.mark.ngspice_only
@pytest.mark.parametrize(
    "line",
    ["C1 a 0 q='1n*v(a)'", "C1 a 0 q={1p*V(a)}", "C1 a 0 Q={1p*V(a)}", "C1 a 0 q={1p*V(a)} m=2"],
)
@pytest.mark.parametrize(
    ("edit", "message"),
    [
        (lambda n, **at: n.set_value("C1", "2p", **at), _VALUE_ON_THE_CHARGE),
        (lambda n, **at: n.set_value("C1", "{2p}", **at), _VALUE_ON_THE_CHARGE),
        (lambda n, **at: n.set_formula("C1", "2p", **at), _VALUE_ON_THE_CHARGE),
        (lambda n, **at: n.set_param("C1", "q", "1", **at), _SECOND_CHARGE),
        (lambda n, **at: n.set_param("C1", "Q", "{2p*V(a)}", **at), _SECOND_CHARGE),
    ],
    ids=["set_value", "set_value-braced", "set_formula", "set_param-q", "set_param-Q"],
)
def test_a_value_or_a_second_charge_on_the_charge_form_is_refused(
    line: str, edit: Callable[..., object], message: str
) -> None:
    # Issue #45: beside `q=`, ngspice 47 ignores a plain value, runs a braced or quoted one as the
    # charge, and ignores a second `q=` (test_ngspice_behavioral_probes.py).
    netlist = Netlist.from_text(f"t\nV1 a 0 1\n{line}\n.end\n", dialect=Dialect.NGSPICE)
    with pytest.raises(EditError, match=message):
        edit(netlist)
    with pytest.raises(EditError, match=message), netlist.batch() as batch:
        edit(batch)
    nested = Netlist.from_text(
        f"t\n.subckt s a\n{line}\n.ends\nX1 a s\nV1 a 0 1\n.end\n", dialect=Dialect.NGSPICE
    )
    with pytest.raises(EditError, match=message):
        edit(nested, scope=("s",), in_definition=True)


@pytest.mark.ngspice_only
@pytest.mark.parametrize("line", ["C1 a 0 1p", "C1 a 0 {1p}", "C1 a 0 c=1p m=2", "C1 a 0 cmod"])
@pytest.mark.parametrize("name", ["q", "Q"])
def test_a_charge_is_not_added_to_a_plain_capacitor(line: str, name: str) -> None:
    # Issue #45: the same line from the other side. `C1 a 0 1p q={…}` runs as the charge form,
    # while the library would read a 1p capacitor.
    netlist = Netlist.from_text(
        f"t\nV1 a 0 1\n{line}\n.model cmod C\n.end\n", dialect=Dialect.NGSPICE
    )
    with pytest.raises(EditError, match=_CHARGE_ON_A_PLAIN_C):
        netlist.set_param("C1", name, "{2p*V(a)}")


@pytest.mark.ngspice_only
def test_the_charge_form_with_a_model_edits_as_the_charge_form() -> None:
    # Issue #43 (decision 0038): the line loads as the charge form, its model kept. Its
    # expression is set, and `q` is not a parameter to set or remove, nor is a model added.
    netlist = Netlist.from_text(
        "t\nV1 a 0 1\nC1 a 0 cmod q={1p*V(a)} m=2\n.model cmod C\n.model c2 C\n.end\n",
        dialect=Dialect.NGSPICE,
    )
    edited = netlist.set_expression("C1", "2p*V(a)").set_param("C1", "m", "3")
    assert _line(edited, "C1") == "C1 a 0 cmod q={2p*V(a)} m=3"
    with pytest.raises(EditError, match="names the charge of `C1`"):
        netlist.set_param("C1", "q", "{2p*V(a)}")
    with pytest.raises(EditError, match="has no parameter `q`"):
        netlist.remove_param("C1", "q")
    with pytest.raises(EditError, match="a form that takes no model"):
        netlist.set_model("C1", "c2")
    assert _line(netlist.remove_model("C1"), "C1") == "C1 a 0 q={1p*V(a)} m=2"


@pytest.mark.ngspice_only
def test_the_charge_form_still_takes_its_parameters_and_its_expression() -> None:
    netlist = Netlist.from_text(
        "t\nV1 a 0 1\nC1 a 0 q={1p*V(a)} m=2\n.end\n", dialect=Dialect.NGSPICE
    )
    edited = netlist.set_param("C1", "m", "3").set_expression("C1", "2p*V(a)")
    assert _line(edited, "C1") == "C1 a 0 q={2p*V(a)} m=3"


def test_set_value_on_an_expression_form_points_to_set_expression() -> None:
    with pytest.raises(EditError, match="is written as an expression .*use set_expression"):
        _netlist().set_value("E1", "3")


def test_a_bare_expression_that_does_not_land_is_refused() -> None:
    # A blank and a name= would end a bare expression, so the new text would not be one slot.
    with pytest.raises(EditError):
        _netlist().set_expression("B1", "2 * v(a) tc2=1")


@pytest.mark.parametrize(
    ("designator", "text", "message"),
    [
        ("B2", "3}", "closes the `{` early"),
        ("B2", "a{b}", "closes the `{` early"),
        ("B2", "1+{k}", "closes the `{` early"),
        ("B1", "{k}", "would make the bare expression a delimited one"),
    ],
)
def test_set_expression_keeps_the_delimiter(designator: str, text: str, message: str) -> None:
    # Review R3: each of these re-reads with another delimiter.
    with pytest.raises(EditError, match=message):
        _netlist().set_expression(designator, text)


@pytest.mark.ngspice_only
def test_a_quote_that_closes_a_quoted_expression_is_refused() -> None:
    with pytest.raises(EditError):
        _netlist().set_expression("E1", "2'+'1")


def test_set_param_edits_the_trailing_parameters() -> None:
    netlist = _netlist()
    name = "tc1" if current_dialect() is Dialect.NGSPICE else "ic"
    assert _line(netlist.set_param("B1", name, "1"), "B1").endswith(f"{name}=1")


def test_a_second_expression_edit_in_a_batch_is_refused() -> None:
    netlist = _netlist()
    with pytest.raises(EditError, match="set_expression B1"):
        with netlist.batch() as batch:
            batch.set_expression("B1", "1")
            batch.set_expression("B1", "2")


_EDITS: list[Callable[[Netlist], Netlist]] = [
    lambda n: n.set_expression("B1", "4*v(a)"),
    lambda n: n.set_expression("B2", "v(b)+1"),
    lambda n: n.set_expression("E1", "v(a)*v(b)"),
    lambda n: n.set_expression("C1", "2n*v(a)"),
    lambda n: n.set_value("E2", "5"),
]


@settings(max_examples=40, deadline=None)
@given(st.lists(st.sampled_from(_EDITS), min_size=1, max_size=5))
def test_no_expression_edit_changes_the_signature(
    steps: list[Callable[[Netlist], Netlist]],
) -> None:
    # An expression may read other nets, which stay out of the signature (decision 0016 item 6).
    netlist = _netlist()
    signature = netlist.signature()
    for step in steps:
        edited = step(netlist)
        assert edited.signature() == signature
        assert step(edited).to_bytes() == edited.to_bytes()
        netlist = edited


def test_set_value_on_a_b_line_names_set_expression() -> None:
    # A B line has no value slot; the refusal names the edit that changes it (M20 D4-n2).
    with pytest.raises(EditError, match="has no value slot; use set_expression"):
        _netlist().set_value("B1", "2")


# A bare expression may run over `+` lines with a comment inside (decision 0042), which replacing
# the expression would delete.
_BARE: dict[str, tuple[str, tuple[Dialect, ...]]] = {
    "B1": ("B1 o 0 V=2*v(a)+", (Dialect.NGSPICE, Dialect.LTSPICE)),
    "E1": ("E1 o 0 value=2*v(a)+", (Dialect.LTSPICE,)),
    "C1": ("C1 o 0 Q=1n*x+", (Dialect.LTSPICE,)),
}


@pytest.mark.parametrize("designator", _BARE)
@pytest.mark.parametrize(
    ("first_end", "gap", "comment"),
    [("", "* c\n", "* c"), (" ; c", "", "; c"), ("", "\n  * c\n\n", "  * c")],
    ids=["comment-line", "trailing", "indented"],
)
def test_set_expression_refuses_to_delete_a_comment(
    designator: str, first_end: str, gap: str, comment: str
) -> None:
    head, dialects = _BARE[designator]
    if current_dialect() not in dialects:
        return
    text = f"t\nV1 a 0 1\n{head}{first_end}\n{gap}+ 1\n.end\n"
    netlist = Netlist.from_text(text, dialect=current_dialect())
    line = text[: text.index(comment)].count("\n") + 1
    with pytest.raises(EditError) as captured:
        netlist.set_expression(designator, "3")
    assert str(captured.value) == (
        f"the expression of `{designator}` holds the comment `{comment}` (line {line}); the edit "
        "would lose it. Edit the line by hand, or remove the comment first"
    )


@pytest.mark.parametrize("designator", _BARE)
@pytest.mark.parametrize(
    "tail", [" ; c", "\n* c", "\n\n"], ids=["trailing", "comment-line", "blank"]
)
def test_set_expression_keeps_a_comment_that_follows_the_expression(
    designator: str, tail: str
) -> None:
    head, dialects = _BARE[designator]
    if current_dialect() not in dialects:
        return
    before = f"t\nV1 a 0 1\n{head}1{tail}\n.end\n"
    netlist = Netlist.from_text(before, dialect=current_dialect())
    old = head.split("=", 1)[1] + "1"
    edited = netlist.set_expression(designator, "3")
    assert edited.text == before.replace(f"={old}", "=3")
