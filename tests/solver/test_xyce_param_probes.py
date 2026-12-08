"""XyceNF 7.10 probes of `.PARAM`, `.GLOBAL_PARAM`, `.FUNC`, bare values and scoping (X-M1 B3;
xm1-tasks 5.1 points 20 to 27; decision 0027 items 9 and 10).

Each probe is a minimal netlist authored here and run with ``Xyce`` through
``tests/support/xyce.py``; nothing Xyce writes is committed. A probe reads a parameter through a
divider: ``R2`` takes the value under test, and ``v(2)`` is 1 when it equals ``R1``'s 1k.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from netlistmod import DiagnosticCode, Netlist, ParseError
from netlistmod.dialects import _XYCE
from tests.support.solvers import Solver
from tests.support.xyce import op, run

pytestmark = pytest.mark.solver("xyce")


def _divider(r2: str, lines: str, *, r1: str = "1k") -> str:
    return f"probe\n{lines}V1 1 0 2\nR1 1 2 {r1}\nR2 2 0 {r2}\n.op\n.end\n"


def _v2(solver: Solver, folder: Path, r2: str, lines: str, *, r1: str = "1k") -> float:
    return op(solver, folder, _divider(r2, lines, r1=r1))["v(2)"]


@pytest.mark.parametrize(
    "lines",
    [
        ".param r=1k\n",
        ".PARAM r = 1k\n",
        ".param a=1, r=1k\n",
        ".param a=1 ,r=1k\n",
        ".param a=1,\n+ r=1k\n",
        ".param a=1\n* c\n+ r=1k\n",
        ".param a=1k r={a}\n",
        ".param a=1k r='a'\n",
        ".param a=500 r=a*2\n",
        ".param r=1x/1k\n",
        ".param r=1e3\n",
        ".param a.b=1k r={a.b}\n",
    ],
)
def test_param_forms(solver: Solver, tmp_path: Path, lines: str) -> None:
    """Blanks or commas between assignments, blanks around `=`, braced, quoted and bare values
    ([xyce-ref] §2.1.26 p120, §2.2 p164), and a `.` in a name, which the manual does not mention
    (observed; xm1-tasks 5.1 point 27)."""
    assert _v2(solver, tmp_path, "{r}", lines) == pytest.approx(1.0)


@pytest.mark.parametrize(
    "lines",
    [
        ".param f(x)={x*1k}\n.param r={f(1)}\n",
        ".param f(x) = 'x*1k' r={f(1)}\n",
        ".param a=1, f(x,y)={x*y} r={f(a,1k)}\n",
        ".func f(x) {x*1k}\n.param r={f(1)}\n",
        ".func f(x)={x*1k}\n.param r={f(1)}\n",
        ".func f(x) = 'x*1k'\n.param r={f(1)}\n",
        ".func f(x){x*1k}\n.param r={f(1)}\n",
        ".param r={f(1)}\n.func f(x) {x*1k}\n",
        ".func g(x) {f(x)}\n.func f(x) {x*1k}\n.param r={g(1)}\n",
    ],
)
def test_functions(solver: Solver, tmp_path: Path, lines: str) -> None:
    """Function assignments on `.PARAM`, and `.FUNC` with or without `=` and with a braced or
    quoted body ([xyce-ref] §2.1.10 p42); a function may be used before its definition, which the
    manual's `.FUNC` wording does not allow (xm1-tasks 5.1 point 23)."""
    assert _v2(solver, tmp_path, "{r}", lines) == pytest.approx(1.0)


def test_a_blank_before_the_argument_list_runs(solver: Solver, tmp_path: Path) -> None:
    """Xyce takes `f (x)`, which the manual's form does not write and the library refuses
    (discrepancies.md)."""
    for index, lines in enumerate(
        [".func f (x) {x*1k}\n.param r={f(1)}\n", ".param f (x)={x*1k} r={f(1)}\n"]
    ):
        assert _v2(solver, tmp_path / str(index), "{r}", lines) == pytest.approx(1.0)


@pytest.mark.parametrize(
    "lines",
    [
        ".func f(x) x*1k\n.param r={f(1)}\n",
        ".func f(x) {x} g(y) {y}\n.param r={f(1k)}\n",
        ".func f(x) {x*1k}\n.func f(x) {x*3k}\n.param r={f(1)}\n",
        ".global_param f(x)={x*1k}\n.param r={f(1)}\n",
        '.param s="abc" r=1k\n',
        ".param ,r=1k\n",
        ".param r=1k,,a=1\n",
        ".param b#=1 r=1k\n",
        ".func f() {1k}\n.param r={f()}\n",
    ],
    ids=[
        "bare-body",
        "two-functions",
        "repeated-function",
        "global-param-function",
        "string",
        "leading-comma",
        "two-commas",
        "hash-name",
        "no-arguments",
    ],
)
def test_xyce_stops_on(solver: Solver, tmp_path: Path, lines: str) -> None:
    """A `.FUNC` body must be braced or quoted, one `.FUNC` defines one function, a function
    may not be defined again, `.GLOBAL_PARAM` defines none, and `.PARAM` takes no strings, no
    leading or doubled comma and no `#` in a name (xm1-tasks 5.1 points 20 and 27). Xyce also
    stops on a call to a function of no arguments, which the manual's form allows
    (discrepancies.md)."""
    assert run(solver, tmp_path, _divider("{r}", lines)).returncode == 1


def test_global_param_is_top_level_only(solver: Solver, tmp_path: Path) -> None:
    """`.GLOBAL_PARAM` stops Xyce in a subcircuit body ([xyce-ref] §2.1.12 p46)."""
    text = (
        "body\n.subckt s a b\n.global_param q=1k\nR1 a b {q}\n.ends\nV1 1 0 2\nX1 1 0 s\n"
        ".op\n.end\n"
    )
    assert run(solver, tmp_path, text).returncode == 1
    top = ".global_param r=1k\n"
    assert _v2(solver, tmp_path / "top", "{r}", top) == pytest.approx(1.0)


@pytest.mark.parametrize(
    "lines",
    [
        ".param r=1k\n.param r=3k\n",
        ".global_param r=1k\n.global_param r=3k\n",
        ".global_param r=3k\n.param r=1k\n",
        ".param r=1k\n.global_param r=3k\n",
    ],
    ids=["param", "global-param", "global-then-param", "param-then-global"],
)
def test_the_first_definition_wins_and_param_beats_global_param(
    solver: Solver, tmp_path: Path, lines: str
) -> None:
    """A repeated `.PARAM` or `.GLOBAL_PARAM` takes the first value, silently in a default Xyce
    7.10 run (scoping.md S3), where the manual says the last (discrepancies.md); a `.PARAM` wins
    over a `.GLOBAL_PARAM` of the same name in either order (xm1-tasks 5.1 points 22 and 24)."""
    assert _v2(solver, tmp_path, "{r}", lines) == pytest.approx(1.0)


def test_a_body_param_is_shadowed_by_a_params_default(solver: Solver, tmp_path: Path) -> None:
    """In a subcircuit, a `.PARAM` that repeats a `PARAMS:` name loses to the default and to the
    instance's value (xm1-tasks 5.1 point 24)."""
    text = (
        "shadow\n.subckt s a b params: r=1k\n.param r=3k\nR1 a b {r}\n.ends\n"
        "V1 1 0 2\nR1 1 2 1k\nX1 2 0 s\n.op\n.end\n"
    )
    assert op(solver, tmp_path / "default", text)["v(2)"] == pytest.approx(1.0)
    instance = text.replace("X1 2 0 s", "X1 2 0 s params: r=1k").replace(
        "r=1k\n.param", "r=5k\n.param"
    )
    assert op(solver, tmp_path / "instance", instance)["v(2)"] == pytest.approx(1.0)


def test_a_bare_value_loses_its_blanks(solver: Solver, tmp_path: Path) -> None:
    """Xyce deletes every blank inside a bare `.PARAM` value, so `r=1 000` is 1000 and
    `a = 500 + 500` is 1000; the library refuses a blank in a bare value (decision X-D5,
    discrepancies.md)."""
    for index, lines in enumerate(
        [".param r=1 000\n", ".param r = 500 + 500\n", ".param r=max(1k, 0)\n"]
    ):
        assert _v2(solver, tmp_path / str(index), "{r}", lines) == pytest.approx(1.0)


@pytest.mark.parametrize("word", ["time", "freq", "vt", "temp", "gmin"])
def test_a_reserved_word_parameter_stops_xyce(solver: Solver, tmp_path: Path, word: str) -> None:
    """Five reserved words stop Xyce as a parameter name ([xyce-ref] §2.1.26 p121)."""
    assert run(solver, tmp_path, _divider("1k", f".param {word}=1\n")).returncode == 1


@pytest.mark.parametrize("word", ["hertz", "temper", "pi", "exp"])
def test_some_reserved_words_are_ignored(solver: Solver, tmp_path: Path, word: str) -> None:
    """`hertz`, `temper`, `pi` and `exp` as a parameter name are silently ignored: the line runs,
    which the library refuses (discrepancies.md; xm1-tasks 5.1 point 25)."""
    assert run(solver, tmp_path, _divider("1k", f".param {word}=1\n")).ok


def test_a_builtin_function_name_is_ignored(solver: Solver, tmp_path: Path) -> None:
    """A `.FUNC` of a built-in name is ignored: `abs` stays the built-in ([xyce-ref] §2.1.10 p42
    forbids the name; discrepancies.md)."""
    lines = ".func abs(x) {3k}\n.param r={abs(-1k)}\n"
    assert _v2(solver, tmp_path, "{r}", lines) == pytest.approx(1.0)


def test_pi_as_an_argument_is_ignored(solver: Solver, tmp_path: Path) -> None:
    """`pi` as a `.FUNC` argument stays the constant: `f(1)` is pi, not 1 ([xyce-ref] §2.1.10
    p42 forbids it; discrepancies.md)."""
    lines = ".func f(pi) {pi*1k}\n.param r={f(1)}\n"
    assert _v2(solver, tmp_path, "{r}", lines, r1="3.14159265k") == pytest.approx(1.0)


@pytest.mark.parametrize("expression", ["{2**3*125}", "{(1^0)*1k}", "{(1|0)*1k}", "{(1&1)*1k}"])
def test_expression_operators(solver: Solver, tmp_path: Path, expression: str) -> None:
    """`**` is the power and `^` a boolean XOR beside `|` and `&` ([xyce-ref] Table 2-32 p164;
    xm1-tasks 5.1 point 26)."""
    assert _v2(solver, tmp_path, expression, "") == pytest.approx(1.0)


def test_an_undefined_function_stops_xyce(solver: Solver, tmp_path: Path) -> None:
    """A call to a function that nothing defines stops Xyce, which is why the library reports it
    as it reports an undefined parameter (`UNRESOLVED_PARAM`; X-M1 B6)."""
    assert run(solver, tmp_path / "undefined", _divider("{f(1k)}", "")).returncode == 1
    defined = ".func f(x) {x}\n"
    assert run(solver, tmp_path / "defined", _divider("{f(1k)}", defined)).returncode == 0


# R1-F1 (scoping.md S14; decision 0034 item 17): TRUE and FALSE, found by probe.


def _library(text: str) -> tuple[DiagnosticCode, ...]:
    return tuple(d.code for d in Netlist.from_text(text, dialect=_XYCE).diagnostics)


@pytest.mark.parametrize(
    ("r2", "lines"),
    [
        ("{TRUE*1k}", ""),
        ("{True*1k}", ""),
        ("{(FALSE*2+1)*1k}", ""),
        ("'true*1k'", ""),
        ("{if(TRUE, 1k, 7k)}", ""),
        ("{(TRUE==1)*1k}", ""),
        ("{r}", ".param r=TRUE*1k\n"),
        ("{r}", ".param r={(1-false)*1k}\n"),
        ("{f(2)}", ".func f(true) {true*500}\n"),
        ("{f(500)}", ".func f(x) {x*(1+TRUE)}\n"),
        ("{true(2)}", ".func true(x) {x*500}\n"),
        ("{f(1,999)}", ".param f(a,false)={a+false}\n"),
    ],
    ids=[
        "true",
        "mixed-case",
        "false",
        "quoted",
        "if",
        "comparison",
        "bare-param",
        "braced-param",
        "masking-argument",
        "constant-in-a-body",
        "function-named-true",
        "param-function-argument",
    ],
)
def test_the_logical_constants_run(solver: Solver, tmp_path: Path, r2: str, lines: str) -> None:
    """`TRUE` is 1 and `FALSE` 0 in any case and in every expression, unless a function argument
    of the name masks it; a function may have the name. Neither manual names them; the library
    reads each without a finding."""
    text = _divider(r2, lines)
    assert _library(text) == ()
    assert _v2(solver, tmp_path, r2, lines) == pytest.approx(1.0)


@pytest.mark.parametrize(
    "lines",
    [
        ".param true=5\n",
        ".param FALSE=5\n",
        ".param a=1, true=5\n",
        ".global_param true=5\n",
        ".subckt s a params: false=5\nR1 a 0 1k\n.ends\nX1 1 s\n",
        ".subckt s a\n.param true=5\nR1 a 0 1k\n.ends\nX1 1 s\n",
    ],
    ids=["param", "param-upper", "param-next", "global-param", "default", "body-param"],
)
def test_defining_a_logical_constant_stops_xyce(solver: Solver, tmp_path: Path, lines: str) -> None:
    """Xyce stops on a parameter, a global parameter or a `PARAMS:` default of either name
    ("Illegal parameter name", "contains illegal character(s)"); the library refuses each."""
    text = _divider("1k", lines)
    with pytest.raises(ParseError, match="logical constant"):
        Netlist.from_text(text, dialect=_XYCE)
    assert run(solver, tmp_path, text).returncode == 1


@pytest.mark.parametrize(
    ("r2", "lines"),
    [
        ("{TRUEX*1k}", ""),
        ("{(true()+1)*1k}", ""),
        ("1k", ".step true list 1 2\n"),
    ],
    ids=["longer-name", "call", "step-target"],
)
def test_a_logical_constant_elsewhere_stops_with_the_warning(
    solver: Solver, tmp_path: Path, r2: str, lines: str
) -> None:
    """A longer name, a call of the name and a `.STEP` target stop Xyce ("not defined", "syntax
    error"); the library keeps its `UNRESOLVED_PARAM` warning."""
    text = _divider(r2, lines)
    assert _library(text) == (DiagnosticCode.UNRESOLVED_PARAM,)
    assert run(solver, tmp_path, text).returncode == 1


# The maintainer at R1, 2026-12-06 (scoping.md S14; decision 0034 item 17): an X line's
# instance parameter.

_SUB = ".subckt s a b params: p=1\nR1 a b {p*1k}\n.ends\n"


@pytest.mark.parametrize(
    "x_params",
    ["true=5", "PARAMS: true=5", "TRUE=5", "p=1 False=5", "params: p=1\n+ false=5"],
)
def test_a_logical_constant_as_an_instance_parameter_stops_xyce(
    solver: Solver, tmp_path: Path, x_params: str
) -> None:
    """Xyce stops on an X line's parameter named TRUE or FALSE, in any case, with or without
    `PARAMS:` ("Parameter name TRUE contains illegal character(s)"); the library refuses it."""
    text = _divider("1e12", f"{_SUB}X1 2 0 s {x_params}\n")
    with pytest.raises(ParseError, match="cannot be defined as a subcircuit instance parameter"):
        Netlist.from_text(text, dialect=_XYCE)
    assert run(solver, tmp_path, text).returncode == 1


@pytest.mark.parametrize("x_params", ["zz=5", "PARAMS: zz=5", "time=5", "truex=5", "p=1 false_=5"])
def test_another_instance_parameter_name_runs(
    solver: Solver, tmp_path: Path, x_params: str
) -> None:
    """A name the subcircuit does not define runs, a reserved word and a longer name too; the
    library reads each without a finding."""
    lines = f"{_SUB}X1 2 0 s {x_params}\n"
    assert _library(_divider("1e12", lines)) == ()
    assert _v2(solver, tmp_path, "1e12", lines) == pytest.approx(1.0, rel=1e-6)


@pytest.mark.parametrize(
    ("r2", "lines"),
    [("{1µ}", ""), ("{p}", ".param p={2µ}\n"), ("{1kfoo}", ""), ("'1µ'", "")],
    ids=["micro", "param-micro", "trailing-letters", "quoted-micro"],
)
def test_a_braced_value_xyce_cannot_read_loads_and_stops_xyce(
    solver: Solver, tmp_path: Path, r2: str, lines: str
) -> None:
    """X-M8 B3: inside braces or quotes the library reads no number (architecture §8), so `µ` and
    letters outside the expression reader's list load without a finding; Xyce stops, "syntax error
    in expression" (discrepancies.md, `reads/stops`, `library-limit`)."""
    text = _divider(r2, lines)
    assert Netlist.from_text(text, dialect=_XYCE).diagnostics == ()
    result = run(solver, tmp_path, text)
    assert result.returncode == 1, result.log
    assert "syntax error in expression" in result.log


# Nested braces and deep bare expressions (X-M8 B2; decision 0035 item 6). Each value is 1k.


@pytest.mark.parametrize(
    ("r2", "lines"),
    [
        ("{1k+{b}-1}", ".param b=1\n"),
        ("{p}", ".param b=1\n.param p={1k+{b}-1}\n"),
        ("r={1k+{b}-1}", ".param b=1\n"),
    ],
)
def test_nested_braces_run(solver: Solver, tmp_path: Path, r2: str, lines: str) -> None:
    """Xyce runs nested braces in a device value and in `.PARAM`, with the value of the braces
    without the inner pair, though the manual calls them an error ([xyce-ref] §2.3.12 p233); the
    library refuses them (discrepancies.md, `manual`)."""
    with pytest.raises(ParseError):
        Netlist.from_text(_divider(r2, lines), dialect=_XYCE)
    assert _v2(solver, tmp_path, r2, lines) == pytest.approx(1.0)


@pytest.mark.parametrize(
    ("r2", "lines"),
    [
        ("r=a*(1+(2*(3+(4))))", ".param a=1k/15\n"),
        ("{p}", ".param a=1k/15\n.param p=a*(1+(2*(3+(4))))\n"),
    ],
)
def test_a_bare_expression_four_parentheses_deep_runs(
    solver: Solver, tmp_path: Path, r2: str, lines: str
) -> None:
    """Xyce runs a bare expression nested four parentheses deep, as its braced form; the library
    reads three levels and refuses it with "write it in braces" (discrepancies.md,
    `library-limit`)."""
    with pytest.raises(ParseError, match="write it in braces"):
        Netlist.from_text(_divider(r2, lines), dialect=_XYCE)
    braced = r2.replace("r=", "r={") + "}" if r2.startswith("r=") else r2
    lines_braced = lines.replace("p=a*", "p={a*").replace("))))\n", "))))}\n")
    Netlist.from_text(_divider(braced, lines_braced), dialect=_XYCE)
    assert _v2(solver, tmp_path / "bare", r2, lines) == pytest.approx(1.0)
    assert _v2(solver, tmp_path / "braced", braced, lines_braced) == pytest.approx(1.0)
