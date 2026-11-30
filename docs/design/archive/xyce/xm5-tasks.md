# X-M5 task list — xyce controlled and behavioural sources, switches

> **Status:** COMPLETE (2026-11-29) — approved by the maintainer as #37 (merged once CI is green); the outcome is [decision 0032](../../../decisions/0032-xyce-controlled-sources-and-switches.md)
> **Follows:** [X-M4](./xm4-tasks.md) (merged as #34) and decisions [0026](../../../decisions/0026-the-xyce-dialect.md) to [0031](../../../decisions/0031-xyce-transistors.md). Plan: [xyce-plan.md](../../xyce-plan.md) sections 3, 5, 8 and 8.1. Governed by [architecture.md](../../../architecture.md) (§2, §6, §7, §9.3, §10, §11, §12) and decisions [0015](../../../decisions/0015-controlled-sources.md), [0016](../../../decisions/0016-behavioral-expressions.md) and [0017](../../../decisions/0017-tables-polynomials-and-transfer-functions.md).

## 1. Scope

X-M5 makes the hidden xyce dialect read E, F, G, H, B, S and W, which it refuses today as `planned` in `xyce-devices.json`. The dialect stays hidden (decision 0026 item 4).

- **In:**
  - **E and G** ([xyce-ref] §2.3.12 p232–233, §2.3.14 p235): the gain form; `VALUE=` (and the `VOL`/`CUR` synonyms); `TABLE`, with the expression allowed unbraced; `POLY(n)`.
  - **F and H** ([xyce-ref] §2.3.13 p234, §2.3.15 p237): the gain, which may be a brace expression; `POLY(n)`; the controlling source (a P port stops Xyce, xm3-tasks 5.1 point 22).
  - **B** ([xyce-ref] §2.3.16 p238–240): `V=` and `I=` expressions; `tablefile("f")`.
  - **S** ([xyce-ref] §2.3.22 p762, §2.3.23 p766): the VSWITCH form with four nodes, and the generic two-node form with a SWITCH model and `CONTROL={expr}`, edited with `set_expression`; `ON`/`OFF`.
  - **W:** the current-controlled switch (ISWITCH); its manual section is found in A3 (the plan's p762 is S's).
  - **Models:** the types VSWITCH, ISWITCH and SWITCH in `model-types.json`.
  - **The expression scan:** the references found in device expressions (`V(…)`, `I(…)`, `X1:node`, `R1:R` accessors, `.FUNC` calls), on top of X-M1's formula grammar (`**`, `^` as XOR, `log` base 10).
  - **The document and edit layers:** the X-M5 sites of plan section 8.1 (their line numbers are from `xm0-xyce-setup` and are relocated in Stage 1), among them `_CONTROL_RUNS` in `document/diagnostics.py`.
  - **Spec entries, corpus files with manifests, solver tests and discrepancy rows** with categories (decision 0029) for every construct read (§10).
- **Not in X-M5:** T, O and the Y-types (X-M6); U (X-M7); a public `Dialect.XYCE` (X-M8).

## 2. Decisions

1. **Workflow as X-M4:** developer and reviewer subagents report to the lead; gates carry the maintainer's decisions; one commit per completed task; one pull request.
2. **Provenance** as decision 0026 items 2 and 3: Xyce source and headers are never read; the manuals are paraphrased and cited by section and page; nothing produced by Xyce is committed.
3. **The manual is the reference and the solver is observed** (decision 0029): every difference is a `discrepancies.md` row with its category.
4. **Reuse first** (§9.3 item 4): the nodes of decisions 0015 to 0017 (`Vcvs`, `Vccs`, `Cccs`, `Ccvs` and their forms, among them `"table"` and `"poly"`; `BehavioralSource`; `VoltageSwitch` and `CurrentSwitch`). New fields, `Literal` values and `DiagnosticCode` members go on the X-M8 checklist (plan section 8.2). ngspice and LTspice do not change.

## 3. Stages and gates

1. **Stage 1 — research and probes** (A1 to A3, independent of each other). Nothing in `src/` changes.
2. **G1 —** the lead writes section 5.1; the maintainer decides the questions.
3. **Stage 2 — implementation** (B1 to B6).
4. **R1 —** an independent review; findings are fixed or recorded.
5. **The pull request,** READY FOR REVIEW.

## 4. Tasks

### Stage 1

- [x] **A1 — E, F, G, H.** The manual against decisions 0015 and 0017 and today's ngspice and LTspice rules: the gain form (F and H's brace gain), `POLY(n)` (counts, coefficients, the controlling sources), `VALUE=`/`VOL=`/`CUR=` on E and G, `TABLE` (braced and unbraced, pair syntax), instance parameters (open or closed), what controls F and H (V, P, other elements). Probes for what the manual leaves unclear; options with a recommendation.
- [x] **A2 — B and the expression scan.** `V=` and `I=`, `tablefile("f")`, other B parameters; `set_expression` on B, E and G. Which names in an xyce device expression are references and what they resolve to, against decision 0016 and X-M1's formula grammar:
  1. a node in `V()` (`B1 out 0 V={V(in)*2}`): an `UNRESOLVED_NODE` when nothing connects it;
  2. a node into an instance (`E1 out 0 VALUE={V(X1:mid)}`): `NODE_INTO_INSTANCE`, as on device lines;
  3. a branch current (`I(V1)`, `H1 out 0 VALUE={I(P1)*2}`): an element reference, and X-M3's P outcome;
  4. a device accessor (`G1 out 0 VALUE={R1:R*1m}`): today a false `UNRESOLVED_PARAM` in a `.param`;
  5. a `.FUNC` call (`B1 out 0 V={f(V(in))}`): confirm X-M1's resolution;
  6. reserved names (`time`, `temp`, `hertz`, …) that are not parameters;
  7. S's `CONTROL={…}`: 1 to 4 there.

  Probes; options with a recommendation.
- [x] **A3 — S, W and the switch models.** The VSWITCH and the generic SWITCH forms of S, W's form, `ON`/`OFF`, `CONTROL=`, the model types and their parameters, what controls W, against decision 0015; the edits (`set_expression` on `CONTROL=`, `set_model`). Probes; options with a recommendation.

### Stage 2

- [x] **B1 — Decision record** for the G1 decisions.
- [x] **B2 — E, F, G and H** in `xyce.lark` and the controlled-source rules.
- [x] **B3 — B and the expression scan.**
- [x] **B4 — S and W,** with the switch model types.
- [x] **B5 — The document and edit layers:** the section 8.1 sites, `_CONTROL_RUNS[_XYCE]`, the expression and model edits.
- [x] **B6 — Evidence:** spec entries, corpus files with manifests, solver tests, discrepancy rows, `devices.md` and `xyce-devices.json`, the README status table, the X-M8 checklist.

## 5. Findings and log

### 5.1 G1 decisions

Stage 1 findings (A1: points 1 to 20; A2: points 21 to 38; A3: points 39 to 49), probed on XyceNF 7.10.0 with `-syntax`, `-norun`, `-namesfile`, `.dc` and `.tran` runs. Each point gives the recommendation; **(G1)** marks a question for the maintainer. Rows are `discrepancies.md` rows, given as Library/Xyce and category (decision 0029). "Stops" means Xyce aborts; "the repeat row" is the row on a value or parameter written twice.

**Across the stages.** Xyce turns E, G and S into the behavioural forms when it parses them, and F, H and W read a branch current, so two results are shared: (i) V, E, H, L and a B with `V=` are the only elements whose current Xyce reads (points 19, 33 and 44), one xyce table for `CONTROL_SOURCE_MISMATCH`; (ii) a bare expression runs wherever Xyce takes an expression (B `V=`/`I=`, E and G `VALUE=` and the TABLE expression, S `CONTROL=`, F and H's gain) and ends at a blank, so the delimiter rule is decided once at G1 for all of them (points 7, 11, 23 and 43), not per letter.

**E, F, G, H** ([xyce-ref] §2.3.12 p232–233, §2.3.13 p234, §2.3.14 p235–236, §2.3.15 p237; POLY §2.2.5 p174–176). E and G take a gain, `VALUE = {expr}` (VOL on E, CUR on G), `TABLE {expr} = (x,y)…` and `POLY(n)`; F and H a gain ("a number, a parameter, or a brace-delimited expression") or `POLY(n)` with V-device names; the controlling device "must be an independent voltage source".

**The gain** (decision 0015 item 6).

1. A number, `{…}`, `'…'`, a negative number and a bare parameter name run on all four. A bare expression (`2*k`) stops E and G, runs on F and H; refused on all four, row for F and H `refuses/runs`, `manual`. A word that is not a parameter stops all four.
2. **(G1) A bare parameter name as the gain:** (a) **recommended:** read it on all four as a `Formula` without delimiters (X-D5's `BARE_FORMULA`, no operators or blanks); row for E and G `reads/runs`, `imprecise`; (b) on F and H only (E and G `refuses/runs`, `manual`); (c) refuse everywhere (F and H `refuses/runs`, `library-limit`). LTspice's `unset_gain` stays LTspice's.
3. **(G1) `V()`/`I()` in E's and G's braced gain** (Xyce stops): (a) **recommended:** refused in the transformer (as `Laplace=`), with the hint `VALUE={…}`; no row; (b) read, row `reads/stops`, `library-limit`. F's and H's gain may read them (A2's scan).
4. `gain=` stops all four: refused, no row. A missing gain or 3 nodes then a gain stops: refused, no row.
5. **After the gain:** a second value stops E and G (refused, agreeing). F and H silently ignore anything after the gain (`M=`, a value, words): refused, row `refuses/ignores`, `manual`; so `M=` on F is refused on xyce, unlike ngspice.

**`VALUE=`, `VOL=`, `CUR=`** (E and G).

6. `VALUE` on E and G, `VOL` on E only, `CUR` on G only, folded; the cross forms, `V=`/`I=` and four nodes before `VALUE` stop (refused). F and H have no VALUE, VOL, CUR or TABLE (refused, no row).
7. **(G1) The `=` and delimiters:** Xyce also runs `VALUE {…}` without `=` and a bare expression, even with blanks (`VALUE=3 * V(in)`); `VALUE=` alone stops. (a) **recommended:** as the manual: `=` required, braced or quoted; rows no `=` and bare `refuses/runs`, `manual`; (b) also accept a missing `=`, as ngspice's `value`; (c) (a) plus bare without blanks (X-D5), with a brace hint when it has blanks.
8. **Instance parameters** (closed lists, `*_unlisted` refusals): linear E none; linear G `M`; F and H none; E `VALUE`/`VOL` `RCCONST SMOOTHBSRC`; G `VALUE`/`CUR` `M`; TABLE and POLY none. `TEMP=` and unknown names stop. Rows: `M=` on E `VALUE` and `smoothbsrc`/`rcconst` on G (run and are ignored) `refuses/ignores`, `manual`; repeats join the repeat row. `M=0` stops at run time (no row).
9. **`VALUE=` twice** runs with the first: refused, row `refuses/runs`, `manual`.
10. **A braced expression over a `+` line** runs (VALUE, the TABLE expression, F's gain); core's `BRACE_FORMULA` closes on its line, so the library refuses it: row `refuses/runs`, `library-limit` ([xyce-ug] §4.1.3.2 p43); check for an existing `.param` row (A2).

**`TABLE`** (E and G).

11. **The expression:** braced, quoted or bare run; a bare one ends at the first `=`, and with blanks runs. `{V(in)+{0}}` runs though the manual calls it an error. Recommend: braced, quoted, or bare as one field without blanks or `=`, on E and G, kept as the `expression` `Formula` (delimiter `''` when bare); bare with blanks refused with a brace hint. Rows: blanks in a bare expression `refuses/runs`, `imprecise`; nested braces `refuses/runs`, `manual`; unbraced on G `reads/runs`, `imprecise` (the manual's note is in E's section).
12. **The points:** only `(x,y)` pairs, at least one; values numbers, `{}` or `''`, with no `_check_numbers`; a flat list, commas between pairs, odd pairs and zero pairs stop. Rows: a bare value (runs) `refuses/runs`, `imprecise`; zero pairs `refuses/stops`, `manual-error` (the manual writes `<…>*`). ngspice's four-node TABLE, LTspice's `table=` and parameters after the points stop (refused, no rows).

**`POLY(n)`.**

13. **The dimension:** decision 0017 item 3 stays (an integer literal ≥ 1); blanks inside the parentheses run; `POLY({1})`, `POLY(k)`, `POLY(-1)` stop. Rows: `POLY(0)` and `POLY(1.0)` (run) `refuses/runs`, `imprecise`.
14. **Controls:** E and G 2N nodes, F and H N sources; fewer stop (refused); `(n+,n-)` pairs and commas stop, so the xyce grammar has no `poly_pair` (no row).
15. **(G1) Coefficients:** numbers run; braced and quoted stop; bare names and expressions run; at least one (`_MIN_COEFFICIENTS[_XYCE] = 1`). (a) **recommended:** numbers only; rows braced/quoted `refuses/stops`, `imprecise`, bare `refuses/runs`, `imprecise`; (b) also bare names and expressions without blanks as formulas. `set_poly_coefficients` follows the same rule. No coefficients: `refuses/stops`, `manual-error`.

**Nodes and controls.**

16. A net named `poly` or `table` as E's or G's third field stops Xyce; elsewhere, and `value`, `vol`, `cur`, run as nets. An xyce check refuses a third-field `poly`/`table` (else `E1 out 0 poly 0 2` reads as linear E, `reads/stops`); ngspice's `value_word` and node checks are not xyce's. No rows.
17. A number as the controlling source stops: a refusal as `_model_not_number`; no row.
18. **`X1:Vq` as the controlling source** runs (linear and POLY): `ctl_ref` takes `NODE_WORD`; kept as text with `UNRESOLVED_ELEMENT` info (decision 0015 item 4, §7.8); row `reads/runs`, `library-limit`. Scope agrees with decision 0015.
19. **What controls F and H** (also on POLY): V, E, H, L and a B with `V=` run; P (confirming xm3 5.1 point 22), R, I, G, F, C, D and a B with `I=` stop. `CONTROL_SOURCE_MISMATCH` keeps warning on every non-V; `_CONTROL_RUNS[_XYCE]` is `Vcvs`, `Ccvs`, `Inductor` and a B of quantity `"v"` (a predicate) — the same set as W (point 44).
20. Case, `+` lines and comments fold and run (no row, but point 10). ngspice's LAPLACE, FREQ, AND(n) and LTspice's `Laplace=`, `table=`, POLY pairs stop and have no rule; LTspice's `value=` is xyce's `VALUE=`.

**Code sites (A1):** `grammar/xyce.lark` (the four rules after X: `E_NAME`…`H_NAME` overrides, `ctl_ref` with `NODE_WORD` and `INDENTED_TRAILING`, the form keywords, TABLE, POLY without `poly_pair`, closed lists, the F and H tail refusal); `xyce-devices.json:5–8`; `model/_rules_controlled.py:66–77` `gain_keyword`, `:153–159` `bare_expression`, `:169–177` `value_word`, `:185–201` node checks, `:218–223` `_gain_or_expression`; `model/_rules_nonlinear.py:46` `_MIN_COEFFICIENTS`, `:107–114` `table_bare`, `:203–219` `_table_fields`, `:443–460` `_coefficients`; `edit/_ops_nonlinear.py:23`, `:86–111` `_check_points`, `:163–190` `set_poly_coefficients`; `edit/_ops_elements.py:117–127` `set_value`, `:154–206` `set_param` (`m=` on F must be refused on xyce); `edit/_ops_behavioral.py:47–60` `_expression_of`; `document/diagnostics.py:683–693` `_CONTROL_RUNS`, `_control_outcome`.

Probes: `scratchpad/xm5-a1` (about 230).

**B** ([xyce-ref] §2.3.16 p238–240, Table 2-66 p240).

21. **Form:** `B n+ n- V=<expr> [params]` or `I=<expr>`, exactly two nodes, folded. LTspice's `R=`/`P=`, `VALUE=`, no quantity and an empty `V=` stop: refused with xyce messages (`b_lt_quantity` cites ngspice). Reuses `BehavioralSource` (`"v"`, `"i"`). No row.
22. **A second quantity:** `V=… I=…` stops; `V=` twice runs with the last. Both refused (decision 0016 item 9); row `refuses/runs`, `manual`.
23. **Delimiters:** braces, quotes and a bare value run (blanks around `=` too). A bare value ends at a blank (`V=V(in) * 2` stops) and not over a `+` line, so X-D5's `BARE_FORMULA` (decision 0027 item 10) fits B exactly, as it does E/G `VALUE=` and S `CONTROL=` (probed). The manual says braces are required on B (p238) but writes `V=tablefile("file.dat")` bare: row `reads/runs`, `imprecise`. `unclosed_expression` (`model/_rules_controlled.py:166`) needs xyce wording.
24. **A braced or quoted formula over a `+` line** runs (B, E, S, `.param`); the library refuses it on xyce already, `.param` included (`BRACE_FORMULA`, `xyce.lark:515`), with no row. Kept refused; one row for every xyce formula, `refuses/runs`, `library-limit` (A1's point 10 too).
25. **Parameters:** closed, from Table 2-66: `M`, `RCCONST`, `SMOOTHBSRC`, `TEMP`. Unknown names (ngspice's and LTspice's B parameters, `ic`, `laplace`) and a comma stop: `ParseError`, no row. A parameter before the quantity runs: refused, row `refuses/runs`, `manual`. A repeat: the repeat row.
26. **(G1) The other quantity's parameters:** `M=` on `V=` and `SMOOTHBSRC`/`RCCONST` on `I=` run and are ignored (p239 gives M to current sources, smoothing to voltage sources). (a) **recommended:** refuse each, naming its quantity (as LTspice's `Rpar=` on `V=`, `_rules_behavioral.py:62`), row `refuses/ignores`, `manual`; (b) read them, row `reads/ignores`, `manual`.
27. **`tablefile("f")`** (p238), with `table("f")`, `spline("f")`, folded, braced or bare, runs. A built-in call with a `STRING` argument, so the scan already has it; but the bare form does not lex (`BARE_FORMULA`, `xyce.lark:528`, excludes `"`): B3 lets a bare value hold a `"…"` inside parentheses. Blanks inside and single quotes stop (refused). An unquoted `tablefile(f.dat)` runs, while the library warns `UNRESOLVED_PARAM`: row `reads/runs`, `manual`. A missing file stops, and a relative path is from the working directory: the PWL FILE rows (`reads/stops`, `library-limit`; `reads/runs`, `imprecise`) extend to it; no file reference.
28. **`POLY` inside braces** (§2.2.5.3 p175: `V={POLY(1) V(in) 0 2}`) runs; `formula_xyce.lark` cannot parse it, so the scan loses its reads. Add a `poly` atom (`POLY(<n>)` then V, I, names and numbers), scan only; no row.
29. **(G1) The manual's inline TABLE** (example p238, `V={Table {V(in)}=(0,0) (1,2) (2,3)}`) runs, but its nested braces break `BRACE_FORMULA`. (a) **recommended:** on B's `V=`/`I=` only, a terminal with one level of nested braces and a `TABLE {expr} = (x,y)…` atom in `formula_xyce.lark`; no row; (b) refuse it with the hint "write `table(<expr>, x1, y1, …)`", row `refuses/runs`, `library-limit`.
30. **`set_expression`** (`edit/_ops_behavioral.py:23`) needs no dialect branch for B, E and G (delimiters kept; verification refuses a bare text with a blank). The quantity is not editable; `set_value` on B stays an `EditError`; B's parameters use `set_param`.

**The expression scan** (the task's points 1 to 7; X-M1's `formula_xyce.lark` and `_formula_references`, `document/index.py:905`). A name in `V()` is a node read, in `I()` a source read, a call a function reference, a reserved word nothing; any other identifier, `:` included, a parameter.

31. **A node in `V()`** (task 1): an unconnected node stops Xyce, on B, E/G, S, `V(a,b)`, in POLY and `table()`; reads are in the element's scope (a top-level node from a body stops, a port works); `GND` without `REPLACEGROUND` stops. Today's `UNRESOLVED_NODE` is right; its message adds "Xyce stops on it". Gap: `_net_node` (`index.py:994`) resolves `$G…` as a global even when nothing connects it, while Xyce stops: on xyce a `$G` read resolves only if an element or `.global` connects it. No row.
32. **(G1) A node into an instance** (task 2): `V(X1:mid)` of an internal node runs; unlike a device line (decision 0027 item 4), `V(X1:p)` of a port, a missing node and a missing instance stop. Today all are `UNRESOLVED_NODE` info saying Xyce reads them (`_into_instance`, `diagnostics.py:696`). (a) **recommended:** classify as `.IC` conditions do (`_reading_of_instance_node`, `:787`): internal node `NODE_INTO_INSTANCE` warning (info in an included definition); a port, missing node or missing instance `UNRESOLVED_NODE`, a warning, "Xyce stops on it"; (b) keep info for an internal node (decision 0016 item 6), warn only on the stops. Either way a port row `reads/stops`, `imprecise` (§2.3.1.2 p182 does not separate ports).
33. **(G1) A branch current** (task 3): `I()` of V, E, H, L, a `V=` B and `X1:Vq` runs; a missing or out-of-scope source stops (`UNRESOLVED_ELEMENT` right; add "Xyce stops on it"); `I()` of R, C, D, Q, F, G, X, an `I=` B and P stops ("Illegal use of lead current"; §2.3.3 p185 does not list the devices), confirming X-M3's P outcome in expressions. (a) **recommended:** on xyce, warn on an `I()` read whose target is not V, `Vcvs`, `Ccvs`, `Inductor` or a `V=` B, reusing `CONTROL_SOURCE_MISMATCH` with an expression message, from a table beside `_CONTROL_RUNS` (the same set as points 19 and 44); paths `I(X1:Vq)` checked through `_path_element` (`index.py:823`), target `None` (§7.8); (b) a new code (X-M8); (c) rows only. Row `reads/stops`, `imprecise`. `IC(Q1)`, `IR(V1)` stop and are reported as unresolved functions (no row).
34. **(G1) A device accessor** (task 4): `R1:R`, `X1:Ra:R`, `rm:rsh`, `V1:DCV0` stop in every expression (B, E/G, S, instance values, model parameters, `.func`, `.param` and `.global_param`, even unused); Xyce reads them only on `.PRINT` and `.MEASURE` (§2.2.2 p172). So today's `UNRESOLVED_PARAM` on `.param p={R1:R*2}` is a real stop with a misleading message; a parameter name holds no `:` (decision 0027). (a) **recommended:** keep `UNRESOLVED_PARAM`, always a warning, with "`R1:R` reads a device parameter, which Xyce reads only on `.PRINT` and `.MEASURE` lines; it stops on it here"; (b) a new code (X-M8). Row `reads/stops`, `imprecise` (p165 calls it legal in general).
35. **(G1) A `.FUNC` call** (task 5): X-M1's resolution confirmed (scope chain, undefined stops, built-ins not references). New: `V()` and `I()` in a function body resolve at the call, in the caller's scope; the library resolves them at the definition (a false `UNRESOLVED_NODE` there, a missed stop at the call). (a) **recommended:** take no node or source reads from a function body; row `reads/stops`, `library-limit`; (b) resolve them at each call, in the caller's scope, reported at the call.
36. **Reserved words** (task 6): `time`, `temp`, `temper`, `vt`, `gmin`, `pi`, `exp`, `hertz`, `freq` evaluate; LTspice's `x` and `s` stop. X-M1's `formula-reserved.json` is right; `_context_words` (`index.py:1016`) needs no xyce entry. No row.
37. **S's `CONTROL=`** (task 7): every outcome of points 31 to 36 holds there; it is scanned as B's `V=`, and point 33's check applies.
38. **(G1) Solution variables where the manual forbids them** (§2.2.1 p172, §2.2.4 p173): `V()`/`I()` in `.param`, `.global_param` and model parameters stop; in an R value and a `.func` body they run; the library reads all silently. (a) a warning where Xyce stops, a new code (X-M8); (b) **recommended:** rows only, `reads/stops`, `library-limit` (`.param`, `.model`) and `reads/runs`, `library-limit` (R and L values).

**Code sites (A2):** `grammar/xyce.lark` (a `behavioral` rule; `:515` `BRACE_FORMULA` for point 29; `:528` `BARE_FORMULA` for point 27); `xyce-devices.json:2`; `grammar/formula_xyce.lark` (the `poly` atom, the TABLE atom); `model/_rules_behavioral.py:47–53` `b_lt_quantity`, `:55–101` `behavioral`; `model/_rules_controlled.py:161–166` `unclosed_expression`; `document/index.py:905–992` `_formula_references` (points 33, 35), `:994` `_net_node` (point 31); `document/diagnostics.py:138` `_UNRESOLVED`, `:329–372` `_reference_findings` (wording, point 34), `:696` `_into_instance` and `:787` (point 32), `:730` `_is_expression_read` (S's `CONTROL=`); specs `XY-BEH-001`, `XY-FML-001`, xyce `scoping.md` S8 and a row on expression reads.

Probes: `scratchpad/xm5-a2`.

**S and W** ([xyce-ref] §2.3.22 p762, which holds both S and W, and Table 2-35 p178; the generic form §2.3.23 p766). Xyce turns S and W into the generic switch when it parses them (p763, p766), so W acts as `CONTROL={I(src)}` and the switch types are interchangeable.

39. **Nodes:** S takes exactly 4 nodes without `CONTROL=` and exactly 2 with it; W takes 2 nodes, then the source. Any other count stops under `-syntax`, as the manual says (no row). Grammar: `S n n n n model state?`, `S n n model state? control`, and W as on ngspice.
40. **The model** is required, in a fixed place. A model named `on` or `control` runs as the model (decision 0015 item 8 agrees). A flag or `CONTROL=` before the model stops (agreeing). `.model 5 vswitch` runs: kept refused, row `refuses/runs`, `imprecise` (as X-M4 point 4).
41. **`ON`/`OFF`** (folded) is an initial guess only. Both on one line stop at setup: kept refused, row `refuses/stops`, `imprecise` (the manual's `[ON] [OFF]` allows both). A repeat runs: refused, repeat row `refuses/runs`, `manual`. `ON=v` runs as the bare flag whatever v: refused with the hint "write `ON` or `OFF`", row `refuses/runs`, `manual`. A state after `CONTROL=` runs: refused (the manual puts it before), row `refuses/runs`, `manual`.
42. **No instance parameters.** On the VSWITCH form and W, Xyce silently ignores anything after the model or state (`ron=5`, `m=2`, words, numbers); on the generic form anything after `CONTROL=`, while anything between the state and `CONTROL=` stops. A closed empty list, so a trailing field is a `ParseError` (decision 0015 item 7); row `refuses/ignores`, `manual`.
43. **`CONTROL=`** (p766): required, folded; blanks and `+` lines inside braces run; quoted runs; bare `CONTROL=V(c)*0` runs, but `CONTROL=V(c) * 0` reads only `V(c)` and drops the rest silently; `CONTROL {…}` without `=` runs; `CONTROL=` alone and `CONTROL=xx` stop; twice, the last wins; a constant (`{0}`, `{k}` with `.param k=2`, `CONTROL=2`) passes `-norun` but crashes at setup, while `{k}` of a `.global_param` and `{if(time>0.5,1,0)}` run. For A2: `I(R1)` inside stops; a top-level node in `V(c)` inside a subcircuit stops.
  - **(G1) The syntax:** (a) **recommended:** braced or quoted, `=` required, once, after the state, last; rows bare `refuses/runs`, `manual` (blanks drop the rest), no `=` and the repeat `refuses/runs`, `manual`, a constant `reads/stops`, `manual` (a solver bug); (b) as (a), plus bare without blanks, as A2 decides for B's `V=`/`I=`; row `reads/runs`, `imprecise`.
  - **(G1) A constant `CONTROL=`:** (a) **recommended:** the row only; (b) a warning when the expression holds no `V(`, `I(` or `time` (needs A2's scan; misfires on a `.global_param`, which runs).
44. **What controls W:** V, E (gain and `VALUE=`), H, L, B with `V=` and `X1:VQ` run; R, C, D, G, F, I, K, S, W, X, P, B with `I=`, a number and an unresolved name stop. A top-level V from inside a subcircuit stops, a local one runs (decision 0015 item 4 agrees). `CONTROL=` on W stops. `_CONTROL_RUNS[_XYCE]`: `Vcvs`, `Ccvs`, `Inductor` and a `BehavioralSource` of quantity `"v"` (a predicate in `_control_outcome`, keyed by owner class if A1's F and H differ). `CONTROL_SOURCE_MISMATCH` stays a warning. Rows: E, H, L, B `V=` where the manual says "voltage source", `reads/runs`, `imprecise`; X-M3 point 22's P row gains W.
45. **Case, `+` lines, comments** fold and run; no row.

**Switch models** (Table 2-151 p764).

46. **Types** VSWITCH, ISWITCH, SWITCH, folded. ngspice's SW and CSW stop ("No model found"): `_MISMATCH_STOPS[_XYCE]` (`document/models.py:54`) gains `Switch`, and `_TYPE_HINTS[_XYCE]` (`:61`) names Xyce's three types. `LEVEL=2` stops (manual silent): row `reads/stops`, `library-limit`.
  - **(G1) Which form takes which type** (every pairing runs; the manual lists VSWITCH and ISWITCH for §2.3.22 without pairing them, all three for §2.3.23): (a) **recommended:** every form takes all three, row SWITCH on the VSWITCH form and W `reads/runs`, `imprecise`; (b) the manual's listing (VSWITCH form and W: VSWITCH, ISWITCH; generic: all three), warning where Xyce runs; (c) by meaning (VSWITCH form VSWITCH, W ISWITCH), not recommended.
47. **Model parameters:** IHOFF, IHON, IOFF, ION, OFF, OFFH, ON, ONH, ROFF, RON, VHOFF, VHON, VOFF, VON. The type picks the thresholds read, on every form (VSWITCH VON/VOFF and ON/OFF; ISWITCH ION/IOFF and ON/OFF; SWITCH ON/OFF); another type's thresholds are ignored silently; an unknown name warns. Row `reads/ignores`, `imprecise`. `RON=0` crashes, as p764 warns (no row).

**The edit layer.**

48. **Edits:** `set_model` on all forms with point 46's check (its docstring at `edit/_ops_elements.py:398–399` becomes per dialect); `set_switch_state` unchanged (the new state goes after the model); `set_expression` (`edit/_ops_behavioral.py:47` `_expression_of`) returns the `CONTROL` formula; `set_param` on S and W stays an `EditError`, and on xyce `"control"` points to `set_expression`. No operation adds or removes `CONTROL=` or changes W's source (P4; decision 0015 item 10).
49. **(G1) The node of the generic form:** (a) **recommended:** a new `ExpressionSwitch(Switch)` with two nodes and `expression: Formula` (X-M8 checklist), so `VoltageSwitch` keeps four nodes and `control_nodes`; (b) `VoltageSwitch` with two nodes and an optional expression (breaks `control_nodes`); (c) `BehavioralSource` (no: the line has a model and a state).

**Code sites (A3):** `document/diagnostics.py:683` `_CONTROL_RUNS` (no xyce key today: an xyce W would raise `KeyError`) and `:689` `_control_outcome`; `model/_rules_controlled.py:113`, `:126` (`vswitch`, `cswitch`: the generic form and the refusals of points 41 to 43); `grammar/xyce.lark`; `xyce-devices.json:18`, `:22`; `model-types.json` (`xyce`); `model/nodes.py:417–438` with exports; `document/index.py:663`, `document/topology.py:287`; `document/models.py:54`, `:61`; `edit/_ops_elements.py:178`, `:389–399`; `edit/_ops_behavioral.py:47`; specs `XY-SWV-001`, `XY-SWC-001`, `XY-SWG-001`. `document/diagnostics.py:674`'s citation is right.

Probes: `scratchpad/xm5-a3` (about 160).

**Maintainer's decisions at G1 (2026-11-28):**

- **7 with 11, 23 and 43 (delimiters):** braced, quoted, or bare without blanks (X-D5's `BARE_FORMULA`), with `=` required, on B `V=`/`I=`, E and G `VALUE=`/`VOL=`/`CUR=` and the TABLE expression, and S `CONTROL=`; a bare text with blanks is refused with a brace hint. Rows: no `=` `refuses/runs`, `manual`; bare on E, G and S `reads/runs`, `imprecise`.
- **2:** (c), a bare parameter name as the gain is refused on all four letters (decision 0015 item 6 stands); Xyce runs it on all four, so one row `refuses/runs`, `library-limit`.
- **3:** (a), `V()`/`I()` in E's and G's gain refused, with the hint `VALUE={…}`.
- **15:** (a), POLY coefficients are numbers only.
- **26:** (a), B's parameters of the other quantity are refused.
- **29:** (a), the manual's inline TABLE on B is read (one level of nested braces on B, a TABLE atom in `formula_xyce.lark`).
- **32:** (a), expression reads into an instance are classified as `.IC` conditions are.
- **33:** (a), a wrong `I()` target is a `CONTROL_SOURCE_MISMATCH`, from one xyce table shared with F, H and W.
- **34:** (a), an accessor stays `UNRESOLVED_PARAM`, always a warning, with an accessor message.
- **35:** (a), no node or source reads from a `.FUNC` body; row.
- **38:** (b), rows only.
- **43 (a constant `CONTROL=`):** (a), the row only.
- **46:** (a), every switch form takes VSWITCH, ISWITCH and SWITCH.
- **49:** (a), a new `ExpressionSwitch(Switch)` (X-M8 checklist).
- The other points as recommended.

### 5.2 Log

- 2026-11-28: task list written; X-M4 merged as #34.
- 2026-11-28: the maintainer kept X-M5 as one pull request (the plan sizes it L); A2 answers the expression-scan points 1 to 7; A1 to A3 relocate the section 8.1 sites; A3 finds W's manual section.
- 2026-11-28: A1, A2 and A3 done (section 5.1, points 1 to 49; about 230, 200 and 160 probes); G1 questions on points 2, 3, 7 with 43 (one delimiter rule), 15, 26, 29, 32 to 35, 38, 43 (a constant `CONTROL=`), 46 and 49 for the maintainer.
- 2026-11-28: G1: the maintainer decided the 14 questions one by one (section 5.1); the rest as recommended.
- 2026-11-28: B1 done: [decision 0032](../../../decisions/0032-xyce-controlled-sources-and-switches.md).
- 2026-11-28: B2 done: E, F, G and H on xyce (`XY-CTL-001`, `XY-VCV-001`, `XY-VCC-001`, `XY-CCC-001`, `XY-CCV-001`, `XY-NLS-001`, `XY-TBL-001`, `XY-PLY-001`, documented until B6); `_CONTROL_RUNS[_XYCE]` is the shared predicate. For B5/B6: `set_param` on F and H (`M=` refused on xyce), `set_poly_coefficients` numbers only, TABLE point edits without the number check; rows for a bare gain name (`refuses/runs`), tight TABLE pairs `(0,0)(2,10)` (read, Xyce runs them), the spec titles against the manual's PDF.
- 2026-11-28: B3 done: B and the expression scan on xyce (`XY-BEH-001`, `XY-FML-002` for the scan-only `POLY(n)` and inline TABLE atoms, documented until B6; `XY-FML-001` stays validated); the read findings of decision 0032 item 7 by per-dialect tables (`_XYCE_READS`, `_ACCESSOR_STOPS`, `_BODY_READS`, `_GLOBAL_READS_RESOLVE`). B's nested braces and `"..."` in a bare expression are B-only terminals. For B4: S's `CONTROL=` joins the scan through its `expression` with no further change. For B5/B6: `set_expression` verification of a bare text with a blank, `set_value` on B; rows, corpus and solver tests; the B and POLY section titles against the manual's PDF.
- 2026-11-28: B4 done: S and W on xyce (`XY-SWV-001`, `XY-SWC-001`, `XY-SWG-001`, documented until B6); the generic S is the new `ExpressionSwitch` (X-M8 checklist), its state in the `Switch` base's `flags`; VSWITCH, ISWITCH and SWITCH on every form, `Switch` in `_MISMATCH_STOPS[_XYCE]`. For B5: `set_expression` on `CONTROL=`, `set_param("control")` pointing to it, `set_model`'s docstring per dialect. For B6: rows, corpus, solver tests, the switch section titles against the manual's PDF.
- 2026-11-28: B5 done: the edit layer by per-dialect tables (`_DEPENDENT_PARAMS`, `_BARE_ENDS_AT_BLANK`, `_MIN_COEFFICIENTS[_XYCE] = 1`, `_NUMBER_COEFFICIENTS`, `_TABLE_VALUES`): the closed `set_param` lists by form (`M=` on F and H refused), POLY coefficients numbers only, TABLE values a number, `{}` or `''`, `set_expression` on `CONTROL=` and a bare text with a blank refused, `control` on S and W pointing to `set_expression`, `set_model`'s docstring per dialect; an undefined controlling source of F, H and W says Xyce stops (`_CONTROL_SOURCE_STOPS`, probed); `edit-layer.md` section 8. For B6: solver tests of the edits.
- 2026-11-28: B6 done: `XY-CTL-001`, `XY-VCV-001`, `XY-VCC-001`, `XY-CCC-001`, `XY-CCV-001`, `XY-NLS-001`, `XY-TBL-001`, `XY-PLY-001`, `XY-BEH-001`, `XY-FML-002`, `XY-SWV-001`, `XY-SWC-001` and `XY-SWG-001` validated by `tests/solver/test_xyce_controlled_probes.py` and `test_xyce_switch_probes.py` (scoping.md S8 too), with the manual titles checked against the text (B: "Nonlinear Dependent Source"; POLY: "POLY expressions"; S and W: "Voltage- or Current-controlled Switch", p762–765); corpus families `controlled_basic` (CRLF twin `dependent_crlf.cir`, and `table.dat` for `tablefile`) and `controlled_rejects` (22 fixtures); 40 new discrepancy rows (14 `manual`, 15 `imprecise`, 9 `library-limit`, 2 `manual-error`), with the repeat row and the two PWL FILE rows extended; README (status table, evidence), `devices.md`, `elements.md` and the X-M8 checklist (no `Literal` value or `DiagnosticCode` added; `ExpressionSwitch` the only union growth; the changed messages and the public edit docstrings listed). Observed beyond 5.1, behaviour unchanged, for the maintainer: (i) `value`/`vol` as E's third field (`value`/`cur` on G) is the form keyword to Xyce (`E1 out 0 value 0 3` is `VALUE={03}`), while the library reads a net (a `reads/runs` row, filed `imprecise`; refusing it as `poly`/`table` are would follow point 16's own reasoning); (ii) `V()` in an L value stops Xyce (5.1 point 38 and decision 0032 item 7 have it run); (iii) `POLY(0)` with control nodes hangs Xyce (`refuses/hangs` on the POLY(0) row); (iv) unquoted `tablefile(f.dat)` runs bare and stops braced; (v) SWITCH on W compares ON/OFF with the current. Categories: decision 0032 gives the port, `I()`-target and accessor rows `reads/stops`, `imprecise`, which decision 0029 item 2 forbids, so they are filed `library-limit`; the `X1:Vq` and solution-variable rows carry their `reads/stops` pair to fit a section. Full run with ngspice, LTspice and Xyce required: 16652 passed, 2 skipped, coverage 99.26%; mypy, ruff and the hooks pass.
- 2026-11-29: B6 findings decided by the maintainer: `value`/`vol` as E's third field and `value`/`cur` as G's are refused, as Xyce reads the form keyword there (decision 0032 item 5); the port-path, `I()`-target and accessor rows are `library-limit` (decision 0029 item 2; decision 0032 item 7 corrected, with `V()` in an L value `reads/stops`). The refusal drops point (i)'s row and adds the reject `e_value_net.cir`: 39 new rows (14 `manual`, 14 `imprecise`, 9 `library-limit`, 2 `manual-error`) and 23 reject fixtures; the affected tests (12559, Xyce required), mypy, ruff and hooks pass.
- 2026-11-29: R1 (light, high level; the lead): no blockers. Findings: (1) an F, H or W controlling source that reaches into an instance is `UNRESOLVED_ELEMENT` info saying Xyce reads it even when the instance has no such element (`H1 o 0 X1:zz 3`; probed: Xyce 7.10 aborts) or the element is not one Xyce reads the current of (`X1:R1`), while the same paths in an `I()` read are classified through `_path_element` (B3); fix: classify the controlling sources as the `I()` reads are. (2) Nit: `model_type_outcome`'s docstring is wrapped mid-sentence (`document/models.py`). (3) Known, kept: three equal per-dialect flags in `document/diagnostics.py` (`_XYCE_READS`, `_ACCESSOR_STOPS`, `_CONTROL_SOURCE_STOPS`), each for its own rule. (4) The full three-solver run predates B6's `value`/`vol`/`cur` follow-up; the affected tests pass after it.
- 2026-11-29: R1 findings 1 and 2 fixed (the maintainer asked): an F, H or W controlling source written as a path into an instance is judged as an `I()` path is (a path to no element a warning that Xyce stops, another kind of element `CONTROL_SOURCE_MISMATCH`; the `X1:Vq` row updated), and the docstring rejoined; document, grammar, edits, architecture, roundtrip, docs and corpus tests (12037), the two X-M5 solver files with Xyce, mypy, ruff and the hooks pass.
- 2026-11-29: full run with ngspice, LTspice and Xyce required: 16670 passed, 2 skipped, coverage 99.27%; pre-commit hooks pass. READY FOR REVIEW.
- 2026-11-29: CI green on #37 (the lint job rerun after a 403 fetching a pre-commit hook); approved by the maintainer; marked COMPLETE and archived in `archive/xyce/` on the branch, to be merged.
