"""`.param` upserts and `.model` parameters (M6 T4; decision 0007 items 4, 6 and 7)."""

from __future__ import annotations

import re
from collections.abc import Callable

import pytest

from netlistmod import Batch, DiagnosticCode, Dialect, EditError, Netlist, Placement
from tests.support.dialects import current_dialect, is_ltspice, ltspice_only

# Cases whose text only ngspice reads (tests/support/dialects.py).
NGSPICE_ONLY_CASES = {
    "test_statement_operation_errors": ["braces", "reserved name"],
}


def _netlist(text: str) -> Netlist:
    return Netlist.from_text(text, dialect=current_dialect())


Operation = Callable[[Netlist], Netlist]

_CASES: list[tuple[str, str, Operation, str]] = [
    (
        "replace",
        "t\n.param Rx=1k\n.end\n",
        lambda n: n.params.set("Rx", "22k"),
        "t\n.param Rx=22k\n.end\n",
    ),
    (
        "add after title",
        "t\nR1 a 0 {Rx}\n.end\n",
        lambda n: n.params.set("Rx", "22k"),
        "t\n.param Rx=22k\nR1 a 0 {Rx}\n.end\n",
    ),
    (
        "add after last param",
        "t\n.param a=1\nR1 a 0 1k\n.param b=2\n.end\n",
        lambda n: n.params.set("c", "3"),
        "t\n.param a=1\nR1 a 0 1k\n.param b=2\n.param c=3\n.end\n",
    ),
    (
        "effective assignment",
        "t\n.param rx=1k\n.param RX=2k ry=3k\n.end\n",
        lambda n: n.params.set("Rx", "5k"),
        "t\n.param rx=1k\n.param RX=5k ry=3k\n.end\n",
    ),
    (
        "crlf",
        "t\r\nR1 a 0 1k\r\n.end\r\n",
        lambda n: n.params.set("Rx", "1"),
        "t\r\n.param Rx=1\r\nR1 a 0 1k\r\n.end\r\n",
    ),
    (
        "placement before end",
        "t\n.end",
        lambda n: n.params.set("k", "{2*3}", placement=Placement.BEFORE_END),
        "t\n.param k={2*3}\n.end",
    ),
    (
        "string value",
        "t\n.end\n",
        lambda n: n.params.set("s", '"text"'),
        't\n.param s="text"\n.end\n',
    ),
    (
        "body add at start",
        "t\n.subckt amp a b\nR1 a b {k}\n.ends\n.end\n",
        lambda n: n.params.set("k", "2", scope=("amp",), in_definition=True),
        "t\n.subckt amp a b\n.param k=2\nR1 a b {k}\n.ends\n.end\n",
    ),
    (
        "body add after body param",
        "t\n.subckt amp a b\n  .param j=1\nR1 a b {k}\n.ends\n.end\n",
        lambda n: n.params.set("k", "2", scope=("amp",), in_definition=True),
        "t\n.subckt amp a b\n  .param j=1\n.param k=2\nR1 a b {k}\n.ends\n.end\n",
    ),
    (
        "body default",
        "t\n.subckt amp a b k=1\nR1 a b {k}\n.ends\n.end\n",
        lambda n: n.params.set("K", "2", scope=("amp",), in_definition=True),
        "t\n.subckt amp a b k=2\nR1 a b {k}\n.ends\n.end\n",
    ),
    (
        "model param add",
        "t\n.model dm d(is=1e-14)\n.end\n",
        lambda n: n.set_model_param("dm", "n", "1.5"),
        "t\n.model dm d(is=1e-14 n=1.5)\n.end\n",
    ),
    (
        "model param replace",
        "t\n.model dm d(is=1e-14, n=1)\n.end\n",
        lambda n: n.set_model_param("DM", "N", "1.5"),
        "t\n.model dm d(is=1e-14, n=1.5)\n.end\n",
    ),
    (
        "model param without parentheses",
        "t\n.model dm d\n.end\n",
        lambda n: n.set_model_param("dm", "n", "1.5"),
        "t\n.model dm d n=1.5\n.end\n",
    ),
    (
        "model param in body",
        "t\n.subckt amp a b\nD1 a b dm\n.model dm d is=1\n.ends\n.end\n",
        lambda n: n.set_model_param("dm", "rs", "2", scope=("amp",), in_definition=True),
        "t\n.subckt amp a b\nD1 a b dm\n.model dm d is=1 rs=2\n.ends\n.end\n",
    ),
    (
        "model param in empty parentheses",
        "t\n.model dm D()\n.end\n",
        lambda n: n.set_model_param("dm", "n", "1.5"),
        "t\n.model dm D(n=1.5)\n.end\n",
    ),
    (
        "model param in spaced empty parentheses",
        "t\n.model dm d ( ) ; c\n.end\n",
        lambda n: n.set_model_param("dm", "n", "1.5"),
        "t\n.model dm d (n=1.5 ) ; c\n.end\n",
    ),
    (
        "model param after the last parameter, before the close",
        "t\n.model dm d(is=1\n+ rs=2 )\n.end\n",
        lambda n: n.set_model_param("dm", "n", "1.5"),
        "t\n.model dm d(is=1\n+ rs=2 n=1.5 )\n.end\n",
    ),
]


@pytest.mark.parametrize(
    ("text", "operation", "expected"),
    [case[1:] for case in _CASES],
    ids=[case[0] for case in _CASES],
)
def test_statement_operation(text: str, operation: Operation, expected: str) -> None:
    edited = operation(_netlist(text))
    assert edited.text == expected
    assert operation(edited).text == expected  # idempotent


def test_params_is_still_the_read_only_table() -> None:
    netlist = _netlist("t\n.param Rx=1k\n.end\n")
    assert list(netlist.params) == ["rx"]
    assert len(netlist.params) == 1
    assert netlist.params["rx"][0].value.text == "1k"


def test_read_back_after_adding_a_param() -> None:
    netlist = _netlist("t\nR1 a 0 {Rx}\n.end\n")
    assert [d.code for d in netlist.diagnostics] == [DiagnosticCode.UNRESOLVED_PARAM]
    edited = netlist.params.set("Rx", "22k")
    assert len(edited.references_to_param("rx")) == 1
    assert edited.diagnostics == ()


def test_earlier_repeats_are_left_as_they_are() -> None:
    edited = _netlist("t\n.param a=1\n.param a=2\n.end\n").params.set("a", "3")
    assert edited.text == "t\n.param a=1\n.param a=3\n.end\n"
    assert [d.code for d in edited.diagnostics] == [DiagnosticCode.DUPLICATE_DEFINITION]


@pytest.mark.parametrize(
    ("text", "operation", "message"),
    [
        ("t\n.end\n", lambda n: n.params.set("Rx", "1k+a"), "braces"),
        ("t\n.end\n", lambda n: n.params.set("time", "1"), "reserved name"),
        ("t\n.end\n", lambda n: n.params.set("Rx", "1k 2k"), "does not parse"),
        (
            "t\n.subckt amp a b\n.ends\n.end\n",
            lambda n: n.params.set("k", "1", scope=("amp",)),
            "in_definition=True",
        ),
        (
            "t\n.subckt amp a b\n.ends\n.end\n",
            lambda n: n.params.set(
                "k", "1", scope=("amp",), in_definition=True, placement=Placement.BEFORE_END
            ),
            "does not apply inside subcircuit `amp`",
        ),
        ("t\n.end\n", lambda n: n.set_model_param("dm", "n", "1"), "no model `dm` in top level"),
        (
            "t\n.model dm d is=1 is=2\n.end\n",
            lambda n: n.set_model_param("dm", "is", "3"),
            "repeated",
        ),
        (
            "t\n.subckt amp a b\n.model dm d\n.ends\n.end\n",
            lambda n: n.set_model_param("dm", "is", "3"),
            "no model `dm` in top level",
        ),
    ],
)
def test_statement_operation_errors(text: str, operation: Operation, message: str) -> None:
    with pytest.raises(EditError, match=message):
        operation(_netlist(text))


def test_a_body_param_can_be_placed_by_a_body_anchor() -> None:
    netlist = _netlist("t\n.subckt amp a b\nR1 a b {k}\nR2 b 0 1\n.ends\n.end\n")
    body = netlist.scope(("amp",)).lines
    scope = {"scope": ("amp",), "in_definition": True}
    before = netlist.params.set("k", "2", placement=Placement.before(body[1]), **scope)
    after = netlist.params.set("k", "2", placement=Placement.after(body[0]), **scope)
    expected = "t\n.subckt amp a b\nR1 a b {k}\n.param k=2\nR2 b 0 1\n.ends\n.end\n"
    assert before.text == after.text == expected
    with pytest.raises(EditError, match="not a line of the body of subcircuit `amp`"):
        netlist.params.set("k", "2", placement=Placement.after(netlist.lines[0]), **scope)


# `remove_param_statement`, `add_model_statement` and `remove_model_statement` (M22; decision
# 0040 items 3 to 5). A removal is not idempotent, so these rows are not in `_CASES`.
_PARAM_REMOVALS: list[tuple[str, str, str]] = [
    ("alone", ".param a=1", ""),
    ("alone with a comment", ".param a=1 ; c", ""),
    ("alone with an empty plus line", ".param a=1\n+", ""),
    ("first of two", ".param a=1 b=2", ".param b=2"),
    ("last of two", ".param b=2 a=1", ".param b=2"),
    ("middle", ".PARAM b=2 a={b*2} c=3", ".PARAM b=2 c=3"),
    ("on its own plus line", ".param\n+ a=1\n+ b=2", ".param\n+ b=2"),
    ("comment of the plus line", ".param b=2 ; k\n+ a=1 ; note", ".param b=2 ; k ; note"),
    ("comment of the keyword line", ".param a=1 ; c1\n+ b=2 ; c2", ".param ; c1\n+ b=2 ; c2"),
]


@pytest.mark.parametrize(
    ("before", "after"),
    [case[1:] for case in _PARAM_REMOVALS],
    ids=[case[0] for case in _PARAM_REMOVALS],
)
def test_remove_param_statement(before: str, after: str) -> None:
    netlist = _netlist(f"t\n{before}\nR1 a 0 1k\n.end\n")
    edited = netlist.remove_param_statement("A")
    assert edited.text == ("t\n" + (f"{after}\n" if after else "") + "R1 a 0 1k\n.end\n")
    with pytest.raises(EditError, match="no parameter `A` in top level"):
        edited.remove_param_statement("A")


# A comma beside a line break, which ngspice does not take in a `.param`.
_PARAM_COMMA_REMOVALS: list[tuple[str, str, str]] = [
    ("ends the keyword line", ".param a=1,\n+ r=3", ".param\n+ r=3"),
    ("ends a plus line", ".param\n+ a=1,\n+ r=3", ".param\n+ r=3"),
    ("starts the next line", ".param a=1\n+ , r=3", ".param\n+ r=3"),
    ("starts, alone", ".param\n+ a=1\n+ , r=3", ".param\n+ r=3"),
    ("comma in a comment", ".param a=1 $ c, d\n+ b=2", ".param $ c, d\n+ b=2"),
    ("last, ends before", ".param b=2,\n+ a=1", ".param b=2"),
    ("last, blank before", ".param b=2 ,\n+ a=1 ; c", ".param b=2 ; c"),
    ("middle", ".param b=2,\n+ a=1, r=3", ".param b=2,\n+ r=3"),
    ("middle, both lines", ".param b=2,\n+ a=1\n+ , r=3", ".param b=2\n+ , r=3"),
]


@pytest.mark.parametrize("newline", ["\n", "\r\n"], ids=["lf", "crlf"])
@pytest.mark.parametrize(
    ("before", "after"),
    [case[1:] for case in _PARAM_COMMA_REMOVALS],
    ids=[case[0] for case in _PARAM_COMMA_REMOVALS],
)
def test_remove_param_statement_beside_a_comma_and_a_line_break(
    before: str, after: str, newline: str
) -> None:
    if not is_ltspice():
        return
    netlist = _netlist(f"t\n{before}\nR1 a 0 1k\n.end\n".replace("\n", newline))
    edited = netlist.remove_param_statement("a")
    assert edited.text == f"t\n{after}\nR1 a 0 1k\n.end\n".replace("\n", newline)


def test_remove_param_statement_in_a_body_and_with_crlf() -> None:
    netlist = _netlist("t\r\n.subckt s x y\r\n  .param a=1 b=2\r\n.ends\r\n.end\r\n")
    edited = netlist.remove_param_statement("a", scope=("s",), in_definition=True)
    assert edited.text == "t\r\n.subckt s x y\r\n  .param b=2\r\n.ends\r\n.end\r\n"
    edited = edited.remove_param_statement("b", scope=("s",), in_definition=True)
    assert edited.text == "t\r\n.subckt s x y\r\n.ends\r\n.end\r\n"


def test_remove_param_statement_leaves_the_reads_to_the_diagnostics() -> None:
    netlist = _netlist("t\n.param a=1\nR1 n 0 {a}\n.end\n")
    edited = netlist.remove_param_statement("a")
    assert [d.code for d in edited.diagnostics] == [DiagnosticCode.UNRESOLVED_PARAM]


@pytest.mark.parametrize(
    ("body", "name", "scope", "message"),
    [
        (".param b=1", "a", (), "no parameter `a` in top level"),
        (
            ".param a=1\n.param A=2",
            "a",
            (),
            "remove_param_statement a: parameter `a` is defined 2 times in top level; the edit "
            "has no single target",
        ),
        (
            ".subckt s x y a=1\n.param a=2\n.ends",
            "a",
            ("s",),
            "parameter `a` is defined 2 times in subcircuit `s`",
        ),
        (
            ".subckt s x y a=1\n.ends",
            "a",
            ("s",),
            "`a` is a default on the `.subckt` line of subcircuit `s`, not a `.param` line; "
            "params.set changes its value",
        ),
        (".subckt s x y\n.ends\n.param a=1", "a", ("s",), "no parameter `a` in subcircuit `s`"),
    ],
)
def test_remove_param_statement_errors(
    body: str, name: str, scope: tuple[str, ...], message: str
) -> None:
    netlist = _netlist(f"t\n{body}\n.end\n")
    with pytest.raises(EditError, match=re.escape(message)):
        netlist.remove_param_statement(name, scope=scope, in_definition=bool(scope))


@pytest.mark.parametrize(
    ("params", "line"),
    [
        (None, ".model dm D"),
        ({}, ".model dm D"),
        ({"is": "1e-14", "n": "1.5"}, ".model dm D(is=1e-14 n=1.5)"),
        ({"n": "{k}", "rs": "1"}, ".model dm D(n={k} rs=1)"),
    ],
)
def test_add_model_statement_writes_one_line(params: dict[str, str] | None, line: str) -> None:
    netlist = _netlist("t\nD1 a 0 dm\n.param k=2\n.end\n")
    edited = netlist.add_model_statement("dm", "D", params)
    assert edited.text == f"t\nD1 a 0 dm\n.param k=2\n{line}\n.end\n"
    assert edited.diagnostics == ()


_TWO_MODELS = "t\n.model a D\n.param k=1\n.model b D\nR1 x 0 1k\n.end\n"
_BODY = "t\n.subckt s x y\n.model a D\n.param k=1\nR1 x y 1k\n.ends\n.end\n"
_PLAIN_BODY = "t\n.subckt s x y\nR1 x y 1k\n.ends\n.end\n"


@pytest.mark.parametrize(
    ("text", "scope", "placement", "after"),
    [
        (_TWO_MODELS, (), None, ".model b D\n"),
        ("t\nR1 x 0 1k\n.end\n", (), None, "R1 x 0 1k\n"),
        (_BODY, ("s",), None, ".model a D\n"),
        (_PLAIN_BODY, ("s",), None, "R1 x y 1k\n"),
        (_TWO_MODELS, (), Placement.AFTER_TITLE, "t\n"),
        (_TWO_MODELS, (), Placement.AFTER_LAST_PARAM, ".param k=1\n"),
        (_TWO_MODELS, (), Placement.BEFORE_END, "R1 x 0 1k\n"),
        (_BODY, ("s",), Placement.AFTER_LAST_PARAM, ".param k=1\n"),
    ],
    ids=[
        "after the last model",
        "before .end",
        "body, after the last model",
        "body, before .ends",
        "after the title",
        "after the last param",
        "before the end",
        "body, after the last param",
    ],
)
def test_add_model_statement_placement(
    text: str, scope: tuple[str, ...], placement: Placement | None, after: str
) -> None:
    edited = _netlist(text).add_model_statement(
        "new", "D", scope=scope, in_definition=bool(scope), placement=placement
    )
    assert edited.text == text.replace(after, f"{after}.model new D\n", 1)


def test_add_model_statement_before_and_after_a_line() -> None:
    netlist = _netlist(_TWO_MODELS)
    line = netlist.lines[2]
    before = netlist.add_model_statement("new", "D", placement=Placement.before(line))
    assert before.text == _TWO_MODELS.replace(".param", ".model new D\n.param")
    after = netlist.add_model_statement("new", "D", placement=Placement.after(line))
    assert after.text == _TWO_MODELS.replace(".model b", ".model new D\n.model b")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("t\r\n.end\r\n", "t\r\n.model dm D\r\n.end\r\n"),
        ("t\n.end", "t\n.model dm D\n.end"),
        ("t\r\n.end", "t\r\n.model dm D\r\n.end"),
    ],
)
def test_add_model_statement_keeps_the_line_endings(text: str, expected: str) -> None:
    assert _netlist(text).add_model_statement("dm", "D").text == expected


def test_an_added_model_may_mask_an_outer_one() -> None:
    netlist = _netlist("t\n.subckt s x y\nD1 x y dm\n.ends\n.model dm D\n.end\n")
    edited = netlist.add_model_statement("DM", "D", scope=("s",), in_definition=True)
    assert edited.text == ("t\n.subckt s x y\nD1 x y dm\n.model DM D\n.ends\n.model dm D\n.end\n")


@pytest.mark.parametrize(
    ("name", "model_type", "params"),
    [
        ("dm n=1", "D", None),
        ("dm", "D n=1", None),
        ("dm", "D(is=1)", None),
        ("dm", "VDMOS pchan", None),
        ("dm", "D", {"is": "1e-14 n=2"}),
        ("dm", "D", {"is": " 1"}),
        ("dm", "D", {"is": "1 ; c"}),
        ("dm", "D", {"is": "1\n+ n=2"}),
        ("dm", "D", {"is n": "1"}),
        ("dm", "D", {"is": "("}),
        ("dm", "D\nR2 a 0 1", None),
    ],
)
def test_add_model_statement_takes_each_argument_as_one_field(
    name: str, model_type: str, params: dict[str, str] | None
) -> None:
    netlist = _netlist("t\n.end\n")
    with pytest.raises(EditError, match="add_model_statement"):
        netlist.add_model_statement(name, model_type, params)


def test_the_message_of_an_argument_that_is_not_one_field() -> None:
    message = (
        "add_model_statement: `.model dm D n=1` does not re-parse as model `dm` of type "
        "`D n=1` with the parameters given; pass a name, a type and each value as one field"
    )
    with pytest.raises(EditError, match=re.escape(message)):
        _netlist("t\n.end\n").add_model_statement("dm", "D n=1")


def test_add_model_statement_refuses_a_name_defined_in_the_scope() -> None:
    netlist = _netlist("t\n.model dx D\n.end\n")
    message = (
        "add_model_statement: model `DX` is already defined in top level; set_model_param edits "
        "it and remove_model_statement removes it"
    )
    with pytest.raises(EditError, match=re.escape(message)):
        netlist.add_model_statement("DX", "D")


def test_add_model_statement_checks_the_scope_first_and_the_strings_next() -> None:
    netlist = _netlist("t\n.model dx D\n.end\n")
    with pytest.raises(EditError, match="subcircuit"):
        netlist.add_model_statement("dx", "D n=1", scope=("no",), in_definition=True)
    with pytest.raises(EditError, match="does not re-parse"):
        netlist.add_model_statement("dx", "D n=1")


@pytest.mark.parametrize("placement", [Placement.BEFORE_END, Placement.AFTER_TITLE])
def test_add_model_statement_refuses_a_top_level_placement_in_a_body(
    placement: Placement,
) -> None:
    with pytest.raises(EditError, match="does not apply inside subcircuit `s`"):
        _netlist(_PLAIN_BODY).add_model_statement(
            "new", "D", scope=("s",), in_definition=True, placement=placement
        )


def test_remove_model_statement_takes_the_whole_statement() -> None:
    netlist = _netlist(
        "t\nR1 a 0 1k\n.model dm D(is=1e-14 ; a\n+ n=1.5 ; b\n+ rs=1) ; c\n.model o D\n.end\n"
    )
    edited = netlist.remove_model_statement("DM")
    assert edited.text == "t\nR1 a 0 1k\n.model o D\n.end\n"
    with pytest.raises(EditError, match="no model `DM` in top level"):
        edited.remove_model_statement("DM")


def test_remove_model_statement_in_a_body_and_with_crlf() -> None:
    netlist = _netlist("t\r\n.subckt s x y\r\nD1 x y dm\r\n.model dm D\r\n.ends\r\n.end\r\n")
    edited = netlist.remove_model_statement("dm", scope=("s",), in_definition=True)
    assert edited.text == "t\r\n.subckt s x y\r\nD1 x y dm\r\n.ends\r\n.end\r\n"
    assert [d.code for d in edited.diagnostics] == [DiagnosticCode.UNRESOLVED_MODEL]


@pytest.mark.parametrize(
    ("body", "name", "message"),
    [
        (".subckt s x y\n.model zz D\n.ends", "zz", "no model `zz` in top level"),
        (
            ".model DX D\n.model dx D",
            "DX",
            "remove_model_statement DX: model `DX` is defined 2 times in top level; the edit has "
            "no single target",
        ),
    ],
)
def test_remove_model_statement_errors(body: str, name: str, message: str) -> None:
    with pytest.raises(EditError, match=re.escape(message)):
        _netlist(f"t\n{body}\n.end\n").remove_model_statement(name)


@ltspice_only
def test_removing_the_base_of_an_ako_model_is_diagnosed() -> None:
    netlist = _netlist("t\nD1 a 0 d2\n.model d1 D\n.model d2 ako:d1 D(n=2)\n.end\n")
    edited = netlist.remove_model_statement("d1")
    assert edited.text == "t\nD1 a 0 d2\n.model d2 ako:d1 D(n=2)\n.end\n"
    assert [d.code for d in edited.diagnostics] == [DiagnosticCode.UNRESOLVED_MODEL]


# In a batch each operation sees the netlist the batch was opened on (decision 0010 item 5).
def test_a_batch_removes_several_parameters() -> None:
    netlist = _netlist("t\n.param a=1 b=2 c=3\nX1 n 0 s p=1 q=2\n.end\n")
    with netlist.batch() as batch:
        batch.remove_param_statement("a")
        batch.remove_param_statement("b")
        batch.remove_param("X1", "p")
        batch.remove_param("X1", "q")
    assert batch.result is not None
    assert batch.result.text == "t\n.param c=3\nX1 n 0 s\n.end\n"


def test_a_batch_cannot_remove_every_assignment_of_a_param() -> None:
    netlist = _netlist("t\n.param a=1 b=2\n.end\n")
    with pytest.raises(EditError, match="does not parse"):
        with netlist.batch() as batch:
            batch.remove_param_statement("a")
            batch.remove_param_statement("b")
    assert netlist.remove_param_statement("a").remove_param_statement("b").text == "t\n.end\n"


@ltspice_only
def test_a_batch_removal_of_comma_separated_assignments_overlaps() -> None:
    netlist = _netlist("t\n.param a=1, b=2\n.end\n")
    with pytest.raises(EditError, match="overlapping"):
        with netlist.batch() as batch:
            batch.remove_param_statement("a")
            batch.remove_param_statement("b")


def test_a_batch_cannot_remove_and_set_one_parameter() -> None:
    netlist = _netlist("t\n.param a=1 b=2\n.end\n")
    with pytest.raises(EditError, match="overlapping"):
        with netlist.batch() as batch:
            batch.remove_param_statement("a")
            batch.params.set("a", "5")


def test_a_batch_adds_a_model_and_points_a_device_at_it() -> None:
    netlist = _netlist("t\nD1 a 0 dm\n.model dm D\n.end\n")
    with pytest.raises(EditError, match="pass allow_external=True"):
        with netlist.batch() as batch:
            batch.add_model_statement("dz", "D")
            batch.set_model("D1", "dz")
    with netlist.batch() as batch:
        batch.add_model_statement("dz", "D")
        batch.set_model("D1", "dz", allow_external=True)
    assert batch.result is not None
    assert batch.result.text == "t\nD1 a 0 dz\n.model dm D\n.model dz D\n.end\n"
    assert batch.result.diagnostics == ()


@pytest.mark.parametrize(
    ("first", "second", "message"),
    [
        (
            lambda b: b.remove_model_statement("dx"),
            lambda b: b.add_model_statement("DX", "D"),
            "is already defined in top level",
        ),
        (
            lambda b: b.add_model_statement("dz", "D"),
            lambda b: b.add_model_statement("DZ", "D"),
            "add_model_statement DZ in top level",
        ),
    ],
    ids=["remove and add one name", "add one name twice"],
)
def test_a_batch_refuses_a_name_twice(
    first: Callable[[Batch], None], second: Callable[[Batch], None], message: str
) -> None:
    netlist = _netlist("t\n.model dx D\n.end\n")
    with pytest.raises(EditError, match=message):
        with netlist.batch() as batch:
            first(batch)
            second(batch)


def test_a_batch_removes_one_model_and_adds_another() -> None:
    netlist = _netlist("t\n.model dx D\n.end\n")
    with netlist.batch() as batch:
        batch.remove_model_statement("dx")
        batch.add_model_statement("dz", "D")
    assert batch.result is not None
    assert batch.result.text == "t\n.model dz D\n.end\n"


# Each removal of a batch sees the unedited line, so two neighbours with a comma after the second
# would leave that comma first in the list, on which LTspice stops. The batch is refused.
_LEFT_COMMA: list[tuple[str, str, str]] = [
    ("x line", "X1 a b s p=2k q=2k, r=3k", "pq"),
    ("param", ".param p=0 q=1, r=3k", "pq"),
    ("x line, line break", "X1 a b s p=0 q=1,\n+ r=2", "pq"),
    ("param, line break", ".param p=0 q=1,\n+ r=2", "pq"),
    ("x line, three", "X1 a b s p=0 q=1 t=2, r=3", "pqt"),
    ("param, three", ".param p=0 q=1\n+ t=2\n+ , r=3", "pqt"),
    ("params:", "X1 a b s params: p=0 q=1, r=3", "pq"),
    ("comment between", "X1 a b s p=0 q=1 ; c, d\n+ , r=3", "pq"),
]


def _remove(netlist: Netlist | Batch, line: str, name: str) -> None:
    if line.startswith("X1"):
        netlist.remove_param("X1", name)
    else:
        netlist.remove_param_statement(name)


@ltspice_only
@pytest.mark.parametrize(
    ("line", "names"),
    [case[1:] for case in _LEFT_COMMA],
    ids=[case[0] for case in _LEFT_COMMA],
)
def test_a_batch_that_would_leave_a_comma_first_is_refused(line: str, names: str) -> None:
    netlist = _netlist(f"t\n{line}\n.end\n")
    with pytest.raises(EditError, match="use a separate call for each removal"):
        with netlist.batch() as batch:
            for name in names:
                _remove(batch, line, name)
    # One call after another leaves no comma behind.
    for name in names:
        netlist = (
            netlist.remove_param("X1", name)
            if line.startswith("X1")
            else (netlist.remove_param_statement(name))
        )
    assert ", r=" not in netlist.text


# Removals of a batch are each computed on the unedited line, so two can leave a comma first. On a
# `.model` line LTspice stops on it, so its re-parse refuses the batch; ngspice runs it.
@pytest.mark.parametrize(
    ("body", "names", "after"),
    [("D is=1 n=2, k=3", ("is", "n"), "D, k=3"), ("D(is=1, n=2, k=3)", ("is", "k"), "D(n=2)")],
)
def test_a_batch_that_leaves_a_comma_first_on_a_model(
    body: str, names: tuple[str, ...], after: str
) -> None:
    netlist = _netlist(f"t\n.model dm {body}\n.end\n")

    def remove() -> str:
        with netlist.batch() as batch:
            for name in names:
                batch.remove_model_param("dm", name)
        return batch.result.text

    # A dialect's entry is whether a comma that the batch leaves first refuses it.
    refused = {Dialect.NGSPICE: False, Dialect.LTSPICE: True, Dialect.XYCE: False}
    if after.startswith("D,") and refused[current_dialect()]:
        hint = "comma right after the type(.|\n)*use a separate call for each removal"
        with pytest.raises(EditError, match=hint):
            remove()
    else:
        assert remove() == f"t\n.model dm {after}\n.end\n"


@pytest.mark.parametrize("body", ["D is=1, n=2", "D is=1 ,n=2", "D\n+ is=1\n+ , n=2"])
@ltspice_only
def test_removing_the_first_model_parameter_leaves_no_comma_first(body: str) -> None:
    netlist = _netlist(f"t\n.model dm {body}\n.end\n")
    edited = netlist.remove_model_param("dm", "is")
    assert "," not in edited.text
    assert _netlist(edited.text).signature() == netlist.signature()


@ltspice_only
def test_a_batch_that_leaves_a_comma_after_an_ako_model_type_changes_nothing() -> None:
    text = "t\n.model dm0 D\n.model dm ako:dm0 D is=1 n=2, rs=3\n.end\n"
    netlist = _netlist(text)
    message = "comma right after the type(.|\n)*use a separate call for each removal"
    with pytest.raises(EditError, match=message):
        with netlist.batch() as batch:
            batch.remove_model_param("dm", "is")
            batch.remove_model_param("dm", "n")
    assert netlist.text == text
    one = netlist.remove_model_param("dm", "is").remove_model_param("dm", "n")
    assert one.text == "t\n.model dm0 D\n.model dm ako:dm0 D rs=3\n.end\n"


# The comment and blank lines between the parameters of an X line and of a `.param` (M24). On
# LTspice and ngspice a removal keeps them.
_GAP_PARAM_REMOVALS: list[tuple[str, str, str]] = [
    ("comment", "a=1\n* c\n+ b=2", "\n* c\n+ b=2"),
    ("blank", "a=1\n\n+ b=2", "\n\n+ b=2"),
    ("last", "b=2\n* c\n+ a=1", "b=2\n* c"),
    ("middle", "b=2\n* c\n+ a=1\n* d\n+ r=3", "b=2\n* c\n* d\n+ r=3"),
]


@pytest.mark.parametrize("newline", ["\n", "\r\n"], ids=["lf", "crlf"])
@pytest.mark.parametrize("head", [".param", "X1 n 0 s"])
@pytest.mark.parametrize(("label", "before", "after"), _GAP_PARAM_REMOVALS)
def test_remove_a_parameter_across_a_gap(
    label: str, before: str, after: str, head: str, newline: str
) -> None:
    def statement(body: str) -> str:
        separator = "" if body.startswith("\n") else " "
        return f"t\n{head}{separator}{body}\n.subckt s x y\n.ends\n.end\n".replace("\n", newline)

    netlist = _netlist(statement(before))
    edited = (
        netlist.remove_param("X1", "a")
        if head.startswith("X1")
        else netlist.remove_param_statement("a")
    )
    reloaded = _netlist(edited.text)
    assert reloaded.signature() == netlist.signature()
    assert all(comment in edited.text for comment in ("* c", "* d") if comment in before)
    assert edited.text == statement(after)


@pytest.mark.parametrize(
    "line", ["X1 a b s p=2k q=2k, r=3k", ".param p=2k q=2k, r=3k"], ids=["x-line", "param"]
)
@ltspice_only
def test_a_batch_that_would_leave_a_comma_first_does_not_parse(line: str) -> None:
    netlist = _netlist(f"t\n{line}\n.end\n")
    with pytest.raises(
        EditError, match="does not parse(.|\n)*use a separate call for each removal"
    ):
        with netlist.batch() as batch:
            for name in "pq":
                _remove(batch, line, name)
