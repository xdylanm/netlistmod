"""Element operations (M6 T3; decision 0007 items 2, 3 and 5; edit-layer.md §2)."""

from __future__ import annotations

import re
from collections.abc import Callable

import pytest

from netlistmod import DiagnosticCode, EditError, Netlist
from tests.support.dialects import current_dialect

# Cases whose text only ngspice reads (tests/support/dialects.py).
NGSPICE_ONLY_CASES = {
    "test_element_operation": [
        "keyword formula",
        "value after nodes",
        "inductor keyword",
        "param",
        "resistor model",
        "add a model",
        "replace a resistor model",
        "add a value after",
        "set a keyword value",
    ],
    "test_element_operation_errors": [
        "takes no model",
        "use set_value",
        "takes no parameters",
        "repeated",
        "type `c`",
        "has no model, so it needs its value",
        "(set_model C1",
        "write a blank instead",
        "which the line already has",
        "the line has no value",
        "parameters between its model",
        "after a formula value",
        "(set_model R1",
    ],
    "test_remove_param_refuses_a_repeated_parameter": ["bipolar area"],
}


def _netlist(body: str, *, rkm: bool = False) -> Netlist:
    return Netlist.from_text(f"title\n{body}\n.end\n", dialect=current_dialect(), rkm=rkm)


def _body(netlist: Netlist) -> str:
    return netlist.text.removeprefix("title\n").removesuffix("\n.end\n")


Operation = Callable[[Netlist], Netlist]

_CASES: list[tuple[str, str, Operation, str]] = [
    ("value", "R22 a b 1k", lambda n: n.set_value("R22", "2.2k"), "R22 a b 2.2k"),
    ("keyword formula", "R1 a b r=10k", lambda n: n.set_formula("R1", "Rx"), "R1 a b r={Rx}"),
    (
        "value after nodes",
        "R1 a b rmod\n.model rmod r",
        lambda n: n.set_value("R1", "1k"),
        "R1 a b rmod 1k\n.model rmod r",
    ),
    ("capacitor", "C1 a 0 1p", lambda n: n.set_value("c1", "2p"), "C1 a 0 2p"),
    (
        "inductor keyword",
        "L1 a 0 inductance=1u",
        lambda n: n.set_param("L1", "INDUCTANCE", "2u"),
        "L1 a 0 inductance=2u",
    ),
    ("param", "R1 a b 1k", lambda n: n.set_param("R1", "tc1", "2m"), "R1 a b 1k tc1=2m"),
    (
        "param before comment",
        "R1 a b 1k ; note",
        lambda n: n.set_param("R1", "tc1", "2m"),
        "R1 a b 1k tc1=2m ; note",
    ),
    (
        "param on continuation",
        "R1 a b 1k\n+ tc1=1m",
        lambda n: n.set_param("R1", "TC1", "2m"),
        "R1 a b 1k\n+ tc1=2m",
    ),
    (
        "param after last field on continuation",
        "R1 a b 1k ; first\n+ tc1=1m $ second",
        lambda n: n.set_param("R1", "tc2", "0"),
        "R1 a b 1k ; first\n+ tc1=1m tc2=0 $ second",
    ),
    (
        "param after backslash continuation",
        "R1 a b \\\\\n1k",
        lambda n: n.set_param("R1", "tc1", "1m"),
        "R1 a b \\\\\n1k tc1=1m",
    ),
    (
        "diode param after flag",
        "D1 a k dm off\n.model dm d",
        lambda n: n.set_param("D1", "area", "2"),
        "D1 a k dm off area=2\n.model dm d",
    ),
    (
        "model",
        "D1 a k dm\n.model dm d\n.model dm2 D",
        lambda n: n.set_model("D1", "dm2"),
        "D1 a k dm2\n.model dm d\n.model dm2 D",
    ),
    (
        "resistor model",
        "R1 a b 1k rm\n.model rm r\n.model rm2 R",
        lambda n: n.set_model("R1", "RM2"),
        "R1 a b 1k RM2\n.model rm r\n.model rm2 R",
    ),
    ("dc", "V1 in 0 DC 3", lambda n: n.set_dc("V1", "5"), "V1 in 0 DC 5"),
    ("dc add", "V1 in 0 AC 1", lambda n: n.set_dc("V1", "2"), "V1 in 0 DC 2 AC 1"),
    ("value on source", "I1 in 0 3", lambda n: n.set_value("I1", "4"), "I1 in 0 4"),
    ("ac add", "V1 in 0 DC 3", lambda n: n.set_ac("V1", "1"), "V1 in 0 DC 3 AC 1"),
    ("ac add phase", "V1 in 0", lambda n: n.set_ac("V1", "1", "45"), "V1 in 0 AC 1 45"),
    ("ac replace", "V1 in 0 ac 1 10", lambda n: n.set_ac("V1", "2"), "V1 in 0 ac 2 10"),
    ("ac phase", "V1 in 0 AC 1 10", lambda n: n.set_ac("V1", "2", "90"), "V1 in 0 AC 2 90"),
    ("ac phase add", "V1 in 0 AC 1", lambda n: n.set_ac("V1", "1", "90"), "V1 in 0 AC 1 90"),
    (
        "coupling",
        "L1 a 0 1u\nL2 b 0 1u\nK1 L1 L2 0.9",
        lambda n: n.set_coupling("K1", "0.95"),
        "L1 a 0 1u\nL2 b 0 1u\nK1 L1 L2 0.95",
    ),
    (
        "instance param",
        "X1 in out div\n.subckt div a b r2=1k\nR1 a b {r2}\n.ends",
        lambda n: n.set_instance_param("X1", "r2", "5k"),
        "X1 in out div r2=5k\n.subckt div a b r2=1k\nR1 a b {r2}\n.ends",
    ),
    (
        "instance param replace and string",
        'X1 in out div r2=1k\n.subckt div a b r2=1k s="x"\nR1 a b {r2}\n.ends',
        lambda n: n.set_instance_param("X1", "s", '"y"'),
        'X1 in out div r2=1k s="y"\n.subckt div a b r2=1k s="x"\nR1 a b {r2}\n.ends',
    ),
    (
        "body edit",
        ".subckt amp a b\nR1 a b 1k\n.ends",
        lambda n: n.set_value("R1", "5k", scope=("AMP",), in_definition=True),
        ".subckt amp a b\nR1 a b 5k\n.ends",
    ),
    (
        "add a model to a resistor",
        "R1 a b 1k ; c\n.model rm r rsh=100",
        lambda n: n.set_model("R1", "rm"),
        "R1 a b rm 1k ; c\n.model rm r rsh=100",
    ),
    (
        "add a model to a resistor with a formula",
        "R1 a b {rx} m=2\n.param rx=1k\n.model rm r",
        lambda n: n.set_model("R1", "rm"),
        "R1 a b rm {rx} m=2\n.param rx=1k\n.model rm r",
    ),
    (
        "add a model whose name starts with a digit to a resistor",
        "R1 a b 1k m=2\n.model 2N2 r",
        lambda n: n.set_model("R1", "2N2"),
        "R1 a b 1k 2N2 m=2\n.model 2N2 r",
    ),
    (
        "add a value after a resistor model, as a formula",
        "R1 a b rm m=2\n.model rm r",
        lambda n: n.set_formula("R1", "2k"),
        "R1 a b rm {2k} m=2\n.model rm r",
    ),
    (
        "add a model before parameters",
        "C1 a 0 1p m=2\n.model cm c",
        lambda n: n.set_model("C1", "cm"),
        "C1 a 0 cm 1p m=2\n.model cm c",
    ),
    (
        "add a model to a formula value",
        "C1 a 0\n+ {2*c0} ; c\n.param c0=1p\n.model cm c",
        lambda n: n.set_model("C1", "cm"),
        "C1 a 0 cm\n+ {2*c0} ; c\n.param c0=1p\n.model cm c",
    ),
    (
        "add a model before a keyword value",
        "C1 a 0 c=1p m=2\n.model cm c",
        lambda n: n.set_model("C1", "cm"),
        "C1 a 0 cm c=1p m=2\n.model cm c",
    ),
    (
        "add a model to a keyword resistor",
        "R1 a b r=1k\n.model rm r",
        lambda n: n.set_model("R1", "rm"),
        "R1 a b rm r=1k\n.model rm r",
    ),
    (
        "add a model to an inductor",
        "L1 a 0 1u nt=2\n.model lm l",
        lambda n: n.set_model("L1", "lm"),
        "L1 a 0 lm 1u nt=2\n.model lm l",
    ),
    (
        "add a model to an inductance=",
        "L1 a 0 inductance=1u\n.model lm l",
        lambda n: n.set_model("L1", "lm"),
        "L1 a 0 lm inductance=1u\n.model lm l",
    ),
    (
        "replace a resistor model that stands first",
        "R1 a b rm 1k\n.model rm r\n.model rm2 r",
        lambda n: n.set_model("R1", "rm2"),
        "R1 a b rm2 1k\n.model rm r\n.model rm2 r",
    ),
    (
        "add a value after a capacitor model",
        "C1 a 0 cm m=2\n.model cm c",
        lambda n: n.set_value("C1", "1p"),
        "C1 a 0 cm 1p m=2\n.model cm c",
    ),
    (
        "add a value after an inductor model",
        "L1 a 0 lm\n.model lm l",
        lambda n: n.set_value("L1", "1u"),
        "L1 a 0 lm 1u\n.model lm l",
    ),
    (
        "set a keyword value after a model",
        "C1 a 0 cm c=1p\n.model cm c",
        lambda n: n.set_param("C1", "c", "2p"),
        "C1 a 0 cm c=2p\n.model cm c",
    ),
]


@pytest.mark.ngspice_only
@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ("R1 a b 1k rm l=20u w=1u", "R1 a b  rm l=20u w=1u"),
        ("R1 a b\n+ 1k rm", "R1 a b\n+  rm"),
        ("C1 a b cm {c0}\n.param c0=1p", "C1 a b cm\n.param c0=1p"),
        ("C1 a b cm 1p m=2", "C1 a b cm m=2"),
        ("C1 a b cm m=2 c=1p ic=1", "C1 a b cm m=2 ic=1"),
        ("C1 a b cm\n+ 1p m=2", "C1 a b cm\n+ m=2"),
        ("R1 a b rm 1k l=20u w=1u", "R1 a b rm l=20u w=1u"),
    ],
)
def test_remove_value(body: str, expected: str) -> None:
    models = "\n.model rm r rsh=100\n.model cm c"
    edited = _netlist(body + models).remove_value(body[:2])
    assert _body(edited) == expected + models
    with pytest.raises(EditError, match="no value to remove"):
        edited.remove_value(body[:2])


@pytest.mark.ngspice_only
@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ("R1 a b 1k rm", "R1 a b 1k"),
        ("R1 a b rm 1k l=20u w=1u", "R1 a b 1k l=20u w=1u"),
        ("R1 a b 1k 2N2222 tc1=0", "R1 a b 1k tc1=0"),
        ("C1 a b cm 1p m=2", "C1 a b 1p m=2"),
        ("C1 a b cm c=1p", "C1 a b c=1p"),
        ("L1 a b lm 1u", "L1 a b 1u"),
        ("C1 a b cm q={1p*V(a)}", "C1 a b q={1p*V(a)}"),
        ("C1 a b q={1p*V(a)} cm m=2", "C1 a b q={1p*V(a)} m=2"),
        ("C1 a b q={1p*V(a)} m=2 cm", "C1 a b q={1p*V(a)} m=2"),
        ("C1 a b cm ; the model\n+ q={1p*V(a)}", "C1 a b ; the model\n+ q={1p*V(a)}"),
        ("C1 a b\n+ cm q={1p*V(a)} m=2", "C1 a b\n+ q={1p*V(a)} m=2"),
        ("C1 a b\n+ cm Q = '1p*V(a)'", "C1 a b\n+ Q = '1p*V(a)'"),
    ],
)
def test_remove_model(body: str, expected: str) -> None:
    # Decision 0038 item 3: the inverse of set_model adding a model; `l=` and `w=` stay.
    models = "\n.model rm r rsh=100\n.model 2N2222 r\n.model cm c\n.model lm l"
    edited = _netlist(body + models).remove_model(body[:2])
    assert _body(edited) == expected + models
    assert not edited.diagnostics
    with pytest.raises(EditError, match="has no model to remove"):
        edited.remove_model(body[:2])


@pytest.mark.ngspice_only
def test_remove_model_in_a_batch() -> None:
    netlist = _netlist("C1 a b cm q={1p*V(a)}\nR1 a b rm 1k\n.model cm c\n.model rm r")
    with netlist.batch() as batch:
        batch.remove_model("C1")
        batch.remove_model("R1")
    assert _body(batch.result) == "C1 a b q={1p*V(a)}\nR1 a b 1k\n.model cm c\n.model rm r"


@pytest.mark.ngspice_only
def test_switch_a_resistor_to_its_semiconductor_model() -> None:
    netlist = _netlist("R2 out 0 1k\n.model rmod r rsh=100")
    with netlist.batch() as batch:
        batch.set_model("R2", "rmod")
        batch.set_param("R2", "l", "20u")
        batch.set_param("R2", "w", "1u")
    edited = batch.result.remove_value("R2")
    assert _body(edited) == "R2 out 0 rmod l=20u w=1u\n.model rmod r rsh=100"
    back = edited.set_value("R2", "1k")
    assert _body(back) == "R2 out 0 rmod 1k l=20u w=1u\n.model rmod r rsh=100"


@pytest.mark.parametrize(
    ("body", "operation", "expected"),
    [case[1:] for case in _CASES],
    ids=[case[0] for case in _CASES],
)
def test_element_operation(body: str, operation: Operation, expected: str) -> None:
    netlist = _netlist(body)
    edited = operation(netlist)
    assert _body(edited) == expected
    assert _body(netlist) == body  # the original is unchanged
    assert edited.signature() == netlist.signature()
    assert _body(operation(edited)) == expected  # idempotent


@pytest.mark.ngspice_only
@pytest.mark.parametrize("value_first", [True, False])
@pytest.mark.parametrize("line", ["R1 a 0 mm", "C1 a 0 mm", "L1 a 0 mm"])
def test_a_batch_sets_a_value_and_a_parameter_in_either_order(line: str, value_first: bool) -> None:
    # Both go at the end of the model; the value leads (decision 0036 item 5).
    netlist = _netlist(f"{line}\n.model mm {line[0]}")
    with netlist.batch() as batch:
        if value_first:
            batch.set_value(line[:2], "5")
        batch.set_param(line[:2], "m", "2")
        if not value_first:
            batch.set_value(line[:2], "5")
    assert _body(batch.result).splitlines()[0] == f"{line} 5 m=2"


@pytest.mark.ngspice_only
def test_set_model_warns_of_a_name_that_starts_with_a_digit() -> None:
    netlist = _netlist("R1 a 0 1k\n.model 2N2 r\n.model rm r")
    edited = netlist.set_model("R1", "2N2")
    (finding,) = [d for d in edited.diagnostics if d.code is DiagnosticCode.DIGIT_LEADING_MODEL]
    assert finding.severity == "warning" and "rename the model" in finding.message
    for other in (netlist, netlist.set_model("R1", "rm")):
        assert DiagnosticCode.DIGIT_LEADING_MODEL not in {d.code for d in other.diagnostics}


def test_read_back_after_an_edit() -> None:
    edited = _netlist("R1 a b 1k").set_formula("R1", "Rx*2")
    value = edited.element("R1").value
    assert value is not None and value.text == "Rx*2"
    assert [reference.name for reference in edited.references] == ["Rx"]


@pytest.mark.ngspice_only
def test_rkm_values_need_the_option() -> None:
    with pytest.raises(EditError, match="rkm=True"):
        _netlist("R1 a b 1k").set_value("R1", "2k7")
    edited = _netlist("R1 a b 1k", rkm=True).set_value("R1", "2k7")
    assert _body(edited) == "R1 a b 2k7"


def test_external_model_needs_an_include_and_the_flag() -> None:
    body = "D1 a k dm\n.model dm d\n.include m.lib"
    with pytest.raises(EditError, match="allow_external=True"):
        _netlist(body).set_model("D1", "dm2")
    edited = _netlist(body).set_model("D1", "dm2", allow_external=True)
    assert _body(edited).startswith("D1 a k dm2\n")
    unresolved = [d for d in edited.diagnostics if d.code is DiagnosticCode.UNRESOLVED_MODEL]
    assert [d.severity for d in unresolved] == ["info"]
    # Without an `.include` the argument alone is enough (decision 0040 item 7).
    body = "D1 a k dm\n.model dm d"
    with pytest.raises(
        EditError,
        match="is not defined \\(searched: top level\\); pass allow_external=True to set it "
        "without a type check$",
    ):
        _netlist(body).set_model("D1", "dm2")
    edited = _netlist(body).set_model("D1", "dm2", allow_external=True)
    unresolved = [d for d in edited.diagnostics if d.code is DiagnosticCode.UNRESOLVED_MODEL]
    assert [d.severity for d in unresolved] == ["warning"]


def test_set_model_says_where_an_unread_model_may_be_defined() -> None:
    message = (
        "model `dm2` is not defined (searched: top level); it may be defined in an `.include` "
        "or `.lib` file or an opaque block, which is not read; pass allow_external=True to set "
        "it without a type check"
    )
    with pytest.raises(EditError, match=re.escape(message)):
        _netlist("D1 a k dm\n.model dm d\n.include m.lib").set_model("D1", "dm2")


def test_set_model_refuses_a_number_as_the_model_name() -> None:
    # A field that reads as a number is never a model name (decision 0024); a part name is.
    netlist = _netlist("D1 a k dm\n.model dm d\n.model 2 d\n.model 1n4148 d")
    with pytest.raises(EditError, match="a model name cannot be a number"):
        netlist.set_model("D1", "2")
    assert "D1 a k 1n4148\n" in netlist.set_model("D1", "1n4148").text


def test_set_model_resolves_through_enclosing_scopes() -> None:
    body = ".model dm2 d\n.subckt amp a b\nD1 a b dm\n.model dm d\n.ends"
    edited = _netlist(body).set_model("D1", "dm2", scope=("amp",), in_definition=True)
    assert "D1 a b dm2\n" in edited.text


@pytest.mark.parametrize(
    ("body", "operation", "message"),
    [
        (
            "D1 a k dm\n.model dm d\n.model dm2 npn",
            lambda n: n.set_model("D1", "dm2"),
            "type `npn`",
        ),
        ("L1 a b l=1u\n.model lm l", lambda n: n.set_model("L1", "lm"), "takes no model"),
        (
            "C1 a 0, 1p\n.model cm c",
            lambda n: n.set_model("C1", "cm"),
            r"does not parse \(set_model C1",
        ),
        ("C1 a,0 1p\n.model cm c", lambda n: n.set_model("C1", "cm"), "write a blank instead"),
        ("C1 a 0, c=1p\n.model cm c", lambda n: n.set_model("C1", "cm"), "write a blank instead"),
        ("C1 a 0 cm 1p, m=2\n.model cm c", lambda n: n.remove_value("C1"), "write a blank instead"),
        (
            "C1 a 0 cm m=2, c=1p\n.model cm c",
            lambda n: n.remove_param("C1", "m"),
            "write a blank instead",
        ),
        (
            "D1 a 0 dm area=2, m=2\n.model dm d",
            lambda n: n.remove_param("D1", "area"),
            "write a blank instead",
        ),
        (
            "M1 d g s b mn w=1u,l=1u\n.model mn nmos",
            lambda n: n.remove_param("M1", "w"),
            "write a blank instead",
        ),
        ("C1 a 0 1n", lambda n: n.set_param("C1", "cap", "2n"), "which the line already has"),
        ("R1 a 0 1k rm\n.model rm r", lambda n: n.set_formula("R1", "2k"), "after a formula value"),
        (
            "R1 a 0 {2*k}\n.param k=1\n.model 2N2 r",
            lambda n: n.set_model("R1", "2N2"),
            r"does not parse \(set_model R1",
        ),
        (
            "C1 a 0 1p\n.model 2N2 c",
            lambda n: n.set_model("C1", "2N2"),
            r"does not parse \(set_model C1",
        ),
        ("R1 a b 1k\n.model rm c", lambda n: n.set_model("R1", "rm"), "type `c`"),
        ("R1 a b 1k", lambda n: n.remove_value("R1"), "has no model, so it needs its value"),
        ("C1 a b cm\n.model cm c", lambda n: n.remove_model("C1"), "the line has no value"),
        ("D1 a k dm\n.model dm d", lambda n: n.remove_model("D1"), "a diode line has no form"),
        ("V1 a 0 1", lambda n: n.remove_model("V1"), "names no model"),
        (
            "C1 a b cm m=2 q={1p}\n.model cm c",
            lambda n: n.remove_model("C1"),
            "parameters between its model and its charge",
        ),
        (
            "C1 a b cm m=2 c=1p\n.model cm c",
            lambda n: n.remove_model("C1"),
            "parameters between its model and `c=`",
        ),
        ("D1 a k dm\n.model dm d", lambda n: n.remove_value("D1"), "only R, C and L"),
        ("V1 a 0 1", lambda n: n.set_model("V1", "x"), "voltage source line and has no model"),
        ("D1 a k dm\n.model dm d", lambda n: n.set_value("D1", "1"), "diode line and has no value"),
        ("X1 a b s\n.subckt s p q\n.ends", lambda n: n.set_value("X1", "1"), "subcircuit call"),
        ("L1 a 0 1u\nL2 b 0 1u\nK1 L1 L2 0.9", lambda n: n.set_value("K1", "1"), "set_coupling"),
        ("V1 a 0 AC 1", lambda n: n.set_value("V1", "1"), "use set_dc"),
        ("R1 a b 1k", lambda n: n.set_param("R1", "r", "2k"), "use set_value"),
        (
            "X1 a b s\n.subckt s p q\n.ends",
            lambda n: n.set_param("X1", "k", "1"),
            "set_instance_param",
        ),
        ("V1 a 0 1", lambda n: n.set_param("V1", "k", "1"), "takes no parameters"),
        ("R1 a b 1k", lambda n: n.set_instance_param("R1", "k", "1"), "use set_param"),
        ("R1 a b 1k tc1=1 tc1=2", lambda n: n.set_param("R1", "tc1", "3"), "repeated"),
        ("R1 a b 1k", lambda n: n.set_dc("R1", "1"), "not an independent source"),
        ("R1 a b 1k", lambda n: n.set_ac("R1", "1"), "not an independent source"),
        ("R1 a b 1k", lambda n: n.set_coupling("R1", "1"), "not a coupling"),
        ("R1 a b 1k", lambda n: n.set_value("R9", "1"), "no element `R9` in top level"),
        ("R1 a b 1k\nr1 b 0 1k", lambda n: n.set_value("R1", "1"), "repeated"),
        ("R1 a b 1k", lambda n: n.set_value("R1", "1", scope=("x",)), "no subcircuit"),
        (
            ".subckt amp a b\nR1 a b 1k\n.ends",
            lambda n: n.set_value("R1", "5k", scope=("amp",)),
            "in_definition=True",
        ),
    ],
)
def test_element_operation_errors(body: str, operation: Operation, message: str) -> None:
    with pytest.raises(EditError, match=message):
        operation(_netlist(body))


@pytest.mark.parametrize(
    ("body", "designator", "name"),
    [
        pytest.param("R1 a b 1k tc1=1 tc1=2", "R1", "tc1", id="resistor tc1"),
        pytest.param("Q1 c b 0 qm area=1 area=2\n.model qm npn", "Q1", "area", id="bipolar area"),
    ],
)
def test_remove_param_refuses_a_repeated_parameter(body: str, designator: str, name: str) -> None:
    with pytest.raises(EditError) as captured:
        _netlist(body).remove_param(designator, name)
    assert str(captured.value) == (
        f"remove_param {designator} {name}: parameter `{name}` is repeated; "
        "the edit has no single target"
    )


def test_remove_model_param_refuses_a_repeated_parameter() -> None:
    with pytest.raises(EditError) as captured:
        _netlist(".model dm D(IS=1 IS=2)").remove_model_param("dm", "IS")
    assert str(captured.value) == (
        "remove_model_param dm IS: parameter `IS` is repeated; the edit has no single target"
    )
