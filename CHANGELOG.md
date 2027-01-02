# Changelog

## Unreleased

Added:

- **Python 3.11 and 3.12** are supported ([decision 0045](docs/decisions/0045-python-3-11.md)). On 3.11, `"ngspice" in Dialect` raises `TypeError`, as for every `Enum` before 3.12; use `Dialect("ngspice")`.

Changed:

- **`typing-extensions`** is a new runtime dependency.

## 1.3.0 — 2026-12-31

Library files and their `.lib name` … `.endl` sections, a non-strict mode, adding and removing parameters and models, and comments between continuation lines. Strict mode stays the default. The refused LTspice lines are ones that LTspice stops on or that 1.2.0 misread.

Non-strict mode ([#59](https://github.com/xdylanm/netlistmod/issues/59), [decision 0041](docs/decisions/0041-non-strict-mode.md)): the [guide](docs/usage/non-strict.md) lists what it reads.

Library files ([#54](https://github.com/xdylanm/netlistmod/issues/54), [decision 0043](docs/decisions/0043-library-files.md)): the [guide](docs/usage/library-files.md) says how to load, edit and save one.

Removing parameters and models, and adding a model ([#56](https://github.com/xdylanm/netlistmod/issues/56), [#57](https://github.com/xdylanm/netlistmod/issues/57), [#58](https://github.com/xdylanm/netlistmod/issues/58), [decision 0040](docs/decisions/0040-statement-and-instance-parameter-edits.md)). Every change to the public API is an addition, or turns an `EditError` into a success, under [decision 0024](docs/decisions/0024-the-1-0-public-api.md).

Added:

- **`Library`**, a file that a netlist includes, with no title line and an optional `.end`: the members of `Netlist`, on all three dialects (#54).
- **Sections of a library file**, `.lib name` … `.endl`, are read and edited: `Library.section(name)` and `Library.sections` give a `Section` view, `Library.batch()` a `LibraryBatch` whose `section(name)` gives a `SectionBatch`, and each section is a `LibSection` node ([decision 0044](docs/decisions/0044-library-sections.md)).
- **`ENDL_NAME_MISMATCH`**, info on a `.endl` whose name differs from the one that opened the section (best-effort).
- **`TITLE_LOOKS_LIKE_STATEMENT`**, a warning on a netlist whose line 1 starts with a dot-command, and **`TITLE_IGNORED`**, a warning on `.title` in an xyce library (best-effort).
- **`Title.command_span`** (best-effort), the dot-command an implicit title starts with, or `None`.
- **Comment and blank lines between a statement and its `+` line** on ngspice and LTspice, in strict mode, as both solvers join them (#52, [decision 0042](docs/decisions/0042-comments-between-continuation-lines.md)).
- **A comment before the line end inside a statement**: after a comma (`D(is=1, ; c` / `+ n=2`) and inside a bare or `{}` expression over `+` lines (`V=v(b) ; c` / `+ +1`) (#52).
- **The flag `noiseless` on an LTspice `.model`**, read with `strict=False`, which `remove_model_param` removes so that `to_strict()` works (#53).
- **`strict=`** on `Netlist.load`, `from_text`, `from_source` and `parse`, and **`Netlist.strict`**. `strict=False` also reads a netlist without `.end` and, on ngspice and LTspice, source functions without parentheses (#59).
- **`Netlist.to_strict()`**, which writes a non-strict netlist the strict way.
- **`NON_STRICT_SYNTAX`**, a warning on each use of those forms in a non-strict netlist.
- **`SourceSpec.non_strict`** and **`Edit.own_line`** (both best-effort, as is the code above).
- **`remove_param_statement(name)`**, on `Netlist` and in a batch: removes a `.param` assignment (on xyce also a `.GLOBAL_PARAM` one), and the whole statement when nothing else is on it (#56).
- **`add_model_statement(name, model_type, params=None)`** and **`remove_model_statement(name)`**: add a `.model` line, or remove one with its `+` lines (#57).
- **`MISSING_INSTANCE_PARAM`**, a warning on LTspice and xyce on an `X` line that leaves out a parameter its subcircuit reads without a default (#65).
- **`SubcktInstance.params_keyword_span`** (best-effort), the span of an X line's `params:`, or `None`.

Changed:

- **A netlist whose line 1 starts with a dot-command**, other than `.title`, loads as before and has the warning `TITLE_LOOKS_LIKE_STATEMENT`.
- **The message for a missing `.end`** also names `Library`.
- **`Batch` is generic** in the document it edits, with `Netlist` as the default, so the annotation `Batch` means what it did.
- **`set_model`'s `allow_external`** defaults to `None`, which means "only in a non-strict netlist"; there is no change in strict mode.
- **Two `ParseError` messages**, for a missing `.end` and for a source function without parentheses, name `strict=False`.
- **`remove_param` removes an X line's parameter**, which it refused (#58).
- **`set_model` to a model that is not defined** needs only `allow_external=True`; it no longer needs an `.include` or `.lib` in scope. The result has `UNRESOLVED_MODEL` (#57).
- **`set_expression` refuses** a bare expression that holds a comment, which the edit would delete (#52).

Refused (each was loaded before; LTspice stops on the line or the library misread it, so this is a correction):

- On LTspice, a comma right after the subcircuit's name of an X line, right after `.param`, or right after the type of a `.model`: LTspice stops on each. So is the comma after the type of an `ako:` model, where LTspice exits normally but logs a syntax error and ignores the parameters after it (#69).
- On LTspice, a `$` with a space on both sides where no comment is read, which was read as a value or a name: `.options reltol= $ c` / `+ 1m` (which LTspice runs), `.param i = a + $ c` / `+ b`, or a `.param` value with a comment line between it and the `+` line (#72).

Fixed:

- **`remove_model_param` beside a comma** takes the comma with the parameter (#70), and so does `remove_param` on an ngspice element line whose comma ends the line before.
- **A statement of hundreds of `+`, comment or blank lines, and hundreds of nested `.if` blocks,** raise `ParseError`, not `RecursionError`. A B expression over that many lines is read.
- **A `$` comment after `.param k=`** on LTspice, with the value on the `+` line, is a comment, and `k` has that value; it was read as `k` = `$` and a second parameter (#72). A `;` comment there, which was refused, is read the same way.
- **A false `UNRESOLVED_PARAM` on LTspice and xyce** for a parameter without a default that every instance passes, which both solvers run (#65).

## 1.2.0 — 2026-12-25

Faster first parse, and corrections to how ngspice R, C and L lines are read and edited ([#28](https://github.com/xdylanm/netlistmod/issues/28), [#40](https://github.com/xdylanm/netlistmod/issues/40), [#43](https://github.com/xdylanm/netlistmod/issues/43), [#45](https://github.com/xdylanm/netlistmod/issues/45), [#47](https://github.com/xdylanm/netlistmod/issues/47), [#48](https://github.com/xdylanm/netlistmod/issues/48), [#50](https://github.com/xdylanm/netlistmod/issues/50)). Every change to the public API is a minor addition or best-effort under [decision 0024](docs/decisions/0024-the-1-0-public-api.md) items 2 and 3. The refused ngspice lines are ones ngspice 47 stops on or runs differently from how 1.1.0 read them. LTspice and xyce read every netlist as in 1.1.0; xyce only fills the new `Capacitor.charge_keyword_span`.

Changed:

- **The parsers are built once per machine.** A process used to spend about 7 s building the ngspice parser, and about 3 s each for LTspice and xyce, the first time it parsed a netlist of that dialect. The built parser is now saved in a per-user cache folder and loaded in 0.1–0.3 s by later processes, until the grammar, Lark or the Python version changes. `NETLISTMOD_CACHE_DIR` names another folder, or turns the cache off when empty. The usage guide gives a command that builds every parser right after installing ([#40](https://github.com/xdylanm/netlistmod/issues/40), [decision 0039](docs/decisions/0039-per-user-parser-cache.md)).

Fixed:

- **A model beside the charge form of an ngspice C** (`C1 a 0 cmod q={…}`) loaded as a model-only C with a parameter `q`, and a model after `q=` was a `ParseError`. ngspice 47 runs both as the charge form and ignores the model; the line now loads that way, with the model kept and the warning `MODEL_IGNORED` (#43). `set_param(…, "q", …)` no longer edits such a `q=` in place: use `set_expression`.

- **`set_model` on an ngspice capacitor written in the charge form** (`C1 a 0 q={…}`) raised a bare `AssertionError`; it now raises `EditError`. ngspice 47 runs the charge form as a behavioural source and ignores a model written before or after `q=`, so the form takes no model; use `set_expression` to change the charge ([#28](https://github.com/xdylanm/netlistmod/issues/28)). LTspice and xyce are unchanged.
- **`set_value`, `set_formula` and `set_param(…, "q", …)` on an ngspice capacitor written in the charge form** wrote a line ngspice runs differently from how the library reads it; they now raise `EditError`, pointing to `set_expression`. Beside `q=`, ngspice 47 ignores a plain value, runs a value in braces or quotes as the charge itself, and ignores a second `q=`, all without a warning. `set_param` no longer adds `q=` to an ngspice capacitor with a value or a model either, which ngspice then runs as a charge ([#45](https://github.com/xdylanm/netlistmod/issues/45)). LTspice and xyce, which already refused these edits, are unchanged.
- **`set_model` on an ngspice C or L with a value, or an R with a formula,** wrote the model after the value, which ngspice 47 stops on; it now writes it right after the nodes (`C1 a 0 cmod 1n`), on every R too, and `set_value` and `set_formula` add a value after the model. A model name that starts with a digit still goes after an R's plain number, the only place ngspice uses it. `set_model` also takes an R, C or L whose value is written as a keyword (`r=1k`), except `l=` ([#47](https://github.com/xdylanm/netlistmod/issues/47)).
- **A model before the value on ngspice R, C and L** (`C1 a 0 cmod 1n`) now loads; it was a `ParseError`, although ngspice 47 runs it. A keyword value after the model (`cmod c=1n`) is now read as the value; it was read as a parameter, with `value` `None` ([#47](https://github.com/xdylanm/netlistmod/issues/47)).
- **A comma before a trailing parameter of an ngspice B source** (`B1 a 0 i={2*v(b)}, tc1=0.01`, or with `tc1=` on the next `+` line) was read as part of the expression, so `expression` was wrong and `set_expression` dropped the comma. `G1 b 0 cur={1m*v(a)}, m=2`, which was a `ParseError`, now loads. A comma before a comment or a `\\` continuation there is now a `ParseError`, as on other lines ([#50](https://github.com/xdylanm/netlistmod/issues/50)).

Added:

- **`DIGIT_LEADING_MODEL`**, a warning on an ngspice R whose model name starts with a digit and follows the value (`R1 a 0 1k 2N2222`): ngspice ignores such a model anywhere else on the line ([#47](https://github.com/xdylanm/netlistmod/issues/47)).
- **`Edit.leads`** puts an insertion before the others at its offset.
- **`remove_model(designator)`**, on `Netlist` and in a batch: removes the model name of an R, C or L line that has a value or a charge, the inverse of `set_model` adding one. `l=` and `w=` stay, which ngspice 47 and Xyce 7.10 ignore without a model ([#43](https://github.com/xdylanm/netlistmod/issues/43), [decision 0038](docs/decisions/0038-ngspice-model-beside-the-charge.md)).
- **`Capacitor.charge_keyword_span`** (best-effort), the span of the charge's keyword (`q`, `Q`), or `None` (#43).
- **`MODEL_IGNORED`**, a warning on a model beside an ngspice C's charge `q=`, which ngspice 47 runs without the model (#43).

Refused:

- **A value beside the charge form of an ngspice C** (`C1 a 0 1u q={…}`, `{1u} q={…}`, `c=1u q={…}`, `q={…} 1u`), which loaded as a capacitor with a parameter `q`, and a number as the charge (`cmod q=1n`). ngspice 47 runs the charge and ignores a plain value, runs a braced one as a constant charge, and stops on a number (#43).

- **A model after the value on an ngspice C or L** (`C1 a 0 1n cmod`), **or after a formula value on an R** (`R1 a 0 {rx} rmod`), is now a `ParseError` that says to write the model first. The manual shows this order, but ngspice 47 stops on it. An R with a plain number still loads in both orders ([decision 0036](docs/decisions/0036-ngspice-model-before-value.md), [#47](https://github.com/xdylanm/netlistmod/issues/47)).
- **A second value beside a leading model** (`C1 a 0 cmod c=1n c=2n`), `cap=`, or `q=` beside a capacitance there, and `l=` beside an L's model, which loaded as parameters. ngspice 47 silently uses one of two values, and stops on `l=` ([#47](https://github.com/xdylanm/netlistmod/issues/47)).
- **A value given twice on an ngspice R, C or L** (`R1 a 0 1k r=2k`, `C1 a 0 c=1n cap=2n`, `L1 a 0 1u inductance=2u`), which loaded with the first value and the second as a parameter. ngspice 47 uses the last one, and stops on `l=` after an L's keyword value. The `ParseError` says so. Two positional values (`R1 a 0 1k 2k`, `1k {2k}`) and a value after a parameter (`1k m=2 2k`, which ngspice stops on) were already refused; their messages now say which. `set_param("C1", "cap", …)` on a C with a value is an `EditError` that points to `set_value` ([#48](https://github.com/xdylanm/netlistmod/issues/48)).
- **A comma between the fields of an ngspice line up to its model or subcircuit name, or right after it**, on every letter that names one (`Q1 c,b,e qn`, `D1 a 0 dm, m=2`, `X1 a, b sub1`, `C1 a, 0, cmod`). ngspice 47 splits the line at blanks to find the name: it stops on many of these lines, and reads `N1 a, b nmod` as a node named `a,`. Some of them run (`Q1 c,b,e qn`) and are refused too, so that one rule holds; write blanks. Also refused: a comma before a parameter of an X, beside the `off` of a Q, right before E's `vol=` or G's `cur=`, beside the name on `.model` and `.subckt`, and before the first parameter of a `.subckt`. An edit that would leave such a comma raises `EditError`. Commas elsewhere still load (`R1 a,0 1k`, `area=2, m=2`) ([decision 0037](docs/decisions/0037-ngspice-commas-near-the-model.md), [#50](https://github.com/xdylanm/netlistmod/issues/50)).

## 1.1.0 — 2026-12-08

The xyce dialect: X-M0 to X-M8 ([xyce-plan.md](docs/design/archive/xyce/xyce-plan.md), [decision 0026](docs/decisions/0026-the-xyce-dialect.md) to [decision 0035](docs/decisions/0035-xyce-public-dialect.md)). Every change to the public API is a minor addition or best-effort under [decision 0024](docs/decisions/0024-the-1-0-public-api.md) items 2 and 11. ngspice and LTspice read every netlist as in 1.0.0: their grammars are unchanged, and the signature snapshot and the compatibility test pass with their 1.0.0 entries.

Added:

- **`Dialect.XYCE`**, the third member, for netlists of Xyce: `Netlist.load(path, dialect=Dialect.XYCE)`, `Dialect.from_name("xyce")`. Validated on XyceNF 7.10.0 on Windows; the references are the Xyce Reference Guide and Users' Guide 7.10. Code that treats "not ngspice" as LTspice now misroutes xyce, and a `match` on `Dialect` should keep a default case.
- **What it reads:** 29 device keys of `xyce-devices.json` are `supported`. The 58 Y types marked `excluded` (the deprecated digital devices, the power-grid devices, YPDE, YEXT and the undocumented ones) raise `UnsupportedConstruct` with "out of scope on Xyce" and a hint. The grammar follows the manuals, and where Xyce differs, [discrepancies.md](docs/grammars/xyce/discrepancies.md) records each difference with a category saying which side the library follows ([decision 0029](docs/decisions/0029-xyce-discrepancy-categories.md)): 195 rows. `rkm=True` is refused on xyce, and only `0` is ground unless `.PREPROCESS REPLACEGROUND TRUE` is present.
- **Designators** `Y<type>!<name>` (`"YDELAY!d1"`) and `U<type>!<name>[!<N>]` (`"UINV!1"`, `"UAND!1!2"`), as written. A designator with a blank, or `"U1"` for a U line, is a `KeyError` or `EditError` naming the form.
- **Node classes** (best-effort), in `netlistmod` and `netlistmod.model`. Seven were already exported in 1.0.0 without a note: `ExpressionSwitch` (xyce's generic S), `LumpedLine` (YTRANSLINE), `IdealDelay` (YDELAY), `LinearDevice` (YLIN), `AcceleratedMass` (YACC), `Memristor` (YMEMRISTOR) and `DigitalDevice` (U). Nine are new exports: `PortSource` (the P port), `DataTable`, `LibCall`, `GlobalParamStatement`, `FuncStatement`, `PrintDirective`, `IndentedLine`, `PreprocessDirective` and `FunctionDefinition`. Only an xyce parse produces them.
- **Union members:** `BodyItem` and `TopLevelItem` grow by the eight device classes above, `FuncStatement`, `IndentedLine` and `PreprocessDirective`, and `TopLevelItem` also by `GlobalParamStatement` and `PrintDirective`. `LibCall` and `DataTable` arrive as subclasses of `OpaqueStatement` and `OpaqueBlock`. On xyce, `IcDirective` and `NodesetDirective` may stand in a `BodyItem`.
- **Fields** (best-effort), each empty, `None` or unchanged on ngspice and LTspice:
  - `Scope.functions`, the user-defined functions by folded name in source order (`.FUNC`, and functions on `.PARAM` lines);
  - `ParseResult.indented_comments`, the spans of indented lines inside a continued statement, which Xyce reads as comments;
  - `ParamStatement.functions`, `MutualCoupling.model`, and `value_keyword_span` on `Resistor`, `Capacitor` and `Inductor`;
  - `TranDirective.noop` and `.schedule`, `AcDirective.data`, `DcDirective.data`, `StepDirective.parameter` and `.data`, `OptionsDirective.package`, `OptionItem.values` and `.pairs`, and `NodeCondition.form` (`"v"` on ngspice and LTspice);
  - `Transistor.area` also holds an xyce Q's positional area.
- **Widened types:** `SourceSpec.args` and `ValueList.values` may hold an `Identifier` (xyce only: PAT's bit string, U's `IC=` list).
- **`Literal` values:** `ReferenceKind` `"function"` and `"data"`; `StepDirective.kind` `"name"`, `"qualified"` and `"data"`; `OpaqueBlock.kind` `"data"`; `NodeCondition.form` `"v"` and `"pair"`.
- **`DiagnosticCode` members**, raised on xyce only: `INDENTED_LINE_IGNORED`, `LIB_EXTRA_ENTRIES`, `NUMERIC_MODEL_NAME`, `UNRESOLVED_DATA`, `ANALYSIS_IGNORED`, `STEPPED_ANALYSIS_FIELD`, `STEP_IGNORED`, `STEPS_WITH_OP`, `IC_WITH_NODESET`, `MEASURE_MODE_MISMATCH`, `CONDITION_IGNORED`, `PRINT_TYPE_MISMATCH` and `NODE_COUNT_MISMATCH` ([errors.md](docs/usage/errors.md)).
- **The device-matrix status `excluded`** (architecture §6.7).

Changed:

- **`UnsupportedConstruct`** is raised for three groups: the ngspice digital U, LTspice `.machine` and the excluded xyce Y types. The docs no longer say "two constructs of v1".
- **Messages on xyce only:** `UNRESOLVED_NODE`, `UNRESOLVED_ELEMENT`, `UNRESOLVED_PARAM`, `NODE_INTO_INSTANCE`, `CONTROL_SOURCE_MISMATCH` and `MODEL_TYPE_MISMATCH` say what Xyce does, and a refused xyce line gives a hint where one helps (`$`, `//`, `µ`, a bare expression in braces).

Documentation:

- **The usage guides** each have an Xyce section; [errors.md](docs/usage/errors.md) describes every xyce diagnostic; the [xyce grammar docs](docs/grammars/xyce/README.md) hold the specs, the discrepancies and the validation status.
- **The usage examples:** `read_only_demo.py` offers `--dialect xyce`, and `edit_and_simulate.py` runs Xyce (`XYCE_EXE`, or `Xyce` on `PATH`).
- **The architecture** takes the amendments of decisions 0026 to 0035 (§4, §6, §7.8, §9, §10.3, §17, §19); [provenance.md](docs/provenance.md) and `CONTRIBUTING.md` state the Xyce clean-room rules.

## 1.0.0 — 2026-11-15

The first stable release. From 1.0.0 the project follows SemVer under the contract of [decision 0024](docs/decisions/0024-the-1-0-public-api.md) (architecture §18). The API is that of 0.10.0; this release changes documentation only.

M21 audited the planned xyce and qspice dialects against the 1.0 contract: neither needs a change to a covered name, signature or exception ([m21-tasks.md](docs/design/archive/v1.0/m21-tasks.md)). M22 records what the audit found.

Documentation:

- **Growth is minor** (decision 0024 item 11, architecture §18). A minor release may add `Dialect` members, node classes, members of the public unions and `Literal` values, so exhaustive matches should keep a default case.
- **A designator** is the string naming an element in its dialect, and need not be a single token (decision 0024 item 11, `elements.md`).
- **QSPICE's built-in help** is the qspice reference, paraphrased and never committed ([decision 0025](docs/decisions/0025-qspice-help-as-reference.md)).
- **The ngspice manual's licence**, CC-BY-SA 4.0, is recorded in `docs/references.md` and architecture §12; the manual is cited and paraphrased, never copied.
- **Draft plans** for the [xyce](docs/design/archive/xyce/xyce-plan.md) and [qspice](docs/design/qspice-plan.md) dialects, for work after 1.0.

## 0.10.0 — 2026-11-14

The second beta: it ships M20's API changes, which update callers of 0.9.0. 1.0 follows an audit of the planned xyce and qspice dialects against the contract.

M20: the 1.0 API review ([decision 0024](docs/decisions/0024-the-1-0-public-api.md)). From 1.0.0 the project follows SemVer as architecture §18 states. The public API is `netlistmod.__all__` and submodules are internal, so import from `netlistmod`. Public names, signatures and the exception raised for a condition are covered; fields, diagnostics, the signature digest, inserted text, annotations and messages are best-effort. The changes below update callers of 0.9.0.

Breaking:

- **Removed `netlistmod.apply_edits`.** Use `Netlist.apply(plan)` or a `Batch`, which verify.
- **Removed `netlistmod.version`**, a stray import. Use `netlistmod.__version__`.
- **Removed `netlistmod.document.Netlist`**, the read-only base. Use `netlistmod.Netlist`.
- **Trimmed the subpackage `__all__`s** to what `netlistmod` imports. `netlistmod.document` no longer lists `GROUND`, `fold`, `is_ground`, `net_name` or `Netlist`, and `netlistmod.grammar` lists nothing.
- **`placement` is keyword-only** on `add_include` and `directives.add`: `add_include("h.cir", placement=Placement.BEFORE_END)`.
- **`scope` is keyword-only** on every read method that takes it: `element`, `elements`, `references_to_param`, `nets`, `elements_on_net`, `connections`, `expression_reads` and `ports`, on `Netlist` and on `TopologyView`. Write `netlist.nets(scope=("amp",))`. `Netlist.scope(path)` is unchanged.
- **`set_formula(designator, text, …)`:** the second parameter is renamed from `expression`.
- **`Lines.insert_before` and `Lines.insert_after` are renamed `point_before` and `point_after`.** They return a zero-width `Span` and insert nothing; to insert a line, pass `Placement.before/after(line)` to an edit.
- **`Scope`'s attributes are read-only.** Assigning one raises `AttributeError`.
- **`Placement(...)` checks its arguments.** An unknown kind, `"before"`/`"after"` without a line, or a constant's kind with an anchor raises `ValueError`. Use `Placement.AFTER_TITLE`, `AFTER_LAST_PARAM`, `BEFORE_END`, `Placement.before(line)` or `Placement.after(line)`.
- **`in_definition=True` with `scope=()` is an `EditError`** on every edit and on `params.set`; it used to be ignored. Drop it, or pass a definition scope.
- **A `Scope` passed as `scope=`** (or to `Netlist.scope`) raises a `TypeError` that says to pass `Scope.path`.

Refused (decision 0024 item 7, extending decision 0021 item 1):

- **A number as the model of a D, S or W line** on both dialects (`D1 a 0 2`, `D1 a 0 4093`, `D1 a 0 1k`, `D1 a 0 4093B`, `S1 a b c d 2`, `W1 a b v1 2`) is a `ParseError`, as on Q. `set_model` to such a name is an `EditError`. Part names such as `1n4148`, `2N2222`, `CD4093` and `4N25` stay models, and a subcircuit may still be named `4093`. On LTspice this is stricter than the reference, and is recorded as an exception (architecture §19 decision 21).
- **A number after the value of an ngspice R, C or L** (`R1 a 0 1k 2`, `C1 a 0 1p 2p`, `L1 a 0 1u 2`) is a `ParseError`. The library read it as the model, while ngspice reads it as the value (`R1 a 0 1k 4093` is 4093 Ω).

Changed:

- **New exports from `netlistmod`:** `ScopePath`, `Severity`, `ReferenceKind`, `BodyItem` and `TopLevelItem`. `netlistmod.__all__` is sorted.
- **`Dialect` is a `StrEnum`:** `str(Dialect.NGSPICE)` is `"ngspice"`.
- **Narrower types, same runtime values:**
  - `set_switch_state` takes `state: Literal["on", "off"] | None`.
  - `ControlledSource.form` and `BehavioralSource.quantity` are `Literal` types.
- **On LTspice, `set_param` and `remove_param` on an E or G `Laplace`** are refused with a message naming `set_expression`.
- **`|` in ngspice node and model names** is validated on ngspice 47 (NG-NOD-001); nothing changes.
- **`set_value` on a B line** names `set_expression` in its refusal.
- **The docs** list every built-in exception the API raises, and document `Scope.may_define_elsewhere` and `Scope.dialect`.
- **Docstrings and §16:** docstrings that named milestones or contradicted behaviour are corrected. For example, `OutputVector`'s now says that only `i(src)` is resolved. Architecture §16 points to the specified API instead of an illustrative sketch.
- **Release smoke test and CI:** the smoke test checks that `py.typed` ships, CI type-checks `docs/usage/examples` with `mypy --strict`, and the project's tests treat warnings as errors.

## 0.9.0 — 2026-11-11

The v1 beta: feature complete, published to PyPI after the v1 gate ([decision 0023](docs/decisions/0023-v1-beta-release.md)). It covers phase 2 from M15b to M19; the entries for M15b to M19 follow the summary.

**v1 summary.** A source-preserving editor for SPICE netlists, feature complete for v1.

- **Dialects:** ngspice, validated on ngspice 47, and LTspice, validated on LTspice 26.1.1 on Windows. The caller always selects the dialect.
- **Device letters:** every letter of both dialects. ngspice: R, C, L, K, V, I, D, X; Q, M, J, Z; E, F, G, H, S, W; B; T, O, U (URC), Y, P; A (code models) and N (OSDI devices). LTspice: R, C, L, K, V, I, D, X; Q, M, J, Z; E, F, G, H, S, W; B; T, O, U; A (special functions), `@` (frequency response analyzer) and `&` (probe). The dependent sources take their expression and nonlinear forms (on ngspice TABLE, POLY, FREQ and the gates; on LTspice `table=`, POLY and `Laplace=`), and V and I their source functions.
- **Edits:** values and formulas, instance and model parameters (set and remove), models, DC and AC values, source functions, coupling, switch states, expressions, tables and POLY coefficients, `.param` lines, directives (add, replace, remove and upsert), and an added `.include`; one at a time, in a batch, or as a verified plan.
- **Guarantees:** an unedited save is byte-identical, and an edit changes only its own text. Each edit is re-parsed and its topology checked against the load, and nothing is written if a check fails. The grammar is strict: a line outside it is refused loudly, never guessed. `src/` never launches a solver.
- **Exclusions:** the ngspice digital U and LTspice's `.machine` raise `UnsupportedConstruct`, as out of scope for v1 ([decision 0020](docs/decisions/0020-special-and-mixed-signal-devices.md)).

M19: the v1 review.

Changes:

- `docs/usage/examples/read_only_demo.py` takes `--help`, `--dialect` and `--rkm`; `--help` used to fail, and the demo read only ngspice with `rkm=True`. With no argument it still reads its corpus file with `rkm=True`; a path given without `--rkm` is now read without it (M19).

M18: the completeness audit.

Changes:

- Refused forms that gave only the list of expected tokens have their own message: on ngspice, POLY control pairs in parentheses, the four-node TABLE and the gates on G, a blank in `and (2)`, `m=` on Y and P, T's `IC=` with blanks, and an odd count in a differential vector (`%vd [in 0 out]`); on LTspice, `window=`, `nfft=` or `mtol=` in the gain's place names `Laplace=`. A formula refused in an ngspice TABLE point is quoted as written, with its braces or quotes, and the expected tokens name `gain=`. What loads and what is refused, and where, do not change (M18).
- The edit message for a source with no source function reads "has no source function" (M18).
- A number written with a letter outside ASCII after a transistor's model (`Q1 c b 0 qm 1μ`, `2Ω`) is never read as the model. On LTspice it is the area, as LTspice reads it, on Q, J and Z, and a POLY coefficient takes it too; on an M, and on ngspice, it is refused at the number. Before, such a line loaded with the model as a node and the number as the model (M18).
- On ngspice, a line after a nested `.if` block inside the outer block loads; it was a `ParseError` (M18).
- A lone CR right before a CRLF (`* abc` CR CR LF) is text in a title, a comment, statement text and a block line, on both dialects; it was a `ParseError` (M18).
- On an LTspice B line with `laplace=`, `set_param` adds a new parameter before `laplace=` (`V=2*V(vs) ic=1 laplace=…`); only `window=`, `nfft=` and `mtol=` go after it. Before, the edit wrote it after `laplace=`, failed verification and wrote nothing (M18).
- On LTspice, a removal (`remove_param`, `remove_model_param`, `remove_stimulus`, `set_switch_state(d, None)`) that would leave a statement's last `+` line holding only a comment joins that comment to the end of the last line with a field (`V1 a 0 ; c` / `+ SIN(0 1) ; d` becomes `V1 a 0 ; c ; d`), since LTspice stops on such a line; ngspice is unchanged (M18).
- LTspice refuses three forms that loaded while LTspice 26.1.1 stops on them, each with its own message: a special function's name or `DIGITAL` as a `.model` type (`.model x BUF(…)`), and a comma right after `params:` on X and on `.subckt` (M18). A statement whose last `+` line holds only a comment (`R1 a 0 1k` / `+ ; note`) still loads, with the comment as a trailing comment; LTspice stops on it ("Syntax error"), a discrepancy (M18 review R1).
- Two LTspice warnings: `FRA_PROBE_IN_IMPEDANCE_MODE` on an `&` probe whose analyzer has `zm`, and `FRA_RANGE_MISSING` on an `@` without `fstart=` or `fend=` in a netlist with `.fra`; LTspice stops on both (M18).

M17 (decision 0020): the special and mixed-signal devices load and edit, and no device letter is planned.

Changes:

- ngspice A lines (XSPICE code models) load as `CodeModelDevice`, with `ports` of `CodeModelPort` and `CodeModelConnection` (port types of Table 8.1, vectors, `~`, `null` and `%vnam`). `nodes` holds every node without `null` and the `%vnam` sources, which are controlling references; the signature records each A line's port structure (M17).
- ngspice N lines (OSDI devices) load as `OsdiDevice`: nodes, the model by the boundary rule, then instance parameters (M17).
- A code model's `.model` takes vectors `[ … ]` (a `ValueList` with the brackets), `TRUE` and `FALSE`, and quoted strings, on a model type that is not built in; A and N take only such a model, with `MODEL_TYPE_MISMATCH` and `set_model`'s check (M17).
- LTspice A lines (special functions) load as `SpecialFunction`, with one of the 13 function names LTspice's symbols write; `@` loads as `FrequencyAnalyzer` (`zm`, its lists, and `refnode=` and `intnode=` as node references), and `&` as `FraProbe`, which names its analyzer (M17).
- Forms the solvers run but the manual or the reference does not show are refused, with rows in each `discrepancies.md`; among them a comma on an LTspice A or `@` line, except `ac=1,0` (M17).
- `set_param` and `remove_param` cover N, LTspice A and `@`; `set_model` covers ngspice A and N; `set_model_param` and `remove_model_param` cover code-model and OSDI models, a vector as a whole. A line's function, `zm`, ports and `%vnam` source are not editable (M17).
- The ngspice digital U and LTspice `.machine` are named exclusions of v1: their `UnsupportedConstruct` says "out of scope for v1" (M17).
- `model-types.json` moves from `netlistmod/document/` to `netlistmod/model/`, read by the new `netlistmod.model.model_types` (M17).

M16 (decision 0019): the transmission lines load and edit.

Changes:

- T (lossless), O (lossy, LTRA) and U (uniform RC) load on both dialects, and Y (TXL) and P (CPL) on ngspice, as `LosslessLine`, `LossyLine`, `RcLine`, `TxlLine` and `CoupledLine`, subclasses of the new `TransmissionLine` (all exported). Every node is topology; `port1`, `port2` and P's `conductors` are properties (M16).
- T takes `Z0=` and `Zo=` on both dialects, as one parameter; it needs `Z0=` and exactly one length form (`TD=`, or `F=` with an optional `NL=`), and ngspice's `IC=` is four comma-separated values. U needs `l=`. Y's and P's reference nodes must be ground, since ngspice ignores them. Forms the solvers run but the manual or the reference does not show are refused, with rows in each `discrepancies.md` (M16).
- An ngspice U line that is not a URC line (three nodes and a model) is the digital U, which raises `UnsupportedConstruct` (M16; out of scope for v1 since M17).
- `.model`: an ngspice LTRA model takes LTRA's flags in `flags`, and a CPL model's `R=`, `L=`, `G=` and `C=` take a list of values, a `ValueList`; both are refused elsewhere. The model types LTRA, URC, TXL and CPL join `MODEL_TYPE_MISMATCH` and `set_model` (M16).
- Add `remove_param` and `remove_model_param`, on `Netlist` and `Batch`, for every line and model that takes named parameters. `set_param`, `set_model` and `set_model_param` cover the new lines and models (M16). A CPL matrix over `+` lines with a comment inside it is set value for value with as many values, so the comment stays; another count, and its removal, are refused (M16 review R3).
- The tests' planned letter is A, which stays planned until M17 (M16).

M15b (decision 0017): the nonlinear dependent-source forms load and edit on both dialects.

Changes:

- **Breaking:** `Cccs.control`, `Ccvs.control` and `CurrentSwitch.control` are now `tuple[ElementReference, ...]`: one source for the linear form, N for POLY in line order, and `()` for LTspice's `value=` (it was `None`). The signature has one `control` entry for each source, in line order; a linear line gives the same entry as before, so no saved digest changes. Read `item.control[0]` where you read `item.control` (M15b, decision 0017 item 2).
- ngspice TABLE (E and G, and E's four-node form), POLY (E, F, G and H), FREQ (E and G) and AND, OR, NAND and NOR (E) load, and so do LTspice's `table=` and POLY (E and G, with `(n+,n-)` pairs) and `Laplace=` (E and G), and B's `laplace=` (M15b). They keep the `Vcvs`, `Vccs`, `Cccs` and `Ccvs` classes, with `form` and the new `ControlledSource.table`, `dimension` and `coefficients`; `Table` and `TablePoint` are exported. POLY's control nodes and sources are topology, counted from the dimension.
- Add `set_table` and `set_poly_coefficients`; `set_expression` covers the expression of TABLE and FREQ and the `Laplace=` formula, and `set_param` covers `window=`, `nfft=` and `mtol=` (M15b).
- A net named `table` on an ngspice E or G line is refused at the node, as `value` is: ngspice stops on it in every node position (M15b).
- The expressions of TABLE and FREQ join `expression_reads`; `s` in `Laplace=` and `laplace=` is not a parameter reference (M15b).
- The M15b corpus files load and run in the solver sweeps, with new variants and golden files (M15b).
- Review round 1 of M15b: a LTspice POLY `(n+,n-)` pair must start on a pair boundary; B's `laplace=` refuses `V()` and `I()` as `Laplace=` does; `set_table` keeps the separators the line wrote, refuses a count change over a comment, and writes each new point on its own continuation line when the points were; ngspice FREQ refuses a first frequency of several characters right after its `(` (ngspice stops; write `( 1e7, ...)`) and contradicting format words, and a unit suffix on a frequency now loads.

## 0.5.0 — 2026-11-07

The first release, an alpha published to PyPI ([decision 0018](docs/decisions/0018-pypi-publication.md)). It covers phase 1 and phase 2 up to M15; M15b (TABLE, POLY, Laplace and the digital gates) is not in it.

**Phase 1 summary.** A source-preserving editor for SPICE netlists.

- **Dialects:** ngspice, validated on ngspice 47, and LTspice, validated on LTspice 26.1.1 on Windows. The caller always selects the dialect.
- **Constructs:** R, C, L, K, V, I, D and X elements; `.param`, `.model`, `.subckt`; `.tran`, `.ac`, `.dc`, `.op`, `.options`, `.temp`, `.ic`, `.nodeset`, `.save`, `.meas`, `.global`; LTspice `.step`. Other dot-commands are preserved verbatim, and `.control`, `.if`, `.include` and `.lib` are opaque.
- **Guarantees:** an unedited save is byte-identical; an edit changes only its own text; each edit is re-parsed and checked against the topology signature of the load, and nothing is written if a check fails; `src/` never launches a solver.
- **Known limits:** Q, M and other device letters wait for phase 2. Contents of opaque items are not read. LTspice's `.end` is required although LTspice lets it be omitted. About 300 nested `.if` levels raise `RecursionError`. Python 3.13 is declared but untested: every run was on 3.14. No stress or performance testing was done (decision 0010), and CI starts with phase 2.

Changes:

- B now loads and edits on both dialects, as `BehavioralSource`, with its `quantity` (`v` or `i`, and on LTspice `r` or `p`), `expression` and trailing parameters (M15, decision 0016). An expression may be in braces, in quotes, or bare; a bare one may hold blanks and continuations and ends at the first trailing parameter.
- The expression forms of the dependent sources load: ngspice E `vol=` and G `cur=` (in quotes or braces) and `value` on both, and LTspice `value=` on E, F, G and H. They keep their M14 classes, with `value` `None` and the text in `expression`, so `ControlledSource.value`, `Cccs.control` and `Ccvs.control` may now be `None`. TABLE, POLY, Laplace, FREQ and AND/OR/NAND/NOR stay unsupported until M15b (M15).
- A capacitor's charge form (ngspice `q=`, LTspice `Q=`) and LTspice's `Flux=` and hysteretic inductor load, as `Capacitor.charge` and `Inductor.flux` (M15).
- Add `set_expression`, which replaces an expression and keeps its delimiters; `set_param` covers B's parameters. Add `Netlist.expression_reads`, the nets and sources an expression reads, which stay out of the topology signature, and the diagnostic `UNRESOLVED_NODE` (M15).
- The formula scan reads `{…}` inside a bare expression, continuations and LTspice's `~`; LTspice's `time` in a B or `value=` expression and `x` in `Q=` and `Flux=` are not parameter references (M15).
- Add the behavioural files to the `controlled_sources` corpus families, with the M15b ones marked pending (M15).
- E, F, G, H, S and W now load and edit on both dialects, as `Vcvs`, `Vccs`, `Cccs`, `Ccvs`, `VoltageSwitch` and `CurrentSwitch` (M14, decision 0015). Control nodes are nodes, and F, H and W name their controlling source in `control`; both are in the topology signature, so an edit cannot rewire a control. A controlling source is found in its own scope only, with `UNRESOLVED_ELEMENT` and the new `CONTROL_SOURCE_MISMATCH`. S and W take SW and CSW models. The nonlinear forms (`VALUE`, `TABLE`, `POLY`, `value=`, `table=`, `Laplace=`, `vol=`, `cur=`) stayed unsupported in M14.
- Add `set_switch_state`; `set_value` and `set_formula` set a dependent source's gain, and `set_param` its `m=` on an ngspice F or G (M14).
- Add the `controlled_sources` corpus families (M14).
- Q, M, J and Z now load and edit on both dialects, as `BipolarTransistor`, `Mosfet`, `Jfet` and `Mesfet` (M13, decision 0014). The model is the last name before any area, flag or parameter; ngspice takes 3 to 5 nodes on Q and M, LTspice 3 or 4, and J and Z take 3. The nodes are those written, so an omitted substrate is not added. A model named with a plain number or `off` is a `ParseError`. `set_model`, `set_param` (with `area` positional on J and Z, and on an LTspice Q) and `set_model_param` cover them, and `MODEL_TYPE_MISMATCH` knows their model types, with NIGBT and PIGBT on LTspice's Z only.
- `.model` takes a bare `pchan` or `nchan` (`ModelStatement.flags`) and a dotted value such as `version=3.3.0`, kept as an `Identifier` (M13). Real BSIM files and `jellybean.lib`'s `BS250_OJ` need them.
- Add the `kicad_transistors` and `ltspice_transistors` corpus families. A corpus manifest's `solver` field may name `external` files, such as `jellybean.lib` from `OPENJELLYBEAN_LIB`, which the solver sweeps copy in or skip (decision 0014 item 10).
- The transformer and the edit operations are split by element family (`model/_rules_*.py`, `edit/_ops_*.py`), with no change in behaviour (M13).
- The test suite runs LTspice on a hidden Windows desktop, so that it no longer takes the foreground window on every run. Tests only; the library is unchanged.
- Source functions now load and edit, as `VoltageSource.stimulus` and `CurrentSource.stimulus`, a typed `SourceSpec` (M12, decision 0013). ngspice: PULSE, SIN, SINE, EXP, PWL, SFFM, AM, TRNOISE, TRRANDOM, EXTERNAL, DISTOF1, DISTOF2 and the RF port parameters. LTspice: PULSE, SINE, SIN, EXP, SFFM, PWL with its file, repeat and scale forms, `wavefile=`, the trigger parameters, and on I `tbl=` and `step(...)`. `half_rectifier.net` now loads.
- Add `set_stimulus`, `set_stimulus_arg` and `remove_stimulus`, in batches too. `set_stimulus` leaves the DC and AC parts alone (M12, decision 0013). `set_param` edits ngspice's `portnum` and `z0`.
- **Behaviour change:** a `.lib name` … `.endl` block is now an opaque block on both dialects (M11, decision 0012). On ngspice its body no longer counts as topology, so a netlist with one has a different topology signature; on LTspice such a netlist now loads instead of raising `ParseError`. Neither solver runs a block in a netlist. Any other `.lib` line stays an opaque statement.
- **Behaviour change:** an opaque `.if` or `.lib` block now counts like an `.include` for unresolved names (M11 H8, decision 0012): an `UNRESOLVED_*` diagnostic in that scope is `info` and says so, and `set_model` accepts such a name with `allow_external=True`.
- **Renamed:** the diagnostic code `UNKNOWN_DIRECTIVE_PRESERVED` is now `UNTYPED_DIRECTIVE_PRESERVED`, because the commands that get it are often documented ones (M11 H6, decision 0012). Code that filters on the old name must change. `UnknownDirective` keeps its name.
- `directives.add` writing a second line of one kind is now documented and tested behaviour, because ngspice runs two `.ac` or `.dc` lines; `directives.set` is the upsert (M11, decision 0012). LTspice's `.end` stays required.
- A string as a scope, or a string passed to `parse`, now raises `TypeError` (M11 H5).
- Messages no longer cite internal documents, and a citation of the ngspice manual says so (M11 H7).
- Add CI on Linux and Windows with Python 3.13 and 3.14, with no solver, plus Dependabot (M10, decision 0011). macOS is not tested or claimed.
- A second upsert of one target in a batch is now an `EditError` naming the target, raised when it is submitted, whether or not the target exists yet (M9 H1, decision 0010 item 5). This covers `set_param`, `set_instance_param`, `set_model_param`, `params.set`, `directives.set` (by kind, or by `.step` quantity), `add_include`, `set_ac` and `set_dc`. Before, a repeated new target could write `m=1 m=2`, or two `.param` or `.tran` lines, one of which stops LTspice. Golden diffs do not change.
- A line that ends before its fields do now has the parse-error reason "this line ends too early", and `expected` leaves out separators, continuations and comments. Text after `.end` has a reason saying the netlist ends there, and is a `ParseError` even when its first letter is a planned device, which was an `UnsupportedConstruct` before. Line and column do not change (M9 H2). `tests/grammar/ngspice/tree_snapshot.json` is regenerated for this: 15 rejected files changed. 14 lost those names from `expected`, `structure_rejects/text_after_end.cir` went from `UnsupportedConstruct` to `ParseError`, and no node or position changed.
- Two edit messages are corrected (M9 H3): `directives.add(".model …")` says a `.model` line cannot be added and that `set_model_param` edits an existing one, and `Placement.after(line)` with a line of a subcircuit body says so, rather than calling the line stale.
- Public docstrings now cover LTspice: `set_param`, `set_model`, `remove_value`, `DirectiveEditor.set` and `Net` (M9 H4).
- Add the review package for phase 1 (M9, decision 0010): a README quick start, usage guides for both dialects, an error reference (`docs/usage/errors.md`), the demo `docs/usage/examples/edit_and_simulate.py`, and the broader oracle. The four design notes are now living references under topic names (`docs/design/elements.md`, `statements.md`, `document-layer.md`, `edit-layer.md`). New tests check that relative Markdown links resolve, and that the notes name each public name.
- `docs/usage/examples/edit_and_simulate.py` also runs `.op` on your own netlist and prints a net's voltage, with `--edit-value`, `--probe` and `--rkm` (M9 hands-on use).
- Add the LTspice dialect (M8, decision 0009). `Dialect.LTSPICE` parses, indexes, edits and
  verifies netlists with the phase 1 elements, through the overlay `ltspice.lark` on a `core.lark`
  that now holds only what both dialects share. ngspice parsing is unchanged. New for LTspice: the
  native embedded decimal in every value slot, closed lists of dot-commands and element parameters,
  a typed `.step` with an upsert, `.ic I(L...)`, Unicode name folding and `$G_*` global nodes.
  `parse_formula`, `reserved_words`, `device_matrix` and `fold` now take a dialect.
- Validate the LTspice dialect on LTspice 26.1.1 (M8 checkpoint B). A shared raw reader
  (`tests/support/raw.py`) and an LTspice harness (`tests/support/ltspice.py`); every accept fixture
  runs and gives identical results after an unedited save; edits are checked against closed forms;
  every `LT-*` entry and rule row has solver evidence. In LTspice, a definition in scope now masks a
  built-in constant (`.param pi=3k` gives a reference to `pi`), and a bare function name, `time` or
  `freq` is an ordinary parameter name, so `{sqrt}` alone gets `UNRESOLVED_PARAM`. New diagnostic
  `NODE_INTO_INSTANCE`: LTspice connects a node named `x1:n` to `n` inside the instance `X1`, which the
  library does not model.
  LTspice raw files and logs are never committed. `--require-solver` may be repeated (only the last
  value used to count). The `DUPLICATE_DEFINITION` message for a repeated LTspice `.model` or
  `.subckt` now says it stops LTspice only when the definition is used.
- Local solver validation (M7, decision 0008). Test and documentation changes only; no
  library code changed. A shared ngspice harness (`tests/support/ngspice.py`: `run`, a
  clean-room ASCII raw-file reader, `op`/`ac`/`tran_rows`, stub wiring through the edit API)
  replaces the per-file helpers; every accept fixture runs in ngspice (stubs for includes kept
  outside the repository, a `solver` field in corpus manifests) and gives identical results
  after an unedited save; every M6 edit operation is checked against a closed form, plus a
  solver-backed Hypothesis test. Spec-entry and rule statuses are now checked against their
  solver evidence; `NG-DIR-001`, `NG-NOD-001`, `NG-PAR-001`, `NG-UNS-001`, `NG-VAL-001` and
  scoping rule S9 are `validated`. New discrepancies: a stray `.endc`, node names with
  `[ ] % < ~ (`, and `params:` on an X line run in ngspice 47 and stay rejected. The pytest
  header names each solver and its version.
- Add the edit layer (M6, decision 0007). `netlistmod.Netlist` (a subclass of the
  read-only `netlistmod.document.Netlist`) gains `set_value`, `set_formula`,
  `set_param`, `set_model` (type-checked, `allow_external=True` for models an
  `.include` may define), `set_dc`, `set_ac`, `set_coupling`,
  `set_instance_param`, `set_model_param`, `params.set` (upsert),
  `directives.add/replace/remove/set` with `Placement`, `add_include`, `batch()`,
  `apply(plan)`, `verify()` and `save(path=None)`. Edits are immutable and eager:
  each returns a new netlist, re-parsed and verified (signature against the load,
  opaque items, text outside the edits, slot checks); `TopologyError` and
  `TopologyViolation` guard topology. Low-level `Edit`, `EditPlan`, `SlotCheck`
  and `apply_edits` are public. Element scopes need `in_definition=True`.
- M6 review round 1 (decision 0007 amendment 1): whole `.control`/`.if` blocks and
  `.include`/`.lib` statements may be added, removed or replaced through `directives`
  (an edit that cuts into one is a `TopologyViolation`); directive text may be a list
  of physical lines (continued statements, blocks); `set_model` adds a model to an R,
  C or L line without one, and the new `remove_value` drops its value; `set_model_param`
  fills empty parentheses. `ModelStatement` gains `open_paren_span` and
  `close_paren_span`.
- New diagnostic `MODEL_TYPE_MISMATCH` (warning): an element's resolved model has
  a type not allowed for its letter (R → `R`, C → `C`, L → `L`, D → `D`;
  `document/model-types.json`).
- `Netlist.load`, `from_text` and `from_source` return `Self`.
- Add the read-only document layer (M5, decision 0006): `Netlist.load`,
  `Netlist.from_text` and `Netlist.from_source` (explicit dialect), logical
  `Line`/`Lines` with search and insertion points, definition `Scope`s with
  `params`/`models`/`subckts`/`elements` tables, `Reference` resolution
  (element → model, X → subcircuit and defaults, K → inductors, `.dc` and
  `.save i(...)` → elements, formula names → parameters), a `TopologyView`
  (`nets`, `elements_on_net`, `connections`, `ports`) with `Net` and
  `Connection`, the exact-text `TopologySignature` with `digest()`, and
  `Diagnostic`/`DiagnosticCode` (new codes `UNRESOLVED_ELEMENT`,
  `DUPLICATE_ELEMENT`, `SUBCKT_PORT_MISMATCH`, `PARAM_USED_BEFORE_DEFINITION`,
  `ENDS_NAME_MISMATCH`). Names and scoping follow `names.md` and `scoping.md`,
  validated against ngspice 47.
- Add a formula grammar (`grammar/formula.lark`, `NG-FML-001`) that finds the
  parameter names in brace and quoted formulas without evaluating them.
- Grammar change that alters what parses: `.global` is a typed
  `GlobalDirective(nodes)` (`NG-GLB-001`) instead of an `UnknownDirective`, needs
  at least one node, and is rejected inside a subcircuit body (ngspice 47
  accepts it there: recorded discrepancy).
- `UnknownDirective` records `name_span`.
- Parse ngspice statements and directives into typed nodes with spans
  (decision 0005): `ParamStatement`, `ModelStatement`, `SubcktDefinition` (with
  its body and `EndsLine`; definitions nest), and the `Directive` subclasses
  `TranDirective`, `AcDirective`, `DcDirective` (`DcSweep`), `OpDirective`,
  `OptionsDirective` (`OptionItem`), `TempDirective`, `IcDirective`,
  `NodesetDirective` (`NodeCondition`), `SaveDirective` (`OutputVector`) and
  `MeasureDirective` (shallow). New value type `Identifier` for option values
  such as `method=gear`.
- Grammar changes that alter what parses: `.param`, `.model`, `.subckt`,
  `.ends`, `.tran`, `.ac`, `.dc`, `.op`, `.options`/`.option`, `.temp`, `.ic`,
  `.nodeset`, `.save` and `.meas`/`.measure` are no longer `UnknownDirective`
  and are checked strictly per the manual. Rejected: bare `.param` expressions,
  the reserved names `time`/`temper`/`hertz`, a `.subckt` port `0`, the analysis,
  option and output directives, `.control`, `.title` and `.end` inside a
  subcircuit, a stray `.ends`, and malformed directive arguments. An
  unterminated `.subckt` and an unclosed `(` are reported at their opener.
  `.opt`, `.probe`, `.print` and other dot-commands stay `UnknownDirective`.
- The `params:` error message now covers `.subckt` lines as well as `X` lines.
- `.save` accepts the standard output-vector forms of the manual (`v(a, b)` with
  blanks, `vr`, `vi`, `vm`, `vp`, `vdb`, `i(src)`) and records their function and
  node or source names; `ir(…)` … `idb(…)` are rejected (M4 review round 1).
- Parse the phase 1 ngspice element lines (R, C, L, K, V, I, D, X) into typed,
  immutable nodes (`Resistor`, …, `SubcktInstance`, base `Component`) with
  value slots (`NumericValue`, `Formula`, `ModelReference`, `ParamAssignment`,
  `AcSpec`, …) and a span for every field (decision 0004).
- `parse()` takes a keyword-only `rkm` option (default `False`). RKM values
  (`2k7`, `4R7`, `4p7`) are a `ParseError` without it. With it they are read per
  IEC 60062 for R and C, and values ngspice reads differently (`1M0`, `4F7`) are
  marked `solver_mismatch`.
- Grammar changes that alter what parses: R, C, L, K, V, I, D and X lines are now
  parsed instead of raising `UnsupportedConstruct`. Source stimulus functions,
  `DISTOF`, the capacitor `q=` form and other element letters still raise it,
  and `params:` on an `X` line is a `ParseError`. A supported letter where no
  element may stand (after `.end`) is a `ParseError`.
- `parse()` reports every syntax error before an RKM value, unsupported form or
  `params:` that it rejects.
- Removed the 20,000-line timing test of the structural parser: no performance
  bound applies at this stage.
- Implemented byte-preserving source text and spans, including BOM-aware
  decoding, configurable fallbacks, atomic file writes, and line/column
  diagnostics.
- Added the public error hierarchy, `Dialect` enum, and package exports.
- Added a strict, cached ngspice LALR parser for source structure, including
  grammar-defined syntax, typed title/comment/directive/opaque nodes,
  immediate continuation spans, required final `.end`, and positioned errors
  for unsupported element lines.
- Added ngspice 47 discrepancy probes, grammar/spec traceability, positive and
  negative structural corpora, property/performance tests, and wheel resource
  checks.
- Spec entries now cite the ngspice manual as `[ngspice-manual] §<section>
  "<title>"` against the edition recorded in `docs/references.md`; the spec
  checker enforces the form and rejects the previous, incorrect section numbers.
- `//` is an end-of-line comment delimiter alongside `;` and `$` (manual
  §2.4.4); a standalone `//` line is still rejected, and a path containing
  `//` must be quoted.
- Each line of a continued statement may end in an end-of-line comment
  (manual §2.4.5). Statement nodes now have `trailing_comments` (a tuple of
  spans) instead of `trailing_comment`.
- `.include` and `.lib` can no longer be continued (manual §2.4.5); a `+`
  line after them is a positioned syntax error.
- A line ending in `\\` continues a statement (manual §2.4.5); the next line
  must start with statement text.
- Made `SourceText.write()` preserve existing permission bits and write through
  symlinks; new files use normal umask-derived permissions.
