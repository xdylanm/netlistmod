# Errors and diagnostics

The library reports problems in two ways. An **exception** means the requested parse or edit did not happen, and nothing was written. A **diagnostic** is a finding about a netlist that did load; it is data and is never raised. This page covers the three dialects, and the examples are executed by the test suite. The rules are in [architecture §17](../architecture.md#17-errors-and-diagnostics).

```python
>>> from pathlib import Path
>>> from tempfile import TemporaryDirectory
>>> from netlistmod import Dialect, Netlist, SourceText, parse
>>> def report(text, dialect=Dialect.NGSPICE, **options):
...     for d in Netlist.from_text(text, dialect=dialect, **options).diagnostics:
...         print(d.line, d.column, d.code.value, d.severity)

```

## Exceptions

All of these derive from `SpiceNetlistError`, so one `except` can catch them.

### `SpiceNetlistError`

The base class. It is never raised itself.

```python
>>> from netlistmod import EditError, SpiceNetlistError
>>> issubclass(EditError, SpiceNetlistError)
True

```

### `ParseError`

The text does not match the dialect's grammar. The library does not guess: it stops at the first error. `line` and `column` are 1-based, `excerpt` shows the line with a caret, and `expected` names what would have been valid there.

```python
>>> from netlistmod import ParseError
>>> try:
...     parse(SourceText("title\nR1 a 0 1k\n"), Dialect.NGSPICE)
... except ParseError as error:
...     print(error.line, error.column)
2 11

```

Two of the refusals are forms that [`strict=False`](./non-strict.md) reads, and their messages say so: a netlist without `.end`, and a source function without parentheses (except LTspice's `PWL`, whose message only asks for the parentheses).

```python
>>> try:
...     parse(SourceText("title\nR1 a 0 1k\n"), Dialect.NGSPICE)
... except ParseError as error:
...     print(error.reason)
the netlist must end with `.end`, which is missing; strict=False reads it without, and Library loads a library file
>>> try:
...     parse(SourceText("title\nV1 a 0 SIN 0 1 1k\n.end\n"), Dialect.NGSPICE)
... except ParseError as error:
...     print(error.column, error.reason)
12 the arguments of `SIN` go in parentheses; strict=False also reads them without, at the end of the line

```

`reason` adds a sentence where the library can say more. A line that ends before its fields do says so, and `expected` then leaves out separators and comments, which would not help. Text after `.end` is told that the netlist ends there. Some forms that a solver runs and the library refuses on purpose name the form to write instead, such as a positional area on an ngspice Q ([decision 0014](../decisions/0014-transistors.md) item 5) or `gain=` on a dependent source ([decision 0015](../decisions/0015-controlled-sources.md) item 6).

```python
>>> try:
...     parse(SourceText("title\nQ1 c b e qm 2\n.end\n"), Dialect.NGSPICE)
... except ParseError as error:
...     print(error.column, error.reason)
13 `2` after the model is a positional area, and an ngspice Q writes its area as `area=2`
>>> try:
...     parse(SourceText("title\nE1 out 0 in 0 gain=2\n.end\n"), Dialect.NGSPICE)
... except ParseError as error:
...     print(error.column, error.reason)
15 `gain=` is not a form of the ngspice manual §4.2: write the gain positionally, as the value after the nodes (`E1 out 0 in 0 2`) or after the controlling source (`F1 out 0 Vs 2`)
>>> try:
...     parse(SourceText("title\nR1 a 0\n.end\n"), Dialect.NGSPICE)
... except ParseError as error:
...     print(error.reason)
this line ends too early
>>> try:
...     parse(SourceText("title\n.end\nR1 a 0 1k\n"), Dialect.NGSPICE)
... except ParseError as error:
...     print(error.reason)
the netlist ends at `.end`: only blank lines may follow it
>>> try:
...     parse(SourceText("title\n.model x BUF(Vhigh=5)\n.end\n"), Dialect.LTSPICE)
... except ParseError as error:
...     print(error.line, error.column, error.reason)
2 10 `BUF` is a special function, not a model type: LTspice stops on this `.model` line ("Expected model definition"); an A line names its function itself, `A1 ... BUF Vhigh=5`

```

On xyce the dot-commands are a closed list, and some habits of the other dialects are refused with a hint: `$` and `//` do not begin a comment there.

```python
>>> try:
...     parse(SourceText("title\n.tf v(a) V1\n.end\n"), Dialect.XYCE)
... except ParseError as error:
...     print(error.line, error.column, error.reason)
2 1 `.tf` is not an Xyce dot-command, or is not allowed here
>>> try:
...     parse(SourceText("title\nR1 a 0 1k $ note\n.end\n"), Dialect.XYCE)
... except ParseError as error:
...     print(error.line, error.column, error.reason)
2 11 `$` does not begin a comment on Xyce; use `;`

```

**What to do:** correct the line, or check that the right dialect is selected. If a solver accepts the line, the dialect's `discrepancies.md` under `docs/grammars/` may list it as a deliberate difference.

### `UnsupportedConstruct`

The dialect has this construct, but the library does not support it. It is separate from `ParseError` so that a caller can tell "not supported" from "wrong". Every device letter is supported. Three groups are named exclusions: the ngspice digital U and LTspice's `.machine` ([decision 0020](../decisions/0020-special-and-mixed-signal-devices.md) items 1 and 11), and the 58 Y types that Xyce has and the library does not read ([decision 0034](../decisions/0034-xyce-digital-devices-and-exclusions.md) item 9; the list is in `docs/grammars/xyce/devices.md`).

```python
>>> from netlistmod import UnsupportedConstruct
>>> try:
...     parse(SourceText("title\nU1 inv vdd vss a y d0 dmio\n.end\n"), Dialect.NGSPICE)
... except UnsupportedConstruct as error:
...     print(error.line, error.column, error.construct)
2 1 ngspice digital U device, out of scope for v1
>>> try:
...     parse(SourceText("title\n.machine\n.state s0 0\n.endmachine\n.end\n"), Dialect.LTSPICE)
... except UnsupportedConstruct as error:
...     print(error.construct)
LTspice .machine state machine, out of scope for v1
>>> try:
...     parse(SourceText("title\nYPDE d1 a b\n.end\n"), Dialect.XYCE)
... except UnsupportedConstruct as error:
...     print(error.line, error.column, error.construct)
2 1 YPDE device, out of scope on Xyce

```

**What to do:** the library supports every device letter of ngspice and LTspice: R, C, L, K, V, I, D, X, the transistors Q, M, J and Z, the dependent sources and switches E, F, G, H, S and W, B, the transmission lines T, O and U (and on ngspice Y and P), ngspice's code models (A) and OSDI devices (N), and LTspice's special functions (A), frequency response analyzer (`@`) and probe (`&`). On xyce it supports every letter of the Xyce Reference Guide, the port P, the digital U and the Y devices YTRANSLINE, YDELAY, YLIN, YACC and YMEMRISTOR; the other Y types are refused with a hint where one helps (a mutual inductance written as a Y line is a `ParseError` that says to write a K line). An ngspice U line that is not a URC line is the digital U: its libraries are written for PSpice compatibility mode, where `$` is a name character, so the library does not read it. Rewrite it with XSPICE code models (A lines), or keep it in a file the netlist includes, which the library does not read; do the same with a `.machine` block or an excluded Xyce Y device. ngspice's `LAPLACE` is a `ParseError`, because ngspice does not offer it. There is no way to skip the line.

### `EditError`

The edit cannot be applied: the target does not exist or is ambiguous, the value is the wrong kind, the new text would not land as one value, or the scope is misstated (a definition scope without `in_definition=True`, or `in_definition=True` at the top level). The original netlist is unchanged.

```python
>>> netlist = Netlist.from_text("t\nR1 a 0 1k\n.end\n", dialect=Dialect.NGSPICE)
>>> try:
...     netlist.set_value("R9", "2k")
... except EditError as error:
...     print(type(error).__name__)
EditError

```

In a batch, a second upsert of one target is an `EditError` when it is submitted, even if the target does not exist yet. Each operation in a batch is computed against the netlist the batch was opened on, so the two would otherwise each add the target, and one of the duplicates can stop a solver. The first one stays in the batch.

```python
>>> with netlist.batch() as batch:
...     batch.set_param("R1", "m", "1")
...     try:
...         batch.set_param("R1", "m", "2")
...     except EditError as error:
...         print(error)
set_param R1 m in top level: this batch already sets this target, and each operation is computed against the netlist the batch was opened on; make one upsert per target
>>> batch.result.text
't\nR1 a 0 1k m=1\n.end\n'

```

**What to do:** read the message, which names the operation and the target. For a repeated upsert, keep the one you mean, or apply the batch and edit its result. The operations and their errors are listed in [edit-layer.md](../design/edit-layer.md).

### `TopologyError`

The operation is not permitted, because it would change the circuit: for example removing an element or `.global`, or adding an element through the directive API.

```python
>>> from netlistmod import TopologyError
>>> try:
...     netlist.directives.add("R2 a 0 1k")
... except TopologyError as error:
...     print(type(error).__name__)
TopologyError

```

**What to do:** nothing in this library changes topology, by design (P4). Change the schematic or the source file by other means, and load it again.

### `TopologyViolation`

A write-time check failed: a plan passed to `apply` changed the topology signature, changed text outside its edits, or cut into an opaque block. Nothing is written.

```python
>>> from netlistmod import Edit, Span, TopologyViolation
>>> try:
...     netlist.apply([Edit(netlist.element("R1").nodes[0].span, "b")])
... except TopologyViolation as error:
...     print(type(error).__name__)
TopologyViolation

```

**What to do:** the public edit methods do not cause this, so look at the hand-built plan.

### `EncodingError`

The bytes could not be decoded, or the edited text cannot be written in the file's encoding. The file is left unchanged.

```python
>>> from netlistmod import EncodingError
>>> folder = TemporaryDirectory()
>>> path = Path(folder.name) / "latin.cir"
>>> _ = path.write_bytes("caf\xe9\nR1 a 0 1k\n.end\n".encode("cp1252"))
>>> loaded = Netlist.load(path, dialect=Dialect.NGSPICE)
>>> loaded.source.encoding
'cp1252'
>>> try:
...     loaded.set_value("R1", "{漢}").save()
... except EncodingError as error:
...     print(type(error).__name__)
EncodingError
>>> path.read_bytes() == "caf\xe9\nR1 a 0 1k\n.end\n".encode("cp1252")
True
>>> folder.cleanup()

```

**What to do:** use characters the file's encoding has. For a file that fails to decode, pass `fallback_encodings` to `Netlist.load`, or to `SourceText.read(path, *, fallback_encodings)`.

A statement that nests too deeply to read is a `ParseError` at that statement: a few hundred `+`,
comment or blank lines in one statement, or nested `.if` blocks in ngspice (the exact number
depends on the Python stack).

### Outside `SpiceNetlistError`

A wrong call, as opposed to a problem with the netlist, gets a standard Python exception:

| Exception | When |
|---|---|
| `ValueError` | An unknown dialect; `rkm=True` with any dialect but ngspice; a `Reference` from another netlist passed to `resolve`; a line that is not in the sequence passed to `Lines.index_of`, `point_before` or `point_after`; a `Placement` built with an unknown kind, `"before"` or `"after"` without a `Line`, or a constant's kind with one (use the constants and `Placement.before(line)`/`after(line)`); a `Span` with negative or reversed offsets, and a line, column or offset outside the text passed to a `SourceText` method |
| `TypeError` | A `str` passed as `scope=` or to `Netlist.scope` (write a one-name tuple, `("amp",)`); a `Scope` object passed there (pass `Scope.path`); `parse` given something other than a `SourceText` |
| `KeyError` | `element`, `scope`, `net`, `connections`, `expression_reads` or `ports` of a name that does not exist (a read, where an edit would give `EditError`) |
| `AttributeError` | Assigning an attribute of a `Scope` or of another read-only object (a frozen dataclass raises `dataclasses.FrozenInstanceError`, a subclass) |
| `FileNotFoundError`, `OSError` | `Netlist.load` or `save` on a path that cannot be read or written |

## Diagnostics

`Netlist.diagnostics` is a tuple of `Diagnostic(code, severity, message, span, line, column)`, computed once at load, in source order. A severity is `warning` (probably a mistake, or the solver will object) or `info` (worth knowing). A code is a member of the public enum `DiagnosticCode`, so compare it with `is`; its `value` is the name used in this page.

```python
>>> from netlistmod import DiagnosticCode
>>> d = Netlist.from_text("t\nD1 a 0 dm\n.end\n", dialect=Dialect.NGSPICE).diagnostics[0]
>>> d.code is DiagnosticCode.UNRESOLVED_MODEL
True
>>> d.code.value
'UNRESOLVED_MODEL'

```

### `UNRESOLVED_MODEL`

A model name that no visible `.model` defines. A warning, or `info` when a searched scope has an `.include`, a `.lib`, or an opaque `.if` or `.lib` block, which may define it.

```python
>>> report("t\nD1 a 0 dm\n.end\n")
2 8 UNRESOLVED_MODEL warning

```

On xyce, when an R, C or L's model name is a visible parameter, the message adds that Xyce reads the word as the value. An M line whose model name no model matches exactly, while models `<name>.<suffix>` are visible (binned models, `nch.1`, `nch.2`), resolves to that set and is not reported, unless `.OPTIONS PARSER MODEL_BINNING=false` (or `0`) turns binning off.

```python
>>> report("t\n.param rm=1k\nR1 a 0 rm 1k\n.end\n", Dialect.XYCE)
3 8 UNRESOLVED_MODEL warning

```

**What to do:** add the `.model` or the `.include`. An `.if` block is not read either, so a model defined only there gets this warning.

### `UNRESOLVED_SUBCKT`

An `X` line's subcircuit is not defined. Severity as for `UNRESOLVED_MODEL`.

```python
>>> report("t\nX1 a b sub\n.end\n")
2 8 UNRESOLVED_SUBCKT warning

```

**What to do:** add the definition or the `.include`.

### `UNRESOLVED_PARAM`

A name in a formula that no visible `.param` or default defines. Severity as for `UNRESOLVED_MODEL`. On LTspice and xyce a subcircuit's parameter without a default is not reported when every `X` line that calls it (or calls an enclosing subcircuit) passes it; see `MISSING_INSTANCE_PARAM`.

```python
>>> report("t\nR1 a 0 {rx}\n.end\n")
2 9 UNRESOLVED_PARAM warning

```

On xyce a call to a function that no visible `.FUNC` (or `.PARAM` function) defines is reported the same way, with a message that names a function. A `.DC` or `.STEP` target that names nothing is reported as a parameter (a plain name: "parameter or element") or, for `head:param`, as an `UNRESOLVED_ELEMENT` ("element or model"). A device accessor in an expression (`R1:R`) is a warning that says Xyce reads accessors only on `.PRINT` and `.MEASURE` lines and stops on one elsewhere.

```python
>>> report("t\nR1 a 0 {g(1)}\n.end\n", Dialect.XYCE)
2 9 UNRESOLVED_PARAM warning
>>> report("t\nV1 a 0 1\nR1 a 0 1k\n.DC zz 0 1 1\n.end\n", Dialect.XYCE)
4 5 UNRESOLVED_PARAM warning

```

**What to do:** define the parameter, or correct the name.

### `MISSING_INSTANCE_PARAM`

On LTspice and xyce, a subcircuit may read a parameter that has no default and no `.param`, and each `X` line passes it. An `X` line that leaves it out gets this warning on its subcircuit name, one for each name; LTspice stops on it, and Xyce stops or silently uses the value an earlier instance passes. `info` when an `.include`, a `.lib` or an opaque block may define the name. On Xyce `m=` on an `X` line is the multiplier and defines no `m` in the body, so a read of `m` is `UNRESOLVED_PARAM` only. ngspice stops on a passed parameter without a default, so there this is never reported and the read is `UNRESOLVED_PARAM`.

```python
>>> report("t\nX1 a 0 s\n.subckt s x y\nR1 x y {p}\n.ends\n.end\n", Dialect.LTSPICE)
2 8 MISSING_INSTANCE_PARAM warning
4 9 UNRESOLVED_PARAM warning

```

**What to do:** pass the parameter on the `X` line (`set_instance_param`), or give it a default.

### `UNRESOLVED_ELEMENT`

A `K` inductor, a `.dc` source, a `.save i(...)`, or an `i(...)` in a behavioural expression, that names no element of its scope. Severity as for `UNRESOLVED_MODEL`.

```python
>>> report("t\n.dc V9 0 1 0.1\n.end\n")
2 5 UNRESOLVED_ELEMENT warning

```

On xyce an F, H or W controlling source that is not defined, or an `I()` of a source that is not in scope, adds that Xyce stops on it; see also `UNRESOLVED_PARAM` for `.DC` and `.STEP` targets.

**What to do:** correct the designator. An element is looked up in its own scope only.

### `DUPLICATE_DEFINITION`

A name defined twice in one scope. For `.param` it is `info` in ngspice, which uses the last one, and a warning in LTspice, which stops. For `.model` and `.subckt` it is a warning in both. On xyce a repeated `.param` is a warning, since Xyce uses the first definition; it also reports a repeated `.OPTIONS` item (Xyce uses the first value; not the OUTPUT package, whose lines all apply), a repeated node in `.IC` and `.DCVOLT` or in `.NODESET`, a repeated `.MEAS` result and a repeated `.DATA` name (Xyce uses the last), and two `.STEP` lines of one quantity (`R2` and `R2:R`), which Xyce nests. In a library, two sections of one name are a warning on every dialect: ngspice reads the first and the others read both.

```python
>>> report("t\n.param x=1\n.param x=2\n.end\n")
3 8 DUPLICATE_DEFINITION info
>>> report("t\n.param x=1\n.param x=2\n.end\n", Dialect.LTSPICE)
3 8 DUPLICATE_DEFINITION warning

```

**What to do:** remove one, unless the repetition is intended.

### `DUPLICATE_ELEMENT`

A designator used twice in one scope, case-insensitively. Edits refuse a repeated designator, because there is no single target.

```python
>>> report("t\nR1 a 0 1k\nr1 b 0 1k\n.end\n")
3 1 DUPLICATE_ELEMENT warning

```

**What to do:** rename one in the source.

### `SUBCKT_PORT_MISMATCH`

An `X` line's node count differs from the definition's port count.

```python
>>> report("t\nX1 a b c div\n.subckt div p q\nR1 p q 1k\n.ends\n.end\n")
2 10 SUBCKT_PORT_MISMATCH warning

```

**What to do:** correct the line or the definition. Solvers stop at this.

### `PARAM_USED_BEFORE_DEFINITION`

A formula uses a parameter that its own scope defines only later in the file. ngspice reads top-level `.param` lines first in some cases but not all, so this is a warning. It is not used for LTspice, where line order does not matter.

```python
>>> report("t\nR1 a b {rx}\n.param rx=1k\n.end\n")
2 9 PARAM_USED_BEFORE_DEFINITION warning

```

**What to do:** move the `.param` above its first use.

### `MODEL_TYPE_MISMATCH`

An element's model resolves to a `.model` whose type the element cannot use.

```python
>>> report("t\nD1 a 0 dm\n.model dm NPN\n.end\n")
2 8 MODEL_TYPE_MISMATCH warning

```

On xyce the types are Xyce's, and the message adds that Xyce 7.10 stops:

- the transistors take Q `NPN`/`PNP`, M `NMOS`/`PMOS`, J `NJF`/`PJF` and Z `NMF`/`PMF`; on an M the message adds that a VDMOS is an `NMOS` or `PMOS` model with `LEVEL=18`, and for an M that names a set of binned models each bin of another type is reported;
- every S and W form takes a `VSWITCH`, `ISWITCH` or `SWITCH` model, so ngspice's `SW` and `CSW` are reported;
- an O line takes an `LTRA` model, a YTRANSLINE a `TRANSLINE`, a YLIN a `LIN`, a YMEMRISTOR a `MEMRISTOR` and a U a `DIG` model.

```python
>>> report("t\n.model dm D\nU1 INV vdd 0 a b dm\nR1 a 0 1\nR2 b 0 1\nV1 vdd 0 1\n.end\n", Dialect.XYCE)
3 18 MODEL_TYPE_MISMATCH warning

```

**What to do:** correct the model name or the type.

### `ENDS_NAME_MISMATCH`

The name on `.ends` differs from the `.subckt` name.

```python
>>> report("t\n.subckt a p\nR1 p 0 1k\n.ends b\n.end\n")
4 7 ENDS_NAME_MISMATCH info

```

**What to do:** correct it. The library pairs them by nesting, not by name.

### `ENDL_NAME_MISMATCH`

The name on the `.endl` line of a [library section](./library-files.md#sections) differs from the
name that opened it. ngspice and LTspice do not check it. Info.

```python
>>> from netlistmod import Library
>>> library = Library.from_text(".lib tt\n.endl ff\n", dialect=Dialect.NGSPICE)
>>> [(d.code.value, d.severity) for d in library.diagnostics]
[('ENDL_NAME_MISMATCH', 'info')]

```

**What to do:** correct the name, unless the file is meant to stay as it is.

### `DIALECT_GATED_SYNTAX`

An ngspice value in RKM notation, which needs `rkm=True` and `ngbehavior=lt` in ngspice. Not used for LTspice, where it is native.

```python
>>> report("t\nR1 a 0 2k7\n.end\n", rkm=True)
2 8 DIALECT_GATED_SYNTAX info

```

**What to do:** nothing if the file is run with that setting.

### `RKM_SOLVER_MISMATCH`

An ngspice RKM value that ngspice 47 reads differently from the notation's meaning, so the library flags the value and keeps its text.

```python
>>> report("t\nR1 a 0 1M0\n.end\n", rkm=True)
2 8 DIALECT_GATED_SYNTAX info
2 8 RKM_SOLVER_MISMATCH warning

```

**What to do:** write the value without RKM notation; see the ngspice `discrepancies.md`.

### `UNTYPED_DIRECTIVE_PRESERVED`

A dot-command the library does not type. It may well be a documented command, such as ngspice `.print` or LTspice `.backanno`. Its text is kept exactly, and its contents are not read, so references inside it are not seen.

```python
>>> report("t\n.print op v(a)\n.end\n")
2 1 UNTYPED_DIRECTIVE_PRESERVED info

```

**What to do:** nothing, unless it is a misspelling. In ngspice a misspelt `.tarn` lands here; LTspice rejects it at load.

### `NODE_INTO_INSTANCE`

LTspice and xyce. A node named `<instance>:<node>` connects to that node inside the instance, which the library does not model: it treats the name as a net of its own. On xyce only an internal node of the definition is joined (not a port or a global), and `X1:X2:m` reaches through both instances; an expression's `V(X1:m)` and an `.IC`, `.DCVOLT` or `.NODESET` condition's node `X1:m` are reported too. A warning, or `info` when the definition is in an include.

```python
>>> report("t\nX1 a s\n.subckt s p\nR1 p n 1k\n.ends\nR2 x1:n 0 1k\n.end\n", Dialect.LTSPICE)
6 4 NODE_INTO_INSTANCE warning
>>> report("t\nX1 a s\n.subckt s p\nR1 p n 1k\n.ends\nB1 b 0 V={V(X1:n)}\nR2 b 0 1\n.end\n", Dialect.XYCE)
6 13 NODE_INTO_INSTANCE warning

```

**What to do:** remember that `nets` and `connections` do not show this join. Edits are not affected.

### `CONTROL_SOURCE_MISMATCH`

An F, H or W line names a controlling source that exists but is not a voltage source. The ngspice manual and the LTspice reference name a voltage source; both solvers also read an E or H there (LTspice an L too) and stop on anything else, and the message says which applies to the source named ([decision 0015](../decisions/0015-controlled-sources.md) item 5). A warning.

```python
>>> report("t\nR1 a 0 1k\nF1 0 b R1 2\nR2 b 0 1k\n.end\n")
3 8 CONTROL_SOURCE_MISMATCH warning

```

On xyce one table says whose current Xyce reads, for F, H and W and for an `I()` in an expression: a V, E, H or L, or a B with `V=`. On an E, H, L or such a B the message adds that Xyce 7.10 runs it, with the current through that element; on any other element, that Xyce stops on it. An `I()` of such an element in an expression is reported with its own message (Xyce reports an illegal use of a lead current).

**What to do:** sense the current with a 0 V voltage source in series with the element, and name that source.

### `UNRESOLVED_NODE`

A behavioural expression reads a node, as `v(a)` or `v(a,b)`, that no element of its scope connects to and that is not ground, a `.global` node or a subcircuit port. ngspice reports a singular matrix and LTspice "No such node". A warning, or `info` where the scope has an `.include`, `.lib` or opaque block, or where the name reaches into a subcircuit instance of the scope (ngspice `v(x1.n)`, LTspice `V(X1:n)`), which both solvers read and the library does not resolve ([decision 0016](../decisions/0016-behavioral-expressions.md) item 6).

```python
>>> report("t\nR1 a 0 1k\nB1 b 0 V=2*v(nonode)\nR2 b 0 1k\n.end\n")
3 14 UNRESOLVED_NODE warning

```

On xyce a node of an `.IC`, `.DCVOLT` or `.NODESET` condition that nothing connects is reported too, and a device expression's `V()` of such a node adds that Xyce stops on it; a `$G…` node resolves only when an element or `.global` connects it. A read through an instance is classified as an `.IC` condition's node is: an internal node is a `NODE_INTO_INSTANCE`, and a port, a missing node or a missing instance an `UNRESOLVED_NODE` warning. A `.FUNC` body's `V()` and `I()` give no reads: Xyce resolves them at each call.

**What to do:** correct the node name. Inside a subcircuit, a top-level net is not visible: pass it in as a port, or make it `.global`. `Netlist.expression_reads` lists what an expression reads.

### `FRA_PROBE_IN_IMPEDANCE_MODE`

LTspice only. An `&` probe whose analyzer, the `@` of its suffix or the scope's only `@` ([decision 0020](../decisions/0020-special-and-mixed-signal-devices.md) item 8), measures an impedance (`zm`). LTspice 26.1.1 stops on it ("FRA Probe not supported … in impedance measurement mode"). A warning, on the probe.

```python
>>> report("t\nV1 a 0 0 AC 1\nR1 a b 1k\nR2 b 0 1k\n@1 a b zm\n&1 b 0 a 0\n.end\n", Dialect.LTSPICE)
6 1 FRA_PROBE_IN_IMPEDANCE_MODE warning

```

**What to do:** remove the probe, or the `zm` flag: an analyzer measures either an impedance or a loop with its probe.

### `FRA_RANGE_MISSING`

LTspice only. An `@` without `fstart=` or `fend=`, in a netlist with a `.fra` command. LTspice 26.1.1 stops on it in the `.fra` run ("Missing parameter"), with or without `flist=`; under another analysis it runs. An `@` with `enabled=` is not checked, since the library does not read the value and LTspice skips a disabled analyzer. A warning, on the `@`.

```python
>>> report("t\nV1 a 0 0 AC 1\nR1 a b 1k\nR2 b 0 1k\n@1 a b flist=1k 2k\n.fra\n.end\n", Dialect.LTSPICE)
5 1 FRA_RANGE_MISSING warning
6 1 UNTYPED_DIRECTIVE_PRESERVED info

```

**What to do:** give the analyzer `fstart=` and `fend=`, beside `flist=` if it has one.

### `INDENTED_LINE_IGNORED`

Xyce only. A line that begins with blanks and is not a `*`, `;` or `+` line: Xyce reads it as a comment and ignores it, even an element line or a dot-command, so the library reads it as a comment too (an `IndentedLine`); also such a line between a statement and its `+` line, which the library keeps among the statement's comments (`ParseResult.indented_comments`). A warning, on the line.

```python
>>> report("t\nR1 a 0 1k\n  R2 a 0 1k\n.end\n", Dialect.XYCE)
3 1 INDENTED_LINE_IGNORED warning

```

**What to do:** remove the indentation if the line is meant as a statement; to keep it as a comment, begin it with `*`.

### `LIB_EXTRA_ENTRIES`

Xyce only. A `.LIB` call that names more than one entry, of which Xyce loads only the first, ignoring the rest with a warning. Info, on the entries after the first.

```python
>>> report("t\n.LIB models.lib fast slow\nR1 a 0 1k\n.end\n", Dialect.XYCE)
2 22 LIB_EXTRA_ENTRIES info

```

**What to do:** write one `.LIB` call per entry.

### `NUMERIC_MODEL_NAME`

Xyce only. A `.model` whose name reads as a number (`.model 2k R`): the library reads `2k` on an element line as a value, while Xyce takes it as that model. A warning, on the model name.

```python
>>> report("t\n.model 2k R\nR1 a 0 2k\n.end\n", Dialect.XYCE)
2 8 NUMERIC_MODEL_NAME warning

```

**What to do:** rename the model so it begins with a letter.

### `UNRESOLVED_DATA`

Xyce only. A `DATA=` field on `.AC`, `.DC` or `.STEP` that names no top-level `.DATA` table; Xyce stops. A warning, `info` if an `.include` or `.lib` may define it, on the name.

```python
>>> report("t\nV1 a 0 1\nR1 a 0 1k\n.DC DATA=tbl\n.end\n", Dialect.XYCE)
4 10 UNRESOLVED_DATA warning

```

**What to do:** define the table, or correct the name.

### `ANALYSIS_IGNORED`

Xyce only. An analysis Xyce does not run: of `.TRAN`, `.AC`, `.DC`, `.NOISE` and `.HB` only the last line's analysis runs, and `.OP` gives way to any of them; every `.DC` line after the first joins it into one nested sweep (with its own message). A warning, on the keyword.

```python
>>> report("t\nV1 a 0 1\nR1 a 0 1k\n.TRAN 1n 1u\n.AC DEC 10 1 1k\n.end\n", Dialect.XYCE)
4 1 ANALYSIS_IGNORED warning

```

**What to do:** keep one analysis line, or one `.DC` line with all its sweeps.

### `STEPPED_ANALYSIS_FIELD`

Xyce only. A field of `.TRAN`, `.AC` or `.DC` reads a parameter that a `.STEP` sweeps. Xyce reads a `.TRAN` field once, so the sweep does not change it, and stops on an `.AC` or `.DC` field. A warning, on the parameter.

```python
>>> report("t\n.param p=1u\nV1 a 0 1\nR1 a 0 1k\n.TRAN 1n {p}\n.STEP p 1u 2u 1u\n.end\n", Dialect.XYCE)
5 11 STEPPED_ANALYSIS_FIELD warning

```

**What to do:** write the field as a number.

### `STEP_IGNORED`

Xyce only. A `.STEP` line beside a `.STEP DATA=` line, which makes Xyce drop every other `.STEP` line. A warning, on the keyword.

```python
>>> report("t\n.param p=1 q=1\nV1 a 0 1\nR1 a 0 {p}\nR2 a 0 {q}\n.DC V1 0 1 1\n.STEP DATA=tbl\n.STEP q 1 2 1\n.DATA tbl p\n+ 1\n.ENDDATA\n.end\n", Dialect.XYCE)
8 1 STEP_IGNORED warning

```

**What to do:** put the swept quantity in the table's columns.

### `STEPS_WITH_OP`

Xyce only. Two or more `.STEP` lines when `.OP` is the analysis that runs; Xyce 7.10 aborts. A warning, on `.OP`.

```python
>>> report("t\n.param p=1 q=1\nV1 a 0 1\nR1 a 0 {p}\nR2 a 0 {q}\n.OP\n.STEP p 1 2 1\n.STEP q 1 2 1\n.end\n", Dialect.XYCE)
6 1 STEPS_WITH_OP warning

```

**What to do:** keep one `.STEP` line, or use `.DC`.

### `IC_WITH_NODESET`

Xyce only. `.IC` or `.DCVOLT` and `.NODESET` in one netlist, on which Xyce aborts. A warning, on each `.NODESET`.

```python
>>> report("t\nV1 a 0 1\nR1 a 0 1k\n.IC V(a)=1\n.NODESET V(a)=1\n.op\n.end\n", Dialect.XYCE)
5 1 IC_WITH_NODESET warning

```

**What to do:** keep one of the two.

### `MEASURE_MODE_MISMATCH`

Xyce only. A `.MEAS` mode whose analysis Xyce does not run (TRAN needs `.TRAN` to be the analysis that runs, AC `.AC`, DC `.DC` and NOISE `.NOISE`, with their `_CONT` forms, and FFT `.TRAN` as well as a `.FFT` line; no mode is `.HB`'s), or FFT without a `.FFT` line when `.TRAN` runs. Xyce stops, except that DC under `.OP` reports the measurement as failed. A warning, on the mode.

```python
>>> report("t\nV1 a 0 1\nR1 a 0 1k\n.op\n.MEAS TRAN m MAX V(a)\n.end\n", Dialect.XYCE)
5 7 MEASURE_MODE_MISMATCH warning

```

**What to do:** match the mode to the analysis, and give FFT a `.FFT` line.

### `CONDITION_IGNORED`

Xyce only. An `.IC`, `.DCVOLT` or `.NODESET` condition in a subcircuit body on a global node (`$G…` or a `.GLOBAL` node), which Xyce ignores with a warning. A warning, on the node.

```python
>>> report("t\n.subckt s p\nR1 p $G1 1k\n.IC V($G1)=1\n.ends\nX1 a s\nR2 a 0 1\nV1 $G1 0 1\n.op\n.end\n", Dialect.XYCE)
4 7 CONDITION_IGNORED warning

```

**What to do:** move the condition to the top level.

### `PRINT_TYPE_MISMATCH`

Xyce only. A `.PRINT` type that does not agree with the first analysis line other than `.OP` (`.OP` when it is the only one), against which Xyce checks every type and stops; or an analysis's type whose analysis is not the one that runs (the last line's, `.HB` taking part), for which Xyce writes nothing. A warning, on the print type.

```python
>>> report("t\nV1 a 0 1\nR1 a 0 1k\n.TRAN 1n 1u\n.PRINT AC V(a)\n.end\n", Dialect.XYCE)
5 8 PRINT_TYPE_MISMATCH warning

```

**What to do:** use the print type of the analysis that runs, and keep one analysis line.

### `NODE_COUNT_MISMATCH`

Xyce only. A Q, M, J or Z line whose model resolves to a visible `.model` with a known LEVEL (its last `level=`, a plain integer; level 1 if it writes none) and whose node count that level does not take (with `TNODEOUT=` on the line, the count the level takes then); for a set of binned models, each bin with a known level, named. The message says what Xyce does: it stops on too few nodes, and on too many it stops, drops the extra nodes silently, or joins them to internal nodes of the device, by level. Also a node after the third that names a visible model whose level takes the count of the nodes before it: Xyce takes that node as the model and stops. Silent when the model is unresolved or its level unknown; the topology stays the nodes written. A warning, on the model name, the extra nodes, or the node.

```python
>>> report("t\n.model mm NMOS level=1\nM1 d g s mm\nR1 d 0 1\nR2 g 0 1\nR3 s 0 1\n.end\n", Dialect.XYCE)
3 10 NODE_COUNT_MISMATCH warning

```

**What to do:** write the node count the model's level takes, or a model whose level takes the nodes written; rename a node that is also a model's name.

### `DIGIT_LEADING_MODEL`

ngspice only. An R whose model name starts with a digit and follows the value, whether the line was loaded or written by `set_model`. ngspice uses the model there, but before the value, or without one, it reads the name as a number and ignores the model. A warning, on the model name.

```python
>>> report("t\nR1 a 0 1k 2N2222\n.model 2N2222 r tc1=1m\n.end\n", Dialect.NGSPICE)
2 11 DIGIT_LEADING_MODEL warning

```

**What to do:** rename the model so it begins with a letter. On a C or L ngspice never uses such a name, and the library refuses the line.

### `MODEL_IGNORED`

ngspice only. A C written with its charge `q=` that also names a model, before or after the charge. ngspice runs the charge and ignores the model without a word, even one that is not defined or has another type, so no other diagnostic is reported for it ([decision 0038](../decisions/0038-ngspice-model-beside-the-charge.md)). A warning, on the model name.

```python
>>> report("t\nV1 a 0 1\nC1 a 0 cmod q={1p*V(a)}\n.model cmod C\n.end\n", Dialect.NGSPICE)
3 8 MODEL_IGNORED warning

```

**What to do:** remove the model with `remove_model`. A value beside `q=` is a `ParseError`.

### `NON_STRICT_SYNTAX`

Only for a netlist read with `strict=False`: a form that strict mode refuses. A warning for each source function written without parentheses, on the function, and one for a missing `.end`, empty, at the end of the text. A strict netlist never has it ([non-strict mode](./non-strict.md)).

```python
>>> report("t\nV1 a 0 SIN 0 1 1k\nR1 a 0 1k", strict=False)
2 8 NON_STRICT_SYNTAX warning
3 10 NON_STRICT_SYNTAX warning

```

**What to do:** nothing, if the netlist is meant to stay as written. `to_strict()` writes it the strict way.

### `TITLE_LOOKS_LIKE_STATEMENT`

Line 1 of a netlist is its title and starts with a dot-command other than `.title`, such as `.param`
or `.subckt`: the command is not read. A warning, on the command. The file may be a
[library](./library-files.md) loaded as a netlist. On LTspice and xyce the commands are those of the
dialect; on ngspice, whose list is open, those its manual names.

```python
>>> report(".param rx=1k\n.end\n")
1 1 TITLE_LOOKS_LIKE_STATEMENT warning

```

**What to do:** load the file with `Library` if it is one, else put a title line before the command.

### `TITLE_IGNORED`

On xyce, a `.title` in a [library](./library-files.md). Xyce does not know the command: it ignores
the line, with a warning. A warning, on the `.title` keyword. A netlist on xyce refuses `.title`.

```python
>>> from netlistmod import Library
>>> for d in Library.from_text(".title parts\n", dialect=Dialect.XYCE).diagnostics:
...     print(d.line, d.column, d.code.value, d.severity)
1 1 TITLE_IGNORED warning

```

**What to do:** remove the line, or write it as a comment.
