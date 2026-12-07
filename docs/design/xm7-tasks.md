# X-M7 task list — xyce digital U and exclusions

> **Status:** DRAFT (2026-12-02)
> **Follows:** [X-M6](./archive/xyce/xm6-tasks.md) (merged as #39) and decisions [0026](../decisions/0026-the-xyce-dialect.md) to [0033](../decisions/0033-xyce-lines-and-y-types.md). Plan: [xyce-plan.md](./xyce-plan.md) sections 3, 6 (X-D6), 8 and 8.1. Governed by [architecture.md](../architecture.md) (§2, §6, §7, §9.3, §10, §11, §12) and decisions [0019](../decisions/0019-transmission-lines.md) and [0020](../decisions/0020-special-and-mixed-signal-devices.md).

## 1. Scope

X-M7 makes the hidden xyce dialect read the digital U, and settles every device key that `xyce-devices.json` still has as `planned`: U and the Y-types X-M6 left. The dialect stays hidden (decision 0026 item 4).

- **In:**
  - **U** ([xyce-ref] §2.3.28 p775–779): `U<name> <type>[(<n>)] <dpwr> <dgnd> <in>* <out>* <model> [IC1= IC2=]`, types INV, BUF, AND, NAND, OR, NOR, XOR, NXOR, DFF, JKFF, TFF, DLTCH and ADD, with NOT a synonym of INV.
  - **The DIG model** (Table 2-158) in `model-types.json`.
  - **Decision X-D6 — exclusions:** the deprecated Y digital types (§2.3.29 p780), YPDE (§2.4 p805), the power-grid types with their verbose synonyms (§2.3.31 p786–796), and YNEURONPOP, YMIL and YMIN (decision 0033 item 15). Each is read or a named exclusion (`UnsupportedConstruct`, decision 0020 style).
  - **The document and edit layers,** with the X-M7 site of plan section 8.1 (`model/_rules_lines.py:175`, U's `l=`).
  - **Spec entries, corpus files with manifests, solver tests and discrepancy rows** with categories (decision 0029) for every construct read or refused (§10).
- **Not in X-M7:** ngspice's U (the `RcLine` rule and the digital U exclusion of decision 0020 item 1 stay as they are); a public `Dialect.XYCE` and the completeness audit (X-M8).

## 2. Decisions

1. **Workflow as X-M6:** developer and reviewer subagents report to the lead; gates carry the maintainer's decisions; one commit per completed task; one pull request.
2. **Provenance** as decision 0026 items 2 and 3: Xyce source and headers are never read; the manuals are paraphrased and cited by section and page; nothing produced by Xyce is committed.
3. **The manual is the reference and the solver is observed** (decision 0029): every difference is a `discrepancies.md` row with its category.
4. **Reuse first** (§9.3 item 4). New nodes, fields, `Literal` values and `DiagnosticCode` members go on the X-M8 checklist (plan section 8.2). ngspice and LTspice do not change.

## 3. Stages and gates

1. **Stage 1 — research and probes** (A1 and A2, independent of each other). Nothing in `src/` changes.
2. **G1 —** the lead writes section 5.1; the maintainer decides the questions, X-D6 among them.
3. **Stage 2 — implementation** (B1 to B5).
4. **R1 —** an independent review; findings are fixed or recorded.
5. **The pull request,** READY FOR REVIEW.

## 4. Tasks

### Stage 1

- [x] **A1 — U and DIG.**
  1. The type: the closed list, folding, `NOT`; `(N)` mandatory on AND, NAND, OR and NOR, optional on the rest; blanks around and inside the parentheses; `N` against the node count, and as an expression.
  2. The nodes: the count each type fixes, the power and ground nodes, and what Xyce does with a node too many or too few; whether the count alone tells where the model stands (decision 0014's boundary rule); the model being required.
  3. Instance parameters: `IC1=`, `IC2=` and the `IC=TRUE,FALSE` list (a comma, an exception to the instance-value rules), `T` and `F`, numbers; the logical values of decision 0033 item 8; other parameters (`M=`, `TEMP=`); `IC2=` on a gate with one output.
  4. The model: type DIG, its parameters, `VREF`/`VLO`/`VHI` (the manual says warned and ignored), another model type, a numeric name; `.OPTIONS DEVICE DIGINITSTATE` (§2.1.25).
  5. The document layer: the node class (the gate type, node roles, and whether it has one class), the signature, `I()` and accessors, F/H/W control, `.STEP`.
  6. The edits: `set_model`, `set_param`, `remove_param`, `set_value`, `set_model_param`. Relocate the section 8.1 site.

  Against ngspice's U rules and decisions 0014, 0019, 0020 and 0033. Probes; options with a recommendation.
- [x] **A2 — X-D6, the exclusions.** For each group (Y digital, YPDE, power grid, YNEURONPOP/YMIL/YMIN):
  1. the manual's form and what Xyce does with it;
  2. what reading it would take (the plan calls the power-grid types "niche", and Y digital's nodes depend on the model card);
  3. read or exclude, and for an exclusion: the message, the `xyce-devices.json` status and milestone (decision 0020 items 1, 10 and 11), the spec entry, and the tests and corpus rejects that name X-M7 today;
  4. `devices.md`, and every test or check that assumes a `planned` xyce key. `test_no_device_letter_is_planned` leaves xyce out only while it is hidden, so an excluded key left `planned` fails at X-M8.

  Probes; options with a recommendation.

### Stage 2

- [x] **B1 — Decision record** for X-D6 and the G1 decisions.
- [x] **B2 — U and DIG** in `xyce.lark`, the model layer and `model-types.json`.
- [x] **B3 — The exclusions** (X-D6).
- [x] **B4 — The document and edit layers:** the section 8.1 site, the model and parameter edits, references to a U device.
- [x] **B5 — Evidence:** spec entries, corpus files with manifests, solver tests, discrepancy rows, `devices.md` and `xyce-devices.json`, the README status table, the X-M8 checklist.

### R1

- [ ] **R1-F1 — `TRUE` and `FALSE` in an expression** (the maintainer, 2026-12-02: fixed in R1, planned before R1 starts). Done with the review's other fixes.

  **Found** (B5, then the lead's probes, `scratchpad/xm7-lead/b5`). Xyce 7.10 reads `TRUE` and `FALSE`, in any case, as the constants 1 and 0 in every expression. `R1 a 0 {TRUE+1}` is 2 Ohm, `{FALSE*2+3}` is 3, and `'true+2'`, a bare `.PARAM p=TRUE+2`, `if(TRUE,3,7)`, B's `V={TRUE}`, T's `TD={TRUE*1n}` and U's `IC1={TRUE}` run. The library reads each with a false `UNRESOLVED_PARAM` warning, which it has given since X-M3, on every xyce expression. Neither manual names the constants. Beside them:
  - Xyce stops on defining one: `.PARAM true=5` ("Illegal parameter name"), `.GLOBAL_PARAM true=5`, and `PARAMS: true=5` ("illegal character(s)"). The library reads these silently today, and `{TRUE+1}` then resolves to the definition.
  - Xyce runs a function argument named `true`, which masks the constant in the body (`.FUNC f(true) {true*3}`, `f(2)` is 6), and a function named `true` (`.FUNC true(x) {x*3}`). So the words are not reserved words as S7 defines them: Xyce ignores an argument `pi`, and `{f(2)}` is then 3π.
  - Xyce stops on `.STEP true …` ("not defined"), `{TRUEX+1}`, `{true()+1}` (no function of that name) and `{TRUE:R}`. The library already warns on each.

  **Plan.** On xyce only; ngspice and LTspice do not change.
  1. **Decision.** Add item 17 to [decision 0034](../decisions/0034-xyce-digital-devices-and-exclusions.md), the maintainer at R1: `TRUE` and `FALSE` are Xyce's constants in an expression, found by probe (a gap in the manual). They are no parameter reference unless a function argument masks them. Defining one as a `.PARAM`, a `.GLOBAL_PARAM` or a `PARAMS:` default is a `ParseError` that says Xyce stops. A function argument or a function of that name stays allowed, as Xyce runs both.
  2. **Formula scan.** A per-dialect table of constants in `grammar/formula-reserved.json`. Either a `constants` list beside xyce's `words`, or the two words added to `words`; the developer picks, and the reason goes in the log. The scan gives them the kind `reserved`, so `document/index.py` makes no reference, and a function argument still masks them (`_context_words`). The JSON `source` says they are found by probe. `RESERVED_NAME` and `RESERVED_DEFAULT` in `xyce.lark` do not take them, since an argument or a function may have the name. `tests/grammar/xyce/test_xyce_params.py:257`'s check that the grammar and the JSON agree must hold.
  3. **Refusal.** The grammar refuses `true=` and `false=` as a `.PARAM`, `.GLOBAL_PARAM` or `PARAMS:` name, by its own terminal and rule, which the Lark grammar decides (P13). The message is in the style of `reserved_def` and `reserved_default`: "`true` is Xyce's logical constant and cannot be defined as a parameter; Xyce stops on it". Check that no other place where a name is defined, such as `.STEP`, a `.DATA` column or a `.MEASURE` result, needs the same.
  4. **Tests.**
     - The document layer: no finding for each form above, a masked argument, and a function named `true`. A defined `.PARAM true` is now refused.
     - The grammar: the three refusals, with line, column and message.
     - Solver tests in `tests/solver/test_xyce_param_probes.py`. Compare values with a resistor, as the lead's probes did: the forms that run and their values, the three definitions Xyce stops on, the masking argument and the function. Also `.STEP true` and `{TRUEX}`, which stop with the existing warning.
     - B5's `test_a_logical_word_in_an_expression_runs_with_a_finding` in `tests/solver/test_xyce_digital_probes.py` becomes "runs without a finding".
  5. **Specs and rows.**
     - A scoping rule in `docs/grammars/xyce/scoping.md`, as S14 or added to S7, validated by the solver tests.
     - `XY-PRM-001`, `XY-PRM-002` (`.GLOBAL_PARAM`, if it is that entry's) and `XY-SBD-001` (the refusals) and `XY-FML-001` (the scan), with their test lists.
     - In `discrepancies.md`, the logical-values row loses B5's tail on `{TRUE}`. Add a row for the constants that neither manual names, as `imprecise` or another category that decision 0029 allows, if the section rules take a form the library reads as Xyce does; otherwise a sentence in an existing row. The developer decides and says why.
     - Recount every count the change touches: rows, spec status and test numbers.
  6. **Checks.** The full non-solver suite, the Xyce solver tests, mypy (package and the CI strict sets), ruff, pre-commit and the import contract. The three-solver run stays the later step.

## 5. Findings and log

### 5.1 G1 decisions

Stage 1 findings (A1: points 1 to 35; A2: points 60 to 80; 36 to 59 unused), probed on XyceNF 7.10.0 (A1 about 630 netlists, A2 135). "Runs" means an output was checked, or the run ended with a result. Each point gives the recommendation and, as Library/Xyce and category (decision 0029), its row; **(G1)** marks a question for the maintainer. "Row N" is line N of `discrepancies.md` at `6216582`; "no row" means both sides agree. Paths are from `src/netlistmod/` unless they start with `tests/` or `docs/`. The lead reproduced points 6, 22, 23 and 71 and `IC=TRUE` on AND(2), and found YEXT in the users' manual (72); the lead's probes are in `scratchpad/xm7-lead`.

#### A1 — U and DIG ([xyce-ref] §2.3.28 p775–779)

**Type and (N).**

1. **Type.** Folds case. The 13 types of the manual and `NOT` run. Closed list, read as written: `INV BUF NOT` 1/1 (inputs/outputs), `XOR NXOR` 2/1, `ADD` 3/2, `DFF DLTCH` 4/2, `TFF` 2/2, `JKFF` 5/2, `AND NAND OR NOR` N/1. `NOT` is a synonym of INV; the manual says it "will be deprecated" (p775–776); Xyce 7.10 runs it without a warning. Read, no diagnostic. No row.
2. **Any other type** (SRFF, XNOR, NAND3, AND3, DLYLINE, STIM, LOGICEXP, quoted, braced, missing, `INV!`; ngspice's URC shape `U1 a b 0 dm l=1u`) stops. `ParseError` "not an Xyce digital device type", positioned at the word, with hints: `XNOR` → `NXOR`; `AND3` → `AND(3)`; the URC shape and PSpice types say what Xyce's U is. No row.
3. **`(N)` on AND, NAND, OR, NOR** is required and must match the inputs. Omitted stops; a mismatch stops both ways; `AND(1)` stops ("more than one input"); `AND(20)` runs. `{2}`, `'2'`, a name, `{n}`, `2.5`, `2e0`, `2.0e0`, `2k`, `0x2`, `"2"`, `()`, unclosed, `(2,1)`, `(2)(2)`, `[2]`, a blank or a `+` line inside the digits stop. Refuse; no row.
4. **Integers Xyce takes beyond a plain one:** `2.0`, `2.`, `02`, `+2`, `+2.0` run as 2. Recommend an unsigned integer literal of at least 2, as POLY's dimension: row 114 gains U, `refuses/runs` `imprecise`. (`AND(0)` with only an output runs, constant high: manual says N ≥ 2, `refuses/runs` `manual`, new row.)
5. **Blanks:** `AND (2)`, `AND( 2 )`, tabs, and `+` lines, comments and blank lines before `(`, inside or before `)` all run; the manual writes `AND(2)` with no blank. Recommend reading all of them as gaps (row `reads/runs` `imprecise`; new). A `+` line inside the type word stops (no row). `AND(2)dp` (no blank after `)`) runs; refuse, `refuses/runs` `manual`. Any comma in the line stops outside an `IC=` list.
6. **`(N)` on a fixed type** (`INV(2)`, `XOR(7)`, `INV(0)`, `INV(-1)`): Xyce ignores any integer and takes the fixed count; `INV()`, `INV(x)`, `INV({1})` stop. The manual calls N optional there. Recommend reading it only when it is the input count and refusing another (point 31): `refuses/ignores` `manual`, new row. `INV(1)` is a plain read.

**Nodes and model.**

7. **Place by count.** `U<name> <type>[(N)] <power> <ground> <inputs> <outputs> <model>`. Every fixed type with one node more or fewer stops ("Incorrect number of nodes"). The type and N give the exact count, so classify words by place (as Y and S); decision 0014's boundary rule is not needed. A word after the model, numbers and braces included, stops. Refuse with the count in the message. No row.
8. **Node words:** numbers, `[a]`, `X1:m` paths, `$G_…`, output to 0, bodies: run. `gnd` follows REPLACEGROUND as elsewhere; `GND!` runs as ground with it. `{dp}` runs as an odd unconnected name; the library refuses a braced node on R and D with the node rule ("Expected: … node name"), and no row records that today, so none is needed for U alone (`refuses/runs` `manual` if the lead wants one).
9. **Node naming a visible DIG model.** A node in the third place or later (input or output) that names a visible DIG model is taken as the model and Xyce stops; in the two reference places, or naming an R or D model, it runs. The lead: the row alone, `reads/stops` `library-limit`; Q's `NODE_COUNT_MISMATCH` (row 171) exists because a transistor's count depends on its model's level, and U's does not.
10. **Model required, type DIG** (folded). Missing, undefined, type R or D, `digital`, a bin `dm.1` named as `dm` stop ("Model is required … no valid model card found"); `dm.1` named exactly runs. Local models shadow. `_MISMATCH_STOPS[_XYCE]` gains the class; `model-types.json` gains DIG (§2.3.28). `.model 5 DIG` and `U1 INV dp 0 a o 5` run: refuse as row 122 (numeric name), which gains DIG, `refuses/runs` `imprecise`. (`.model 5 DIG` itself already gets `NUMERIC_MODEL_NAME`.)

**Instance parameters.**

11. **Closed list `IC`, `IC1`, `IC2`**, any case and order, blanks around `=`, `+` lines. Any other name (`IC3 M TEMP DTEMP DELAY TNOM IO_LEVEL MNTYMXDLY PARAMS:`), positional word or `OFF` stops. Refuse. No row.
12. **`IC1=`, `IC2=` values (logical).** Run: TRUE/FALSE any case, numbers (nonzero is true), `{1}`, `'1'`, `{p}`, `{TRUE}`, `"TRUE"`, `1V`, bare `1+0`, `p-1`, `-p`. Stop: `T`, `F`, `yes`, `on`, any other word, `{T}`, a bare `.PARAM` name (`IC1=p`). Read as decision 0033 item 8: `TRUE`/`FALSE` as `Identifier`, numbers, `{}`, `''`, and the bare expression of X-D5; `T`/`F` refused with `logical_refusal`. Rows 254 and 217 gain U. `"TRUE"` refused: `refuses/runs` `manual` (new, or row 254's refused part). `xyce-values.json` gains device key `U`, `logical`: `IC1 IC2 IC`, Table 2-157 p776 (its "source" text and the docstrings that say "Y device" need a word).
13. **Bare `.PARAM` name:** stops on `IC1=p`, runs on `IC=p` and list elements `IC=z,p`. Refuse both; row 128 gains U's IC (`refuses/runs` `imprecise`). The manual allows only TRUE and FALSE (p776).
14. **`IC=` list.** `IC=a,b` with blanks around the comma, after or before it over a `+` line, mixed numbers, words, `{}`, `''` and `"TRUE"` run. `IC=TRUE FALSE`, leading or trailing comma, parentheses, whole list quoted or braced, three values ("vector-composite") and bare expressions (`1+0`, `(1)`) stop. Grammar as Q's list, but each element only NUMBER, `{}`, `''` or TRUE/FALSE. Refused although Xyce runs them, as the list rule of Q does: the comma first on a `+` line and a comment after the comma (`refuses/runs` `library-limit`; new row or Q's). Decision 0033's comma rule needs no change, as the list is closed.
15. **IC2 on a one-output gate, and a second list value there:** run and are ignored (bad words still stop). Manual (p776): IC2 belongs to two-output gates. Refuse (point 31): `refuses/ignores` `manual`, new row. One value on a two-output gate sets the first output only: read.
16. **IC beside IC1/IC2:** IC rules in either order for the outputs it covers; IC2 applies where IC has one value. Read; row 243 gains U, and this answers the row's "not observed" for U only.
17. **Repeats** run with the last value: refuse, row 68 gains U. **Missing `=`** with a value (`IC1 TRUE`, `IC FALSE,TRUE`) runs: refuse, row 130 gains U, `refuses/runs` `manual`; at the end of the line it stops.
18. **Expressions that vary:** `IC1={V(a)}`, `{time}` and `{p}` with p swept by `.STEP` stop ("cannot be set to expression"); `{p}` otherwise runs. Row 177 gains U's IC (`reads/stops` `library-limit`); the swept parameter is a new row, `reads/stops` `library-limit`.
19. **Effect:** IC on flip-flops works (a DFF with `IC1=TRUE` gives both Q and Qbar high at t = 0) and overrides DIGINITSTATE, as the manual says (p778). No row.

**DIG model and DIGINITSTATE.**

20. **DIG.** The 15 listed parameters run; all are numbers, so no new `.MODEL` rules and no `xyce-values.json` model entry. No parameters, parentheses or not, `+` lines run. Rows that gain DIG: 191 (unknown names, and VREF/VLO/VHI, which warn and are ignored as the manual says: `reads/ignores` `library-limit`); 179 (`LEVEL=2`, `LEVEL=0` stop); 189 (`S0RLO=0`, `RLOAD=0` stop; other zeros, negative DELAY, CLO, CLOAD run); 177 (`{V(a)}`); 127 (a bare flag is ignored); 68 does not apply, and a repeat stops in Xyce and is refused by the library. `TRUE` on a numeric parameter stops and is refused.
21. **DIGINITSTATE.** 0 to 3 take effect on DFF; other numbers warn and reset to 3; `1.5` and TRUE act as 1; `{1}` stops; a repeat takes the first. Already loads today, with `{1}` refused and a repeat warned; no change. The range is not checked by the library: any row belongs to the general `.OPTIONS` rows, none added.

**References.**

22. **Xyce's name for a U is `U<type>!<name>[!<N>]`** as written on the line, `UINV!1`, `UAND!1!2`, `UINV!1!1` for `INV(1)`; in a body `X1:UINV!1`. `.STEP`/`.DC` of `UINV!1:IC1`, `X1:UAND!1!2:IC1` run; `U1:IC1`, `U1`, `UINV!1`, `UAND!1:IC1` stop at the run, though `-norun` passes. `.STEP dm:DELAY` runs. Same in `.PRINT`: `UINV!1:IC1` and `dm:DELAY` run; `I(U1)`, `P(U1)`, `U1:IC1` stop.
23. **Uniqueness** follows that name: `U1 INV` beside `U1 BUF`, `U1 AND(2)` beside `U1 AND(3)` and `U1 INV` beside `U1 INV(1)` run; the same type, name and N stops.
24. **Expressions, F/H/W, K:** `I(U1)`, `I1(U1)`, accessors, F/H/W controlled by U and K of U stop. U has no `_CONTROL_RUNS` entry, so they warn as on T and Y; row 182 gains U, row 183 (accessors) gains U, row 186 (`.STEP U1`) gains U.
25. **Library today:** `.step U1:IC1` and `.step UINV!1:IC1` both give `UNRESOLVED_ELEMENT` because no U is read. After B2, `U1:IC1` resolves silently (`reads/stops` `library-limit`) and `UINV!1:IC1` is a false warning, unless point 29 (c) is taken.
26. `!` and `:` in a U name stop (the new `U_NAME` excludes both); bare `U`, `U-1+`, `U$1`, `U_a.b#c` run. `.AC`, `.NOISE`, `.HB`, `.DC` run (AC output 0).

**Document and edits.**

27. **Node class (point 28):** `DigitalDevice(Component)`: "A digital device, xyce U (XY-DIG-001). `gate` is the type as written, an `Identifier`; `input_count` is N as written, `None` when absent, a `NumericValue` that is not evaluated further. Nodes are power, ground, inputs, outputs, in line order. Only an xyce parse produces it." Fields: `gate: Identifier`, `input_count: NumericValue | None`, `model: ModelReference`, inherited `nodes` and `params`; properties `power` (`nodes[0]`), `ground` (`nodes[1]`), `inputs`, `outputs` (from the type's counts). `ELEMENT_NAMES`: "digital device". Signature: the ordinary element entry; gate type and N are left out, as SpecialFunction's function is. The signature would not see `AND` changed to `OR`, so no edit may do that.
28. **(G1) Node class.** (a) **recommended:** one class `DigitalDevice`; (b) one class per gate, or per family (gate, adder, flip-flop). One class is the manual's one section and one model type, and the roles differ only in counts.
29. **(G1) Designator and references.** (a) `U1` as written, rows only: the duplicate check warns on `U1 INV`/`U1 BUF`, which Xyce runs (`reads/runs` `imprecise`; its text says Xyce "stops with an error", so the row is needed), `.STEP U1:IC1` reads silently (`reads/stops` `library-limit`), `UINV!1:IC1` a false `UNRESOLVED_ELEMENT`; (b) designator `UINV!1`, as X-D4 for Y; (c) **recommended:** `U1` as written, and in `.STEP`/`.DC` targets and `_path_element` a U resolves by Xyce's `U<type>!<name>[!<N>]` only (the lead: `U1:IC1` then stays `UNRESOLVED_ELEMENT`, which is true in Xyce, so it needs no row). (c) keeps `_element` and the edits simple and removes both the false warning and the silent read. (b) would make `set_model("UINV!1", …)` the API and depend on the type in a designator. The duplicate-check row stays in both (a) and (c).
30. **(G1) IC list values.** `ValueList.values` holds `Value`, not `Identifier`. (a) **recommended:** widen to `Value | Identifier` (precedent: `SourceSpec.args`, decision 0030), an X-M8 checklist line; only an xyce parse holds an `Identifier` there, so ngspice and LTspice readers see no change, but the public annotation widens (`elements.md` too), and `_ops_statements.py:120` and `:202` are to be rechecked in B2; (b) numbers and expressions only, refusing TRUE/FALSE in the list, although the manual's own example is `IC=TRUE,FALSE`.
31. **(G1) Declared but unused words.** A wrong `(N)` on a fixed type (point 6), and IC2 or a second IC value on a one-output gate (point 15): (a) **recommended:** refuse both (P5); (b) read both as Xyce does, with rows `reads/ignores`.
32. **set_model:** allowed, with the DIG check as on other models (`_MISMATCH_STOPS`). **set_param / remove_param** of IC1, IC2, IC: through the generic `_assign` and `_removal`; an IC list is replaced or removed whole. `_VALUE` (`_ops_common.py:81`) already accepts ValueList and Identifier, so `"FALSE,TRUE"` needs no new slot check; a comment inside a list does not arise, as the grammar refuses it. Elements inside the list are not edited singly. **set_value:** `EditError` naming set_param. **set_model_param** unchanged.
33. **Type and N are not editable** by any operation: changing the gate or N changes what the device is, or its node list, so it is topology (architecture §7.3, P4), as SpecialFunction's function is. `set_param` on `gate` or `N` is refused as any name not on the list.
34. **Plan 8.1 site.** U's `l=` is no longer at `_rules_lines.py:175`: it is in `rc_line` at `_rules_lines.py:270–274`, with the message at 271 and 277 and `_line_model` at 338. Xyce does not reach it: `xyce.lark` has no `rc_line` or `u_word` rule, and the new xyce rules must not be named so. The checklist entry can be closed as "not reached".
35. **ngspice and LTspice unchanged.** Must not move: ngspice `rc_line`, `u_word`, `u_other`, `U_WORD`, `U_NAME` (`ngspice.lark:584–602`), LTspice `rc_line`, `U_NAME` (`ltspice.lark:499–504`), `RcLine`, `LinesRules.rc_line`/`_urc_shape`, the core `LPAR RPAR rparen CSEP EQ`, and `q_ic_param`/`tc_param` as Q and others use them. `Q_IC_KW` (`xyce.lark:862`) must not be widened; U needs its own keyword token.

**Rows.**

- New: 4 (`AND(0)`), 5 (blanks; `AND(2)dp`), 6, 9 (node naming a DIG model), 12 (`"TRUE"`), 14 (comma first on a `+` line, comment in the list), 15, 18 (swept parameter), 25 and 23 (per point 29).
- Extended: 68, 114, 122, 127, 128, 130, 177, 179, 182, 183, 186, 189, 191, 217, 243, 254.

**Code sites (A1).**

Line numbers at 6216582.

- Grammar: `grammar/xyce.lark` body_statement list :87–128 (new U rule), `_inst_value` :724, `q_ic_param` :856, `Q_IC_KW` :862, POLY :1199–1206 (a token pattern like `POLY_DIM` for N), Y rules :1338–1395 (the model for type-first lines and refusals); `LPAR`, `RPAR`, `rparen` already imported. `grammar/xyce-devices.json:20` (U `planned`). `grammar/loader.py:443` `_TYPED_LETTERS`, :670, :701, :922 (Y only: U's type is the second field, so not applicable).
- Model: `model/_rules_elements.py:84` `noeq_refusal`, :409 `_refuse_repeats`, `tc_param` :136–150; `model/_rules_xyce.py:446` `_ic_list`; `model/xyce-values.json` `devices`; `model/xyce_values.py:78` `device_values`, :85 `LOGICAL_WORDS`, :88 `logical_refusal`; `model/_rules_ydevices.py:427` (the logical-word pattern); `model/model-types.json:25`; `model/values.py:48` `ValueList`; `model/nodes.py:645` CodeModelDevice, :679 SpecialFunction, :1255 `ELEMENT_NAMES`, the `BodyItem` union :1150ff; exports `netlistmod/__init__.py`, `model/__init__.py`. Widening `ValueList.values` touches its readers: `_ops_statements.py:120–129` and :202, `_rules_lines.py:240`, `_rules_special.py:466` (type checks only).
- Document: `document/index.py:111` `_MODEL_LINES`, :672–690 model-reference isinstance list, :812 `_sweep_target`, :866 `_path_element`, :884 `step_quantity`, `_PRIMARY_PARAMS` :174 (no U entry); `document/models.py:66–70` `_MISMATCH_STOPS`; `document/diagnostics.py:586` (node-count pattern), :748 `_xyce_reads_current`, :757 `_CONTROL_RUNS` (no entry), :1130–1140 `DUPLICATE_ELEMENT`; `document/topology.py:271` `_signature_entries` (no change).
- Edits: `edit/_ops_elements.py` set_value :139–155, set_param :271 (`isinstance` tuple → `_assign`), :471 `_assign`, set_model :526–544 tuple; `edit/_ops_remove.py:103–120` `takes`, :236 `_removal`; `edit/_ops_common.py:81` `_VALUE`. `edit/api.py` docstrings wait for X-M8.
- 8.1 site: `model/_rules_lines.py:270–274`, 277, 338.
- Tests and docs that name U as planned: `tests/corpus/xyce/structure_rejects/manifest.json:150` and `unsupported_letter.cir`, `tests/grammar/xyce/test_xyce_structure.py:193`, `tests/architecture/test_hidden_dialects.py:124`, `docs/grammars/xyce/devices.md:42`, `docs/grammars/xyce/specs/XY-UNS-001.yaml`. (Y ones are A2's.)

Probes: `scratchpad/xm7-a1`.

#### A2 — X-D6, the exclusions

**Today:** 27 keys of `xyce-devices.json` are `planned`, X-M7: U and 26 Y-types (14 digital, YPDE, 8 power grid, YNEURONPOP, YMIL, YMIN). No other key is `planned`.

**Y digital ([xyce-ref] §2.3.29 p780–785, deprecated).**

60. **Form and behaviour.** `Y<gate> <name> [vlo] [vhi] [vref] <in>* <out>* <model> [IC=…]`. The manual's YAND, YNOT and YNOR, and YADD, YDFF, YJKFF and YINV, run, each with the warning that the Y digital device is deprecated and U should be used. `IC=TRUE,FALSE` runs; `IC=T` stops. INV is read as NOT. A missing model, or a word after it, stops.
61. **The plan's claim holds for the roles, not for the node list.** `YAND A1 x in1 in2 out DM`, unchanged, has `x` as the low, high or reference node by which of VLO, VHI and VREF the model card leaves out (V(out) 2.985, 2.913 and 1.496). It stops when the card gives all three ("Found 4, should be 3"); with none given, 6 nodes are required. The model is required and last (a node named as the model runs), so decision 0014's boundary rule gives the flat node list from the line alone. The roles and the count (3 to 6 on YAND) need the model card, which may be in an include.
62. **Cost of reading:** small after U (the gate terminals, one rule, a node with a flat `nodes`, the DIG model), but with no input/output roles, unlike U, and an open count. **Who:** B2's developer. **Recommend exclude:** deprecated, replaced by U, roles not readable. **(G1 with 66 and 69, X-D6.)** Row: `refuses/runs`, `library-limit` (the manual and Xyce accept it; decision 0029 item 2).

**Power grid ([xyce-ref] §2.3.31 p786–796).**

63. **Form.** `Y<type> <name> <in1> <out1> <in2> <out2> [control] [params]`, no model. Short and verbose types (YPGBR/YPOWERGRIDBRANCH, YPGBS/…BUSSHUNT, YPGTR/…TRANSFORMER, YPGGB/…GENBUS) give equal results. They are distinct keys: `YPGBR g1` beside `YPowerGridBranch g1` runs (xm6 point 31), although the manual says they may be mixed and names are unique among the device.
64. **Behaviour.** Branch, bus shunt, transformer and generator bus run in AT=IV (the generator bus in PQP); PQR (shunt) and PQP (branch, transformer) were run only lightly, on a circuit whose outputs were 0, so nothing is claimed about their results. `at=iv` runs; `AT='IV'`, `AT=FOO`, `M=`, a fifth node on YPGBR, and a branch with R and X both zero stop; `AT IV` without `=` runs; `YPGBR … m` with a `.model m PowerGridBranch` runs. `.STEP YPGBR!g1:R` runs; `I()` of the device in an expression and F's control stop, as on YDELAY.
    - The manual contradicts Xyce: its YPGBS examples with `R=` and `X=` stop, and its YPGTR example with `B=` stops (Tables 2-165 and 2-166 list neither); "TT is 2 or 3" for the fifth node (p790) is wrong against `TT=VT`/`PS` (`TT=2` stops).
    - Transformer nodes: 4, or 5 with `TT=VT`/`PS`; each mismatch stops. TT=PS runs with 5. TT=VT was not seen to run: the 4 tried (AT=PQP twice, IV twice) failed to converge, so only the parse of the 5-node form is shown.
65. **Cost of reading, against an X-M6 Y device.** The node list is decidable from the line alone (no model; 4, or 5 only on the transformer). Reading needs: 8 type terminals; a closed list per device (Tables 2-164 to 2-167), with two word-valued parameters, AT and TT, as YDELAY's logical words are; the count/TT check; new public node classes (one with a `kind`, or four); specs, corpus and solver tests; two or three `manual-error` rows; and the rule that a netlist uses one AT (the manual says violation is unpredictable), which is a cross-statement warning. Two or three times YACC or YDELAY; about size M by itself, on top of U. **Who:** a B2-type developer after U; not blocked by anything.
66. **(G1) X-D6: power grid.** (a) **recommended: exclude**, recorded as in 70 to 76. It is the only group whose reading would be sound, but it is steady-state power flow, no exporter is known to write it, and it adds public node classes the 1.x contract then keeps; reading it later is a minor change (architecture §18, `docs/architecture.md:654`: reading a form that raised `UnsupportedConstruct`). (b) Read it, as a separate B task. Row under (a): `refuses/runs`, `library-limit` (one row for both spellings).

**YPDE ([xyce-ref] §2.4 p805–829; [xyce-ug] §15 p221–227).**

67. **Form and behaviour.** `YPDE <name> <node> … [model] [params]`, nodes 1 to 4 by the manual. The users' manual's 1D diode (p222) and 2D BJT (p225) run in `.op`. The model is required in fact, though bracketed: with no model Xyce stops. One node stops. Four nodes on a level 1 model crash (exit 0xC0000005).
68. **Reading it:** the node list is decidable (the model is last, as required in fact). The parameters are not a closed list of expressions: `node = {name = collector, base, emitter}`, LAYER, DOPINGPROFILES and REGION are composite brace lists of `name = value` (Tables 2-177 to 2-181), so a brace is not always an expression (it conflicts with the brace rule of every other line), and Tables 2-175 and 2-176 differ by the model's LEVEL, which the line does not show. A large new sublanguage.
69. **Recommend exclude** (X-D6), no hint. Row: `refuses/runs`, `library-limit`.

**YNEURONPOP, YMIL, YMIN, and types the closed list does not name.**

70. **YNEURONPOP** (not in either manual). It needs a model (NEURONPOP); with one it passes `-norun`, and `.tran` runs when both nodes are sourced (DCOP failed on my other circuits). **Recommend exclude** with its own row: the manual is silent, so `refuses/runs`, `imprecise`.
71. **YMIL and YMIN are internal names only.** YMIL stopped or crashed in all 12 probes (with and without nodes, inductors, values, vectors, IC); YMIN stopped or crashed in all 6 probes (with and without a CORE model, `-syntax` included). Messages hold uninitialised text, exits include 0xC0000005, and one YMIN line stopped under `-syntax` and crashed under `-norun`. No form ran, so "Xyce 7.10 reads YMIL and YMIN" (devices.md:84–86, decision 0033 item 3) is not supported by these probes; the key is recognised, and no netlist line was found to use it. The manual names `YMIN!K1` only as a K line's internal name (§2.3.6 p197); users write K.
    **(G1)** (a) **recommended:** drop both keys; they become a `ParseError` "not an Xyce Y device type" with a hint: "an Xyce internal name for a mutual inductor: write a K line". (b) Keep them `UnsupportedConstruct`, as excluded. No row either way: `refuses/stops` in both, and the manual does not document the line form.
72. **Types Xyce reads that the matrix does not name** (a correction to xm6 point 39, which probed `YFOO`, `YDELAY2`, `Y DELAY d1`). Today each is a `ParseError` "not an Xyce Y device type", which is untrue of them:
    - **YEXT is documented** ([xyce-ug] §12.3 p195–197, two-level Newton): `YEXT y1 a b externcode=xyce netlist=inner.cir` runs with an inner netlist that I wrote, and stops without the file ("Could not open netlist file").
    - **YGENEXT** is named once in [xyce-ref] §2.1.31.11 (p147); it stops in a normal run ("can only be used through the GenCouplingSimulator interface") and passes `-syntax`.
    - **Undocumented, run:** YADC, YDAC, YAWL, YANTIWINDUPLIMITER, YNEURON, YSYNAPSE, YRXN (with a model where needed), and the device letters as types: `YR r1 a b 1k` (equal to R), YC, YD, YE, YG, YI, YL, YM, YQ, YO, YS, YT, YZ, YB, and YRES.
    - **Undocumented, recognised but stop in my runs:** YBATTERY and YOPAMP (singular matrix), YROM, YIBIS and YPOWERGRID (missing file or data), YV and YK (arguments). YU, YX, YCAP, YNPN, YZOD, YOPT stop as unknown.
    **(G1)** (a) **recommended:** YEXT joins the excluded types, and every other unlisted type stays a `ParseError`, whose text says "not a Y device type the library reads" instead of "not an Xyce Y device type"; a row for YEXT `refuses/runs`, `library-limit`, and one row for the undocumented types and letter synonyms `refuses/runs`, `imprecise`. (b) Also exclude YGENEXT and each undocumented type by name: about 20 more keys for types no manual describes. (c) Leave the text as it is, with the rows only. YGENEXT: `refuses/stops`, no row.

**Recording the exclusions.**

73. **(G1) The status.** Today's readers accept `supported`, `planned` and `error` (`test_spec_coverage.py:224`; architecture §6.7, line 339). `error` means a letter the dialect does not have; no JSON entry uses it and the loader does not read it. No precedent: ngspice's U stays `supported` (the exclusion is a shape of the line) and `.machine` is not a letter.
    - (a) **recommended: a new status `excluded`**, milestone X-M7 kept (the milestone that decided it), e.g. `"YPDE": {"status": "excluded", "phase": 2, "milestone": "X-M7"}`. `_typed_device_error` reads it. At X-M8 `test_no_device_letter_is_planned` passes with no change, since no key is `planned`; architecture §6.7's list of statuses gains it through the B1 record.
    - (b) `planned` with a flag `"excluded": true`: fails at X-M8 unless that test learns the flag; rejected.
    - (c) the types move to a table in the loader and the keys go: two sources for one list; `known` (loader.py:721) and devices.md lose them.
74. **(G1) The message.** Precedents: "ngspice digital U device, out of scope for v1", "LTspice .machine state machine, out of scope for v1". On xyce the dialect arrives in a 1.x minor release, so "v1" is not false, but a later 1.x minor may read the type. (a) **recommended:** `"<TYPE> device, out of scope on Xyce"`, and on the digital types `"<TYPE> device, out of scope on Xyce: write a U line"`, replacing "not yet supported on Xyce (planned for X-M7)"; (b) "Xyce <TYPE> device, out of scope for v1", the precedents' words. Messages are best-effort (decision 0024), so this can change later.
75. **What X-M8 needs.** Nothing in the matrix test. Docs and docstrings that say "two constructs" or "v1" in an absolute way: `README.md:17,62`, `docs/architecture.md:326–341,632`, `docs/usage/errors.md:79–96`, `docs/usage/elements.md:181,216`, `docs/usage/structural-parse.md:55`, `src/netlistmod/model/transform.py:99`, `loader.py:511`. Decision 0021 item 11 ("raised in v1 only for …") needs the amendment; put it on the plan 8.2 checklist.
76. **Spec entry.** `XY-UNS-001` exists ("lines the dialect does not read yet", `documented`, already in `XYCE_REFUSALS` (`test_spec_coverage.py:59`), so it needs no accept test). When U is read it has no `planned` letter left. Recommend: extend it to the excluded types (construct, §2.3.29, §2.3.31 and §2.4 citations, the exclusion tests, status `validated` with `validated_on`), and have `XY-YDS-001` point to it, dropping the X-M7 wording in its `validation_note` and `notes`. A separate `XY-UNS-002` would need adding to `XYCE_REFUSALS`.
77. **Tests.** `test_the_types_x_m7_decides_are_unsupported` is parametrised by `milestone == "X-M7"`, so it would also pick up U-era keys: key it on status `excluded` and assert the new message. `test_every_element_line_is_unsupported` is parametrised by planned letters, so once U is read its list is empty and pytest only skips it: it needs a mocked matrix, as the ngspice tests use, or removal. `test_the_x_m1_to_x_m6_letters…` asserts the status set is exactly {planned, supported}. `test_a_continued_planned_line_is_unsupported_whole` and `test_hidden_dialects.py:124` use a U line (A1). `test_a_type_x_m7_decides…` asserts "X-M7" in the message. Also needed: solver tests that Xyce runs each excluded documented type.
78. **Corpus.** `lines_rejects/y_planned_type.cir` (YPGBR, `xyce: runs`, UnsupportedConstruct, 4:1): rename to `y_excluded_type.cir` and change the title line, the note and the family `notes`; its sha256 changes. Add one reject each for digital, YPDE and YEXT; and, if 71 (a) is taken, YMIL (a `ParseError`, `stops`). `structure_rejects/unsupported_letter.cir` is U's (A1).
79. **Discrepancies rows.** `test_xyce_discrepancies.py` `SECTIONS` requires "ParseError" in the library cell of the first two sections, so an `UnsupportedConstruct` row fails it: the word becomes a set {"ParseError", "UnsupportedConstruct"}. Rows: digital, power grid, YPDE and YEXT in "Forms the manual and Xyce accept and the library refuses" (`library-limit`); YNEURONPOP with the undocumented types in "Forms Xyce runs and the library refuses" (`imprecise`). The digital U of ngspice has no discrepancies row (its evidence is NG-UNS-001, NG-URC-001 and the solver probe `u-digital`); LTspice's `.machine` has one. Follow LTspice.
80. **Interaction.** An excluded line is refused at the parser's stop, before later lines are read, so a syntax error after it is not reported (as today, unlike `.machine`, which the transformer refuses). No change proposed.

**Code sites (A2).**

- `src/netlistmod/grammar/xyce-devices.json:26–55` (the planned Y keys, less U at 20): status (and YMIL/YMIN out, YEXT in, per G1).
- `src/netlistmod/grammar/loader.py:438–446` comment on planned types, `:511` docstring, `:666–678` (planned letters), `:701–766` `_typed_device_error` (713–717 the `planned` test and message; 743 the "not an Xyce Y device type" text; 721 `known` uses all keys, so excluded types still get the two-field hint). No other reader of `planned`: `document/index.py:416` uses `element_types` (the five read types), unaffected.
- `src/netlistmod/grammar/xyce.lark:19` and `:1326–1330` (comments naming X-M7 and `planned`).
- `tests/architecture/test_spec_coverage.py:224` (status regex), `:59` (`XYCE_REFUSALS`, only if a new entry); `tests/architecture/test_contracts.py:448–453` (no change under 73 a); `tests/architecture/test_xyce_discrepancies.py:36–50` (`SECTIONS` words).
- `tests/grammar/xyce/test_xyce_ydesignator.py:7, 106, 117, 160–193` (_EXCLUDED, the message, the matrix test, the docstring; `YPGBR p1` at the end stays valid); `tests/grammar/xyce/test_xyce_structure.py:126–145, 147–165, 189`; `tests/architecture/test_hidden_dialects.py:124` (U, A1); `tests/solver/test_xyce_ydevice_probes.py:234–243`; `tests/solver/test_xyce_solver_corpus.py` (manifest-driven, no name in code).
- `tests/corpus/xyce/lines_rejects/manifest.json:7, 113–120` and `y_planned_type.cir:1`; `structure_rejects/manifest.json:150` and `unsupported_letter.cir:1` (A1).
- `docs/grammars/xyce/devices.md:17–18, 42–75` (the rows), `82–88`; `README.md:265–272, 291–292`; `discrepancies.md` sections 1 and 2; `specs/XY-UNS-001.yaml`, `specs/XY-YDS-001.yaml:12, 30, 51, 59`.
- `docs/design/xyce-plan.md:50–52` (section 3 notes), `:113` (X-D6, decided), `:139`, 8.2 checklist (75); `docs/decisions/`: the B1 record amends 0033 items 3 and 15, 0021 item 11 and architecture §6.7.

Probes: `scratchpad/xm7-a2`.

**The lead, after the maintainer's questions at G1:**

- **29:** Xyce's name takes the type and N as written: `UNOT!1` for `U1 NOT` (`UINV!1` stops), `UINV!1!1` for `INV(1)`, `UAND!1!2` for `AND ( 2 )`, `UAND!1!02` for `AND(02)` (which the grammar refuses), `UINV!` for a bare `U`; it folds. As the designator it makes `.STEP`/`.DC` targets, paths and `I()` resolve with no new lookup, since the index is keyed by designator, and makes point 23's pair no false duplicate. Costs: callers write `UINV!1`; a change of the type or N in the source renames the device; the designator is not its slice, and unlike a Y's is not two fields in order (`U1 AND(2)` to `UAND!1!2`), so the `Component` docstring needs a second case.
- **72:** `xyce -param` ([xyce-ref] p834 says it makes the guide's device tables) lists 64 device types in this build: the 5 read, the 26 planned and 33 others: 14 named types (ADC, ANTIWINDUPLIMITER, AWL, BATTERY, DAC, EXT, GENEXT, IBIS, NEURON, OPAMP, POWERGRID, ROM, RXN, SYNAPSE) and 19 letters (B C D E F G H I J L M O P Q R S T V Z). RES runs and is not listed, so the list is this build's and not provably closed. F, H, J and P were not run as Y types. A dozen and more other names (RESISTOR, CAP, IND, NPN, DIG, U, X, W, N, A) get the unknown word's error; `YK` gets its own ("unable to determine type").

**Maintainer's decisions at G1 (2026-12-02):**

- **28:** (a), one class `DigitalDevice`.
- **29:** (b), the designator is Xyce's name, `U<type>!<name>` and `!<N>` when N is written, the type and N as written; it resolves in `.STEP`/`.DC` targets and paths. `U1` is not accepted: its error gives the `UINV!1` form. So point 23 needs no row, and `U1:IC1` stays `UNRESOLVED_ELEMENT` (point 25).
- **30:** (a), `ValueList.values` widens to `Value | Identifier` (X-M8 checklist).
- **31:** (a), both refused.
- **66, with 62 and 69 (X-D6):** (a), Y digital, power grid and YPDE excluded; YNEURONPOP excluded (70).
- **71:** (a), YMIL and YMIN are a `ParseError` that says to write a K line; this corrects decision 0033 item 3 and the maintainer's entry of X-M6 B3.
- **72:** the maintainer's question gave a fourth option: all 34 other types (the 33 and RES) are named as excluded, a closed list noted as found by probe, a gap in the manual (YEXT and YGENEXT excepted); a letter type's message adds the line to write ("write an R line"); any other type stays a `ParseError` "not an Xyce Y device type".
- **73:** (a), a new status `excluded`, milestone X-M7 kept.
- **74:** (a), "`<TYPE>` device, out of scope on Xyce", and on the digital types ": write a U line".
- The other points as recommended; point 9, the row alone.

### 5.2 Log

- 2026-12-02: task list written; X-M6 merged as #39.
- 2026-12-02: A1 and A2 done (section 5.1; about 630 and 135 probes); G1 questions on points 28, 29, 30, 31, 66 (with 62 and 69), 71, 72, 73 and 74 for the maintainer. A2 corrects X-M6: no YMIL or YMIN line was found to run (71), and Xyce runs types the library calls "not an Xyce Y device type", YEXT among them (72).
- 2026-12-02: G1: the maintainer decided the nine questions (section 5.1); 29 is Xyce's name as the designator, not the recommended form, and 72 excludes all 34 other types by name.
- 2026-12-02: B1 done: [decision 0034](../decisions/0034-xyce-digital-devices-and-exclusions.md). Point 14, completed by the lead: a single bare expression stops too (`IC=1+0`, `IC=p-1`, `IC=(1)`, on one- and two-output gates), while `IC1=1+0` runs (`scratchpad/xm7-lead`).
- 2026-12-02: B2 done: the digital U and DIG on xyce (`XY-DIG-001`, documented until B5; `DigitalDevice`, `model/_rules_digital.py`; U `supported`; `DigitalDevice: [DIG]`; U in `xyce-values.json`; `ValueList.values` widened). Where 0034 is silent: `gate` and `input_count` have their own spans inside `designator_span`; `U1` gets the hint only in a scope whose U lines write that name, with each such line's designator; a braced or quoted field in a node's place and a field glued to the name are refused with what Xyce does (it runs some: odd unconnected nodes, `U1"a"` as `U1`, a non-ASCII name); blank lines after a comma of `IC=` are read (`reads/runs`), a comment or indented line is refused; `IC1="1"` runs and is refused with `"TRUE"`; on a one-output type a bad value or a third value is reported before the second. `dig_close` is a rule of its own, because REST_TEXT after `rparen` would reach every `)` of the grammar. 33 probes beyond the 145 of the design, all in `scratchpad/xm7-b2`. The reject `structure_rejects/unsupported_letter.cir` must change (B5 or the lead). For B3: the `planned` letter branch of the loader has no letter left (a mocked matrix tests it), and `xyce.lark`'s header, the README and `XY-UNS-001` still speak of `planned`. For B4: edits of U. For B5: validate the entry, corpus, solver tests, the rows of 0034 item 14, `devices.md` prose. The lead swapped the reject `structure_rejects/unsupported_letter.cir` from a U line to a YINV line (Xyce runs it, by the solver corpus test).
- 2026-12-02: B3 done: the exclusions (X-D6). 58 types are `excluded` in `xyce-devices.json`, none is `planned`; YMIL and YMIN are dropped and, also as `YMIN!K1`, a `ParseError` with the K-line hint. Hints are data in `loader.py`. Decided where 0034 is silent, by 164 probes (`scratchpad/xm7-b3`): YF and YH run only the B device's `V=` and `I=` forms, with a B line's results, and stop on F's and H's own: "write a B line"; YP ran and stopped as YV on 26 forms, and as a V line or, with `port=`, a P line where both run: "write a V line, or a P line for a `port=`" (the library refuses `port=` on V); YRES equals a level 1 R and stops on R's levels 2 and 3: "write an R line". The lead: YV has YP's hint (a `port=` behaves as on YP), and an excluded type written in one field (`YR!r1`, `YC_1`) gets the general two-field form, as its own (`YR r1`) is refused too. `XY-UNS-001` is extended and stays documented: for B5, its solver tests (one per excluded documented type), the rows, the corpus (`lines_rejects/y_planned_type.cir` renamed, the rejects of point 78), `SECTIONS`, then `validated`. The other letters keep 0034's hints.
- 2026-12-02: B4 done: the edit layer on the digital U (decision 0034 items 3, 4, 6 and 7; `edit-layer.md` section 8), by `DigitalDevice` in the class tuples of `set_value`, `set_param`, `set_model` and `remove_param`; nothing else in `src/` changed. `IC1`, `IC2` and `IC` go through the generic assignment and removal (a list replaced or removed whole, also over `+` and blank lines), and the reparse refuses the rest; `set_model` takes DIG ("Xyce stops"); `set_value` names `set_param`; the other operations had the right `EditError`. `U1` gets B2's hint in the addressed scope. A crafted change of the type, N or the name is a `TopologyViolation` (a change of case too, as for any designator), an `EditError` where the line no longer parses, and `AND(2)` written `AND ( 2 )` is no change. Where 0034 is silent: no message of its own for `set_param` on `gate` or `N` (the closed list's, item 6); no hint for a wrong N (`UAND!1`). A comment after `IC1=` is refused as on every xyce parameter, so no comment stands in an edited field. Plan 8.1's X-M7 site closed as "not reached". Tests: `tests/edits/test_xyce_digital_edits.py` (111, each under both fixture dialects: 222); document-layer tests added in `tests/grammar/xyce/test_xyce_digital.py` (nested paths, uniqueness in a body, the accessor's message, `U1` in `I()`, F and H, topology). For B5, in `tests/solver/test_xyce_edit_results.py`: `IC1=` set and removed on a DFF, `IC=` from a scalar to a list and back, a list over `+` lines removed, `set_model` on `UAND!1!2`, `set_model_param` of DELAY on DIG, and `U1 INV` edited beside `U1 BUF`. The parser's "Expected" lists print `DIG_IC_KW` and `DIG_PARAM_KW` as they are (as `YDL_WORD`).
- 2026-12-02: B5 done: the evidence. `XY-DIG-001` and `XY-UNS-001` are validated (80 entries: 74 validated, 6 observed); `XY-YDS-001` holds, with YMIL and YMIN. Solver tests `test_xyce_digital_probes.py` (282 cases) and `test_xyce_exclusion_probes.py` (90), and 13 U edit cases in `test_xyce_edit_results.py`. Corpus: `digital_basic` (4 files, a CRLF twin), `digital_rejects` (30), and in `lines_rejects` `y_excluded_type` (renamed) and four new. Rows: 16 new, 17 extended (173 to 189; the 16 of 0034 item 14 and the names row for B2's `U1"a"`, `U1é` and odd nodes); `SECTIONS` takes `UnsupportedConstruct` beside `XY-UNS-001` only. YJ, not probed before, equals J. Contradicted: `U1"a"` is not read as `U1` (B2): Xyce names it `UINV!1"A"`, beside `U1` without a duplicate, so the refusal's "drops" was untrue (the lead corrected the message; the form stays refused); `S0RLO=0` stops only where an output is low; `IC1={TRUE}` runs, and the library reads it with an `UNRESOLVED_PARAM` warning (the lead: `TRUE` and `FALSE` run in any Xyce expression, as in `R1 a 0 {TRUE+1}`, `.PARAM`, `B` and `TD=`, with the same warning from before X-M7, `scratchpad/xm7-lead/b5`; for R1 to settle with the maintainer); of B3's YP and YV forms only a number, an expression or `DCV0=`, with or without `port=`, run (`DC`, `AC` and source functions stop). The plan's 8.2 gained X-M7's checklist.
- 2026-12-02: the maintainer: B5 committed; the false `UNRESOLVED_PARAM` on `TRUE` and `FALSE` in an xyce expression is fixed in R1 (R1-F1, planned in section 4 from the lead's probes in `scratchpad/xm7-lead/b5`); R1 not started.
