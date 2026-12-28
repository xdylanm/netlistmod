# Editing a netlist

This guide's examples use ngspice; [LTspice](#ltspice) and [Xyce](#xyce) differ as noted at the end. `netlistmod.Netlist` edits values, parameters and directives in place and writes the netlist
back with a minimal diff, without changing its topology ([decision 0007](../decisions/0007-edit-lifecycle-and-edit-semantics.md)). Every edit method
returns a **new** netlist that has been re-parsed and verified; the original is unchanged. The
operations, the slots they edit and their errors are listed in
[edit-layer.md](../design/edit-layer.md). The examples below are executed by the test suite.

```python
>>> from netlistmod import Dialect, Netlist
>>> text = (
...     "amplifier\n"
...     "V1 in 0 DC 3\n"
...     "R1 in out 10k ; top\n"
...     "R22 out 0 1k\n"
...     ".tran 1u 5u\n"
...     ".end\n"
... )
>>> netlist = Netlist.from_text(text, dialect=Dialect.NGSPICE)

```

## Set a value

```python
>>> edited = netlist.set_value("R22", "2.2k")
>>> print(edited.text, end="")
amplifier
V1 in 0 DC 3
R1 in out 10k ; top
R22 out 0 2.2k
.tran 1u 5u
.end
>>> netlist.element("R22").value.text  # the original netlist is unchanged
'1k'

```

The value is written as given into exactly the value's span: blanks, comments and the rest of
the line stay as they were. Text that would not land as one value is rejected:

```python
>>> netlist.set_value("R22", "1k rmod")
Traceback (most recent call last):
...
netlistmod.errors.EditError: set_value R22: `1k rmod` does not re-parse as a value; the text would change more than the intended slot

```

## Edit a source's function, DC and AC parts separately

A V or I line has three separate parts, and each operation changes only its own. `set_stimulus`
replaces the function, or adds one after the DC and AC parts. `set_dc` and `set_ac` edit those
parts, and they stay when the function changes.

```python
>>> from netlistmod import Dialect, Netlist
>>> source = Netlist.from_text(
...     "t\nV1 a 0 DC 2 AC 1 SIN(0 1 1k)\nR1 a 0 1k\n.end\n", dialect=Dialect.NGSPICE
... )
>>> print(source.set_stimulus("V1", "PULSE(0 5 1u)").text, end="")
t
V1 a 0 DC 2 AC 1 PULSE(0 5 1u)
R1 a 0 1k
.end
>>> print(source.set_dc("V1", "3").set_ac("V1", "2").text, end="")
t
V1 a 0 DC 3 AC 2 SIN(0 1 1k)
R1 a 0 1k
.end

```

`set_stimulus_arg` sets one argument by 0-based position, or by a name the line writes as
`name=value`, such as a PWL's `td`. A position one past the end appends, and a further one is an
`EditError`, because the library does not invent the arguments between. Argument counts are not
checked: that is the solver's job. `remove_stimulus` removes the function and keeps the rest.

```python
>>> print(source.set_stimulus_arg("V1", 1, "5").set_stimulus_arg("V1", 3, "1u").text, end="")
t
V1 a 0 DC 2 AC 1 SIN(0 5 1k 1u)
R1 a 0 1k
.end
>>> print(source.remove_stimulus("V1").text, end="")
t
V1 a 0 DC 2 AC 1
R1 a 0 1k
.end

```

`set_value` on a V or I line replaces its DC value, as `set_dc` does, but it is an `EditError`
on a line without one, where `set_dc` adds it. `remove_param` takes out a named parameter of the
line, such as an ngspice port's `z0=` or LTspice's `Rser=`:

```python
>>> port = Netlist.from_text(
...     "t\nV1 a 0 DC 2 portnum=1 z0=50\nI1 a 0 1m\nR1 a 0 1k\n.end\n", dialect=Dialect.NGSPICE
... )
>>> edited = port.set_value("V1", "3").set_value("I1", "2m").remove_param("V1", "z0")
>>> print(edited.text, end="")
t
V1 a 0 DC 3 portnum=1
I1 a 0 2m
R1 a 0 1k
.end

```

## Set a coupling

A K line's coupling value is set with `set_coupling`; `set_value` on a K line is an `EditError`
that points to it. The inductors it couples are topology.

```python
>>> coupled = Netlist.from_text(
...     "t\nV1 a 0 AC 1\nL1 a 0 1u\nL2 b 0 1u\nR1 b 0 50\nK1 L1 L2 0.9\n.ac dec 10 1k 1meg\n.end\n",
...     dialect=Dialect.NGSPICE,
... )
>>> print(coupled.set_coupling("K1", "0.95").text.splitlines()[5])
K1 L1 L2 0.95
>>> coupled.set_value("K1", "0.95")
Traceback (most recent call last):
...
netlistmod.errors.EditError: `K1` is a coupling; use set_coupling to set its value

```

## Replace a value with a formula and add the `.param`

`set_formula(designator, text)` writes `{text}`. `params.set` replaces the value of an existing parameter,
or adds a `.param` line after the last one (after the title when there is none). A batch makes
both edits one plan with one verification; if any operation fails, nothing is applied.

```python
>>> with netlist.batch() as batch:
...     batch.set_formula("R1", "Rx")
...     batch.params.set("Rx", "22k")
>>> edited = batch.result
>>> print(edited.text, end="")
amplifier
.param Rx=22k
V1 in 0 DC 3
R1 in out {Rx} ; top
R22 out 0 1k
.tran 1u 5u
.end
>>> [reference.name for reference in edited.references_to_param("rx")]
['Rx']
>>> print(edited.params.set("Rx", "47k").text.splitlines()[1])
.param Rx=47k

```

## Set up an analysis

`directives.set` replaces the one `.tran`, `.ac`, `.dc`, `.op` or `.temp` line of that kind, or
adds one before `.end`. `directives.add` is different: it writes the line it is given even if one of
its kind exists, because ngspice runs two `.ac` or `.dc` lines and gives a plot for each. LTspice stops
on a second analysis, and the library does not check for that. Repeatable directives (`.options`, `.save`, `.ic`, …) are added,
replaced or removed explicitly: `directives.replace` writes a new line in place of a given one.

```python
>>> from netlistmod import Placement, TranDirective
>>> edited = netlist.directives.set(".tran 1u 10m").directives.add(".save v(out)")
>>> print(edited.text, end="")
amplifier
V1 in 0 DC 3
R1 in out 10k ; top
R22 out 0 1k
.tran 1u 10m
.save v(out)
.end
>>> tran = edited.lines.find(TranDirective)
>>> print(edited.directives.replace(tran, ".tran 1u 20m").text.splitlines()[4])
.tran 1u 20m
>>> print(edited.directives.remove(tran).directives.set(".op").text, end="")
amplifier
V1 in 0 DC 3
R1 in out 10k ; top
R22 out 0 1k
.save v(out)
.op
.end

```

An inserted line takes the line ending of the line before it, so a CRLF file gets CRLF lines.
`directives.add` writes before `.end` by default (`Placement.BEFORE_END`), or at the end of a
[non-strict](./non-strict.md) netlist that has no `.end`; another place is
passed as the keyword `placement=`, as for `add_include` and `params.set`. A placement can also
be `Placement.AFTER_TITLE`, `Placement.AFTER_LAST_PARAM` or relative to a line: `Placement.before(line)` / `Placement.after(line)`, where `line` comes from the netlist
being edited. In a [library file](./library-files.md) `AFTER_TITLE` is the start of the file.
The [sections of a library](./library-files.md#sections) are edited through `library.section(name)`.

## Sweep a parameter across runs

Each run is a separate single-shot netlist; the library never launches a simulator.

```python
>>> import tempfile
>>> from pathlib import Path
>>> base = netlist.set_formula("R22", "rbot")
>>> folder = Path(tempfile.mkdtemp())
>>> for index, value in enumerate(["1k", "2.2k", "4.7k"]):
...     base.params.set("rbot", value).save(folder / f"run{index}.cir")
>>> print((folder / "run1.cir").read_text().splitlines()[1])
.param rbot=2.2k

```

## Add a test harness

Sources, loads and probes are prepared in a separate file by a harness tool; the netlist only
gains an `.include` of it ([architecture §7.9](../architecture.md#79-test-harnesses)). The path is written as given and never read.
ngspice resolves a relative path from the netlist file's folder, not from the working
directory (validated on ngspice 47).

```python
>>> print(netlist.add_include("harness.cir").text.splitlines()[1])
.include "harness.cir"

```

## Edit inside a subcircuit

An element of a definition is addressed by its scope. Editing a definition changes every
instance, so it needs `in_definition=True`; one instance is changed with a parameter override
on its `X` line.

```python
>>> amp = Netlist.from_text(
...     "t\nX1 in out amp\nX2 out o2 amp\n.subckt amp a b g=1\nR1 a b {g*1k}\n.ends\n.end\n",
...     dialect=Dialect.NGSPICE,
... )
>>> amp.set_value("R1", "5k", scope=("amp",))
Traceback (most recent call last):
...
netlistmod.errors.EditError: scope ('amp',) edits the definition of subcircuit `amp`, which changes every instance of it; pass in_definition=True to confirm, or use set_instance_param on an X line to change one instance
>>> print(amp.set_value("R1", "5k", scope=("amp",), in_definition=True).text.splitlines()[4])
R1 a b 5k
>>> print(amp.set_instance_param("X2", "g", "3").text.splitlines()[2])
X2 out o2 amp g=3

```

## Switch a resistor to its semiconductor model

ngspice uses a given value over the model's geometry, so the switch adds the model and its
`l`/`w`, then removes the value.

```python
>>> div = Netlist.from_text(
...     "t\nV1 in 0 DC 3\nR1 in out 1k\nR2 out 0 1k\n.model rmod r rsh=100\n.op\n.end\n",
...     dialect=Dialect.NGSPICE,
... )
>>> with div.batch() as batch:
...     batch.set_model("R2", "rmod")
...     batch.set_param("R2", "l", "20u")
...     batch.set_param("R2", "w", "1u")
>>> print(batch.result.text.splitlines()[3])
R2 out 0 rmod 1k l=20u w=1u
>>> print(batch.result.remove_value("R2").text.splitlines()[3])
R2 out 0 rmod l=20u w=1u

```

The model goes right after the nodes, before the value: the only order ngspice runs on a C or L, and
on an R whose value is a formula. A model name that starts with a digit, such as `2N2222`, goes after
an R's plain number, the only place ngspice uses it, with the warning
[`DIGIT_LEADING_MODEL`](./errors.md#digit_leading_model).

```python
>>> rc = Netlist.from_text(
...     "t\nR1 in out 1k\nC1 out 0 1n m=2\n.model cmod c cj=1u\n.end\n", dialect=Dialect.NGSPICE
... )
>>> rc = rc.set_model("C1", "cmod")
>>> print(rc.text.splitlines()[2])
C1 out 0 cmod 1n m=2
>>> print(rc.remove_value("C1").text.splitlines()[2])
C1 out 0 cmod m=2

```

`remove_model` takes the model out of an R, C or L line that has a value or a charge, the inverse of
`set_model` adding one ([decision 0038](../decisions/0038-ngspice-model-beside-the-charge.md)). On a
plain line the model's parameters no longer apply. ngspice ignores a model beside a C's charge `q=`,
with the warning [`MODEL_IGNORED`](./errors.md#model_ignored), so there it changes nothing. `l=` and
`w=` stay, unused without a model; `remove_param` removes them.

```python
>>> charge = Netlist.from_text(
...     "t\nV1 a 0 1\nC1 a 0 cmod q={1p*V(a)}\n.model cmod c\n.end\n", dialect=Dialect.NGSPICE
... )
>>> print(charge.remove_model("C1").text.splitlines()[2])
C1 a 0 q={1p*V(a)}

```

`set_model_param` also fills empty parentheses: `.model dz d()` becomes `.model dz d(n=1.5)`.

## Edit a transistor

`set_model` checks the new model's type against the letter (an NPN or PNP for Q), and
`set_param` writes `area` where the dialect writes it: positionally for J and Z, as `area=` on
an ngspice Q ([decision 0014](../decisions/0014-transistors.md)).

```python
>>> amp = Netlist.from_text(
...     "t\nV1 c 0 5\nV2 b 0 0.7\nQ1 c b 0 qn\nJ1 c b 0 jn\n"
...     ".model qn NPN\n.model qp PNP\n.model jn NJF\n.op\n.end\n",
...     dialect=Dialect.NGSPICE,
... )
>>> with amp.batch() as batch:
...     batch.set_model("Q1", "qp")
...     batch.set_param("Q1", "area", "2")
...     batch.set_param("J1", "area", "3")
...     batch.set_model_param("jn", "beta", "2m")
>>> print("\n".join(batch.result.text.splitlines()[3:7]))
Q1 c b 0 qp area=2
J1 c b 0 jn 3
.model qn NPN
.model qp PNP
>>> amp.set_model("Q1", "jn")
Traceback (most recent call last):
  ...
netlistmod.errors.EditError: model `jn` has type `NJF`, but `Q1` takes a model of type `NPN`, `PNP`

```

The new model must be defined where the element can see it. A model that is defined in an
`.include` or `.lib` file, which the library does not read, or that is added later, is set with
`set_model(..., allow_external=True)`, without a type check; the result has
`UNRESOLVED_MODEL`. In a [non-strict](./non-strict.md) netlist such a model is accepted without
`allow_external`, unless `allow_external=False` is passed.

```python
>>> external = Netlist.from_text(
...     "t\n.include models.lib\nV1 a 0 1\nD1 a 0 d1\n.end\n", dialect=Dialect.NGSPICE
... )
>>> print(external.set_model("D1", "d2", allow_external=True).text.splitlines()[3])
D1 a 0 d2

```

## Edit a dependent source or a switch

The gain of E, F, G and H is the value, and `set_switch_state` sets or removes a switch's
initial state ([decision 0015](../decisions/0015-controlled-sources.md)). A control node or a
controlling source cannot be edited: any change to one is a `TopologyViolation`.

```python
>>> amp = Netlist.from_text(
...     "t\nV1 in 0 2\nVs in a 0\nR1 a 0 1k\nH1 out 0 Vs 1k\nR2 out 0 1k\n"
...     ".model sm SW\nS1 out 0 a 0 sm\n.op\n.end\n",
...     dialect=Dialect.NGSPICE,
... )
>>> with amp.batch() as batch:
...     batch.set_value("H1", "2k")
...     batch.set_switch_state("S1", "off")
>>> print("\n".join(line for line in batch.result.text.splitlines() if line[:2] in ("H1", "S1")))
H1 out 0 Vs 2k
S1 out 0 a 0 sm off

```

## Edit a behavioural expression

`set_expression` replaces the text of an expression and keeps its delimiters: braces, quotes
or none ([decision 0016](../decisions/0016-behavioral-expressions.md)). It works on B, the
expression forms of E, F, G and H, a capacitor's charge, an inductor's flux and an R, C or L
formula value. The quantity (`V=`, `I=`) and the form (`vol=`, `value`) cannot be changed, and
the trailing parameters use `set_param`. On an LTspice B line with `laplace=`, a new parameter
goes before `laplace=` (`V=2*V(vs) ic=1 laplace=…`), and `window=`, `nfft=` and `mtol=` after
it. What the expression reads is not topology, so the
signature does not change.

```python
>>> behavioural = Netlist.from_text(
...     "t\nV1 in 0 1\nR1 in 0 1k\nB1 out 0 V = 2 * v(in) tc1=0\nR2 out 0 1k\n.op\n.end\n",
...     dialect=Dialect.NGSPICE,
... )
>>> edited = behavioural.set_expression("B1", "3 * v(in)").set_param("B1", "tc1", "1m")
>>> print(next(line for line in edited.text.splitlines() if line.startswith("B1")))
B1 out 0 V = 3 * v(in) tc1=1m
>>> [(read.kind, read.name) for read in edited.expression_reads("B1")]
[('node', 'in')]

```

## Edit a table or a polynomial

`set_table` replaces the points of an ngspice `TABLE`, `FREQ` or gate, or of an LTspice `table=`,
and `set_poly_coefficients` replaces the coefficients of a `POLY`
([decision 0017](../decisions/0017-tables-polynomials-and-transfer-functions.md)). The number of
points or coefficients may change; the dimension, the control nodes and the controlling sources
are topology, so a change to one is a `TopologyViolation`. The expression of a `TABLE` or `FREQ`
and a `Laplace=` formula use `set_expression`.

```python
>>> from netlistmod import EditError
>>> nonlinear = Netlist.from_text(
...     "t\nV1 in 0 2\nR1 in vx 1k\nR2 vx 0 2k\nR3 a 0 1k\nR4 b 0 1k\n"
...     "E1 a 0 TABLE {v(vx)} = (0,0) (2,4)\nE2 b 0 POLY(1) vx 0 0 2\n.op\n.end\n",
...     dialect=Dialect.NGSPICE,
... )
>>> edited = nonlinear.set_table("E1", [("0", "0"), ("1", "1"), ("2", "5")])
>>> edited = edited.set_poly_coefficients("E2", ["0", "3", "4"])
>>> print("\n".join(line for line in edited.text.splitlines() if line.startswith("E")))
E1 a 0 TABLE {v(vx)} = (0,0) (1,1) (2,5)
E2 b 0 POLY(1) vx 0 0 3 4
>>> edited.signature() == nonlinear.signature()
True
>>> try:
...     nonlinear.set_poly_coefficients("E2", ["1"])
... except EditError as error:
...     print(error)
a POLY line takes at least 2 coefficients on ngspice; `E2` was given 1

```

## Edit a transmission line

`set_param` sets a line's parameters, `set_model` its model, and `remove_param` and
`remove_model_param` take a parameter out ([decision 0019](../decisions/0019-transmission-lines.md)).
A T keeps the spelling of its impedance, and its length form is switched in one batch:

```python
>>> from netlistmod import Dialect, Netlist
>>> line = Netlist.from_text(
...     "t\nT1 a 0 b 0 Zo=50 TD=1n\nR1 b 0 50\n.end\n", dialect=Dialect.NGSPICE
... )
>>> print(line.set_param("T1", "z0", "75").text.splitlines()[1])
T1 a 0 b 0 Zo=75 TD=1n
>>> with line.batch() as batch:
...     batch.set_param("T1", "f", "100meg")
...     batch.set_param("T1", "nl", "0.1")
...     batch.remove_param("T1", "td")
>>> print(batch.result.text.splitlines()[1])
T1 a 0 b 0 Zo=50 f=100meg nl=0.1

```

A CPL matrix is set as a whole list, and `remove_model_param` takes a parameter out of a `.model`:

```python
>>> cpl_text = (
...     "t\nP1 a1 a2 0 b1 b2 0 pmod\n.model pmod cpl length=1\n+R=1 0 1\n+L=50n 5n 50n\n"
...     "+G=0 0 0\n+C=20p -2p 20p\n.model lm ltra(r=10 l=50n c=20p len=1)\n.end\n"
... )
>>> cpl = Netlist.from_text(cpl_text, dialect=Dialect.NGSPICE)
>>> print(cpl.set_model_param("pmod", "L", "60n 6n 60n").text.splitlines()[4])
+L=60n 6n 60n
>>> print(cpl.remove_model_param("lm", "r").text.splitlines()[7])
.model lm ltra(l=50n c=20p len=1)

```

A CPL matrix over `+` lines may hold a comment at a line's end. Then `set_model_param` with as
many values replaces each value in place, so the comment stays; a different count, and
`remove_model_param` of that matrix, are an `EditError` that names the comment, and the line is
edited by hand, as for `set_table`:

```python
>>> commented = Netlist.from_text(
...     "t\nP1 a1 a2 0 b1 b2 0 pmod\n.model pmod cpl length=1\n+R=10 0 ; coupling\n+10\n"
...     "+L=50n 5n 50n\n+G=0 0 0\n+C=20p -2p 20p\n.end\n",
...     dialect=Dialect.NGSPICE,
... )
>>> print(commented.set_model_param("pmod", "R", "20 0 20").text.splitlines()[3:5])
['+R=20 0 ; coupling', '+20']

```

A removal never touches a comment: a field that is alone on its `+` line goes with the line
break before it, so a comment after it moves to the end of the line before
(`R1 a 0 1k` / `+ m=2 ; note` becomes `R1 a 0 1k ; note`). On LTspice, which stops on a
statement whose last `+` line holds only a comment, a removal that would leave one joins its
comments to the end of the last line with a field instead (`V1 a 0 ; c` / `+ SIN(0 1) ; d`
loses its function as `V1 a 0 ; c ; d`); ngspice keeps `+ ; d`. A removal that leaves a line
without what it needs (a T's `Z0=`, a U's `l=`) is refused by the verification.

Comment and blank lines between `+` lines stay where they are, and a removal takes a comma that
would be left beside the parameter. An edit that would replace a bare expression with a comment
inside it (`set_expression`) is an `EditError` that names the comment. On a `.model`,
`remove_model_param` also removes the LTspice flag `noiseless` (see [non-strict
mode](./non-strict.md)). Nodes, P's
line count and an O line's (absent) parameters are not editable.

## Edit a code model, an OSDI device or an analyzer

A code model's values are on its `.model` line: `set_model_param` replaces a vector whole, and
sets `TRUE`, `FALSE` and a quoted string as written. An N line's instance parameters, an LTspice
A line's and an `@` line's are set with `set_param`; an `@` list is replaced whole
([decision 0020](../decisions/0020-special-and-mixed-signal-devices.md)).

```python
>>> code = Netlist.from_text(
...     "t\nV1 in 0 1\na1 [in in] out sum\nN1 out 0 rmod w=1u\n"
...     ".model sum summer(in_gain=[1 1] fraction=FALSE)\n.model rmod r2_cmc\n.end\n",
...     dialect=Dialect.NGSPICE,
... )
>>> edited = code.set_model_param("sum", "in_gain", "[2 0.5]").set_param("N1", "l", "20u")
>>> print(edited.text.splitlines()[4])
.model sum summer(in_gain=[2 0.5] fraction=FALSE)
>>> print(edited.text.splitlines()[3])
N1 out 0 rmod w=1u l=20u
>>> lt = Netlist.from_text(
...     "t\n@1 in q fstart=1k fend=10k flist=1k 2k\n.end\n", dialect=Dialect.LTSPICE
... )
>>> lt = lt.set_param("@1", "flist", "1k 2k 5k").set_param("@1", "fend", "20k")
>>> print(lt.text.splitlines()[1])
@1 in q fstart=1k fend=20k flist=1k 2k 5k

```

An A line's ports and its `%vnam` source are topology, and are not editable. `set_param` on an
ngspice A line is an `EditError` that points to `set_model_param`; an LTspice A line's function
and an analyzer's `zm` flag are not editable (edit the line by hand); and a probe (`&`) takes no
parameters. A code-model vector with a comment inside it over `+` lines is set value for value
when the new vector has as many values, and is otherwise refused; an `@` list with a comment
inside it is refused. Either way the comment is never lost.

## Continued lines, blocks and includes

Text over several physical lines is passed as a list; the lines are joined with the file's
line ending. A `.control`, `.if` or `.lib` block, or an `.include`/`.lib` statement, is added, replaced
or removed whole; its contents are never edited, and what it brings in is not verified.

```python
>>> lib = Netlist.from_text(
...     "t\n.include old.lib\nX1 in out amp\n.tran 1u 5u\n.end\n", dialect=Dialect.NGSPICE
... )
>>> from netlistmod import OpaqueStatement
>>> swapped = lib.directives.remove(lib.lines.find(OpaqueStatement)).add_include("new.lib")
>>> with swapped.batch() as batch:
...     batch.directives.set([".tran 1u 10m", "+ 0 1u"])
...     batch.directives.add([".control", "run", ".endc"])
>>> print(batch.result.text, end="")
t
.include "new.lib"
X1 in out amp
.tran 1u 10m
+ 0 1u
.control
run
.endc
.end

```

## What cannot be edited

Topology has no setter. Where an API could be misused it raises `TopologyError`, and a plan
that changes the topology anyway raises `TopologyViolation`; nothing is returned or written.

```python
>>> netlist.directives.add("R9 out 0 1k")
Traceback (most recent call last):
...
netlistmod.errors.TopologyError: directives.add: `R9 out 0 1k` is a resistor line (an element), which is topology; only directives and whole opaque items can be added or replaced
>>> from netlistmod import Edit
>>> node = netlist.element("R22").nodes[0]
>>> netlist.apply([Edit(node.span, "mid")])
Traceback (most recent call last):
...
netlistmod.errors.TopologyViolation: the edit changes the topology at signature entry 2: expected ('element', (), 'R22', 'Resistor', ('out', '0')), found ('element', (), 'R22', 'Resistor', ('mid', '0')); nothing was written

```

`directives` does not touch `.param` and `.model` lines, which have their own operations:

```python
>>> netlist.directives.add(".model dm D")
Traceback (most recent call last):
...
netlistmod.errors.EditError: directives.add: `.model dm D` is a `.model` line, not a directive; use add_model_statement

```

## Remove parameters, add and remove models

`remove_param_statement` removes a `.param` assignment, and the whole line when nothing else is
on it. `add_model_statement` writes one `.model` line, after the last `.model` of the scope or
before its `.end`, and `remove_model_statement` removes one with its `+` lines. `remove_param`
also removes an X line's instance parameter. What still refers to a removed name is reported, not
refused. In a batch, removing neighbouring parameters separated by a comma can be refused; use
separate calls.

```python
>>> parts = Netlist.from_text(
...     "t\nD1 a 0 d1\n.param rx=1k ry=2k\n.model d1 D(is=1e-14)\n.end\n",
...     dialect=Dialect.NGSPICE,
... )
>>> edited = parts.remove_param_statement("rx")
>>> edited = edited.add_model_statement("d2", "D", {"is": "1e-12", "n": "1.5"})
>>> edited = edited.set_model("D1", "d2").remove_model_statement("d1")
>>> print(edited.text, end="")
t
D1 a 0 d2
.param ry=2k
.model d2 D(is=1e-12 n=1.5)
.end
>>> [d.code.value for d in edited.remove_model_statement("d2").diagnostics]
['UNRESOLVED_MODEL']

```

In a `batch()` each operation sees the netlist the batch was opened on, so a model added in the
batch is set with `allow_external=True`, and a name is removed and added again in separate calls.

```python
>>> call = Netlist.from_text(
...     "t\nV1 a 0 1\nX1 a 0 s p=3k\n.subckt s x y\nR1 x y {p}\n.ends\n.end\n",
...     dialect=Dialect.LTSPICE,
... )
>>> without = call.remove_param("X1", "p")
>>> print(without.text.splitlines()[2])
X1 a 0 s
>>> [d.code.value for d in without.diagnostics]
['MISSING_INSTANCE_PARAM', 'UNRESOLVED_PARAM']

```

## Verification

`apply` applies a hand-built plan of `Edit`s with the same verification as every edit: it
splices the plan, re-parses the text and checks the slots and the topology. It is the only way a
plan reaches a netlist. `verify()` checks the current text again: it re-parses it and compares
its signature with `baseline`, the signature of the original load.

```python
>>> value = netlist.element("R22").value
>>> edited = netlist.apply([Edit(value.span, "3k")])
>>> edited.text.splitlines()[3]
'R22 out 0 3k'
>>> edited.verify()
>>> edited.baseline == netlist.signature()
True

```

## Save

`save(path)` verifies again and writes atomically in the original encoding, BOM and line
endings; without a path it writes back to the file the netlist was loaded from, its `path`
(`None` for a netlist made from text). An unedited
netlist saves its original bytes. Text that the original encoding cannot hold raises
`EncodingError` before anything is written.

```python
>>> path = folder / "amplifier.cir"
>>> _ = path.write_bytes(text.replace("\n", "\r\n").encode("cp1252"))
>>> loaded = Netlist.load(path, dialect=Dialect.NGSPICE)
>>> loaded.path == path, netlist.path
(True, None)
>>> loaded.set_value("R22", "2.2k").save()
>>> path.read_bytes().splitlines()[3]
b'R22 out 0 2.2k'
>>> b"\r\n" in path.read_bytes()
True
>>> import shutil
>>> shutil.rmtree(folder)

```

## LTspice

Conventions, verification and `save()` are the same, and the examples above that use forms both dialects read work unchanged. Some operations go further or are refused ([decision 0009](../decisions/0009-ltspice-dialect.md) item 17):

```python
>>> lt = Netlist.from_text(
...     "t\nV1 a 0 3\nD1 a 0 dm 2 off\nR1 a 0 1k\n.model dm D\n.step param x 1 2 1\n.end\n",
...     dialect=Dialect.LTSPICE,
... )
>>> lt = lt.set_param("V1", "Rser", "1").set_param("D1", "area", "4").set_param("D1", "off", "1")
>>> lt = lt.directives.set(".step param x 1 9 1")
>>> print(lt.text, end="")
t
V1 a 0 3 Rser=1
D1 a 0 dm 4 off=1
R1 a 0 1k
.model dm D
.step param x 1 9 1
.end
>>> lt.set_model("R1", "rm")
Traceback (most recent call last):
...
netlistmod.errors.EditError: `R1` takes no model: LTspice has no R, C or L model

```

`directives.set` upserts a `.step` by its swept quantity, so a nested `.step` of another quantity adds a line.

## Xyce

Conventions, verification and `save()` are the same. The forms are Xyce's, so some operations
write differently or are refused (decisions [0027](../decisions/0027-xyce-structure-names-and-values.md)
item 9 and [0030](../decisions/0030-xyce-stimulus-and-port.md) to
[0034](../decisions/0034-xyce-digital-devices-and-exclusions.md)):

```python
>>> xy = Netlist.from_text(
...     "t\n.model rm R (R=1)\n.model qm NPN\nR1 a 0 1k\nQ1 c b 0 qm\nR2 c 0 1\nR3 b 0 1\n"
...     ".STEP R1 1k 2k 1k\n.op\n.end\n",
...     dialect=Dialect.XYCE,
... )
>>> xy = xy.set_model("R1", "rm").set_param("Q1", "area", "2")
>>> xy = xy.directives.set(".STEP R1:R 1k 3k 1k")
>>> print(xy.text, end="")
t
.model rm R (R=1)
.model qm NPN
R1 a 0 rm 1k
Q1 c b 0 qm area=2
R2 c 0 1
R3 b 0 1
.STEP R1:R 1k 3k 1k
.op
.end

```

- **`set_model`** puts an added model right after the nodes, before the value, and checks
  Xyce's types (O `LTRA`, U `DIG`, YTRANSLINE `TRANSLINE`, YLIN `LIN`, YMEMRISTOR `MEMRISTOR`, S
  and W `VSWITCH`, `ISWITCH` or `SWITCH`); YDELAY and YACC have no model. An M may name a set of
  binned models.
- **`set_value`** on a P (port) line replaces its DC value; T, O, U and the Y devices have no
  value slot.
- **`set_param`** adds a missing area of Q, J or Z as `area=` (a written positional area is
  replaced), and D's in the positional slot; M has no area. The linear E, F and H, S and W take
  no parameter. A T takes only `Z0=`, `TD=`, `F=` and `NL=`: switch between `TD=` and `F=` in one
  `batch()`. A U's `IC1=`, `IC2=` and `IC=` are replaced or removed whole. A Y device or a U is
  named by its `!` designator.
- **`set_stimulus_arg`** adds a missing named argument only to PWL (`TD=`, `R=`) and PAT (`R=`);
  the other functions take theirs by position. A P line takes the source methods too.
- **`set_expression`** also edits an S's `CONTROL=`; a bare expression there takes no blank.
  `set_table` edits an E or G `TABLE`, and `set_poly_coefficients` keeps at least one
  coefficient.
- **`set_model_param`** takes a file's path or `TRUE`/`FALSE` where the model has one; pass a path
  with a blank in double quotes.
- **`params.set`** writes a bare expression without blanks as given, and replaces the first
  definition of a repeated parameter, the one Xyce uses.
- **`directives.set`** upserts a `.STEP` by its swept quantity (`R1` and `R1:R` are one), at the
  top level. A `.PREPROCESS` line is topology and cannot be added, replaced or removed.
