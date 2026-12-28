# Xyce grammar

The Xyce grammar ([decision 0026](../../decisions/0026-the-xyce-dialect.md), the
[xyce plan](../../design/archive/xyce/xyce-plan.md)) and its conformance records:

- [Device-letter matrix](./devices.md) and its packaged
  [machine-readable source](../../../src/netlistmod/grammar/xyce-devices.json).
- [Numbers and values](./numbers.md).
- [Spec entries](./specs/) cite the manuals and link to tests.
- [Names](./names.md) and [scoping](./scoping.md) rules of the document layer.
- [Discrepancies](./discrepancies.md) records where Xyce, its manuals and the library differ.

The manuals for this dialect are the Xyce Reference Guide and Users' Guide, Version 7.10, cited as
`[xyce-ref] §<section> p<page> "<title>"` and `[xyce-ug] §<section> p<page> "<title>"`
([references.md](../../references.md)). They are paraphrased, never copied. Xyce is GPLv3: its
source code, and the headers installed with it, are never read (P10, architecture §12). The
solver evidence is generated at test time and never committed (xm0-tasks decision 2).
`core_rules` in an entry names the shared rules of `core.lark` it relies on; `grammar` names the
rules of `xyce.lark`.

## The dialect

The dialect is the member `Dialect.XYCE` (`Dialect("xyce")`, `Dialect.from_name("xyce")`),
passed wherever a dialect is, for example `Netlist.from_text(text, dialect=Dialect.XYCE)`. It was
built hidden, as an internal `Dialect` instance, from X-M0 to X-M7 (decision 0026), and became a
member after the X-M8 review ([decision 0035](../../decisions/0035-xyce-public-dialect.md)
item 1). The internal name `netlistmod.dialects._XYCE` stays as an alias of the member, which the
package's own code uses.

The node classes that only an xyce parse produces are exported from `netlistmod` and
`netlistmod.model`: `ExpressionSwitch`, `LumpedLine`, `IdealDelay`, `LinearDevice`,
`AcceleratedMass`, `Memristor` and `DigitalDevice` (decisions 0032 to 0034), and, with the member,
`PortSource`, `DataTable`, `LibCall`, `GlobalParamStatement`, `FuncStatement`, `PrintDirective`,
`IndentedLine`, `PreprocessDirective` and the value `FunctionDefinition` (decision 0035 item 3).

## What the dialect reads

X-M0 read the structure of a netlist (decision 0026). X-M1 (decision 0027) adds, task by task:

- **B2, structure, names and numbers:**
  - the title, line 1, whatever it holds, even when it is blank (`XY-TTL-001`);
  - comments: `*` lines, lines that begin with `;`, and `;` at the end of any line, the `.END`
    line included (`XY-COM-001`, `XY-END-001`);
  - indented lines, which Xyce reads as comments: a node of their own kind, `IndentedLine`, which
    the document layer reports with `INDENTED_LINE_IGNORED` (`XY-IND-001`; decision X-D1);
  - `+` continuation lines, across blank, comment and indented lines, which then belong to the
    statement (`XY-CNT-001`);
  - the final `.END`, required, with only blank lines after it (`XY-END-001`);
  - the name class and the node-field terminal (`XY-NAM-001`), `.GLOBAL` (`XY-GLB-001`) and
    `.PREPROCESS REPLACEGROUND` (`XY-PRE-001`); ground, `$G` globals and case are rules of
    [names.md](./names.md);
  - the two number readers, for device fields and for expressions (`XY-NUM-001`, `XY-NUM-002`;
    [numbers.md](./numbers.md)).

- **B3, parameters and expressions:**
  - `.PARAM` assignments and function assignments, with blanks or commas (`XY-PRM-001`),
    `.GLOBAL_PARAM` (`XY-PRM-002`) and `.FUNC` (`XY-FUN-001`);
  - values in braces, in single quotes, or bare without blanks (`XY-VAL-001`; decision X-D5);
  - the formula grammar `formula_xyce.lark` and its reserved words (`XY-FML-001`), and the
    scoping rules of [scoping.md](./scoping.md).

- **B4, statements:**
  - `.SUBCKT`/`.ENDS`, with at least one port other than `0`, optional `PARAMS:` defaults
    without commas, and nesting (`XY-SBD-001`); `.GLOBAL`, `.GLOBAL_PARAM` and `.END` are refused
    in a body;
  - `.MODEL`, its parameters with or without one pair of parentheses and no comma, a repeated
    parameter refused, and xyce's own model types (`XY-MOD-001`);
  - `.INC`, `.INCL` and `.INCLUDE`, opaque, with one path (`XY-INC-001`);
  - `.LIB`: a call with a file and entries, opaque, or a definition block closed by `.ENDL` and
    its name (`XY-LIB-001`).

- **B5, elements** (R, C, L, K, D, V, I and X; [devices.md](./devices.md)):
  - the fields they share: node fields that may hold a `:` path into an instance, instance
    parameters with bare values without blanks, and no comma (`XY-ELM-001`);
  - R, C and L with the model right after the nodes, then the value, positional or `R=`, `C=`,
    `L=`; C's charge `Q=`; R's and C's geometry forms; the ngspice order refused with a hint
    (`XY-RCL-001`);
  - K with an optional CORE model after the coupling (`XY-MUT-001`), D with its model, an
    optional positional area, flags and parameters (`XY-DIO-001`);
  - V and I with their DC and AC parts (`XY-SRC-001`; the transient functions from X-M3, `XY-SRC-002` to `XY-SRC-004`);
  - X with optional `PARAMS:` and `M=` (`XY-SUB-001`).

- **B7, the instance-parameter lists:** R, C, L and D take only the names of their
  instance-parameter tables, for every level of the device, in any case, and refuse any other
  name at the name, as Xyce stops on it (`XY-IPN-001`; xm1-tasks 5.1 point 29). X's parameters
  are the subcircuit's and stay open; K, V and I take none.

- **B7, the corpus:** `tests/corpus/xyce/` holds authored netlists with manifests: accept families
  (`structure_basic`, `statements_basic`, `elements_basic`, with CRLF twins) that cover every
  construct above, round-trip byte for byte and run in Xyce with an `.op` added, and rejection
  families (`*_rejects`) whose manifests give each refusal's position and kind and Xyce's own
  outcome (`tests/grammar/xyce/test_xyce_corpus.py`, `tests/solver/test_xyce_solver_corpus.py`).

X-M2 ([decision 0028](../../decisions/0028-xyce-directives.md)) adds:

- **B2, analyses and sweeps**, top level only (Xyce ignores them in a body, so there they are a
  `ParseError`):
  - `.TRAN tstep tstop [tstart [tmax]] [NOOP] [UIC] [{schedule(...)}]`, the manual's form, a
    repeated flag refused (`XY-TRN-001`);
  - `.AC LIN|OCT|DEC points fstart fstop` (`XY-ACA-001`), `.DC` with any number of sweeps, each
    with its own `LIN`, `DEC`, `OCT` or `LIST` of at least two values (`XY-DCA-001`), and
    `DATA=table` on `.AC`, `.DC` and `.STEP` (`XY-DCA-002`);
  - `.OP`, with no fields (`XY-OPP-001`);
  - `.STEP`, one sweep per line, plain numbers only, no `param` keyword (`XY-STP-001`), and the
    sweep targets of `.DC` and `.STEP`, which may hold `:` (`XY-STP-002`).

- **B3, options, initial conditions, measurements and the `.DATA` block:**
  - `.OPTIONS` and `.OPTION` with a package of the manual's 21, in any case; any other word, a
    missing package or a package with no item is a `ParseError` with a hint, except
    `.OPTION SCALE=v` (`XY-OPT-001`); `name=value` items whose value is a number, a word or a comma
    list, braces and quotes only in SAMPLES and EMBEDDEDSAMPLES, and OUTPUT's and RESTART's
    `INITIAL_INTERVAL` pairs (`XY-OPT-002`); top level only;
  - `.IC` and `.DCVOLT` (`XY-ICN-001`) and `.NODESET` (`XY-NOD-001`): `V(node)=value` or `node value`
    pairs, one form per statement, nodes with `:` paths and `$G` names; allowed in a subcircuit
    body, where Xyce applies them in every instance;
  - `.MEASURE` and `.MEAS`, typed shallowly, with a required mode of the closed list
    (`XY-MEA-001`); top level only;
  - the `.DATA name columns... values... .ENDDATA` table, an opaque block with plain numbers in a
    non-zero multiple of the columns and a bare `.ENDDATA` (`XY-DAT-001`); top level only.

- **B4, the closed list of dot-commands, and directives in a body:**
  - `.FOUR`, `.FFT`, `.RESULT`, `.SAVE`, `.SENS`, `.NOISE`, `.HB`, `.LIN`, `.SAMPLING`,
    `.EMBEDDEDSAMPLING` and `.PCE`, in any case, read as `UnknownDirective` with
    `UNTYPED_DIRECTIVE_PRESERVED` (info), continued by `+` lines, top level only (`XY-DIR-001`;
    `.PRINT` was one until X-M2.1); `.SAVE` is never ngspice's `SaveDirective` (`XY-SAV-001`);
  - any other dot-command is a `ParseError` "not an Xyce dot-command", at its first character, so
    the lines of a would-be block are never read, with hints for `.TEMP`, `.PROBE`, `.title` and
    `.opt` (`XY-DIR-002`);
  - `.PREPROCESS ADDRESISTORS ONETERMINAL|NODCPATH value`, an `UnknownDirective` allowed in a body,
    one of each kind per netlist; any other word after `.PREPROCESS` is a `ParseError`
    (`XY-PRE-002`);
  - in a subcircuit body the analyses, `.STEP`, `.OPTIONS`, `.MEAS`, `.DATA` and the untyped
    commands are a `ParseError` saying Xyce silently ignores them there; `.IC`, `.DCVOLT`,
    `.NODESET` and `.PREPROCESS` are allowed (`XY-DIR-003`).

- **B6, the evidence:** the solver tests `tests/solver/test_xyce_analysis_probes.py`,
  `test_xyce_directive_probes.py` and `test_xyce_closed_list_probes.py` run each X-M2 construct
  and each claim a diagnostic makes about Xyce; the corpus families `directives_basic` (with a
  CRLF twin, and `sampling.cir`, which runs without `-r`) and `directives_rejects`; the X-M2
  entries are `validated`, or `observed` where the reading rests on the binary (`.OPTION` as a
  synonym, the measure modes against the analysis that runs, `.NOISE` in the last-line rule;
  X-M2.1 adds `.HB` to the rule, `tests/solver/test_xyce_analysis_probes.py`).
  The refusals of `.IC`/`.DCVOLT`/`.NODESET` fields now say per keyword what Xyce does, and a
  package-less `TEMP=` or `TNOM=` gets the DEVICE hint.

X-M2.1 ([decision 0029](../../decisions/0029-xyce-discrepancy-categories.md) item 5) types
`.PRINT` shallowly, as `.MEAS` is: `PrintDirective` (internal) with a required print type of the
manual's closed list (AC, AC_IC, DC, ES, HB, HB_FD, HB_IC, HB_STARTUP, HB_TD, NOISE, PCE, TRAN,
HOMOTOPY, SENS and TRANADJOINT, in any case), then the rest as text, at least one field, continued
by `+` lines, top level only; `TR`, another word, no type or no field is a `ParseError`
(`XY-PRT-001`). `PRINT_TYPE_MISMATCH` (warning) reports a type that does not agree with the first
analysis line other than `.OP`, on which Xyce stops, and an analysis's type whose analysis does
not run, for which Xyce writes nothing (`tests/solver/test_xyce_print_probes.py`).

X-M3 ([decision 0030](../../decisions/0030-xyce-stimulus-and-port.md)) reads the transient
functions and the port:

- **The functions** of V and I, the line's last field, after the DC and AC parts, at most one:
  PULSE, SIN, EXP and SFFM (`XY-SRC-002`), PAT, whose DATA bit string is an `Identifier` in
  `SourceSpec.args` and whose repeat count is `R=` after the list (`XY-SRC-003`), and PWL, with
  time-value pairs or `FILE` and a double-quoted or bare path (held as the parameter `FILE`,
  never read, with no file reference), then `TD=` and `R=` (`XY-SRC-004`). The parentheses are
  optional and balanced; the arguments are blank-separated numbers or braced or quoted
  expressions; each function's count is checked. A comma, a `name=` argument, a positional PAT
  repeat count (hint `R=`) and an odd PWL count are a `ParseError` with their own messages.
- **The P port** (`XY-POR-001`): `PortSource` (internal), a sibling of V and I, with `port=` and
  `Z0=` in `params`, between the DC and AC parts in either order; `port=` is required and is an
  integer of 1 or more or a formula. P is allowed in a subcircuit body.
- **The edits:** the source edits work on P (`set_ac` and `set_stimulus` insert after `port=` and
  `Z0=`; `set_param` takes `port` and `z0`; `remove_param` refuses `port`); on xyce
  `set_stimulus_arg` adds only PWL's `TD=` and `R=` and PAT's `R=` by name.
- **The evidence:** `tests/solver/test_xyce_source_probes.py` and
  `tests/solver/test_xyce_port_probes.py`, and the corpus families `sources_basic` (with a CRLF
  twin, and `wave.csv` for PWL FILE) and `sources_rejects`. Under `.HB` a DC sweep uses a function
  source's time-0 value, and `.LIN` needs the ports numbered 1..N: rows, with no diagnostic.

X-M4 ([decision 0031](../../decisions/0031-xyce-transistors.md)) reads the transistors Q, M, J and Z
(B2 and B3):

- **The line shape** (`XY-XTR-001`): the fixed nodes, then names, the last of which is the model
  (decision 0014 item 1); a name field is a node field, so `[s]` and `X1:n` are nodes; a number is
  a node before the model and the area after it; `off` right after the fixed nodes is a node. A
  number, `off` or a `:` in the model's place is refused. The area is positional, right after the
  model and before any flag or parameter (where it is a `ParseError`), or `area=`, not both.
- **Q** (`XY-BJT-001`): 3 to 5 nodes, a 6th a `ParseError`; `OFF` or `OFF=`; `IC=` a comma list of
  at most two values; the closed list of the BJT levels' instance tables.
- **M** (`XY-MOS-001`): 3 to 7 nodes, an 8th a `ParseError`; no area (a number or expression after
  the model and `area=` are refused); `OFF` or `OFF=`; `IC=` a comma list of at most five values;
  `TNODEOUT=` a listed parameter, a bare `TNODEOUT` refused with the hint `TNODEOUT=1`; ngspice's
  `thermal` refused; the closed list of the MOSFET levels' instance tables (125 names and `IC`).
- **J and Z** (`XY-JFT-001`, `XY-MES-001`): exactly 3 nodes; `area=`, `dtemp=` and `temp=` only;
  no flag, no `M=`, no `IC=`. A parameter written twice is a `ParseError` on all four letters.
- **Models and the document and edit layers** (B4; `XY-XTR-001`, `XY-PRE-003`, scoping.md S13): the
  model types of each letter; binned M models (`nch` for `nch.1`, `nch.2`); `NODE_COUNT_MISMATCH`
  against a visible model's LEVEL (`model/xyce-levels.json`); the area, model and parameter edits;
  `.PREPROCESS REMOVEUNUSED` as an `UnknownDirective`.
- **Evidence** (B5): the solver tests `tests/solver/test_xyce_transistor_probes.py` and
  `tests/solver/test_xyce_transistor_model_probes.py`, and the corpus families `transistors_basic`
  (with a CRLF twin) and `transistors_rejects`. Xyce ends the nodes by the model's LEVEL, stops on
  a positional area followed by parameters, and stops on a second line that selects the same bin:
  rows of [discrepancies.md](./discrepancies.md).

X-M5 ([decision 0032](../../decisions/0032-xyce-controlled-sources-and-switches.md)) reads the
dependent sources E, F, G and H (B2), the behavioural source B with the expression scan (B3) and
the switches S and W (B4):

- **The shape** (`XY-CTL-001`, `XY-VCV-001`, `XY-VCC-001`, `XY-CCC-001`, `XY-CCV-001`): E and G
  write the output pair, the control pair and the gain; F and H the output pair, a controlling
  source (`X1:Vq` kept as text) and the gain. The gain is a number, braced or quoted; a bare name
  or expression, `gain=`, a second value, and `V()`/`I()` in E's and G's gain (hint `VALUE={...}`)
  are refused. Anything after F's and H's gain is refused, as Xyce ignores it. A number as the
  controlling source and `poly` as E's or G's third field are refused, and so are `value` and
  `vol` as E's and `value` and `cur` as G's third field, which Xyce reads as the form keyword
  without `=` (B6).
- **The expression forms** (`XY-NLS-001`): `VALUE=` on E and G, `VOL=` on E, `CUR=` on G, braced,
  quoted or bare without blanks; no `=` and a bare text with blanks are refused.
- **TABLE** (`XY-TBL-001`): a braced, quoted or bare expression, `=`, then at least one `(x,y)`
  pair of numbers or braced or quoted values. **POLY** (`XY-PLY-001`): the dimension an integer
  literal of at least 1, 2N control nodes or N sources, then numeric coefficients, at least one.
- **Instance parameters** are closed lists: none on linear E, F, H, TABLE and POLY; `M` on G;
  RCCONST and SMOOTHBSRC on E's expression forms. A name outside the list, or written twice, is a
  `ParseError`.
- **B** (`XY-BEH-001`): two nodes, `V=` or `I=` and an expression, braced (one level of nested
  braces, for the manual's inline `TABLE`), quoted, or bare without blanks (a `"..."` inside
  parentheses allowed, for `tablefile("f")`), then M (on `I=`), RCCONST and SMOOTHBSRC (on `V=`)
  and TEMP. LTspice's `R=` and `P=`, `VALUE=`, no quantity, a second quantity, a parameter before
  the quantity or of the other quantity, and a bare text with blanks are refused.
- **The expression scan** (`XY-FML-002`; decision 0032 item 7): `POLY(n)` inside braces and the
  inline `TABLE {expr} = (x,y) ...` are scan-only atoms. An unresolved `V()` or `I()` read says
  Xyce stops on it, and a `$G` read resolves only when something connects it; a path into an
  instance is classified as an `.IC` condition's node is; an `I()` of an element outside the
  shared current table is a `CONTROL_SOURCE_MISMATCH`; a device accessor (`R1:R`) is an
  `UNRESOLVED_PARAM` warning; a `.FUNC` body gives no reads.
- **S and W** (`XY-SWV-001`, `XY-SWC-001`, `XY-SWG-001`): S writes four nodes and the model
  (`VoltageSwitch`), or two nodes, the model and `CONTROL=` with a braced, quoted or bare
  expression (`ExpressionSwitch`, whose reads join the scan); W two nodes, a controlling source
  (`X1:Vq` kept as text) and the model; each then `ON` or `OFF`. A model named `on` or `control`
  is the model. Another node count, both states or one twice, `ON=v`, a state after `CONTROL=`,
  `CONTROL=` twice, on W or on the four-node form, and any trailing field (no instance
  parameters) are refused. Every form takes a VSWITCH, ISWITCH or SWITCH model; another type,
  ngspice's SW and CSW included, is a `MODEL_TYPE_MISMATCH` that says Xyce stops.
- **Evidence** (B6): the solver tests `tests/solver/test_xyce_controlled_probes.py` and
  `tests/solver/test_xyce_switch_probes.py`, and the corpus families `controlled_basic` (with a
  CRLF twin and the table `tablefile` reads) and `controlled_rejects`. Xyce runs most of what the
  library refuses here (a bare gain name, a form without `=`, a parameter written twice or ignored,
  a braced formula over a `+` line), reads `value` as E's third field as the `VALUE` keyword (now
  refused), and
  crashes at setup on a constant `CONTROL=`: rows of [discrepancies.md](./discrepancies.md).

X-M6 ([decision 0033](../../decisions/0033-xyce-lines-and-y-types.md)) reads the transmission
lines T and O (B2), the Y designator (B3) and five Y devices (B4):

- **T** (`XY-TLL-001`): four nodes, then `Z0=` (or `ZO=`) and the length as `TD=` or `F=` with an
  optional `NL=`, each an instance value. Both impedance spellings, a name written twice, no
  length, `TD=` with `F=`, `NL=` without `F=`, a name outside the list (`IC=` with the hint that
  Xyce's T takes no initial condition), a listed name without `=` and any other field are
  refused.
- **O** (`XY-LTR-001`): four nodes and a required LTRA model, then nothing; another model type is
  a `MODEL_TYPE_MISMATCH` that says Xyce stops.
- **Words on `.MODEL`** (`XY-MOD-002`): a bare word among the parameters (ngspice's LTRA flags
  among them) is refused, as Xyce ignores it; a word as a value is read only as `TRUE` or `FALSE`
  of a logical parameter (LTRA's options, LIN's `ISC_FD`, MEMRISTOR's `RESNOISE` and `XNOISE`;
  `model/xyce-values.json`), and a word, a number or a string in double quotes as the path of a
  path parameter (LIN's `TSTONEFILE`, MEMRISTOR's `FXPDATA` and `FXMDATA`), kept as text and never
  read; `T`, `F`, other words (a `.PARAM` name among them, which Xyce reads: write `{p}`), other
  strings and a path in braces or single quotes are refused.
- **The Y designator** (`XY-YDS-001`, B3; decision X-D4): a Y line writes its type and its name as
  two fields, with blanks, `+` lines or comments between them, and the designator is the two joined
  by `!` as written, `YDELAY!d1`, with one span over both fields; references and lookups use that
  form. The type is one of YTRANSLINE, YDELAY, YLIN, YACC and YMEMRISTOR; the excluded types (X-M7,
  below) are `UnsupportedConstruct` by their own rows in [devices.md](./devices.md); the type and the name in
  one field (`YDELAY!d1`), and any other type, are a `ParseError`. A designator with a blank whose
  first word is one of the five gets the hint to write the `!` form (X-M6 R1).
- **The five Y devices** (B4; decision 0033 item 7): YTRANSLINE (`XY-YTL-001`, a `LumpedLine`: two
  nodes, a TRANSLINE model, `LEN=` required and `LUMPS=`), YDELAY (`XY-YDL-001`, an `IdealDelay`:
  four nodes, no model, `TD=` required and three logical parameters), YLIN (`XY-YLN-001`, a
  `LinearDevice`: an even number of nodes, at least two, and a LIN model), YACC (`XY-YAC-001`, an
  `AcceleratedMass`: three nodes, `V0=` and `X0=`) and YMEMRISTOR (`XY-YMR-001`, a `Memristor`: two
  nodes, a MEMRISTOR model, `IVRELATION=` and `XO=`). After the name every name is classified by
  its place; another node count, a name after the nodes and the model, a listed parameter without
  `=`, a name outside the closed list, a parameter written twice, a positional value and a missing
  `LEN=` or `TD=` are refused. Another model type is a `MODEL_TYPE_MISMATCH` that says Xyce stops.
- **Evidence** (B6): the solver tests `tests/solver/test_xyce_line_probes.py`,
  `tests/solver/test_xyce_ydevice_probes.py` and the X-M6 edits in
  `tests/solver/test_xyce_edit_results.py`, and the corpus families `lines_basic` (with a CRLF twin
  and the Touchstone file YLIN reads) and `lines_rejects`. Xyce runs much of what the library
  refuses here (a parameter without `=` when a value follows it, both `Z0=` and `ZO=`, `NL=`
  beside `TD=`, O's extra node, a bare word on `.MODEL`, a `.PARAM` name as a `.MODEL` value, a
  word before a Y model, YDELAY's DELAY model, an undocumented `M=` on YLIN), stops on `T` and `F` as logical values and on O without its model or with `IC=`, which
  the manual allows, and runs T and O in `.AC` as a through-connection: rows of
  [discrepancies.md](./discrepancies.md).

X-M7 ([decision 0034](../../decisions/0034-xyce-digital-devices-and-exclusions.md)) reads the digital
device U (B2; `XY-DIG-001`, a `DigitalDevice`):

- **The line:** `U<name> <type>[(N)] <power> <ground> <inputs> <outputs> <model>`, with a closed
  list of types in any case, and `(N)` required on AND, NAND, OR and NOR (an integer literal of at
  least 2) and elsewhere only the type's true input count. Gaps may stand before `(`, inside the
  parentheses and before `)`. The type and N give the node count, so every name is classified by
  its place; the model is required and of type DIG (another type is a `MODEL_TYPE_MISMATCH` that
  says Xyce stops).
- **The designator** is Xyce's name, `U<type>!<name>[!<N>]` as written (`UINV!1`, `UAND!1!2`), so
  `.STEP` and `.DC` targets, paths and uniqueness follow it; `U1` is a `KeyError` or `EditError`
  that names the form.
- **Parameters:** `IC1=` and `IC2=`, and `IC=` with one value or two and a comma; `TRUE` and
  `FALSE` are names, and `T`, `F`, any other word, `"TRUE"`, a bare expression in `IC=`, and IC2 or
  a second value on a type with one output are refused.

It also decides the exclusions (B3; decision X-D6, decision 0034 items 9 to 12; `XY-UNS-001`): 58 Y
types have the status `excluded` ([devices.md](./devices.md)), the deprecated digital types, the
power-grid types, YPDE, YNEURONPOP and 34 that Xyce 7.10 recognises and the manuals mostly do not name.
Each is `UnsupportedConstruct`, "<TYPE> device, out of scope on Xyce", with the line to write where
one is equivalent ("write a U line" on the digital types, "write an R line" on YR). YMIL and YMIN,
which are only Xyce's internal names, are a `ParseError` that says to write a K line.

**Evidence** (B5): the solver tests `tests/solver/test_xyce_digital_probes.py`,
`tests/solver/test_xyce_exclusion_probes.py` and the X-M7 edits in
`tests/solver/test_xyce_edit_results.py`, the corpus families `digital_basic` (with a CRLF twin) and
`digital_rejects`, and five Y fixtures of `lines_rejects`. Xyce runs much of what the library refuses
on a U line (a gate with no input, other spellings of `(N)`, a wrong `(N)` or a second IC value that it
ignores, quoted values, a `.PARAM` name in `IC=`, a comma first on a `+` line) and runs the excluded
types, and it stops on some of what the library reads (a node that names a DIG model, an IC moved by
`.STEP` or a solution variable, DIG contents): rows of [discrepancies.md](./discrepancies.md).

Every other line is refused (`XY-UNS-001`): no letter is planned any more; A and N, not Xyce letters, are a
`ParseError`; `.PREPROCESS REMOVEUNUSED` is read since X-M4, as an `UnknownDirective` (`XY-PRE-003`). A `+` line with only the title, comments and blank
lines before it joins nothing and is a `ParseError`, as on Xyce. `$` and `//` are not comments, so
at the start of a line they are a `ParseError`. `rkm=True` is a `ValueError`.

Every difference between the manuals, Xyce and the library is a row of
[discrepancies.md](./discrepancies.md), with a category that says which side the library follows
([decision 0029](../../decisions/0029-xyce-discrepancy-categories.md)): `manual` (the manual is
precise, Xyce lenient or buggy), `imprecise` (Xyce fills a gap in the manual), `manual-error`
(the manual is wrong; the library follows Xyce) or `library-limit` (the library's model cannot
express or check the form). Its sections sort the rows by what the library does beside Xyce.
It holds 195 rows (counted at X-M8 B5 from the table; no test checks these counts):

| Section | Rows | `manual` | `imprecise` | `manual-error` | `library-limit` |
|---|---:|---:|---:|---:|---:|
| Forms Xyce runs and the library refuses | 92 | 73 | 19 | 0 | 0 |
| Forms the manual and Xyce accept and the library refuses | 9 | 0 | 0 | 0 | 9 |
| Forms the library reads and Xyce stops on or ignores | 43 | 10 | 0 | 0 | 33 |
| Forms the library reads or refuses as Xyce does, against the manual | 18 | 0 | 0 | 18 | 0 |
| Where the manual is silent or imprecise | 33 | 0 | 33 | 0 | 0 |
| **All** | **195** | **83** | **52** | **18** | **42** |

- **Xyce runs, the library refuses** (`manual`, `imprecise`): Xyce runs without `.END`, ignores
  text after it and on its line, warns on an unknown dot-command and ignores it, takes commas in
  `.GLOBAL`, `"` and non-ASCII in names, a few number forms that no list holds, trailing letters on
  a later `.DATA` value and the `.PREPROCESS ADDRESISTORS` value, blanks in a bare `.PARAM` value,
  a blank before a function's `(`, some reserved and built-in names, which it ignores, a second
  field on `.INC`, nested braces outside B, and, on element lines, the ngspice order of R, C and L,
  an R without a value, a value written twice, one inductor on K without a model, a number before
  D's model, a comma on a source line and `:` in a designator; on sources a function before `AC`,
  `name=` arguments, extra or unbalanced arguments and an odd PWL, and a P line without `port=` or
  with an odd port; on transistors extra nodes, a model named by a number and an area after a
  parameter; `.PREPROCESS REMOVEUNUSED` letters apart or with a trailing comma; on `.MODEL` a bare
  word or a `.PARAM` name as a value; on E, F, G, H, B, S and W a bare expression as F's and H's gain, a keyword without
  `=`, a repeated `VALUE=`, `V=` or `CONTROL=`, a bare name as a TABLE value or a POLY
  coefficient, `POLY(0)`, a switch's `ON=` or a state after `CONTROL=`, and text after the gain or
  the model, which it ignores; on T, O and the Y devices parameters without `=`, extra nodes and undocumented models
  and types; on U a gate with no input, a wrong `(N)`, quoted values and `IC2=` on one output; on
  directives a repeated `.TRAN` flag, extra fields on `.OP`, a one-value `LIST`, two sweeps on one
  `.STEP` line, an unknown or a missing `.OPTIONS` package, a bare word after an option, the `TR`
  mode and print type, a `.PRINT` without an output variable, a table without its bare
  `.ENDDATA`, and directives in a body, which it silently ignores.
- **The manual and Xyce accept, the library refuses** (`library-limit`): a bare `AC`, a bare
  parameter name as the gain of E, F, G and H, a braced or quoted formula over a `+` line, a bare
  expression more than three parentheses deep, a comma first on a `+` line in U's `IC=`, and the
  documented excluded Y types (the deprecated digital and power-grid types, YPDE and YEXT).
- **The library reads, Xyce stops on or ignores** (`manual`, `library-limit`): a schedule after
  tstart, the full `.TRAN` form and a zero-argument `.FUNC`, which the library reads as the manual
  writes them; `.PCE`; a `.PRINT` type that does not agree with the first analysis, which the
  manual says is not processed (`PRINT_TYPE_MISMATCH` warns); a positional area before parameters
  or a bare `off`, a second M that selects a bin of a set, an unquoted `tablefile` name and a
  constant `CONTROL=`; and what the library does not check: R's and D's parameter lists (the union
  of their levels' tables), node counts and models by LEVEL and a Q's unknown LEVEL, the `DEC` and
  `OCT` point counts, ngspice's `.save v(2)`, a `_CONT` measure type, a `.MEAS` mode or `.LIN`
  against the analysis, a `.PRINT` line's output variables, `µ` or other letters inside braces,
  PWL's `R=`, files that are missing, `.LIN` port numbers, bin selection, `.PREPROCESS
  REMOVEUNUSED`, a `.FUNC` body's reads, `V()` and `I()` where Xyce forbids them, paths through an
  instance, currents and accessors Xyce does not read, T and O in `.AC`, a LEVEL in switch, LTRA
  and TRANSLINE models, the contents of LTRA, MEMRISTOR and LIN models, the parameters a model's
  type has, YTRANSLINE's `LUMPS` and YDELAY's `TD`, `.STEP` of a device without a default
  parameter, YLIN's nodes against its file, a U node that names a DIG model and a swept U
  `IC=`.
- **The library follows Xyce against the manual** (`manual-error`): `//` is no comment, `µ` no
  scale factor, a bracketed `[s]` is a node name, a `.SUBCKT` needs a port, `PARAMS:` takes no
  comma, a one-field `.LIB` opens a block, a `.DATA` table needs its name, a repeated `.PARAM`
  resolves to the first definition, two `.OPTIONS OUTPUT` lines both apply, PAT's repeat count is
  `R=` only, `TNODEOUT` needs a value, MEXTRAM 504 and 505 take four and five nodes, TABLE needs a
  pair and POLY a coefficient, O needs its model and takes no `IC=`, `NOSTEPLIMIT=1` does not turn
  the step limit off, and `T` and `F` are no logical values.
- **The manual is silent or imprecise** (`imprecise`): the readings that rest on Xyce alone.

The records of X-M1, X-M2, X-M2.1, X-M3, X-M4, X-M5, X-M6 and X-M7 are
[archive/xyce/xm1-tasks.md](../../design/archive/xyce/xm1-tasks.md),
[archive/xyce/xm2-tasks.md](../../design/archive/xyce/xm2-tasks.md),
[archive/xyce/xm2.1-tasks.md](../../design/archive/xyce/xm2.1-tasks.md),
[archive/xyce/xm3-tasks.md](../../design/archive/xyce/xm3-tasks.md),
[archive/xyce/xm4-tasks.md](../../design/archive/xyce/xm4-tasks.md),
[archive/xyce/xm5-tasks.md](../../design/archive/xyce/xm5-tasks.md),
[archive/xyce/xm6-tasks.md](../../design/archive/xyce/xm6-tasks.md) and
[archive/xyce/xm7-tasks.md](../../design/archive/xyce/xm7-tasks.md).

## Validation status

Status words have the meanings of
[decision 0008](../../decisions/0008-validation-status-and-solver-harnesses.md);
`tests/architecture/test_spec_coverage.py` checks each against its evidence and this table against
the entries. The probes (`tests/solver/test_xyce_*.py`) ran on XyceNF Release 7.10.0, which each
entry records under `validated_on`. `validated_on` records an entry's first validation
([decision 0035](../../decisions/0035-xyce-public-dialect.md) item 9): a task that later extended
an entry did not always add a date (`XY-MOD-001` is dated 2026-11-15, though its model types grew
in X-M4 and X-M6), and a full solver run reruns every entry without adding one. A new Xyce
version is validated by appending to it (decision 0024 item 5). An entry they confirm is validated, and one whose reading rests
only on the binary is observed; `XY-UNS-001` is a refusal of the library's own choice, validated in that
the solver runs the documented types it excludes. "Tests" counts an entry's test references: those outside `tests/solver/`,
then the solver probes, which run only where the solver is installed. The table and its totals line
are the output of `python -m tests.support.spec_coverage xyce`.

| Entry | Construct | Status | Tests | Validated on |
|---|---|---|---|---|
| [XY-ACA-001](./specs/XY-ACA-001.yaml) | .AC small-signal analysis (a sweep, or DATA=) | validated | 5 + 5 solver | xyce XyceNF Release 7.10.0 (2026-11-16) |
| [XY-BEH-001](./specs/XY-BEH-001.yaml) | B behavioural source lines (V= or I= and an expression; M, RCCONST, SMOOTHBSRC, TEMP) | validated | 6 + 12 solver | xyce XyceNF Release 7.10.0 (2026-11-28) |
| [XY-BJT-001](./specs/XY-BJT-001.yaml) | Q bipolar transistor lines (3 to 5 nodes, area, OFF, IC= and the closed parameter list) | validated | 9 + 18 solver | xyce XyceNF Release 7.10.0 (2026-11-23) |
| [XY-CCC-001](./specs/XY-CCC-001.yaml) | F current-controlled current source lines (a controlling source and a gain, or POLY) | validated | 6 + 9 solver | xyce XyceNF Release 7.10.0 (2026-11-28) |
| [XY-CCV-001](./specs/XY-CCV-001.yaml) | H current-controlled voltage source lines (a controlling source and a gain, or POLY) | validated | 4 + 8 solver | xyce XyceNF Release 7.10.0 (2026-11-28) |
| [XY-CNT-001](./specs/XY-CNT-001.yaml) | `+` continuation lines, across blank, comment and indented lines | validated | 7 + 4 solver | xyce XyceNF Release 7.10.0 (2026-11-15) |
| [XY-COM-001](./specs/XY-COM-001.yaml) | comments (`*` lines, `;` lines and `;` at the end of a line) | validated | 6 + 3 solver | xyce XyceNF Release 7.10.0 (2026-11-15) |
| [XY-CTL-001](./specs/XY-CTL-001.yaml) | shared shape of the dependent sources E, F, G and H (the gain, the controlling source, the refused gain forms) | validated | 10 + 13 solver | xyce XyceNF Release 7.10.0 (2026-11-28) |
| [XY-DAT-001](./specs/XY-DAT-001.yaml) | the .DATA ... .ENDDATA table (an opaque named block) | validated | 9 + 7 solver | xyce XyceNF Release 7.10.0 (2026-11-16) |
| [XY-DCA-001](./specs/XY-DCA-001.yaml) | .DC sweeps (any number, each LIN, DEC, OCT or LIST) | validated | 6 + 5 solver | xyce XyceNF Release 7.10.0 (2026-11-16) |
| [XY-DCA-002](./specs/XY-DCA-002.yaml) | DATA=table on .AC, .DC and .STEP | validated | 6 + 6 solver | xyce XyceNF Release 7.10.0 (2026-11-16) |
| [XY-DIG-001](./specs/XY-DIG-001.yaml) | U digital device lines (type, (N), power, ground, inputs, outputs, a DIG model, IC1=, IC2= and IC=) | validated | 34 + 50 solver | xyce XyceNF Release 7.10.0 (2026-12-02) |
| [XY-DIO-001](./specs/XY-DIO-001.yaml) | D diode lines (model, positional area, flags and parameters) | validated | 4 + 3 solver | xyce XyceNF Release 7.10.0 (2026-11-16) |
| [XY-DIR-001](./specs/XY-DIR-001.yaml) | the closed list's untyped dot-commands (.FOUR, .FFT, .RESULT, .SAVE, .SENS, .NOISE, .HB, .LIN, .SAMPLING, .EMBEDDEDSAMPLING, .PCE) as UnknownDirective | observed | 11 + 11 solver | xyce XyceNF Release 7.10.0 (2026-11-16, 2026-11-22) |
| [XY-DIR-002](./specs/XY-DIR-002.yaml) | any other dot-command is refused (not an Xyce dot-command), with hints | validated | 8 + 8 solver | xyce XyceNF Release 7.10.0 (2026-11-16) |
| [XY-DIR-003](./specs/XY-DIR-003.yaml) | directives in a subcircuit body (the analyses, .STEP, .OPTIONS, .MEAS, .DATA and the untyped commands refused; .IC, .DCVOLT, .NODESET and .PREPROCESS allowed) | validated | 9 + 7 solver | xyce XyceNF Release 7.10.0 (2026-11-16) |
| [XY-ELM-001](./specs/XY-ELM-001.yaml) | element fields (node fields with `:` paths, instance parameters with bare values) | validated | 5 + 4 solver | xyce XyceNF Release 7.10.0 (2026-11-15) |
| [XY-END-001](./specs/XY-END-001.yaml) | required final .END statement | validated | 4 + 4 solver | xyce XyceNF Release 7.10.0 (2026-11-15) |
| [XY-FML-001](./specs/XY-FML-001.yaml) | formula expression syntax for reference scans (formula_xyce.lark) | validated | 10 + 5 solver | xyce XyceNF Release 7.10.0 (2026-11-15) |
| [XY-FML-002](./specs/XY-FML-002.yaml) | the POLY(n) and inline TABLE atoms of the formula scan (formula_xyce.lark) | validated | 5 + 4 solver | xyce XyceNF Release 7.10.0 (2026-11-28) |
| [XY-FUN-001](./specs/XY-FUN-001.yaml) | .FUNC user-defined functions | validated | 8 + 5 solver | xyce XyceNF Release 7.10.0 (2026-11-15) |
| [XY-GLB-001](./specs/XY-GLB-001.yaml) | .GLOBAL node names | validated | 5 + 1 solver | xyce XyceNF Release 7.10.0 (2026-11-15) |
| [XY-ICN-001](./specs/XY-ICN-001.yaml) | .IC and .DCVOLT initial conditions (V(node)=value or node value pairs) | validated | 9 + 10 solver | xyce XyceNF Release 7.10.0 (2026-11-16) |
| [XY-INC-001](./specs/XY-INC-001.yaml) | .INC, .INCL and .INCLUDE | validated | 3 + 2 solver | xyce XyceNF Release 7.10.0 (2026-11-15) |
| [XY-IND-001](./specs/XY-IND-001.yaml) | indented lines (a comment to Xyce, decision X-D1) | validated | 6 + 3 solver | xyce XyceNF Release 7.10.0 (2026-11-15) |
| [XY-IPN-001](./specs/XY-IPN-001.yaml) | closed instance-parameter lists of R, C, L and D | validated | 9 + 3 solver | xyce XyceNF Release 7.10.0 (2026-11-16) |
| [XY-JFT-001](./specs/XY-JFT-001.yaml) | J JFET lines (3 nodes, area and the closed parameter list) | validated | 8 + 11 solver | xyce XyceNF Release 7.10.0 (2026-11-23) |
| [XY-LBF-001](./specs/XY-LBF-001.yaml) | library file (no title, optional .end) | validated | 2 + 2 solver | xyce XyceNF Release 7.10.0 (2026-12-26) |
| [XY-LBS-001](./specs/XY-LBS-001.yaml) | section of a library file | validated | 4 + 3 solver | xyce XyceNF Release 7.10.0 (2026-12-27) |
| [XY-LIB-001](./specs/XY-LIB-001.yaml) | .LIB calls and .LIB/.ENDL definitions | validated | 8 + 4 solver | xyce XyceNF Release 7.10.0 (2026-11-15) |
| [XY-LTR-001](./specs/XY-LTR-001.yaml) | O lossy transmission line lines (four nodes and a required LTRA model) | validated | 11 + 13 solver | xyce XyceNF Release 7.10.0 (2026-12-01) |
| [XY-MEA-001](./specs/XY-MEA-001.yaml) | .MEASURE and .MEAS (a required mode of the closed list; the body kept as text) | observed | 5 + 11 solver | xyce XyceNF Release 7.10.0 (2026-11-16, 2026-11-22) |
| [XY-MES-001](./specs/XY-MES-001.yaml) | Z MESFET lines (3 nodes, area and the closed parameter list) | validated | 7 + 9 solver | xyce XyceNF Release 7.10.0 (2026-11-23) |
| [XY-MOD-001](./specs/XY-MOD-001.yaml) | .MODEL statements (parameters with or without parentheses; xyce model types) | validated | 8 + 4 solver | xyce XyceNF Release 7.10.0 (2026-11-15) |
| [XY-MOD-002](./specs/XY-MOD-002.yaml) | words on a .MODEL line (a bare word refused; TRUE or FALSE for a logical parameter; a path for a path parameter) | validated | 11 + 15 solver | xyce XyceNF Release 7.10.0 (2026-12-01) |
| [XY-MOS-001](./specs/XY-MOS-001.yaml) | M MOSFET lines (3 to 7 nodes, no area, OFF, IC=, TNODEOUT= and the closed parameter list) | validated | 17 + 19 solver | xyce XyceNF Release 7.10.0 (2026-11-23) |
| [XY-MUT-001](./specs/XY-MUT-001.yaml) | K mutual inductors (coupling and optional CORE model) | validated | 4 + 4 solver | xyce XyceNF Release 7.10.0 (2026-11-15) |
| [XY-NAM-001](./specs/XY-NAM-001.yaml) | node and device names (legal characters) | validated | 4 + 3 solver | xyce XyceNF Release 7.10.0 (2026-11-15) |
| [XY-NLS-001](./specs/XY-NLS-001.yaml) | the expression forms of E and G (VALUE=, VOL= on E, CUR= on G; braced, quoted or bare) | validated | 7 + 9 solver | xyce XyceNF Release 7.10.0 (2026-11-28) |
| [XY-NOD-001](./specs/XY-NOD-001.yaml) | .NODESET (the forms of .IC) | validated | 6 + 3 solver | xyce XyceNF Release 7.10.0 (2026-11-16) |
| [XY-NST-001](./specs/XY-NST-001.yaml) | netlist without .end (non-strict mode) | validated | 2 + 2 solver | xyce XyceNF Release 7.10.0 (2026-12-25) |
| [XY-NUM-001](./specs/XY-NUM-001.yaml) | numbers in device fields (scale factors and units) | observed | 4 + 6 solver | xyce XyceNF Release 7.10.0 (2026-11-15) |
| [XY-NUM-002](./specs/XY-NUM-002.yaml) | numbers in expressions and .PARAM values (units and the imaginary J) | observed | 2 + 3 solver | xyce XyceNF Release 7.10.0 (2026-11-15) |
| [XY-OPP-001](./specs/XY-OPP-001.yaml) | .OP operating point | validated | 4 + 4 solver | xyce XyceNF Release 7.10.0 (2026-11-16) |
| [XY-OPT-001](./specs/XY-OPT-001.yaml) | .OPTIONS and .OPTION packages (the manual's closed list; .OPTION SCALE) | observed | 8 + 9 solver | xyce XyceNF Release 7.10.0 (2026-11-16) |
| [XY-OPT-002](./specs/XY-OPT-002.yaml) | .OPTIONS items (name=value, comma lists, expressions in SAMPLES, INITIAL_INTERVAL pairs) | validated | 7 + 6 solver | xyce XyceNF Release 7.10.0 (2026-11-16) |
| [XY-PLY-001](./specs/XY-PLY-001.yaml) | POLY(n) on E, F, G and H (control nodes or sources, then numeric coefficients) | validated | 5 + 6 solver | xyce XyceNF Release 7.10.0 (2026-11-28) |
| [XY-POR-001](./specs/XY-POR-001.yaml) | P port (`port=` and `Z0=` between the DC and AC parts) | validated | 10 + 8 solver | xyce XyceNF Release 7.10.0 (2026-11-22) |
| [XY-PRE-001](./specs/XY-PRE-001.yaml) | .PREPROCESS REPLACEGROUND TRUE\|FALSE | validated | 7 + 5 solver | xyce XyceNF Release 7.10.0 (2026-11-15) |
| [XY-PRE-002](./specs/XY-PRE-002.yaml) | .PREPROCESS ADDRESISTORS ONETERMINAL\|NODCPATH value (an UnknownDirective), and any other .PREPROCESS word refused | validated | 6 + 4 solver | xyce XyceNF Release 7.10.0 (2026-11-16) |
| [XY-PRE-003](./specs/XY-PRE-003.yaml) | .PREPROCESS REMOVEUNUSED with a comma list of C, D, I, L, M, Q, R and V (an UnknownDirective) | validated | 6 + 8 solver | xyce XyceNF Release 7.10.0 (2026-11-23) |
| [XY-PRM-001](./specs/XY-PRM-001.yaml) | .PARAM assignments and function assignments | validated | 11 + 6 solver | xyce XyceNF Release 7.10.0 (2026-11-15) |
| [XY-PRM-002](./specs/XY-PRM-002.yaml) | .GLOBAL_PARAM | validated | 6 + 4 solver | xyce XyceNF Release 7.10.0 (2026-11-15) |
| [XY-PRT-001](./specs/XY-PRT-001.yaml) | .PRINT (a required print type of the closed list; the rest kept as text) | observed | 17 + 15 solver | xyce XyceNF Release 7.10.0 (2026-11-21, 2026-11-22) |
| [XY-RCL-001](./specs/XY-RCL-001.yaml) | R, C and L lines (the model before the value; R=, C=, L= and Q=; the geometry forms) | validated | 17 + 8 solver | xyce XyceNF Release 7.10.0 (2026-11-16) |
| [XY-SAV-001](./specs/XY-SAV-001.yaml) | .SAVE (an UnknownDirective, never a SaveDirective) | validated | 3 + 3 solver | xyce XyceNF Release 7.10.0 (2026-11-16) |
| [XY-SBD-001](./specs/XY-SBD-001.yaml) | .SUBCKT/.ENDS subcircuit definitions (ports, `PARAMS` defaults, nesting) | validated | 20 + 8 solver | xyce XyceNF Release 7.10.0 (2026-11-16) |
| [XY-SRC-001](./specs/XY-SRC-001.yaml) | V and I independent sources, DC and AC parts, then a transient function | validated | 4 + 3 solver | xyce XyceNF Release 7.10.0 (2026-11-15) |
| [XY-SRC-002](./specs/XY-SRC-002.yaml) | transient source functions PULSE, SIN, EXP and SFFM, and the argument list shared by every function | validated | 13 + 7 solver | xyce XyceNF Release 7.10.0 (2026-11-22) |
| [XY-SRC-003](./specs/XY-SRC-003.yaml) | PAT pattern source function (the DATA bit string and `R=`) | validated | 7 + 6 solver | xyce XyceNF Release 7.10.0 (2026-11-22) |
| [XY-SRC-004](./specs/XY-SRC-004.yaml) | PWL piecewise linear source function (pairs or FILE, `TD=` and `R=`) | validated | 9 + 9 solver | xyce XyceNF Release 7.10.0 (2026-11-22) |
| [XY-STP-001](./specs/XY-STP-001.yaml) | .STEP parametric sweep (one sweep per line) | validated | 11 + 9 solver | xyce XyceNF Release 7.10.0 (2026-11-16) |
| [XY-STP-002](./specs/XY-STP-002.yaml) | sweep targets of .DC and .STEP (names, `dev:param`, `model:param`, paths, TEMP) | validated | 4 + 5 solver | xyce XyceNF Release 7.10.0 (2026-11-16) |
| [XY-STR-001](./specs/XY-STR-001.yaml) | netlist structure (title line, body lines, blank lines, final .END) | validated | 8 + 6 solver | xyce XyceNF Release 7.10.0 (2026-11-15) |
| [XY-SUB-001](./specs/XY-SUB-001.yaml) | X subcircuit calls (nodes, optional `PARAMS`, `M=`) | validated | 7 + 5 solver | xyce XyceNF Release 7.10.0 (2026-11-16) |
| [XY-SWC-001](./specs/XY-SWC-001.yaml) | W current-controlled switch lines (two nodes, a controlling source, a model and an optional ON or OFF) | validated | 6 + 11 solver | xyce XyceNF Release 7.10.0 (2026-11-28) |
| [XY-SWG-001](./specs/XY-SWG-001.yaml) | the generic S switch (two nodes, a model, an optional ON or OFF and CONTROL=) | validated | 6 + 16 solver | xyce XyceNF Release 7.10.0 (2026-11-28) |
| [XY-SWV-001](./specs/XY-SWV-001.yaml) | S voltage-controlled switch lines (four nodes, a model and an optional ON or OFF) | validated | 6 + 13 solver | xyce XyceNF Release 7.10.0 (2026-11-28) |
| [XY-TBL-001](./specs/XY-TBL-001.yaml) | TABLE on E and G (a braced, quoted or bare expression, =, then (x,y) pairs) | validated | 6 + 8 solver | xyce XyceNF Release 7.10.0 (2026-11-28) |
| [XY-TLL-001](./specs/XY-TLL-001.yaml) | T lossless transmission line lines (four nodes and the closed list Z0, ZO, TD, F, NL) | validated | 9 + 10 solver | xyce XyceNF Release 7.10.0 (2026-12-01) |
| [XY-TRN-001](./specs/XY-TRN-001.yaml) | .TRAN transient analysis (NOOP, UIC and a schedule) | validated | 10 + 9 solver | xyce XyceNF Release 7.10.0 (2026-11-16) |
| [XY-TTL-001](./specs/XY-TTL-001.yaml) | first-line title | validated | 1 + 3 solver | xyce XyceNF Release 7.10.0 (2026-11-15) |
| [XY-TTL-002](./specs/XY-TTL-002.yaml) | dot-command on line 1 of a netlist | validated | 1 + 1 solver | xyce XyceNF Release 7.10.0 (2026-12-26) |
| [XY-UNS-001](./specs/XY-UNS-001.yaml) | lines the dialect does not read (element lines of an excluded Y type or a planned letter, `+` lines after a refused line) | validated | 13 + 19 solver | xyce XyceNF Release 7.10.0 (2026-12-02) |
| [XY-VAL-001](./specs/XY-VAL-001.yaml) | expression values (braces, single quotes, bare expressions without blanks) | validated | 9 + 6 solver | xyce XyceNF Release 7.10.0 (2026-11-15) |
| [XY-VCC-001](./specs/XY-VCC-001.yaml) | G voltage-controlled current source lines (gain, VALUE=, CUR=, TABLE, POLY; M) | validated | 7 + 7 solver | xyce XyceNF Release 7.10.0 (2026-11-28) |
| [XY-VCV-001](./specs/XY-VCV-001.yaml) | E voltage-controlled voltage source lines (gain, VALUE=, VOL=, TABLE, POLY) | validated | 5 + 7 solver | xyce XyceNF Release 7.10.0 (2026-11-28) |
| [XY-XTR-001](./specs/XY-XTR-001.yaml) | shared transistor line shape (Q, M, J, Z), with the model types, binned M models, the node count against the model's LEVEL and the area edits | validated | 32 + 26 solver | xyce XyceNF Release 7.10.0 (2026-11-23) |
| [XY-YAC-001](./specs/XY-YAC-001.yaml) | YACC accelerated mass lines (three nodes, no model, V0= and X0=) | validated | 10 + 6 solver | xyce XyceNF Release 7.10.0 (2026-12-01) |
| [XY-YDL-001](./specs/XY-YDL-001.yaml) | YDELAY ideal delay lines (four nodes, no model, TD= and three logical parameters) | validated | 21 + 8 solver | xyce XyceNF Release 7.10.0 (2026-12-01) |
| [XY-YDS-001](./specs/XY-YDS-001.yaml) | the Y designator (the type and the name as two fields, joined as `Y<type>!<name>`; the closed list of Y types) | validated | 24 + 12 solver | xyce XyceNF Release 7.10.0 (2026-12-01, 2026-12-02) |
| [XY-YLN-001](./specs/XY-YLN-001.yaml) | YLIN linear device lines (an even number of nodes and a LIN model) | validated | 9 + 11 solver | xyce XyceNF Release 7.10.0 (2026-12-01) |
| [XY-YMR-001](./specs/XY-YMR-001.yaml) | YMEMRISTOR memristor lines (two nodes, a MEMRISTOR model, IVRELATION= and XO=) | validated | 14 + 12 solver | xyce XyceNF Release 7.10.0 (2026-12-01) |
| [XY-YTL-001](./specs/XY-YTL-001.yaml) | YTRANSLINE lumped transmission line lines (two nodes, a TRANSLINE model, LEN= and LUMPS=) | validated | 12 + 10 solver | xyce XyceNF Release 7.10.0 (2026-12-01) |

84 entries: 78 validated, 6 observed, 0 disputed, 0 documented.

## Lookaround terminals

As for ngspice ([ngspice README](../ngspice/README.md#lookaround-terminals)): Lark's strict mode
checks equal-priority collisions only for terminals interegular can model, so it skips a terminal
with a lookaround it cannot read, and `UNCHECKED_TERMINALS` in
`tests/architecture/test_contracts.py` lists them. The xyce grammar has twelve, each reviewed by
hand (Lark 1.3.1; X-M0 to X-M7, and again at X-M8 against the grammar of this commit, A1 and B5).
`.N` is a terminal's priority. The counts in "Candidate in" are parse states, from
`build_parser(Dialect.XYCE).parser.lexer.lexers` (3233 states); a same-priority overlap was checked
by matching each competitor's pattern on the contested text. The blocks are a `.LIB` definition and a
`.DATA` table.

| Terminal | Matches | Candidate in | Competitors | Why no collision |
|---|---|---|---|---|
| `BARE_FORMULA.5` | an expression without blanks: no `= , ; ( ) { } ' "` or non-ASCII outside parentheses, `[<>!=]=`, parentheses three deep; its lookahead refuses a word that begins like a number and runs to the end of the field | 54: `.PARAM` and `.GLOBAL_PARAM` values, instance-parameter values (T, Y and U parameters included), E's and G's expression forms, and the gain's place of E, F, G and H (to be refused) | at 5: `NL`; above: `GAIN_KEY.6`, `DIG_WORD.6`, `YDL_WORD.6`, `SEP`, `TRAILING_COMMENT.12`, `INDENTED_TRAILING.12`, `WS`, `CONT`; below: `NUMBER`, `EXPR_NUMBER`, `BRACE_FORMULA`, `QUOTE_FORMULA`, `STRING_VALUE` | `NL` is a line end, which it excludes. The lookahead leaves numbers (and the number forms the readers refuse) to `NUMBER`/`EXPR_NUMBER`. It cannot begin with `{`, `'` or `"`. The .6 words take a one-word value or a `name=` by design. Blanks, `;` and line ends are excluded, and its states follow `=` on the same line, so the gap terminals never compete |
| `B_BARE_FORMULA.5` | as `BARE_FORMULA`; its parentheses may also hold `"…"` without blanks | 5: B's expression after `V=`/`I=` | at 5: `NL`; above: `SEP`, `TRAILING_COMMENT`, `INDENTED_TRAILING`, `WS`, `CONT`; below: `NUMBER`, `B_BRACE_FORMULA.4`, `QUOTE_FORMULA` | as `BARE_FORMULA`, which is not offered there |
| `BLANK_TAIL.12` | blanks not followed by a blank, `,`, `;`, a line end, or the next `name=`/`name(…)=`, then the rest of the line | 48: right after a `.PARAM`/`.GLOBAL_PARAM` value | at 12: `TRAILING_COMMENT`, `INDENTED_TRAILING`; below: `CSEP.11`, `SEP.10`, `WS`, `CONT`, `NL` | `INDENTED_TRAILING` matches the same text (`  x`) but only right after a line end. These states follow a value token, and no value token ends at a line end, so the two never meet at one position. `TRAILING_COMMENT`'s `;` alternative starts with `;`. The lookaheads leave `SEP`/`CSEP` every blank before a field, a comma, `;` or a line end |
| `BLOCK_TEXT.2` | a non-blank, then text to the end of the line (a lone CR is text) | 20: the lines of a `.LIB` definition | above: `BLOCK_DOT_NAME.4`, `ENDL_KW.4`, `LINE_END`, `NL`, `CONT`, `WS` | No competitor at its priority; it is the fallback. No state offers it beside a statement start (`test_no_lexer_state_offers_a_block_line_and_a_statement_start`). `CONT` joins a `+` line to the block line before it, which is harmless in opaque text |
| `COMMENT_LINE.3` | `*` or `;` to the end of the line | 1175: line starts | at 3: `PLUS_LINE`; above: the designator and dot-keyword terminals (.4), `INDENTED_LINE.10`, `LINE_END`, `WS`, `CONT` | Disjoint by first character: no designator or keyword starts with `*` or `;`, and `INDENTED_LINE` excludes `*` and `;` after its blanks. No line-start state offers `TRAILING_COMMENT`, whose `*` alternative would outrank it |
| `INDENTED_LINE.10` | blanks, then a character other than a blank, `+`, `*` or `;`, then the rest of the line | 1175: line starts | below only: the line-start terminals, `WS.9`, `CONT` | Nothing at or above its priority. It outranks `WS`, so an indented line is one token; a line of blanks stays `WS` + `LINE_END`. `INDENTED_TRAILING` is never offered at a line start |
| `INDENTED_TRAILING.12` | right after a line end (lookbehind): blanks, then a character other than a blank, `+`, `*` or `;`, then the rest of the line | 1635: every gap of a statement | at 12: `TRAILING_COMMENT`, `BLANK_TAIL`; below: `CSEP`, `EQ`, `SEP`, `NL`, `CONT`, `WS` and 109 field terminals | Inside a statement only `SEP`'s third alternative ends at a line end, and its lookahead guarantees the next line is a skipped line. The first non-blank separates it from `TRAILING_COMMENT`'s indented `*`/`;` and from a `+` line (`SEP`'s first alternative). `BLANK_TAIL` is offered only after a value, never after a line end. It outranks `SEP`, whose blank alternative also matches its leading blanks, and no field terminal starts with a blank |
| `PLUS_LINE.3` | `+` to the end of the line | 1163: line starts after the first statement | at 3: `COMMENT_LINE`; above: as `COMMENT_LINE` | Disjoint by first character; `INDENTED_LINE` excludes `+`, and `WS` takes the blanks before an indented `+`. In practice it is reached only after a refused line ending in `REST_TEXT … NL`, since after any read statement `SEP` takes the `+` line |
| `REST_TEXT.2` | a non-blank, then text to the end of the line | 243: the tails of refused forms | above: `NL`, `CONT`, `WS`, `SEP`, `TRAILING_COMMENT`, `INDENTED_TRAILING`, `EQ.11`, `INST_KEY.3`, `B_QUANTITY_KW`/`B_LT_QUANTITY_KW`/`B_PARAM_KW.4`, `EV_PARAM_KW.4`, `G_PARAM_KW.4` | No competitor at its priority; it is the fallback. Where a `;`, `=` or `name=` could begin it, the higher terminal wins on purpose (a comment, TABLE's `=`, T's `name=`). It never starts with a blank or a line end |
| `SEP.10` | blanks; or a line end and a `+` line's `+`; or a line end whose lookahead finds blank, comment or indented lines and then a `+` line | 1637: the gaps of statements | above: `CSEP.11`, `EQ.11`, `BLANK_TAIL.12`, `TRAILING_COMMENT.12`, `INDENTED_TRAILING.12`; below: `NL.5`, `CONT.7`, `WS.9`, the field terminals | It outranks `NL` and `CONT`, so a line end that a `+` line joins is a separator; the third alternative needs the `+` line. `CSEP` and `EQ` take blanks around `,` and `=`, and `BLANK_TAIL`'s lookaheads give it back every blank before a field. Fields never start with a blank or a line end. No line-start state offers it |
| `TITLE_TEXT.2` | any text to the end of the line | 1: line 1 | `LINE_END`, `WS`, `CONT` | No competitor at its priority; xyce has no `TITLE_KW` |
| `TRAILING_COMMENT.12` | `;` to the end of the line; or, right after a line end, a `*` line or an indented `*`/`;` line | 1637: the gaps of statements, and after `.END` | at 12: `BLANK_TAIL`, `INDENTED_TRAILING`; below: `SEP`, `CSEP`, `EQ`, `NL`, `LINE_END` (the `.END` state only) and 110 field terminals | Of its competitors only `REST_TEXT` can start with `;`, and a `;` there is a comment, as Xyce reads it. The other alternatives match only after `SEP`'s third alternative, on a skipped line. The first non-blank separates it from `INDENTED_TRAILING`, and `BLANK_TAIL` never stands after a line end. It is never offered at a line start, so `COMMENT_LINE` keeps `*` lines there |

### Lookahead terminals Lark checks

These terminals hold only lookaheads that interegular can model, so Lark's strict mode checks them
for collisions like any other terminal. The rows say why each matches where it does; they have no
state counts.

| Terminal | Matches | Candidate in | Competitors | Why no collision |
|---|---|---|---|---|
| `DOT_NAME.4` | one of the closed list's untyped commands (`.print`, `.four`, `.fft`, `.result`, `.sens`, `.noise`, `.hb`, `.lin`, `.sampling`, `.embeddedsampling`, `.pce`), in any case, when a blank, `;` or a line end follows (a lookahead; X-M2 B4) | line starts | the keywords (`END_KW.4`, `MODEL_KW.4`, `LIB_KW.4`, `PARAM_KW.4`, `PREPROCESS_KW.4`, …) and `XY_SAVE_KW.4` at its priority | Its words are none of the keywords' and no keyword is a prefix of one (`.lin` against `.lib`, `.pce` against `.param`), and the lookahead makes `.prints` or `.linx` no match, so such a word matches no terminal and is refused (XY-DIR-002). Lark now checks it for collisions; it was unchecked before B4, when it matched any dot-name but `.ends` and `.endl`. |
| `XY_SAVE_KW.4` | `.save` in any case, when a blank, `;` or a line end follows (a lookahead; X-M2 B4) | line starts | as `DOT_NAME` | As `DOT_NAME`, whose list it completes; core.lark's `SAVE_KW` is not imported, so `.save` is never ngspice's `save_stmt`. |
| `INST_KEY.3` | a letter or `_`, then name characters, when a `=` follows (a lookahead) | after an element's fixed fields | `WORD.2`, `NODE_WORD.2`; at its priority `NUMBER.3`, `PARAMS_KW.3`, `XFN_KW.3`, `PAT_KW.3`, `PWL_NAME_KW.3`; above: the parameter keywords below | It outranks the names, so a name before `=` is a parameter; it starts with a letter, so no number, and it holds no `:`, so no `PARAMS:`. On R, C, L and D it is the name outside the letter's list, which the keywords outrank. |
| `TC_KW.4`, `OFF_VALUE_KW.4` | `tc` or `off`, when a `=` follows | after R, C and L's fields; after D's model | `INST_KEY.3`; at their priority the parameter keywords below | They outrank `INST_KEY`, so `TC=` takes its list and `OFF=` is a flag; the lookahead keeps `tcx=` and `offset=` ordinary parameters. No list holds `tc` or `off`, so they meet no keyword. |
| `R_PARAM_KW.4`, `C_PARAM_KW.4`, `L_PARAM_KW.4`, `D_PARAM_KW.4` | one name of the letter's closed list, in any case, when a `=` follows (a lookahead) | after R, C and L's fields; after D's model | `INST_KEY.3`, `WORD.2`, `NODE_WORD.2`; at their priority `TC_KW.4` (R, C, L) or `OFF_VALUE_KW.4` (D) | Each is offered only after its own letter's fields, so they never meet each other. They outrank `INST_KEY`, so a listed name is a parameter and any other is `INST_KEY`, refused; the lookahead makes the name end at the `=`, so `l` never takes the start of `lg=` and `m` never the start of `mult=`. |
| `Q_PARAM_KW.4`, `JZ_PARAM_KW.4`, `M_PARAM_KW.4`, `Q_IC_KW.4` | one name of the letter's closed list (Q; J and Z; M), or `ic` (`Q_IC_KW`, on Q and M), in any case, when blanks and a `=` follow (a lookahead; X-M4 B2 and B3) | after the model, the area, a flag or a parameter of Q, J, Z and M | `INST_KEY.3`, `WORD.2`, `NODE_WORD.2`; at their priority `OFF_VALUE_KW.4` | Each list is offered only after its own letter's model, so they never meet each other; `Q_IC_KW` stands beside `Q_PARAM_KW` or `M_PARAM_KW`, whose lists hold `ic1` to `ic5` but not `ic`, so the two never match the same text, and `OFF_VALUE_KW` is `off`, in no list. They outrank `INST_KEY`, so a listed name is a parameter and any other is `INST_KEY`, refused; the lookahead makes the name end at the `=`, so `ic` never takes the start of `ic1=`, `m` never that of `mult=` and `d` never that of `dtemp=`. A node field after the fixed nodes is a `NODE_WORD`, which holds no `=`, so the lookahead keeps a node named `w` or `temp` a node. |
| `XFN_KW.3`, `PAT_KW.3`, `PWL_NAME_KW.3` | a function name (PULSE, SIN, EXP or SFFM; PAT; PWL), in any case, when a blank, `(`, `;` or a line end follows (a lookahead; X-M3 B2) | after a source's nodes, DC or AC part | `NUMBER.3`, `DC_KW.2`, `AC_KW.2` | A function name starts with a letter, so it never meets a number; the keywords are other words. The lookahead makes `SINE` and `PULSEX` no match, so they are refused. |
| `PAT_BITS.4` | `b` or `B` and a string of 0s and 1s, when a blank, `)`, `;` or a line end follows (a lookahead; X-M3 B2) | in PAT's list, and after a comma in any function's list (refused) | `NUMBER.3`, `BRACE_FORMULA.3`, `QUOTE_FORMULA.3`, `INST_KEY.3` | It starts with a letter, so it meets no number or expression; `INST_KEY` needs a `=`, which the lookahead refuses, so `b01=` is a name. |
| `PORT_KW.4`, `Z0_KW.4` | `port` or `z0`, in any case, when a `=` follows (a lookahead; X-M3 B3) | after a P line's nodes and DC part, and after `port=` or `Z0=` | `NUMBER.3`, `BRACE_FORMULA.3`, `QUOTE_FORMULA.3`, `DC_KW.2`, `AC_KW.2`, the function names | They start with a letter, so they meet no number or expression, and the keywords and function names are other words; the lookahead makes `port 1`, `Z0 100` and `zo=` no match, so each is refused. |
| `PWL_FILE_KW.4`, `TD_KW.4` | `file` when a blank, `;` or a line end follows; `td` when a `=` follows (lookaheads; X-M3 B2) | after PWL's name; after its list or path | `INST_KEY.3`, `NUMBER.3`; at their priority `R_VALUE_KW.4` | They outrank `INST_KEY`; the lookaheads leave `FILE=` to `INST_KEY`, refused with a hint, and make `td` end at its `=`. `R_VALUE_KW` is another word. |
| `RU_LETTER.3` | one of `c d i l m q r v`, in any case, when no name character follows (a lookahead; X-M4 B4) | 6 states: the letters of `.PREPROCESS REMOVEUNUSED`, after a blank, a `+` line or a comma | `WORD.2`, `BRACE_FORMULA.3`, `QUOTE_FORMULA.3` | It outranks `WORD`, and the lookahead makes it a whole field, so `RC` or `rx` is a `WORD` (refused), never a letter and a name; the expressions start with `{` or `'`. |
| `DATA_KW.4` | `data` in any case, when a `=` follows (a lookahead; X-M2 B2) | after `.AC`, after `.DC`, after `.STEP` | `NODE_WORD.2` (`.DC`, `.STEP`); `DEC_KW.2`, `OCT_KW.2`, `LIN_KW.2`; `STEP_PARAM_KW.3` (`.STEP`) | It outranks the target's `NODE_WORD`, and the lookahead leaves a target named `data` (`.DC data 0 1 1`) a name; `NODE_WORD` holds no `=`. The other keywords are other words. |
| `STEP_PARAM_KW.3` | `param` in any case, when blanks and a letter or `_` follow and that word is not `list` (a lookahead whose alternatives spell out every word but `list`, case-folded, with no nested lookaround, so Lark still checks it for collisions; X-M2 B2 and R1) | after `.STEP` | `NODE_WORD.2`, `DATA_KW.4`, `DEC_KW.2`, `OCT_KW.2`, `LIN_KW.2` | It outranks `NODE_WORD`, so `.STEP param x ...` is recognised, to be refused with a hint; the lookahead leaves a target named `param` a name before a number (`.STEP param 1 2 1`) and before `LIST` (`.STEP param LIST 1k 2k`, which Xyce runs as a sweep of a parameter `param`), while `.STEP param listx ...` is still refused. `DATA_KW` needs a `=`, which this lookahead cannot meet. |
| `SCHEDULE_FORMULA.4` | `{` or `'`, blanks, `schedule` in any case, blanks and `(`, then an expression to the closing delimiter (X-M2 B2) | after `.TRAN`'s keyword and tstep (to be refused), and after its tstop, tstart, tmax and flags | `BRACE_FORMULA.3`, `QUOTE_FORMULA.3`, `NUMBER.3`, `NOOP_KW.2`, `UIC_KW.2` | It outranks the expressions it is also one of, so a schedule there is the schedule field, not tstart or tmax; in tstep's and tstop's place it is offered only through `tran_early_schedule`, which refuses it (X-M2 R1; it was the transformer's before). It starts with a delimiter, so no number or keyword. |
| `OPT_PACKAGE_KW.4` | a package of the manual's 21, in any case, when a blank, `;` or a line end follows (a lookahead; X-M2 B3) | after `.OPTIONS` and `.OPTION` | `OPT_KEY.3`, `WORD.2` | It outranks `WORD`, so a listed package is read and any other word is `WORD`, refused with the closest package; its lookahead makes `nonlin_tran` and `device=1` other tokens, and leaves `nonlin` to `nonlin-tran`. |
| `OPT_KEY.3` | a letter or `_`, then name characters, when a `=` follows (a lookahead; X-M2 B3) | after `.OPTIONS`'s package and items | `WORD.2`, `NUMBER.3`, `BRACE_FORMULA.3`, `QUOTE_FORMULA.3`; above: `OPT_PACKAGE_KW.4` | It outranks `WORD`, so a name before `=` is an item and a bare word is `WORD`, refused; it starts with a letter or `_`, so it meets no number or expression. `OPT_PACKAGE_KW` cannot match before a `=`. |
| `ALL_KW.4` | `all` in any case, when a `=` follows (a lookahead; X-M2 B3) | at a condition of `.IC`, `.DCVOLT` and `.NODESET` | `NODE_WORD.2`; at its priority `V_OPEN.4`, `IC_CURRENT_OPEN.4` | It outranks `NODE_WORD`, so `all=` is recognised, to be refused; the lookahead leaves a node named `all` (`.IC all 1`) a name. `V(` and `I(` begin with other letters. |
| `MEAS_MODE_KW.4` | a mode of the closed list, in any case, when a blank, `;` or a line end follows (a lookahead; X-M2 B3) | after `.MEASURE` and `.MEAS` | `WORD.2` | It outranks `WORD`, so a listed mode is read and any other word (`TR`, `HB`, a result name) is `WORD`, refused; the lookahead makes `tran_x` a word, and the `_CONT` forms come first. |
| `GAIN_KEY.6` | a letter or `_`, then letters, digits and `_`, when blanks and a `=` follow (a lookahead; X-M5 B2) | the gain's place of E, F, G and H | `BARE_FORMULA.5`, `NUMBER.3`, `BRACE_FORMULA.3`, `QUOTE_FORMULA.3` | It outranks `BARE_FORMULA`, which would take the name of `gain=` or `VALUE=` and leave the `=`; it starts with a letter or `_`, so no number or expression, and it is offered only there, where every match is refused. |
| `E_FORM_KW.4`, `G_FORM_KW.4`, `E_FORM_WORD.4`, `G_FORM_WORD.4`, `TABLE_KW.4`, `POLY_WORD.4`, `POLY_KW.5` | `value` or `vol` (E), `value` or `cur` (G), when blanks and a `=`, `{` or `'` follow (`*_FORM_KW`), or when a blank, `;` or a line end follows and no blanks and `=`, `{` or `'` do (`*_FORM_WORD`, X-M5 B6); `table` when a blank, `;`, `{`, `'` or a line end follows; `poly` when a blank, `;` or a line end follows; `poly` and blanks when a `(` follows (lookaheads; X-M5 B2) | the third field of E and G (`POLY_KW` also F's and H's) | `NODE_WORD.2`, `INST_KEY.3`; at their priority each other | They outrank `NODE_WORD`, and their lookaheads leave `table` a net when a node follows it (`tablex` and `values` are nets), while `poly` and the `*_FORM_WORD` words before a node are recognised only to be refused; each `*_FORM_KW` and its `*_FORM_WORD` exclude each other by their lookaheads; `INST_KEY` takes `cur=` on E and `table=`, refused. Their words differ, so they never match the same text; `POLY_KW` outranks `POLY_WORD`, so `poly (` is the keyword. E's and G's keywords are offered on their own letters only. |
| `EV_PARAM_KW.4`, `G_PARAM_KW.4` | `rcconst` or `smoothbsrc` (E's expression forms), `m` (G), in any case, when blanks and a `=` follow (a lookahead; X-M5 B2) | after E's expression; after G's gain or expression | `INST_KEY.3`, `REST_TEXT.2` | They outrank `INST_KEY`, so a listed name is a parameter and any other is `INST_KEY`, refused; the lookahead makes `m` never take the start of `mult=`. |
| `CONTROL_KW.4` | `control` in any case, when blanks and a `=`, `{` or `'` follow (a lookahead; X-M5 B4) | after an S or W line's two nodes, wherever a name may stand | `NODE_WORD.2`, `INST_KEY.3`, `BRACE_FORMULA.3`, `QUOTE_FORMULA.3` | It outranks `NODE_WORD` and `INST_KEY`, so `CONTROL=` is the keyword, and its lookahead leaves a model named `control` a name; the expressions start with `{` or `'`. On W and the four-node S it is offered only to be refused. |
| `B_QUANTITY_KW.4`, `B_LT_QUANTITY_KW.4`, `B_PARAM_KW.4` | `v` or `i`; `r` or `p`; `m`, `rcconst`, `smoothbsrc` or `temp`; in any case, when blanks and a `=` follow (lookaheads; X-M5 B3) | after B's nodes (the quantities); after B's expression (`B_QUANTITY_KW`, refused, and `B_PARAM_KW`) | `INST_KEY.3`, `REST_TEXT.2` | They outrank `INST_KEY`, so a quantity or a listed name is read and any other `name=` is `INST_KEY`, refused; their words differ, and the lookahead makes `m` never take the start of `mult=` or `v` that of `value=`. |
| `T_PARAM_KW.4`, `T_NOEQ_KW.4` | `z0`, `zo`, `td`, `f` or `nl`, in any case, when blanks and a `=` follow (`T_PARAM_KW`), or when a blank, `;` or a line end follows and no blanks and `=` do (`T_NOEQ_KW`, refused) (lookaheads; X-M6 B2) | after a T line's four nodes and each of its parameters | `INST_KEY.3`, `NODE_WORD.2`, `NUMBER.3`, `BRACE_FORMULA.3`, `QUOTE_FORMULA.3`; at their priority each other | They outrank `INST_KEY` and `NODE_WORD`, so a listed name before `=` is a parameter, any other `name=` is `INST_KEY` (refused), and a listed name without `=` is recognised to be refused with its own message; their lookaheads exclude each other and make `f` never take the start of `fx=` or `td` that of `td2`. `NODE_WORD` there is only a field to refuse (`t_positional`), so a word they outrank is never a node. |
| `Y_TRANSLINE.4`, `Y_DELAY.4`, `Y_LIN.4`, `Y_ACC.4`, `Y_MEMRISTOR.4` | `ytransline`, `ydelay`, `ylin`, `yacc` or `ymemristor`, in any case, when no character but a blank, a tab, `;` or a line end follows (a negative lookahead; X-M6 B3) | at the start of a statement | the other designator terminals (`R_NAME.4` and the rest), none of which begins with `y` | The lookahead ends the type where its field ends, so `YDELAY2`, `YLINX`, `YDELAY!d1` and `YDELAY_d1` match no terminal: the parser stops at the line's `Y` and the loader refuses the field by the type list (`XY-YDS-001`). The five words differ, and none is a prefix of another followed by a blank. |
| `YTL_PARAM_KW.4`, `YDL_PARAM_KW.4`, `YAC_PARAM_KW.4`, `YMR_PARAM_KW.4` | `len` or `lumps`; `td`, `extrapolation`, `bpenabled` or `linearinterp`; `v0` or `x0`; `ivrelation` or `xo`; in any case, when blanks and a `=` follow (lookaheads; X-M6 B4) | after a YTRANSLINE, YDELAY, YACC or YMEMRISTOR line's name, wherever a name may stand, each in its own device's rule | `INST_KEY.3`, `NODE_WORD.2`, `BRACE_FORMULA.3`, `QUOTE_FORMULA.3` | They outrank `INST_KEY` and `NODE_WORD`, so a listed name before `=` is a parameter and any other `name=` is `INST_KEY` (refused, `y_unlisted`); without a `=` the lookahead fails, so a node or model named `td` or `len` stays a `NODE_WORD`, and a listed name without `=` is refused by its place. The lookahead makes `len` never take the start of `length=` or `td` that of `td2=`. |
| `YDL_WORD.6` | a letter or `_`, then letters, digits and `_ . # @ $` and the backtick, when no character but a blank, a tab, `;` or a line end follows (a negative lookahead; X-M6 B4) | the value of a YDELAY parameter, after `=` | `BARE_FORMULA.5`, `NUMBER.3`, `BRACE_FORMULA.3`, `QUOTE_FORMULA.3` | It outranks `BARE_FORMULA`, so a bare value that is one word is its own token, which the transformer reads as `TRUE` or `FALSE` on a logical parameter, refuses as another word there, and reads as a bare expression on `TD=`; the lookahead leaves `p*2` or `max(a,b)` to `BARE_FORMULA`. It starts with a letter or `_`, so it never meets a number, and the expressions start with `{` or `'`. |
| `DIG_TYPE.4` | one of the 14 digital types, in any case, when no character but a blank, a tab, `;`, `(` or a line end follows (a negative lookahead; X-M7 B2) | after a U line's name | `FIELD_TEXT.2` | It outranks `FIELD_TEXT`, so a listed word is the type and any other field is `FIELD_TEXT`, refused (`dig_bad_type`); the lookahead makes `and` never take the start of `and3` or `INV` that of `INV!`, so the order of the alternatives does not matter. |
| `DIG_PARAM_KW.4`, `DIG_IC_KW.4` | `ic1` or `ic2`; `ic`; in any case, when blanks and a `=` follow (lookaheads; X-M7 B2) | after a U line's type, wherever a name may stand | `INST_KEY.3`, `NODE_WORD.2`, `BRACE_FORMULA.3`, `QUOTE_FORMULA.3`, `STRING_VALUE` | They outrank `INST_KEY` and `NODE_WORD`, so a listed name before `=` is a parameter and any other `name=` is `INST_KEY`, refused; without a `=` a node named `IC` stays a `NODE_WORD`. The lookaheads keep `ic` from the start of `ic1=`, and no word matches both. |
| `DIG_WORD.6` | a letter or `_`, then letters, digits and `_ . # @ $` and the backtick, when no character but a blank, a tab, `,`, `;` or a line end follows (a negative lookahead; X-M7 B2) | the value of a U parameter, after `=` or a comma of `IC=` | `BARE_FORMULA.5`, `NUMBER.3`, `BRACE_FORMULA.3`, `QUOTE_FORMULA.3`, `STRING_VALUE` | As `YDL_WORD`, with the comma of `IC=` ending the word: a bare value that is one word is its own token, which the transformer reads as `TRUE` or `FALSE` and refuses otherwise, and `p*2` is left to `BARE_FORMULA`. |
