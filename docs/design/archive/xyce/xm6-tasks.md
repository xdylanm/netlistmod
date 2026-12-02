# X-M6 task list — xyce transmission lines and Y-types

> **Status:** COMPLETE (2026-12-02) — approved by the maintainer and merged as #39; the outcome is [decision 0033](../../../decisions/0033-xyce-lines-and-y-types.md)
> **Follows:** [X-M5](./xm5-tasks.md) (merged as #37) and decisions [0026](../../../decisions/0026-the-xyce-dialect.md) to [0032](../../../decisions/0032-xyce-controlled-sources-and-switches.md). Plan: [xyce-plan.md](../../xyce-plan.md) sections 3, 5, 6 (X-D4), 8 and 8.1. Governed by [architecture.md](../../../architecture.md) (§2, §6, §7, §9.3, §10, §11, §12) and decisions [0019](../../../decisions/0019-transmission-lines.md) and [0020](../../../decisions/0020-special-and-mixed-signal-devices.md).

## 1. Scope

X-M6 makes the hidden xyce dialect read T, O and five Y-types, which it refuses today as `planned` in `xyce-devices.json`. The dialect stays hidden (decision 0026 item 4).

- **In:**
  - **T** ([xyce-ref] §2.3.25 p769): `T a+ a- b+ b- Z0= [TD=] [F= [NL=]]`, with `ZO` a synonym; the length rule against decision 0019.
  - **O** ([xyce-ref] §2.3.21 p760): the lossy line with an LTRA model.
  - **Decision X-D4 — the Y-type designator** ([xyce-ref] Table 2-35 p177–178, §2.3.29 p780): either the two tokens as written (`"YMEMRISTOR mr1"`) or xyce's internal `Y<type>!<name>`. The choice covers the designator span, the signature entries, the uniqueness check (type plus name), and how other lines refer to a Y device (instance paths, `I()`, accessors).
  - **The Y devices:** YTRANSLINE (§2.3.26 p771), YDELAY (§2.3.27 p773), YLIN (§2.3.24 p767, a Touchstone file), YACC (§2.3.30 p785) and YMEMRISTOR (§2.3.32 p797).
  - **Models:** the types LTRA, LIN, TRANSLINE and MEMRISTOR in `model-types.json`, where they are missing.
  - **The document and edit layers:** the X-M6 sites of plan section 8.1 (`model/_rules_lines.py`; their line numbers are from `xm0-xyce-setup` and are relocated in Stage 1).
  - **Spec entries, corpus files with manifests, solver tests and discrepancy rows** with categories (decision 0029) for every construct read (§10).
- **Not in X-M6:** the excluded Y-types (YPG power-grid devices, the deprecated Y digital devices and YPDE), which X-M7 decides with X-D6; U (X-M7); a public `Dialect.XYCE` (X-M8). Until X-M7, a Y-type that X-M6 does not read is refused as today.

## 2. Decisions

1. **Workflow as X-M5:** developer and reviewer subagents report to the lead; gates carry the maintainer's decisions; one commit per completed task; one pull request.
2. **Provenance** as decision 0026 items 2 and 3: Xyce source and headers are never read; the manuals are paraphrased and cited by section and page; nothing produced by Xyce is committed.
3. **The manual is the reference and the solver is observed** (decision 0029): every difference is a `discrepancies.md` row with its category.
4. **Reuse first** (§9.3 item 4): the nodes of decision 0019 (`LosslessLine`, `LossyLine` and the `TransmissionLine` base). New nodes, fields, `Literal` values and `DiagnosticCode` members go on the X-M8 checklist (plan section 8.2). ngspice and LTspice do not change; in particular ngspice's `Y` (`TxlLine`) stays ngspice's.

## 3. Stages and gates

1. **Stage 1 — research and probes** (A1 to A3, independent of each other). Nothing in `src/` changes.
2. **G1 —** the lead writes section 5.1; the maintainer decides the questions, X-D4 among them.
3. **Stage 2 — implementation** (B1 to B6).
4. **R1 —** an independent review; findings are fixed or recorded.
5. **The pull request,** READY FOR REVIEW.

## 4. Tasks

### Stage 1

- [x] **A1 — T and O.** The manual against decision 0019 and today's ngspice and LTspice rules: T's nodes, `Z0=`/`ZO=`, `TD=`, `F=` and `NL=` (which are required, which together, their repeats), other instance parameters (open or closed), the length rule (`_rules_lines.py`); O's nodes and its LTRA model, the model's parameters and type, and what Xyce does with other model types. The edits (`set_param`, `set_model`). Relocate the section 8.1 sites. Probes; options with a recommendation.
- [x] **A2 — X-D4, the Y-type designator.** How Xyce reads `Y<type> <name>`:
  1. folding, and blanks or `+` lines between the type and the name;
  2. which names are unique: the same name under two types, a Y name equal to another element's;
  3. how other lines refer to a Y device: `X1:…` paths into an instance, `I()` in an expression, accessors, `.PRINT`, and whether `Y<type>!<name>` is accepted anywhere in a netlist;
  4. unknown types and the excluded types (refused today; X-M7 decides them).

  Against the names layer, `Net`/`Element` designators, the signature entries, the uniqueness check, `ELEMENT_NAMES`, `rename` and other edits that take a designator, and ngspice's `Y` (`TxlLine`). Options for X-D4 with a recommendation. Probes.
- [x] **A3 — The five Y devices.** YTRANSLINE, YDELAY, YLIN, YACC and YMEMRISTOR: node counts (the manual's YLIN example against its rule, plan section 9 risk 6), the model (required or not, its type), instance and model parameters, YLIN's Touchstone file (a file reference, as PWL FILE and `tablefile`), against decisions 0019 and 0020; reuse or new nodes. Probes; options with a recommendation.

### Stage 2

- [x] **B1 — Decision record** for X-D4 and the G1 decisions.
- [x] **B2 — T and O** in `xyce.lark` and the line rules.
- [x] **B3 — The Y-type designator (X-D4)** in the grammar, the names layer and the document's uniqueness and reference checks.
- [x] **B4 — The five Y devices,** with their model types.
- [x] **B5 — The document and edit layers:** the section 8.1 sites, the model and parameter edits, edits that take a Y designator.
- [x] **B6 — Evidence:** spec entries, corpus files with manifests, solver tests, discrepancy rows, `devices.md` and `xyce-devices.json`, the README status table, the X-M8 checklist.

## 5. Findings and log

### 5.1 G1 decisions

Stage 1 findings (A1: points 1 to 24; A2: points 25 to 45; A3: points 46 to 77), probed on XyceNF 7.10.0 with `-syntax`, `-norun`, `-namesfile` and `.tran`, `.ac`, `.dc`, `.op` and `.hb` runs. Each point gives the recommendation; **(G1)** marks a question for the maintainer. Rows are `discrepancies.md` rows, given as Library/Xyce and category (decision 0029; its item 2 limits the categories of a `reads/stops` row). "Stops" means Xyce aborts; "the repeat row" is the row on a value or parameter written twice.

**Today** every T, O and Y line on xyce is `UnsupportedConstruct` (planned, `xyce-devices.json`, by letter through `grammar/loader.py`); `.model` lines of type LTRA, TRANSLINE or MEMRISTOR with numeric values load with no type check.

**Across the stages.**
- (i) **Values that are not numbers on a `.model` line or a Y instance** come up three times: LTRA's logical options (point 23), the path and logical parameters of LIN and MEMRISTOR (point 50) and YDELAY's logical instance parameters (point 51). Xyce runs `1`, `0`, `{1}` and `true`/`false` in any case, and stops on `T`, `F` and `yes` (although the manual writes "logical (T/F)"). A path runs bare or in `"…"`, and stops in `'…'` or `{…}`. So G1 decides one rule for all three (points 23, 50 and 51 together).
- (ii) **Numeric model names** (`.model 5 ltra`, `transline`, `memristor`) run: refused, as on transistors and switches; the existing row gains O and the Y devices (points 19 and 48).
- (iii) **A Y-type that X-M6 does not read** must stay refused: the excluded types `UnsupportedConstruct` (planned for X-M7), the rest a `ParseError` (points 39 and 76).

**T** ([xyce-ref] §2.3.25 p769, Table 2-153 p770). Four nodes, `Z0=` (`ZO` a synonym) and the length as `TD=` or `F=` with an optional `NL=` (default 0.25); not both. Decision 0019's length rule holds on xyce: the three refused forms stop Xyce.

1. Exactly four nodes; paths and `GND` as on other devices. No row.
2. **A closed list** `Z0 ZO TD F NL`, folded, any order. ngspice's `IC=`, `rel=`, `abs=`, `M=`, `LEN=`, `TEMP=`, a positional value, a model name, a comma and an empty value stop: refused by an xyce `t_unlisted` (`INST_KEY`), with the hint that Xyce's T takes no initial condition for `IC=` (Table 6-2 p850 agrees). No rows.
3. **Values** fit X-D5's instance value (units, `{}`, `''`, bare without blanks run; a bare value with a blank stops); LTspice's `LINE_BARE` refusal is not xyce's. `V(a)` in `Z0=` stops: the solution-variable row gains it (`reads/stops`, `library-limit`).
4. **No `=`** (`Z0 100 TD 2n`) runs: refused; row `refuses/runs`, `manual`.
5. Without `Z0`/`ZO` Xyce stops and the library refuses. No row.
6. **Both spellings:** Xyce uses `Z0=` in any order and ignores `ZO=`: refused at the second; row `refuses/runs`, `imprecise`; the message adds that Xyce uses `Z0=`.
7. A repeat of one spelling runs with the last: the repeat row.
8. `TD=` alone and `F=` alone run; TD = NL/F, NL's default confirmed.
9. **No length, `TD=` with `F=`, `NL=` alone** stop Xyce, and the library refuses: no rows, but the messages (`_rules_lines.py:127`, `:139`) say the solvers run, false on xyce: per-dialect wording.
10. **`NL=` beside `TD=`** runs, NL ignored: refusal kept (the manual nests `[NL=]` in `[F=]`); row `refuses/runs`, `manual`.
11. Repeats of TD, F, NL run with the last: the repeat row.
12. Zero or negative values stop at setup: read, no value checks, no row.
13. **(G1) T and O in `.AC`:** the manual says neither works in AC (p769, p760, §2.1.1 p25, Table 6-2 p850); Xyce runs `.AC` silently as a DC through-connection (`VM` 0.667, `VP` 0 at every frequency into a matched divider). (a) **recommended:** read; row `reads/ignores`, `library-limit`; (b) an xyce warning when a T or O meets `.AC` (a new `DiagnosticCode`, X-M8).
14. **Lead currents:** `.PRINT I1(T1)`/`I2(T1)` work, `I(T1)` stops; in expressions `I(T1)`, `I1(T1)`, `I1(O1)` and an H controlled by T stop. The library already warns (`CONTROL_SOURCE_MISMATCH` "Xyce stops"; `I1()` an `UNRESOLVED_PARAM`). No change, no row.
15. `+` lines, comments, tabs, case, a T in a body and `.STEP T1:TD` run. No row.

**O** ([xyce-ref] §2.3.21 p760–761, Table 2-150). Four nodes and an LTRA model.

16. **The model is required** (Table 2-35 and Xyce), though §2.3.21 brackets it: kept required; row `refuses/stops`, `manual-error`.
17. Five or six nodes then the model run, the extra node dropped: refused (`line_extra`); row `refuses/ignores`, `manual`.
18. Nothing after the model (`len=`, `IC=`, `M=`, words) stop: refused, no row; Table 6-2 p850 claims an initial condition on the lossy line but no form exists and `IC=` stops: row `refuses/stops`, `manual-error`.
19. **Model type LTRA** only, folded; an undefined model, another type and a binned `lm.1` named `lm` stop. `model-types.json` `xyce` gains `LossyLine: [LTRA]`; `_MISMATCH_STOPS[_XYCE]` gains `LossyLine`. A numeric model name: across (ii).

**LTRA model** (Table 2-150).

20. Parameters ABS, C, COMPACTABS, COMPACTREL, COMPLEXSTEPCONTROL, G, L, LEN, LININTERP, MIXEDINTERP, NOSTEPLIMIT, QUADINTERP, R, REL, STEPLIMIT, TRUNCDONTCUT, TRUNCNR; the options are `name=value`, not ngspice's bare flags. `LEVEL=2` stops: the switch `LEVEL=2` row gains LTRA (`reads/stops`, `library-limit`). An unknown name warns and is ignored (point 49). A repeat stops (refused).
21. **A bare word after the parameters** is silently ignored on any xyce `.MODEL` line (first, it shifts the pairs and stops). The library refuses with a generic message: `_LTRA_FLAG_REFUSALS[_XYCE]` (`_rules_statements.py:153`) for ngspice's flag words, "Xyce silently ignores a bare word on a `.MODEL` line; write `NOSTEPLIMIT=1`"; row `refuses/ignores`, `manual`, for every model type.
22. **`NOSTEPLIMIT=1`** (p761's advice) conflicts with STEPLIMIT, true by default, which wins: read; row `reads/ignores`, `manual-error`.
23. **(G1, with 50 and 51) Logical values:** see across (i). A1 recommends refusing `true`/`false` with the hint "write `1` or `0`" (row `refuses/runs`, `imprecise`); the alternative is reading them (a new value shape, X-M8).
24. **(G1) The model's contents:** no parameters, R alone, RL, RLCG, negative values and a missing or zero `LEN` stop; LC, RC, RG run. (a) **recommended:** read (decision 0019 checks no model contents; `.STEP lm:len` runs); row `reads/stops`, `library-limit`; (b) a warning on literal values (a new code).

**Edits (A1).** `set_param` on T uses the generic `_assign` (the reparse refuses `ic`, `rel`, `abs`, `m`; `TD=` to `F=` in one `batch()` works), docstring per dialect; `set_param`/`remove_param` and `set_value` on O, and `set_value` on T, are already `EditError`s; `set_model` on O checks LTRA ("Xyce stops"); `set_model_param` values follow point 23.

**Code sites (A1):** plan 8.1's `_rules_lines.py:85` is now `:86` (`t_unlisted`: a table `_T_UNLISTED[_XYCE]`), `:135` is `:136` (`dialect_form`: "`TD=`, or `F=`"), `:174` is `:175` (U's `l=`: unreachable on xyce, moves to X-M7); also `:126–127`, `:139` (and `:118–119`); `model/model-types.json`; `document/models.py:54`; `model/_rules_statements.py:153`; `grammar/xyce.lark` (`lossless_line`, `lossy_line`, `T_PARAM_KW`, `t_unlisted`, `line_extra`, the `.MODEL` flag words); `xyce-devices.json` (O, T); `devices.md`; specs `XY-TLL-001`, `XY-LTR-001`, `XY-MOD-001`. Not reached on xyce: `_rules_lines.py:63–76`, `:142–149`, `:250–260`, `grammar/loader.py:771`.

Probes: `scratchpad/xm6-a1` (about 175).

**The Y designator (X-D4)** ([xyce-ref] Table 2-35 p178; §2.3.29 p780 "unique with the type"; §2.3.31 p786–796; K §2.3.6 p197, internally `YMIN!K1`; `!` a name character §2.3.2 p184). Xyce reads a Y line as two fields, the type and then always the name; everywhere else it names the device `Y<type>!<name>` (its messages, `.PRINT`, `.MEASURE`, `.STEP`, `.DC`, F/H/W, `I()`, accessors), with a path before it (`X1:YDELAY!d1`). The two tokens or the bare name in a reference stop, and so does `YDELAY!d1` on the Y line. Names are unique by type as written plus name, folded, per scope.

25. **The line:** type and name fold; blanks, tabs, `+` lines and comments between them run. A terminal per X-M6 type, ending at a blank, then the usual gap rules, then the name. No row.
26. The name is any `WORD`; `d:1`, `d(1)` and `TD=…` are `ParseError`s, agreeing. No row.
27. **A missing name:** Xyce takes the field after the type as the name (`YDELAY 2 0 1 0 TD=1n` is `YDELAY!2` with a node too few); the library refuses by the node count, its message naming that rule. No row.
28. `YDELAY!d1 …` and `YDELAY_d1 …` on the line stop: a `ParseError` with the hint "write the type and the name as two fields (`YDELAY d1`)". No row.
29. **Uniqueness:** the same type and name twice stops; one name under two types, and `YDELAY R1` beside `R1`, run. `DUPLICATE_ELEMENT` is right on either key. Row "a Y device's name is unique only with its type" `reads/runs`, `imprecise`. The manual's YDELAY example (p773) writes four `delay1` lines that stop together; read as alternatives, no row.
30. K lines are `YMIL!`/`YMIN!` devices inside Xyce; those types are undocumented and refused (point 39), so no collision is reachable. No row.
31. Synonym types (`YPGBR`, `YPowerGridBranch`) are distinct keys in Xyce: for X-M7.
32. **References** use `Y<type>!<name>` in `.PRINT` (`I()`, `P()`, `W()`, accessors, wildcards, `N(YMEMRISTOR!mr1_x)`), `.MEASURE`, `.STEP` and `.DC`; the bare name, the two tokens and the type alone stop. `.PRINT` and `.MEASURE` are text (decision 0029 item 5). No row.
33. **Paths:** `X1:YDELAY!d1` runs (`I()`, `P()`, accessors, `.STEP`); `_path_element` resolves it under option (b) with no change. Internal variables in a body are spelled `y:x1:delay!d1_branch` (`.PRINT` text). No row.
34. A device-line node spelled like an internal variable is a net of its own, agreeing. No row.
35. **Currents:** `I()` of YDELAY, YMEMRISTOR or YACC in an expression, and each as the controlling source of F, H or W, stop; under (b) they resolve and are `CONTROL_SOURCE_MISMATCH` "Xyce stops" (not in `_CONTROL_RUNS[_XYCE]`), with no change; the `I()`-target row gains them (`reads/stops`, `library-limit`).
36. **Accessors** (`{YDELAY!d1:TD}`) stop in expressions, as decision 0032 item 7 says; but `IDENT` (`formula_xyce.lark:77`) has no `!`, so the scan drops them silently. `IDENT` takes `!` not followed by `=` (`{a!=b}` stays a comparison, probed); the accessor row gains the Y form. `_sweep_target` resolves `YDELAY!d1:TD` under (b).
37. **(G1) `.STEP YDELAY!d1` with no parameter** passes `-norun` and stops at run ("no default parameter"); the library is silent, as on `.STEP D1`. (a) **recommended:** a row only, `reads/stops`, `library-limit`, for every device without a default parameter; (b) a warning when the swept class has no `_PRIMARY_PARAMS` entry (X-M8).
38. K coupling a Y device stops; the library's `L_REF` refuses it. No row.
39. **Unknown types** (`YFOO`, `YDELAY2`, `Y DELAY d1`, ngspice's `Y1 … txl`) stop. Xyce reads YPGBR, the deprecated digital Y and YPDE (X-M7's). A closed list of Y types: the five read; the excluded types `UnsupportedConstruct` planned for X-M7 through type-level entries beside the letter's; any other a `ParseError` "not an Xyce Y device type", with point 28's hint and, for `Y1`, "ngspice's TXL line; on Xyce write T or YTRANSLINE". No row.
40. ngspice and LTspice are unchanged (`TxlLine` stays ngspice's).
41. **(G1) X-D4, the designator string:**
    - (a) the two tokens joined by one blank, `"YDELAY d1"`: every reference (`I()`, F/H/W, `.STEP`, paths) is written `YDELAY!d1`, so each lookup must translate, and a caller's lookup must normalise blanks;
    - (b) **recommended:** `"YDELAY!d1"`, the type and name as written joined by `!`: Xyce's own name everywhere but the line; the folded key is Xyce's; references resolve with today's index; messages read as Xyce's;
    - (c) the name `"d1"` with a type field: false duplicates (`YDELAY d1` beside `YMEMRISTOR d1`, `R1` beside `YDELAY R1`) and a lookup signature change.
42. **(G1) The designator span:** (i) **recommended:** one span from the type's first character to the name's last (its slice the two tokens as written); the `Component` docstring says so; (ii) also `type_span` and `name_span` (X-M8). B5 checks `_field_spans` with a `+` line between the tokens.
43. **(G1) What a caller passes:** (i) **recommended:** only `Y<type>!<name>`, in any case; a designator with a blank gets a `KeyError`/`EditError` naming the `!` form; (ii) also the two tokens.
44. **The type** is the designator's prefix and the class (point 77); no `y_type` field. `ELEMENT_NAMES` entries per class (X-M8). X-D4 adds no `Literal` value and no `DiagnosticCode` member.
45. **Grammar:** a two-field designator (`Y_TYPE`, a gap, `WORD`) joined by the transformer; the loader's letter test gains type-level entries; `IDENT` takes `!`; names.md gains N8; the X-M8 checklist gains the designator form for the usage docs (decision 0024 item 11).

**Code sites (A2):** `grammar/xyce.lark:208–210`, `:741`; `xyce-devices.json:24`; `grammar/loader.py:646–657`; `grammar/formula_xyce.lark:77`; `model/_tree.py:329`, `:378–379`; `model/nodes.py:168–182`, `:1171`; `document/index.py:170`, `:296`, `:360`, `:781`, `:835`, `:911`, `:916`; `document/diagnostics.py:717`, `:757`, `:870–930`, `:1130–1140`; `document/document.py:162`; `document/topology.py:163`, `:189`, `:282`; `edit/_ops_common.py:267`; `edit/_ops_remove.py:281`. Unchanged: `dialects.py` `fold_name`, `document/names.py`.

Probes: `scratchpad/xm6-a2` (145).

**The five Y devices.**

46. **Node counts:** YTRANSLINE 2, YDELAY 4, YACC 3, YMEMRISTOR 2; YLIN point 60. On YTRANSLINE and YMEMRISTOR Xyce takes N nodes, then the first word that names a model, dropping any word between silently; exact counts, a `ParseError` otherwise; row `refuses/ignores`, `manual`. On YDELAY and YACC (no model) an extra field stops.
47. **Instance parameters** are closed lists per type (points 54, 58, 61, 66, 70); unknown names, `M=`, `TEMP=`, `IC=`, positional values, flags and model parameters stop (refused, no row). Folded, any order, `+` lines; braced, quoted and bare values run (X-D5). A comma stops. A repeat runs with the last: the repeat row. A missing `=` runs: refused, row `refuses/runs`, `manual`.
48. **The model** of YTRANSLINE, YLIN and YMEMRISTOR is required, right after the nodes; missing, undefined or wrongly typed stops. Types TRANSLINE, LIN and MEMRISTOR, folded, no synonyms; `model-types.json` `xyce` gains them and `_MISMATCH_STOPS[_XYCE]` the three classes. Numeric model names: across (ii).
49. **Model parameter names** are not checked by the library; Xyce warns and ignores an unknown one (also another memristor level's): row `reads/ignores`, `library-limit` (B6 checks for an existing row). A repeat stops (refused).
50. **(G1, with 23 and 51) Values that are not numbers on `.model`:** LIN's `TSTONEFILE` and MEMRISTOR's `FXPDATA`/`FXMDATA` take a path; LIN's `ISC_FD` and MEMRISTOR's `RESNOISE`/`XNOISE` are logical (Table 2-152 p767; Tables 2-171, 2-173 p800–802). The library refuses the manual's own `.MODEL YLIN_MOD1 LIN TSTONEFILE=yparams.y2p` today. (a) **recommended (A3):** a closed table per model type of path parameters (a bare path without blanks or a `"…"` string, never an expression; `'…'` and `{…}` refused, Xyce stops) and of logical parameters (`TRUE`/`FALSE` in any case, or a number, `{}`, `''`), kept as data beside `model-types.json`; every other parameter as today; (b) any `.model` value may be a bare word or a `"…"` string (a word in a numeric parameter `reads/stops`, `library-limit`); (c) today's rule (YLIN and level 4 memristors cannot be written; `refuses/runs`, `library-limit`).
51. **(G1, with 23 and 50) Logical instance values** on YDELAY (`EXTRAPOLATION`, `BPENABLED`, `LINEARINTERP`; Table 2-156 p774): `true`/`false`, `1`, `0`, `2`, `{1}` run; `yes`, `T` stop; today X-D5 would read `true` as a parameter (a false `UNRESOLVED_PARAM`). (a) **recommended (A3):** on these names `TRUE`/`FALSE` is an `Identifier` and numbers, `{}`, `''` read as usual; row for numbers `reads/runs`, `imprecise`; (b) `TRUE`/`FALSE` only; row `refuses/runs`, `manual`.
52. **Ranges** are not checked: `LUMPS` non-integer, negative or 0 (a segmentation fault), `TD` zero or negative stop; one row `reads/stops`, `library-limit`. A negative `LEN` runs: no row.

**YTRANSLINE** ([xyce-ref] §2.3.26 p771–772, Tables 2-154, 2-155).

53. `YTRANSLINE <name> <in> <out> <model> LEN= LUMPS=`: two nodes, ground references; `LUMPS` internal R-L-C sections; runs in `.tran` and `.ac`.
54. **(G1) Required parameters:** the form writes both, Table 2-154 gives defaults (LEN 0, LUMPS 1); without `LEN` the operating point fails silently (exit 1); without `LUMPS` it runs. (a) **recommended:** `LEN=` required, `LUMPS=` optional, no rows; (b) both required, row `refuses/runs`, `library-limit`.
55. The TRANSLINE model: `R`, `L`, `C`, `G`, `ELEV` (LC alone runs); `LEVEL=2` stops: the `LEVEL=2` row gains TRANSLINE.
56. Node: point 77.

**YDELAY** ([xyce-ref] §2.3.27 p773–774, Table 2-156).

57. `YDELAY <name> <out+> <out-> <ctl+> <ctl-> TD= [EXTRAPOLATION=] [BPENABLED=] [LINEARINTERP=]`: four nodes, one branch, like an E; the delay observed; a bare flag stops; in `.ac` unity gain (manual silent, no row).
58. A closed list of the four; `TD=` required (Xyce stops without it). Values point 51, ranges point 52.
59. **An undocumented `DELAY` model** (`YDELAY d1 2 0 1 0 dm TD=10n`, `.model dm delay`) runs: refused, row `refuses/runs`, `manual`; DELAY stays out of `model-types.json`.

**YLIN** ([xyce-ref] §2.3.24 p767–768, Table 2-152; plan section 9 risk 6).

60. **(G1) The node count:** the form and Table 2-35 write two nodes, the example four; Xyce requires twice the Touchstone file's port count (a 2-port file with 4 nodes runs, giving the expected 1/3; a 1-port with 2 runs; other counts stop at `-norun`; `ISC_FD=true` changes the port count). (a) **recommended:** an even count of at least 2, as `(n+, n-)` pairs per port, a `ParseError` otherwise; rows: the form against the example `reads/runs`, `imprecise`, a count that does not match the file `reads/stops`, `library-limit`; (b) exactly 2 nodes (refuses the manual's example, `refuses/runs`, `manual-error`); (c) any count of at least 2 (an odd count `reads/stops`, `library-limit`).
61. The LIN model is required (in point 60's form row), though bracketed; no instance parameters (a closed empty list).
62. **Analyses:** the manual says `.HB` only (p767); in `.tran`, `.ac`, `.dc` and `.op` Xyce runs it as an open circuit, silently. No row, no diagnostic.
63. Model parameters `TSTONEFILE`, `ISC_FD`, `INTERPOLATION`, `HIGHPASS`, `LOWPASS`; without `TSTONEFILE` Xyce stops: not checked, row `reads/stops`, `library-limit`.
64. **(G1) The Touchstone file reference** is on the model only; a relative path resolves against the working directory, not the netlist's folder; the extension is not checked; a missing file stops at `-syntax`. (a) **recommended:** as PWL FILE (decision 0030 item 5) and `tablefile` (decision 0032 item 6): the path is text, never read, no file reference; the two PWL FILE rows extend to `TSTONEFILE` and `FXPDATA`/`FXMDATA`; `set_model_param` replaces it, verified by point 50's rule; (b) a new file-reference kind against the netlist's folder (wrong for Xyce; a new `ReferenceKind`, X-M8).
65. Node: point 77.

**YACC** ([xyce-ref] §2.3.30 p785).

66. `YACC <name> <acc> <vel> <pos> [V0=] [X0=]`: exactly 3 nodes, no model (a model stops), both parameters optional (default 0), either order; the manual's example reproduced; Xyce's one-connection warnings are expected. No row.
67. Node: point 77.

**YMEMRISTOR** ([xyce-ref] §2.3.32 p797–802, Tables 2-168 to 2-173).

68. `YMEMRISTOR <name> <n+> <n-> <model> [params]`: two nodes, a required model, one internal state `ymemristor!mr1_x`; the manual's level 2 and 3 examples parse.
69. **(G1) The LEVEL:** MEMRISTOR takes `LEVEL=2`, `3` or `4`; no LEVEL, 1 and 5 stop (with a misleading message naming the first node). (a) **recommended:** no check; row `reads/stops`, `library-limit`; (b) a warning on a visible model without a level or with a literal level outside 2–4, from a level table like decision 0031 item 5's (X-M8).
70. **Instance parameters** by level: `IVRELATION` (level 2), `XO` (3 and 4); another level's stops. The closed union, both optional; the level row gains YMEMRISTOR (`reads/stops`, `library-limit`).
71. `FXPDATA`/`FXMDATA` behave as `TSTONEFILE` (point 64); when absent Xyce opens `filep.dat` and `filem.dat` and stops if missing (point 64's rows).
72. Node: point 77.

**Edits, look-alikes, the nodes.**

73. `model-types.json` `xyce` gains TRANSLINE, LIN and MEMRISTOR; `_MISMATCH_STOPS[_XYCE]` the three classes; `_TYPE_HINTS` nothing.
74. **Edits:** `set_param`/`remove_param` with the closed lists and point 51's values (removing `LEN` and `TD` refused by verification); YLIN's `set_param` an `EditError` naming `set_model_param`, as O's; `set_model` on YTRANSLINE, YLIN and YMEMRISTOR with point 48's check, an `EditError` on YDELAY and YACC; `set_value` an `EditError` on all five; `set_model_param` with point 50's verification. `_ops_elements.py:142`, `:245`, `:500` and `_ops_remove.py:103` branch on `isinstance(TransmissionLine)`, which a subclass inherits.
75. ngspice's `Y` (`TxlLine`) is nearest to YTRANSLINE but stays ngspice's; a TXL model on YTRANSLINE is a type mismatch. No other dialect has the other four.
76. Every Y type that X-M6 does not read keeps a refusal (point 39).
77. **(G1) The nodes:** (a) **recommended:** one class per type, as decisions 0019 and 0020 did (X-M8 checklist; no existing class changes): `LumpedLine(TransmissionLine)` with `model` (reusing `_MODEL_LINES` and the line edits); `IdealDelay(Component)` with `output_nodes`/`control_nodes`; `LinearDevice(Component)` with `model` and `port_pairs`; `AcceleratedMass(Component)` with `acceleration`/`velocity`/`position`; `Memristor(Component)` with `model`; (b) as (a), with `IdealDelay` under `TransmissionLine` (it would inherit line edits that assume a model); (c) one `YDevice` with `y_type` (rejected as decision 0020 item 2's single class was). Not `TxlLine`, `_TwoPortLine`, `Vcvs` or `Resistor`.

**Code sites (A3):** `grammar/xyce-devices.json:24`; `grammar/loader.py:653`; `grammar/xyce.lark` (the five rules; `:640–645` and core `param` `core.lark:203` for point 50; `TRUE`/`FALSE` for point 51); `model/_rules_lines.py` (`:187` `txl_line` stays ngspice's); `model/_rules_special.py` or a new module; `model/_rules_statements.py:145`; `model/model-types.json`; `model/nodes.py:451–514`, `:566–660`; `document/index.py:107`, `:656`; `document/models.py:55`, `:63`; `edit/_ops_elements.py:137–146`, `:226–245`, `:490–505`; `edit/_ops_remove.py:87`, `:103`; `discrepancies.md` (the repeat row, numeric model names, the level and `LEVEL=2` rows, the PWL FILE rows).

Probes: `scratchpad/xm6-a3` (about 230).

**Maintainer's decisions at G1 (2026-11-29):**

- **41 (X-D4):** (b), a Y device's designator is `Y<type>!<name>`, the type and the name as written joined by `!` (`"YDELAY!d1"`).
- **42:** (i), one designator span over both tokens as written.
- **43:** (i), a caller passes only the `!` form, in any case.
- **77:** (a), one class per type: `LumpedLine`, `IdealDelay`, `LinearDevice`, `AcceleratedMass`, `Memristor` (X-M8 checklist).
- **23 with 50 and 51:** (a) of point 50, per-parameter tables kept as data: the path parameters (LIN `TSTONEFILE`, MEMRISTOR `FXPDATA`/`FXMDATA`) take a bare path without blanks or a `"…"` string, never an expression; the logical parameters (LTRA's options, LIN `ISC_FD`, MEMRISTOR `RESNOISE`/`XNOISE`, YDELAY's `EXTRAPOLATION`/`BPENABLED`/`LINEARINTERP`) take `TRUE`/`FALSE` as an `Identifier`, or a number, `{}` or `''`; every other parameter as today.
- **60:** (a), YLIN takes an even node count of at least 2.
- **64:** (a), the Touchstone and memristor data files as PWL FILE: text, never read.
- **54:** (a), YTRANSLINE's `LEN=` required, `LUMPS=` optional.
- **13, 24, 37, 69:** (a), rows only.
- The other points as recommended.

### 5.2 Log

- 2026-11-29: task list written; X-M5 merged as #37.
- 2026-11-29: the maintainer kept X-M6 as one pull request.
- 2026-11-29: A1, A2 and A3 done (section 5.1, points 1 to 77; about 175, 145 and 230 probes); G1 questions on points 13, 23 with 50 and 51 (one rule for values that are not numbers), 24, 37, 41 (X-D4), 42, 43, 54, 60, 64, 69 and 77 for the maintainer. Plan 8.1's third X-M6 site (`_rules_lines.py:175`, U's `l=`) is unreachable on xyce and moves to X-M7.
- 2026-11-29: G1: the maintainer decided the 12 questions (section 5.1), all as recommended; for points 23, 50 and 51, A3's per-parameter tables.
- 2026-11-30: B1 done: [decision 0033](../../../decisions/0033-xyce-lines-and-y-types.md). Beyond section 5.1, the lead: one logical-value row for every logical parameter (`true`/`false` and numbers `reads/runs`, `imprecise`), and `T`/`F` refused with a row `refuses/stops`, `manual-error` (Xyce stops on the manual's own spelling).
- 2026-11-30: B2 done: T and O on xyce (`XY-TLL-001`, `XY-LTR-001`, and `XY-MOD-002` for bare words and logical values on `.MODEL`, documented until B6; `XY-MOD-001` stays validated); per-dialect tables in `_rules_lines.py`; every bare word on an xyce `.MODEL` line refused (decision 0033 item 6); the logical parameters in `model/xyce-values.json` (LTRA's eight; B4 adds LIN, MEMRISTOR and YDELAY); T and O `supported` in `xyce-devices.json` and the `devices.md` rows; the reject `structure_rejects/unsupported_letter.cir` moved from T to a U line (Xyce runs it, probed). For B5: `set_param` on T per dialect, `set_model` on O, `set_model_param` with words, `edit-layer.md`. For B6: validate the three entries; rows per decision 0033 (a first-position bare word on an R model runs with warnings, its pairs shifted); `devices.md` prose.
- 2026-11-30: B3 done: the Y designator on xyce (`XY-YDS-001`, documented until B6; names.md N8): one terminal per X-M6 type (`Y_TRANSLINE` and the rest, not one `Y_TYPE`, so that B4's five rules can differ), `y_name`, and the join `Y<type>!<name>` with one span (`model/_rules_ydevices.py`, `_y_element` for B4); the five are `UnsupportedConstruct`, planned for X-M6, through the placeholder `y_planned` until B4 replaces it; type-level rows in `xyce-devices.json` and `devices.md` (the five at X-M6; the X-M7 types, which Xyce 7.10 reads, probed in `scratchpad/xm6-b3`: YPGBR, YPGBS, YPGGB, YPGTR, the four verbose YPOWERGRID synonyms, 14 deprecated digital types and YPDE); any other first field a `ParseError` with the two-field hint and, for `Y1`, the TXL hint; formula `IDENT` takes `!` not before `=`; a designator with a blank gets the `!` form in `KeyError`/`EditError`. For B4: the five rules and their tests of uniqueness, resolution and the gap's comments. For B5: `_field_spans` with a `+` line between type and name. For B6: validate `XY-YDS-001` and N8, the uniqueness row, and the X-M7 type list against [xyce-ref] §2.3.29 and §2.3.31.
- 2026-11-30: B3, the maintainer: YNEURONPOP, YMIL and YMIN, which Xyce 7.10 reads but decision 0033 item 3 does not list (YNEURONPOP and YMIL are not in the manual; YMIN only as the internal name of a K line, §2.3.6), are refused as `UnsupportedConstruct`, planned for X-M7, not as a `ParseError` "not an Xyce Y device type" (decision 0033 item 15). The lead checked the X-M7 types against the manual (Xyce_RG.pdf in the install's `doc/`): §2.3.29 "Y-Type Behavioral Digital Devices (Deprecated)" p780 lists the 13 digital types and the synonym INV; §2.3.31 "Power Grid" p786 the four verbose types and their short forms; Table 2-35 YPDE. They agree with the probed list.
- 2026-12-01: B4 done: the five Y devices on xyce (`XY-YTL-001`, `XY-YDL-001`, `XY-YLN-001`, `XY-YAC-001`, `XY-YMR-001`, documented until B6; `XY-MOD-002` and `XY-YDS-001` extended), with the nodes `LumpedLine(TransmissionLine)`, `IdealDelay` (`output_nodes`, `control_nodes`), `LinearDevice` (`model`, `port_pairs`), `AcceleratedMass` (`acceleration`, `velocity`, `position`) and `Memristor`, exported, in `BodyItem` and `ELEMENT_NAMES` (`elements.md`); `y_planned` and `y_rest` replaced by one rule per device over the shared `y_word`, `y_unlisted` and `y_extra`, every name after the name classified by place (`model/_rules_ydevices.py`, the `_SHAPES` table), so a wrong count names the device's form and the two-field rule (point 27); `model-types.json` gains TRANSLINE, LIN and MEMRISTOR, `_MISMATCH_STOPS[_XYCE]` the three classes, and the index's model references the three (`document/index.py`); the logical and path parameters of LIN, MEMRISTOR and YDELAY in `model/xyce-values.json` (a `path` kind and a `devices` section); the five types and the letter Y `supported`. Where section 5.1 is silent, B4 decided: a `.MODEL` word (`MODEL_WORD`) is any text without blanks, `;`, quotes, parentheses, braces, `=` or `,`, so a path such as `./y.s2p`, `sub/../y.s2p` or `C:/d/y.s2p` reads (a value that was a syntax error, such as `./x` on an R model, now gets the word refusal); a string in double quotes is read for a path parameter and refused elsewhere; a number as a path is the path it spells (Xyce opens a file named `10`); a bare one-word YDELAY value is its own terminal (`YDL_WORD`, P13: no regular expression in `model/`), refused on a logical parameter unless `TRUE` or `FALSE` (a parameter name too: write `{p}`), while a bare expression such as `p*1` stays decision X-D5's. Probes: `scratchpad/xm6-b4` (8: bare, dotted, relative, absolute and numeric paths run; `YDELAY 2 0 1 0 TD=1n` stops as `YDELAY!2`; `ISC_FD=F` stops). For B5: `set_param`, `remove_param`, `set_model`, `set_value` and `set_model_param` on the five per decision 0033 item 13 (a path as a number, a logical word), `rename` of a Y device, `_field_spans` with a `+` line between type and name, the `TransmissionLine` branches for `LumpedLine`, `edit-layer.md`. For B6: validate the five entries, `XY-MOD-002` and `XY-YDS-001`; corpus files and solver tests; the rows of decision 0033 items 7, 9, 11 and 12 (with the uniqueness row, the PWL FILE rows extended to `TSTONEFILE`, `FXPDATA` and `FXMDATA`); `devices.md` prose and the README status table; the X-M8 checklist (the five classes, their exports and `ELEMENT_NAMES`, the designator form, `xyce_values.Kind` gaining `path`).
- 2026-12-01: B5 done: the edit layer on T, O and the five Y devices (decision 0033 item 13; `edit-layer.md` section 8), by the class-keyed tables `_VALUES_IN_MODEL` (`_ops_common.py`: O and LTRA, YLIN and LIN) and `_NO_MODEL` (`_ops_elements.py`: YDELAY, YACC), since only an xyce parse produces the Y classes, so no dialect branch was needed. `set_param` and `remove_param` on YDELAY, YACC and YMEMRISTOR now reach the generic assignment and removal, and YTRANSLINE the `TransmissionLine` branches, so the grammar's closed lists, logical values and required `LEN=`/`TD=` refuse through the reparse; YLIN's `set_param`, `remove_param` and `set_value` name `set_model_param`/`remove_model_param` and its LIN model, as O's; `set_model` takes YLIN and YMEMRISTOR (with the type check and "Xyce stops"), and on YDELAY and YACC is an `EditError` citing §2.3.27 p773 and §2.3.30 p785; `set_value` on YDELAY, YACC and YMEMRISTOR names `set_param`; the docstrings of `set_param` (T's closed list and the length switch in one `batch()`), `set_model`, `set_value` and `remove_param` say the xyce rules. `set_model_param` with a path (bare, `"…"`, a number read as the path it spells) and a logical word needed no change: the reparse verifies it. The `+` line between type and name needed no change in `_field_spans` (the designator span covers it); tested. Rename: no operation exists, and changing a designator is forbidden (architecture §1.3 item 3, §7.3; P4), so none was added; a crafted plan that changes a Y device's name is a `TopologyViolation` and one that changes its type makes another device (the reparse refused `YACC` with four nodes); tests pin both. Tests: `tests/edits/test_xyce_line_edits.py` (74 tests, each run under both fixture dialects: 148). For B6: solver tests of the edits (T `TD=`→`F=` in a batch, YTRANSLINE `LEN=`, YDELAY `TD=` and a logical word, YACC `V0=`, YMEMRISTOR `XO=`, `set_model` on O and the Y devices, `set_model_param` of `TSTONEFILE` and `NOSTEPLIMIT=true`) in `tests/solver/test_xyce_edit_results.py`.
- 2026-12-01: B6 done: `XY-TLL-001`, `XY-LTR-001`, `XY-MOD-002`, `XY-YDS-001` (and names.md N8), `XY-YTL-001`, `XY-YDL-001`, `XY-YLN-001`, `XY-YAC-001` and `XY-YMR-001` validated by `tests/solver/test_xyce_line_probes.py` (71 tests) and `test_xyce_ydevice_probes.py` (120), with the edits in `test_xyce_edit_results.py` (16 new: T `TD=` to `F=` in a batch, YTRANSLINE `LEN=`, YDELAY `TD=` and `EXTRAPOLATION=FALSE`, YACC `V0=` and `X0=`, YMEMRISTOR `XO=`, `set_model` on O, YTRANSLINE, YLIN and YMEMRISTOR, `set_model_param` of `TSTONEFILE` bare, quoted and as a number, and of LTRA `NOSTEPLIMIT=true` and `=1`); `XY-FML-001` notes that `IDENT` takes `!`; the manual titles and pages checked against the text (§2.3.21, §2.3.24 to §2.3.27, §2.3.30, §2.3.32, §2.3, §2.3.2). Corpus families `lines_basic` (`lines.cir`, `ydevices.cir`, the CRLF twin `ydevices_crlf.cir`, and the Touchstone file `series.y2p` YLIN reads in `.op`, where it is open) and `lines_rejects` (25 fixtures; `ylin_odd_nodes.cir` carries no Xyce outcome, as Xyce stops on the missing file first); the corpus solver test leaves out a T's and an O's internal variables (`t1_i1`, `o1_branch1`) from the nodes. 25 new discrepancy rows (9 `manual`, 4 `imprecise`, 4 `manual-error`, 8 `library-limit`); extended: the repeat row, the numeric-model row, the level row, the two PWL FILE rows, the solution-variable row, `LEVEL=2`, the `I()`-target and accessor rows (no existing row on unknown model parameters: a new one). README (status table, evidence), `devices.md`, the X-M8 checklist (the five classes, exports, unions and `ELEMENT_NAMES`, the designator form, `xyce_values.Kind` with `path`; no `Literal` value or `DiagnosticCode` member added; the changed messages and the public edit docstrings X-M8 updates) and plan 8.1 (`_rules_lines.py:175` moves to X-M7); `elements.md` needed nothing beyond B4. Observed beyond 5.1, behaviour unchanged, for the maintainer: (i) YLIN takes an undocumented `M=` (`M=2` and `M=0.5` run with no effect on the `.HB` load; `M=0` stops, "must be non-negative"); no other X-M6 Y device takes it. The library refuses it, as decided, with a message that says Xyce stops, false for `M=`: a row `refuses/ignores`, `manual`; proposed fix, the YLIN message per name (for `M=`, that Xyce takes and ignores it). (ii) On a MEMRISTOR model, a path in single quotes or braces stops Xyce only where the level reads it (level 4); on level 3 it runs unused. The refusal stands; the test uses level 4. (iii) A first bare word on an LTRA model makes Xyce report the RLC rule ("Specify at least two of R, L, G, or C"), and it says LTRA supports RLC, besides the RC, RG and LC 5.1 point 24 lists. Unchanged.
- 2026-12-01: B6 finding (i) decided by the maintainer: the YLIN refusal is worded per name (`_XYCE_IGNORES` in `model/_rules_ydevices.py`); for `M=` it says that Xyce takes an undocumented `M=` there and ignores it (`M=0` stops). The refusal stands; the row's library column follows.
- 2026-12-01: R1 (independent reviewer): no blockers. Findings: (1, should-fix) a listed T or Y parameter without `=` was refused with "Xyce reads the line" whatever follows, though Xyce stops when no value follows (`T1 2 0 3 0 Z0=50 TD=1n f`, `F=1g NL`, `YTRANSLINE y 2 3 tm LUMPS LEN=1`, `YDELAY d 3 0 2 0 TD`); (2, should-fix) a `.param` name as an xyce `.MODEL` value (`IS=p`, LTRA `R=p`, `STEPLIMIT=p`) was refused as a word Xyce stops on, though Xyce reads it (it stops on an undefined word, `yes` and `T`; on the YDELAY instance `BPENABLED=p` stops); (3, nit) the `I()`-target row and its tests left out O, YTRANSLINE and YLIN; (4, nit) the hint on a designator with a blank came for any first word (`R 1`); (5, nit) `set_model_param` of a path with a blank failed the reparse with the bare-word message; (6, nit) "has 1 names", the `TransmissionLine` docstring without YTRANSLINE, and the README's X-M7 Y types without YNEURONPOP, YMIL and YMIN. All six fixed (maintainer): the refusals stand, the messages say that Xyce runs a listed name with a value after it and stops on one without (`noeq_refusal`; `t_noeq` takes a following `name=` or comment, so the grammar tells the two apart); the `.MODEL` word messages say that Xyce reads a parameter name there and stops on any other word (`logical_refusal(..., model=True)`); the hint comes only before a Y type the dialect reads (`grammar.loader.element_types`, per dialect); a path with a blank is an `EditError` telling the caller to quote it (P11). Rows: one added, `imprecise` (a `.PARAM` name as a `.MODEL` value, `refuses/runs`; the manual says only that braces are best and bare expressions are accepted "in some circumstances", §2.2 p164); extended: the two `manual` rows on a missing `=` (T, Y; `refuses/stops` beside `refuses/runs`), the `I()`-target row (O, YTRANSLINE, YLIN), and the `T`/`F` row (a `.PARAM` name excepted on `.MODEL`). `XY-MOD-001` (notes) and `XY-MOD-002` corrected. Probes: `scratchpad/xm6-r1fix` (about 30).
- 2026-12-02: full run with ngspice, LTspice and Xyce required, after the R1 fixes: 17595 passed, 2 skipped, coverage 99.29%; mypy (the package, and `--strict` on the named tests and the usage examples), ruff and the hooks pass.
- 2026-12-02: the maintainer: decision 0033 item 8 corrected in place for R1 finding 2 (a `.PARAM` name as a logical value on `.MODEL` runs in Xyce; the refusal stands).
- 2026-12-02: READY FOR REVIEW.
- 2026-12-02: CI green on #39; approved by the maintainer; marked COMPLETE and archived in `archive/xyce/` on the branch, to be merged.
