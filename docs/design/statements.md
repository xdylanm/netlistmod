# Statement and directive nodes, grammar and spans

> **Status:** ACTIVE — living reference, kept current with the code; began as the M4 design note (D2 of
> [m4-tasks.md](./archive/phase-1/m4-tasks.md)). [Decision 0005](../decisions/0005-statement-and-directive-grammar.md)
> and [decision 0009](../decisions/0009-ltspice-dialect.md) record why. The statement and directive
> operations are specified in [edit-layer.md](./edit-layer.md). Sections 2 and 3 describe the ngspice
> grammar; section 5 gives what LTspice changes.

## 1. Node shapes

All are frozen, slotted dataclasses (`netlistmod.model`, exported from `netlistmod`). Every
typed dot-command has `keyword` (as written), `keyword_span`, `span` (the item span, which
tiles the source) and `trailing_comments` (every end-of-line comment, in source order).

| Node | Fields |
|---|---|
| `ParamStatement` | `assignments: tuple[ParamAssignment, ...]` |
| `ModelStatement` | `name`, `name_span`, `model_type`, `model_type_span`, `params`, `parenthesized`, `open_paren_span`, `close_paren_span` (the `(` and `)` tokens, `None` without parentheses), `ako: ModelReference \| None` (LTspice's `ako:` base), `flags: tuple[Flag, ...]` (bare flags in source order: `pchan` or `nchan`, decision 0014; an ngspice LTRA model's flags, decision 0019 item 8) |
| `SubcktDefinition` | `name`, `name_span`, `ports: tuple[Node, ...]`, `params` (defaults), `body: tuple[BodyItem, ...]`, `ends: EndsLine`, `header_span` |
| `EndsLine` | `name: str \| None`, `name_span: Span \| None`, `span`, `trailing_comments` |
| `Directive` | base of the directives below (top level only) |
| `TranDirective` | `tstep`, `tstop`, `tstart \| None`, `tmax \| None`, `uic: Flag \| None`, `modifiers: tuple[OptionItem, ...]` (LTspice), `noop: Flag \| None` and `schedule: Formula \| None` (xyce's `NOOP` and `{schedule(...)}`) |
| `AcDirective` | `variation`, `variation_span`, `points`, `fstart`, `fstop`, `frequencies` (LTspice `.ac list`; range fields `None`), `file` (LTspice `.ac file=`), `data: Identifier \| None` (xyce `.AC DATA=table`; `variation` is `data` as written) |
| `DcDirective` | `sweeps: tuple[DcSweep, ...]`; `DcSweep(source, source_span, start, stop, increment, span, variation, values, file)`; the last three are LTspice's, and xyce's sweeps take `variation` and `values` (`LIST`) too; `data: Identifier \| None` (xyce `.DC DATA=table`, with no sweeps) |
| `OpDirective` | — |
| `OptionsDirective` | `options: tuple[OptionItem, ...]`; `OptionItem(name, name_span, value: Value \| Identifier \| None, span, values, pairs)`, `values` an xyce comma list (`value` `None`) and `pairs` the `(t, i)` pairs of an xyce `INITIAL_INTERVAL` (both `()` otherwise); `package: Identifier \| None` (an xyce `.OPTIONS` package as written, `None` on ngspice and LTspice and for xyce's `.OPTION SCALE=`) |
| `TempDirective` | `value`, `others` (LTspice's further values) |
| `IcDirective`, `NodesetDirective` | `conditions: tuple[NodeCondition, ...]`; `NodeCondition(node: Node \| None, value, span, current, form)`, `node is None` for `all=` or for an LTspice `.ic i(L1)=…` (`current: ElementReference`); `form: "v" \| "pair"` (`pair`: an xyce `node value` pair, the span from the node to the value); xyce's `.DCVOLT` is an `IcDirective` |
| `SaveDirective` | `vectors: tuple[OutputVector, ...]`; `OutputVector(text, span, function: str \| None, nodes: tuple[Node, ...], source: ElementReference \| None)` |
| `MeasureDirective` | `analysis` (on xyce the required mode, as written), `analysis_span`, `result`, `result_span`, `body_text`, `body_span` |
| `PrintDirective` (xyce, internal) | `print_type` (the required print type, as written), `print_type_span`, `body_text`, `body_span` |
| `StepDirective` (LTspice, xyce) | `kind: "param" \| "source" \| "temp" \| "model" \| "name" \| "qualified" \| "data"` (the last three xyce's), `name`, `name_span`, `model_type`, `model`, `variation`, `variation_span`, `start`, `stop`, `increment`, `values`, `file`, `parameter: str \| None` (xyce: the part of a `qualified` target after the last `:`), `data: Identifier \| None` (xyce `DATA=table`) |
| `GlobalDirective` | `nodes: tuple[Node, ...]`; not a `Directive` subclass, because it is topology |
| `Title` | `text`, `explicit` (written `.title`), `span`, `command_span` (the dot-command an implicit title starts with, else `None`; [decision 0043](../decisions/0043-library-files.md) item 7) |
| `TitleDirective` | `text`, `span`; a `.title` after the first line, or anywhere in a library |
| `BlankLine` | `span` |
| `CommentLine` | `text`, `span` |
| `UnknownDirective` | `name`, `raw`, `span`, `trailing_comments`, `name_span` |
| `OpaqueBlock` | `kind: "control" \| "if" \| "lib" \| "data"` (a `.lib name` … `.endl` block; `data`, an xyce `DataTable`), `span` |
| `OpaqueStatement` | `kind: "include" \| "lib"`, `raw`, `span`, `trailing_comments` |
| `End` | `span` |
| `LibSection` (library parsers only) | `name` (without the quotes that ngspice drops), `name_span`, `end_name: Identifier \| None` (the name on the `.endl` line), `body: tuple[TopLevelItem, ...]`, `header_span` (the `.lib` line), `end_span` (the `.endl` line), `span`; a member of `TopLevelItem`, never in a body ([decision 0044](../decisions/0044-library-sections.md)) |

Values are `Value` (`NumericValue | Formula`, M3); `Identifier(name, span)` is new, for an
option value such as `gear`. `ParamAssignment` (M3) serves `.param`, `.model` parameters and
`.subckt` defaults. `BodyItem` is the union of items allowed in a body; `TopLevelItem` adds
`Title`, `TitleDirective`, `End` and the directives. Both unions are exported from `netlistmod`
(`SubcktDefinition.body` and `Line.item` use them). Deviations from task 3.1: `Identifier`
(decision 0005 item 6), `DcSweep.span`, `EndsLine.trailing_comments`, and `SubcktDefinition`
also carries the keyword fields.

## 2. Spec IDs (T9)

`NG-PRM-001` `.param` · `NG-MOD-001` `.model` · `NG-SBD-001` `.subckt`/`.ends` and body rules ·
`NG-TRN-001` · `NG-ACA-001` · `NG-DCA-001` · `NG-OPP-001` · `NG-OPT-001` · `NG-TMP-001` ·
`NG-ICN-001` `.ic`/`.nodeset` · `NG-SAV-001` · `NG-MEA-001`. `NG-STR-001` (`body_line`,
`top_statement`), `NG-OPA-001` (`.control` top level only) and `NG-DIR-001` (`.ends` is a
stray terminator) were updated.

## 3. Grammar (form → rule → fields)

Fields reuse the M3 separator design: each field rule starts with its gap (`SEP`, `CSEP`,
`BS_CONT`, after optional comments and continuations), so `x_name`, `value`, `param` and
`x_param` are shared with element lines. Every statement ends with `NL` or `eol`.

| Manual form | Rule | Fields |
|---|---|---|
| `.param <ident> = <expr> …` (§2.11.1) | `param_stmt: PARAM_KW param_def+ …` | `assignments` |
| bare expression (§2.11.1) | `bare_value`, `bare_tail` | `ParseError` at the value |
| `.model mname type(pname=pval …)` (§2.5), unparenthesized (§3.2.2) | `model_stmt: MODEL_KW x_name x_name (param* \| model_paren)` | `name`, `model_type`, `params`, `parenthesized` |
| a CPL matrix `R=1 0 1` (§6.4.2); LTRA's flags (§6.2.1) | ngspice `model_more` after a parameter, and `_ltra_flag` in `model_flag` | the matrix is one `ParamAssignment` whose value is a `ValueList` (first value to last); the flags are `flags` (decision 0019 items 8 and 9) |
| a code model's vector `in_gain=[2.0 1.0]`, `TRUE`/`FALSE`, `file="in.txt"` (§8.1) | ngspice `model_code` and `model_param_first` with `_code_value` (`m_vector`, `BOOL_KW`, `STRING_VALUE`) | a `ValueList` whose span and text take the brackets; an `Identifier`; a `Formula` with the `"` delimiter, never read as an expression. Only on a type that is not built in (`model-types.json`); a comma between vector values is refused (decision 0020 item 5) |
| `.SUBCKT subnam N1 … <ident>=<value> …` (§2.6.1, §2.11.3) | `subckt_header: SUBCKT_KW x_name subckt_port+ x_param*` | `name`, `ports`, `params` |
| body | `subckt_def: subckt_header subckt_item* ends_line` | `body`, `header_span` |
| statements not allowed in a body | `not_in_subckt` | `ParseError` at the keyword |
| `.ENDS <SUBNAM>` (§2.6.2) | `ends_line: ENDS_KW x_name?` | `ends` |
| `.tran tstep tstop <tstart <tmax>> <uic>` (§11.3.10) | `tran_stmt: TRAN_KW value value (value value?)? uic?` | values in order, `uic` |
| `.ac dec\|oct\|lin n fstart fstop` (§11.3.1) | `ac_stmt: DOT_AC_KW ac_variation value value value` | `variation`, `points`, `fstart`, `fstop` |
| `.dc src start stop incr [src2 …]` (§11.3.2) | `dc_stmt: DOT_DC_KW dc_sweep dc_sweep?`; `dc_sweep: x_name value value value` | `sweeps` |
| `.op` (§11.3.5) | `op_stmt: OP_KW` | — |
| `.options opt opt=val …` (§11.1) | `options_stmt: (OPTIONS_KW \| OPTION_KW) option_item+` | `options` |
| `.temp value` (§2.14) | `temp_stmt: TEMP_KW value` | `value` |
| `.ic v(n)=val …` (§11.2.2), `.nodeset … \| all=val` (§11.2.1) | `ic_stmt`, `nodeset_stmt`; `node_condition: … V_OPEN WORD RPAR EQ …`; `nodeset_all` | `conditions` |
| `.save vector …` (§11.6.1) | `save_stmt: SAVE_KW output_vector+` | `vectors` |
| `V(N1<,N2>)`, `VR`/`VI`/`VM`/`VP`/`VDB`, `I(src)` (§11.6.2) | `voltage_vector: VOLTAGE_OPEN WORD (CSEP WORD)? RPAR`; `current_vector` | `function`, `nodes` or `source`; `IR` … `IDB` rejected |
| `.meas {DC\|AC\|TRAN\|SP} result …` (§11.4) | `meas_stmt: (MEAS_KW \| MEASURE_KW) meas_analysis x_name meas_body` | `analysis`, `result`, `body_text` |

## 4. Spans

- Item spans tile the source as before: from the end of the previous item to the end of the
  statement's last `NL`, so they include leading blanks, continuation lines and comments.
  On ngspice and LTspice also the comment and blank lines before a `+` line, whose comments are in
  `trailing_comments` (decision 0042).
- In a `SubcktDefinition`, `header_span` runs from `span.start` to the end of the header line
  (with its continuations), the `body` items tile from there to `ends.span.start`, and
  `ends.span` runs to `span.end`. The same holds recursively for nested definitions.
- Sub-spans cover exactly their text, never a separator: `keyword_span`; every name span
  (`.param`/`.model`/default parameter names, model name and type, subcircuit name, ports,
  `.ends` name, `.dc` source, option names, `.ic` nodes, `.meas` analysis and result); every
  value span (with formula delimiters); each `OutputVector.span` (from the function to `)`,
  blanks inside included, so `text` is its slice) and its node or source spans; the `uic` flag;
  `variation_span`. `ParamAssignment.span`, `OptionItem.span`, `NodeCondition.span` (from `v(`
  or `all`) and `DcSweep.span` run from their first to their last token. `body_span` runs
  from the first to the last text token of the `.meas` body.
- **What the edits replace:** `.param` values (`assignments[i].value.span`), `.model` parameter values,
  directive arguments (the value spans above, `variation_span`, option values, condition
  values), and whole directive lines (`span`) for replace and remove (architecture §7.2).
  Names, ports and `.subckt` structure are topology or identity and are not edited.

## 5. LTspice

The rules are in [decision 0009](../decisions/0009-ltspice-dialect.md) items 4, 5, 11 and 12, and the syntax facts in [docs/grammars/ltspice/](../grammars/ltspice/README.md). What differs:

- **Spec IDs:** `LT-PRM-001`, `LT-MOD-001`, `LT-SBD-001`, `LT-TRN-001`, `LT-ACA-001`, `LT-DCA-001`, `LT-OPP-001`, `LT-OPT-001`, `LT-TMP-001`, `LT-ICN-001`, `LT-SAV-001`, `LT-MEA-001`, `LT-STP-001`, `LT-GLB-001`, `LT-STR-001`, `LT-OPA-001`, `LT-DIR-001`, `LT-END-001`, `LT-MCH-001`.
- **`.end`** is required, with only blank lines after it (a deliberate exception, decision 0009 item 4).
- **Dot-commands** are a closed list. Anything else is a `ParseError`, including `.control` and `.if`. `.machine` is an `UnsupportedConstruct`.
- **`.tran`** may have one argument (`tstep` is then `None`) and modifiers.
- **`.ac`** also has `list` and `file=`; **`.dc`** a variation per sweep, up to three sweeps, and `list` or `file=` on the last; **`.temp`** a list.
- **`.param`** also has `.param x 3k` and bare expressions, which give a `Formula` with an empty `delimiter`.
- **`.model`** has `ako:`, and a string or bare word for `mfg` and `type` only. LTRA's ngspice flags are refused with their own message (the reference lists none), and a list of values after a parameter is a syntax error (LTspice has no CPL).
- **`.ic`** has `i(L1)=value`; **`.meas`** may omit the analysis, and has `noise` and `op`; **`.save`** has device currents and wildcards.
- **`.step`** is a typed node, with no limit on nesting. A parameter swept by `.step param` counts as defined.

## 6. Xyce

The rules are in [decision 0027](../decisions/0027-xyce-structure-names-and-values.md) and the
syntax facts in [docs/grammars/xyce/](../grammars/xyce/README.md). The xyce-only nodes live in
`netlistmod.model.nodes` and are exported from `netlistmod` and `netlistmod.model` (decision
0035 item 3). What differs:

- **Spec IDs:** `XY-STR-001`, `XY-TTL-001`, `XY-COM-001`, `XY-CNT-001`, `XY-IND-001`, `XY-END-001`,
  `XY-NAM-001`, `XY-GLB-001`, `XY-PRE-001`, `XY-NUM-001`, `XY-NUM-002`, `XY-UNS-001`.
- **Comments:** `;` starts a comment line or ends any line, `.END`'s included (`CommentLine`, a
  trailing comment). A `+` line joins across blank, comment and indented lines, which belong to
  the statement: their comments are in its `trailing_comments`, and its `span` covers them.
- **`IndentedLine(text, span)`:** a line that begins with blanks and is not a `*`, `;` or `+` line,
  which Xyce reads as a comment; `text` keeps the blanks.
- **`PreprocessDirective`** (`_DotCommand` fields, `option: Identifier`, `value: Identifier`,
  `enabled: bool`): `.PREPROCESS REPLACEGROUND TRUE|FALSE`, allowed in a body; a second one is a
  `ParseError`. It is topology (net identity), not a `Directive`. `.PREPROCESS ADDRESISTORS` is an
  `UnknownDirective` (X-M2 B4), and so is `REMOVEUNUSED` (X-M4 B4); any other word is a
  `ParseError`.
- **`.GLOBAL`** is `GlobalDirective`, with no commas between its names.
- **`.PARAM`** is `ParamStatement`, with commas allowed between assignments, values that are
  numbers, braced, quoted or bare expressions without blanks (no strings), and function
  assignments in `functions: tuple[FunctionDefinition, ...]` (empty on the other dialects).
  `FunctionDefinition(name, name_span, args, body, span)` (in `netlistmod.model.values`): the
  name without its `(`, the argument `Identifier`s and the body `Formula`.
- **`GlobalParamStatement`**, a `ParamStatement` subclass of its own keyword, is `.GLOBAL_PARAM`:
  top level only, no functions.
- **`FuncStatement`** (`_DotCommand` fields, `function: FunctionDefinition`) is `.FUNC`, one
  function per line.
- **Spec IDs** of B3: `XY-VAL-001`, `XY-PRM-001`, `XY-PRM-002`, `XY-FUN-001`, `XY-FML-001`.
- **`.SUBCKT`/`.ENDS`** is `SubcktDefinition`: at least one port, never `0`; `PARAMS:` optional
  and kept out of the node; defaults with no comma and no bare value. `.GLOBAL`, `.GLOBAL_PARAM` and
  `.END` are refused in a body. A stray `.ENDS` or `.ENDL` is a `ParseError`.
- **`.MODEL`** is `ModelStatement`, with or without one pair of parentheses, no comma, no flags;
  a parameter written twice is a `ParseError`. xyce's model types replace the shared list
  (`model-types.json`, `model_types._MODES`).
- **`.INC`, `.INCL` and `.INCLUDE`** are `OpaqueStatement` of kind `include`, one path, quoted or
  not, and may be continued by `+` lines.
- **`.LIB`** with two or more fields is a **`LibCall`**, an `OpaqueStatement` of kind `lib` that
  adds `entries: tuple[Identifier, ...]` (the names after the file); with one field it opens an
  `OpaqueBlock` of kind `lib`, closed by `.ENDL` and the same name.
- **Spec IDs** of B4: `XY-SBD-001`, `XY-MOD-001`, `XY-INC-001`, `XY-LIB-001`.
- **X-M2 B3** ([decision 0028](../decisions/0028-xyce-directives.md) items 2 and 5 to 8):
  - **`.OPTIONS`** and **`.OPTION`** are `OptionsDirective` with `package` (the package as written,
    one of the manual's 21, in any case; any other word, none, or a package with no item is a
    `ParseError`), except `.OPTION SCALE=v`, singular with one item, whose `package` is `None`.
    Items are `name=value` only; a value is a number, a word, or (SAMPLES and EMBEDDEDSAMPLES
    only) an expression in braces or quotes; a comma list sets `OptionItem.values` (`value` is
    `None`); OUTPUT's and RESTART's `INITIAL_INTERVAL=i t i ...` sets `OptionItem.pairs`.
  - **`.IC`**, **`.DCVOLT`** (also `IcDirective`) and **`.NODESET`** take `V(node)=value`
    (`NodeCondition.form` `v`) or `node value` pairs (`form` `pair`, the span from the node to
    the value), one form per statement; a node may be a `:` path or a `$G` name. They are
    allowed in a subcircuit body (`BodyItem` holds `IcDirective` and `NodesetDirective`).
  - **`.MEASURE`** and **`.MEAS`** are `MeasureDirective`, with a required mode of the closed list
    (TRAN, DC, AC, NOISE, FFT and the four `_CONT` forms) in `analysis`.
  - **`DataTable`** (`OpaqueBlock` fields, `kind` `data`; `keyword`, `keyword_span`,
    `name: Identifier`, `columns: tuple[Identifier, ...]`, `rows: int`, `body_text`, `body_span`,
    `end_span`) is a `.DATA name columns... values... .ENDDATA` block: plain numbers whose count is
    a non-zero multiple of the columns, and a bare `.ENDDATA`. Directive edits add, replace and
    remove it whole.
  - `.OPTIONS`, `.MEAS` and `.DATA` are refused in a body, where Xyce silently ignores them.
  - **Spec IDs:** `XY-OPT-001`, `XY-OPT-002`, `XY-ICN-001`, `XY-NOD-001`, `XY-MEA-001`,
    `XY-DAT-001`.
- **X-M2 B4** ([decision 0028](../decisions/0028-xyce-directives.md) items 1 and 2), the closed
  list of dot-commands:
  - **`UnknownDirective`** for `.FOUR`, `.FFT`, `.RESULT`, `.SAVE`, `.SENS`, `.NOISE`,
    `.HB`, `.LIN`, `.SAMPLING`, `.EMBEDDEDSAMPLING` and `.PCE` (`raw` from the name to its last
    field, continued by `+` lines), top level only; xyce's `.SAVE` is never `SaveDirective`.
    `.PRINT` was one until X-M2.1 (below).
  - **`.PREPROCESS ADDRESISTORS ONETERMINAL|NODCPATH value`** is an `UnknownDirective`, allowed in
    a body, one of each kind per netlist (a second is a `ParseError`).
  - **`.PREPROCESS REMOVEUNUSED letters`** (X-M4 B4; decision 0031 item 10) is an
    `UnknownDirective` too: a comma list of at least one of C, D, I, L, M, Q, R and V (a repeated
    letter read), one line per netlist, allowed in a body. An empty list, another letter or word,
    braces, a trailing comma and blank separators are a `ParseError`. The devices Xyce removes stay
    in the netlist and its topology (P4), with no device warning.
  - Any other dot-command is a `ParseError` ("not an Xyce dot-command"), with hints for `.TEMP`,
    `.PROBE`, `.title` and `.opt`.
  - In a body the analyses, `.STEP`, `.OPTIONS`, `.MEAS`, `.DATA` and the untyped commands are a
    `ParseError` (Xyce silently ignores them there); `.IC`, `.DCVOLT`, `.NODESET` and
    `.PREPROCESS` are allowed.
  - **Spec IDs:** `XY-DIR-001`, `XY-DIR-002`, `XY-DIR-003`, `XY-PRE-002`, `XY-SAV-001`.
- **X-M2.1 C3** ([decision 0029](../decisions/0029-xyce-discrepancy-categories.md) item 5):
  **`.PRINT`** is `PrintDirective` (internal, in `netlistmod.model.nodes`; `TopLevelItem` holds
  it), typed shallowly as `.MEASURE` is: `print_type` is a type of the manual's closed list (AC,
  AC_IC, DC, ES, HB, HB_FD, HB_IC, HB_STARTUP, HB_TD, NOISE, PCE, TRAN, HOMOTOPY, SENS and
  TRANADJOINT, in any case), required and first; `body_text` is the rest, from the first to the
  last field, at least one, across `+` lines. Another word in the type's place (`TR` with the
  hint "write `TRAN`"), no type, or no field after it is a `ParseError`; top level only. ngspice's
  and LTspice's `.print` stay `UnknownDirective`. **Spec ID:** `XY-PRT-001`.
