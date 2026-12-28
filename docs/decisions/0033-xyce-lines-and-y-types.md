# 0033 — xyce transmission lines and Y-types: T, O, the Y designator (X-D4) and five Y devices

- **Status:** accepted (2026-11-29, maintainer; X-M6 gate G1)
- **Date:** 2026-11-30
- **Amends:** [decision 0019](0019-transmission-lines.md) items 2 (xyce's closed T list and its messages), 8 (ngspice's LTRA flag words on xyce), 10 (xyce model types) and 11 (the line edits on xyce); [decision 0027](0027-xyce-structure-names-and-values.md) items 10 (X-D5 on logical parameters) and 11 (the formula `IDENT` takes `!`). Extends [decision 0030](0030-xyce-stimulus-and-port.md) item 5 (PWL FILE's path rule) and [decision 0032](0032-xyce-controlled-sources-and-switches.md) items 5 and 7 (Y currents and accessors). The hidden xyce dialect only.
- **Context:** X-M6 ([xm6-tasks.md](../design/archive/xyce/xm6-tasks.md)) adds T, O and five Y-types to the hidden xyce dialect, and decides X-D4, the Y-type designator ([xyce-plan.md](../design/archive/xyce/xyce-plan.md) section 6). Stage 1 compared the Xyce 7.10 reference manual ([xyce-ref] Table 2-35 p177–178, §2.3.21, §2.3.24 to §2.3.27, §2.3.29, §2.3.30, §2.3.32) with about 550 probes on the XyceNF 7.10.0 binary (section 5.1, points 1 to 77). The maintainer decided points 13, 23 with 50 and 51, 24, 37, 41, 42, 43, 54, 60, 64, 69 and 77 at G1, all as recommended (for 23, 50 and 51, A3's per-parameter tables), and accepted the recommendations on the rest. Differences between the manual and the binary are rows in `docs/grammars/xyce/discrepancies.md`, given here as Library/Xyce and category ([decision 0029](0029-xyce-discrepancy-categories.md)). Item numbers below are xm6-tasks.md section 5.1 points, which hold the evidence.
- **Decision:**
  1. **Scope.** The xyce dialect reads T, O, YTRANSLINE, YDELAY, YLIN, YACC and YMEMRISTOR, which `xyce-devices.json` plans today. The model types LTRA, TRANSLINE, LIN and MEMRISTOR join `model-types.json` under `xyce`. The excluded Y-types (YPG, the deprecated digital Y, YPDE) and U are X-M7's. The dialect stays hidden (decision 0026 item 4); ngspice and LTspice do not change, and ngspice's `Y` (`TxlLine`) stays ngspice's (points 40, 75).
  2. **X-D4, the Y designator** ([xyce-ref] Table 2-35 p178, §2.3.29 p780; points 25 to 36, 41 to 45):
     - A Y line is the type, then the name, as two fields; both fold, and blanks, tabs, `+` lines and comments may stand between them. The name is any `WORD` (point 26).
     - The designator is `Y<type>!<name>`, the type and the name as written joined by `!` (`"YDELAY!d1"`), which is Xyce's own name for the device everywhere but its line (G1 point 41, option b).
     - The designator span runs from the type's first character to the name's last, so its slice is the two tokens as written; the `Component` docstring says so (G1 point 42, option i).
     - A caller passes only the `!` form, in any case; a designator with a blank is a `KeyError` or `EditError` that names the `!` form (G1 point 43, option i).
     - Uniqueness is keyed on the folded designator, per scope: the same type and name twice is `DUPLICATE_ELEMENT`; one name under two types, and `YDELAY R1` beside `R1`, are distinct (point 29).
     - References (`I()`, F, H and W controls, `.STEP`, `.DC`, paths such as `X1:YDELAY!d1`, accessors) are written `Y<type>!<name>` and resolve with today's index, `_path_element` and `_sweep_target`, unchanged (points 32, 33, 36).
     - `IDENT` in `formula_xyce.lark` takes `!` when not followed by `=`, so `{a!=b}` stays a comparison and `{YDELAY!d1:TD}` is scanned (point 36).
     - On the line, `YDELAY!d1 …` and `YDELAY_d1 …` are a `ParseError` with the hint to write the type and the name as two fields (point 28). A missing name is refused by the node count, with a message naming the two-field rule (point 27).
     - The type is the designator's prefix and the class (item 10); there is no `y_type` field (point 44).
  3. **The closed list of Y-types** (points 39, 76; across (iii)): the five of item 1 are read. The excluded types are `UnsupportedConstruct`, planned for X-M7, through type-level entries in `xyce-devices.json` beside the letter's. Any other type (`YFOO`, `YDELAY2`, `Y DELAY d1`) is a `ParseError` "not an Xyce Y device type", with point 28's hint; ngspice's `Y1 … txl` adds that it is ngspice's TXL line and that on Xyce one writes T or YTRANSLINE. *Corrected at X-M7 ([decision 0034](0034-xyce-digital-devices-and-exclusions.md) items 9 and 10):* the excluded types, YNEURONPOP among them, have the status `excluded`, and the 34 other types that Xyce 7.10 reads join them; YMIL and YMIN, which no probe ran, are a `ParseError`, not excluded types.
  4. **T** ([xyce-ref] §2.3.25 p769–770, Table 2-153; points 1 to 15):
     - Exactly four nodes. Parameters are a closed list, `Z0 ZO TD F NL`, folded, in any order; anything else (ngspice's `IC=`, `rel=`, `abs=`, `M=`, `LEN=`, `TEMP=`, a positional value, a model name, a comma, an empty value) is refused by an xyce `t_unlisted`, with the hint for `IC=` that Xyce's T takes no initial condition. Values are X-D5's instance values.
     - `=` is required: `Z0 100 TD 2n` is refused (`refuses/runs`, `manual`). `Z0=` or `ZO=` must be given.
     - Both spellings are refused at the second, with a message that Xyce uses `Z0=` (`refuses/runs`, `imprecise`). A repeat of one spelling, or of TD, F or NL, is the repeat row.
     - The length is `TD=` or `F=` with an optional `NL=` (decision 0019 item 2). No length, `TD=` with `F=`, and `NL=` alone are refused as today, but the messages (`_rules_lines.py:127`, `:139`), which say the solvers run, are worded per dialect: Xyce stops. `NL=` beside `TD=` stays refused (`refuses/runs`, `manual`).
     - Values are not range-checked (point 12). Lead currents keep today's warnings (point 14).
  5. **O** ([xyce-ref] §2.3.21 p760–761; points 16 to 19):
     - Four nodes, then a required model (`refuses/stops`, `manual-error`, against §2.3.21's brackets). Five or six nodes before the model are refused by `line_extra` (`refuses/ignores`, `manual`).
     - Nothing after the model; `IC=` is refused (`refuses/stops`, `manual-error`, against Table 6-2 p850).
     - The model type is LTRA only: `model-types.json` `xyce` gains `LossyLine: [LTRA]`. A numeric model name is refused (across (ii)).
  6. **The LTRA model** (Table 2-150; points 20 to 22):
     - Its options are `name=value`, not ngspice's bare flags. A bare word after a `.MODEL` line's parameters is refused on every xyce model type through `_LTRA_FLAG_REFUSALS[_XYCE]` (`_rules_statements.py:153`), with the message that Xyce silently ignores a bare word on a `.MODEL` line and the hint to write `NOSTEPLIMIT=1` (`refuses/ignores`, `manual`).
     - `NOSTEPLIMIT=1` is read, though STEPLIMIT, true by default, wins (`reads/ignores`, `manual-error`).
     - A repeated parameter is refused. Model parameter names are not checked (item 7). The model's contents are not checked (G1 point 24, option a; item 12).
  7. **The five Y devices** (points 46 to 76):

     | Device | Nodes | Model and type | Instance parameters (closed) | Required |
     | --- | --- | --- | --- | --- |
     | YTRANSLINE (§2.3.26 p771–772) | 2 | required, TRANSLINE | `LEN`, `LUMPS` | `LEN` (G1 point 54, option a) |
     | YDELAY (§2.3.27 p773–774) | 4 (output, then control) | none | `TD`, `EXTRAPOLATION`, `BPENABLED`, `LINEARINTERP` | `TD` |
     | YLIN (§2.3.24 p767–768) | even, at least 2 | required, LIN | none | — |
     | YACC (§2.3.30 p785) | 3 | none | `V0`, `X0` | — |
     | YMEMRISTOR (§2.3.32 p797–802) | 2 | required, MEMRISTOR | `IVRELATION`, `XO` | — |

     - Node counts are exact, a `ParseError` otherwise. On YTRANSLINE and YMEMRISTOR a word between the nodes and the model is refused (`refuses/ignores`, `manual`). YLIN's count is even, as `(n+, n-)` pairs per port (G1 point 60, option a); rows: the form against the manual's example `reads/runs`, `imprecise`; a count that does not match the file `reads/stops`, `library-limit`.
     - The model comes right after the nodes. Its types are TRANSLINE, LIN and MEMRISTOR, folded, with no synonyms. YDELAY's undocumented DELAY model is refused (`refuses/runs`, `manual`) and DELAY stays out of `model-types.json`. A model on YACC is refused.
     - Instance parameters fold, take any order and `+` lines, and take X-D5's values. Unknown names, `M=`, `TEMP=`, `IC=`, positional values, flags, model parameters and a comma are refused. A missing `=` is refused (`refuses/runs`, `manual`); a repeat is the repeat row. YMEMRISTOR's list is the union over levels (another level's parameter `reads/stops`: the level row gains YMEMRISTOR).
     - Ranges (`LUMPS`, `TD`) are not checked (one row, `reads/stops`, `library-limit`). YLIN's analyses get no diagnostic (point 62). MEMRISTOR's `LEVEL` is not checked (G1 point 69, option a).
     - Model parameter names are not checked (`reads/ignores`, `library-limit`; B6 checks for an existing row). A missing `TSTONEFILE` is not checked (`reads/stops`, `library-limit`). TRANSLINE's `LEVEL=2` joins the `LEVEL=2` row.
  8. **Values that are not numbers** (G1 points 23, 50 and 51, option a of point 50; across (i)): a closed table per model type and per Y device, kept as data beside `model-types.json`:
     - **Path parameters** (LIN `TSTONEFILE`, MEMRISTOR `FXPDATA`, `FXMDATA`) take a bare path without blanks or a `"…"` string, never an expression; `'…'` and `{…}` are refused.
     - **Logical parameters** (LTRA's options, LIN `ISC_FD`, MEMRISTOR `RESNOISE`, `XNOISE`, YDELAY `EXTRAPOLATION`, `BPENABLED`, `LINEARINTERP`) take `TRUE` or `FALSE`, in any case, as an `Identifier` (not a parameter reference), or a number, `{…}` or `'…'`. The manual writes "logical (T/F)" (Table 2-150) or `<true|false>` (p773), so one row covers every logical parameter: `true`/`false` and numbers `reads/runs`, `imprecise`. Any other bare word, `T` and `F` among them, is refused; Xyce stops on them although the manual writes T/F (`refuses/stops`, `manual-error`). *Corrected at X-M6 R1:* on a `.MODEL` line Xyce reads a `.PARAM` name there (`STEPLIMIT=p` runs) and stops only on other words; on the YDELAY instance it stops on a parameter name too. The refusal stands everywhere (write `{p}`), and the `.MODEL` case is its own row, `refuses/runs`, `imprecise`.
     - Every other parameter is as today.
  9. **File references** (G1 point 64, option a; points 64, 71): `TSTONEFILE`, `FXPDATA` and `FXMDATA` are as PWL FILE (decision 0030 item 5) and `tablefile` (decision 0032 item 6): text, never read, with no file reference, since Xyce resolves them against the working directory. The two PWL FILE rows extend to them. `set_model_param` replaces the path, verified by item 8.
  10. **The nodes** (G1 point 77, option a): one class per type, each a `Component`, as decisions 0019 and 0020 did:
      - `LumpedLine(TransmissionLine)` (YTRANSLINE) with `model`, reusing `_MODEL_LINES` and the line edits;
      - `IdealDelay(Component)` (YDELAY) with `output_nodes` and `control_nodes`;
      - `LinearDevice(Component)` (YLIN) with `model` and `port_pairs`;
      - `AcceleratedMass(Component)` (YACC) with `acceleration`, `velocity` and `position`;
      - `Memristor(Component)` (YMEMRISTOR) with `model`.

      T and O reuse `LosslessLine` and `LossyLine`. No existing class changes; not `TxlLine`, `_TwoPortLine`, `Vcvs` or `Resistor`.
  11. **Diagnostics** (no new `DiagnosticCode`):
      - `CONTROL_SOURCE_MISMATCH` ("Xyce stops") is reached for `I()` of YDELAY, YMEMRISTOR or YACC and for each as the control of F, H or W, which are not in `_CONTROL_RUNS[_XYCE]`; the `I()`-target row gains them (point 35).
      - A Y accessor (`{YDELAY!d1:TD}`), which the scan drops today, gives decision 0032 item 7's `UNRESOLVED_PARAM` warning; the accessor row gains the Y form (point 36).
      - `MODEL_TYPE_MISMATCH`: `_MISMATCH_STOPS[_XYCE]` gains `LossyLine`, `LumpedLine`, `LinearDevice` and `Memristor`; `_TYPE_HINTS[_XYCE]` gains nothing (points 19, 48, 73). A TXL model on YTRANSLINE is a mismatch (point 75).
      - T's length messages are per dialect (item 4).
  12. **Rows only** (G1 points 13, 24, 37, 69, option a), each `library-limit`: T and O in `.AC`, which Xyce runs as a DC through-connection, `reads/ignores`; the LTRA model's contents (no parameters, R alone, RL, RLCG, negative values, a missing or zero `LEN`) `reads/stops`; `.STEP` of a device without a default parameter (`YDELAY!d1`), `reads/stops`, for every such device; MEMRISTOR's `LEVEL` outside 2–4 or missing, `reads/stops`.

      **Rows by category:**
      - `manual`: T without `=`; `NL=` beside `TD=`; O's extra nodes; a bare word on `.MODEL`; a word before the model on YTRANSLINE and YMEMRISTOR; a missing `=` on Y instance parameters; YDELAY's DELAY model.
      - `imprecise`: both `Z0=` and `ZO=`; a Y name unique only with its type; `true`/`false` and numbers as logical values; YLIN's form against its example.
      - `manual-error`: O's required model; O's `IC=`; `NOSTEPLIMIT=1`; `T`/`F` as logical values.
      - `library-limit`: item 12's four; YLIN's count against its file; Y ranges; a missing `TSTONEFILE`; unknown model parameters.
      - Existing rows extended: the repeat row (T, Y parameters); numeric model names (O, Y devices); the solution-variable row (`V()` in `Z0=`); `LEVEL=2` (LTRA, TRANSLINE); the level row (YMEMRISTOR); the `I()`-target and accessor rows (item 11); the PWL FILE rows (item 9).
  13. **The edit layer** (points 43, 74; Edits (A1)):
      - Every operation that takes a designator takes item 2's `!` form.
      - `set_param` on T uses the generic `_assign` (its docstring per dialect); the reparse refuses unlisted names, and a length switch goes through one `batch()`. On the Y devices, `set_param` and `remove_param` follow the closed lists and item 8's values; removing `LEN` or `TD` is refused by verification. On YLIN, as on O, `set_param` is an `EditError` naming `set_model_param`.
      - `set_model` on O checks LTRA ("Xyce stops"), and on YTRANSLINE, YLIN and YMEMRISTOR item 7's types; on YDELAY and YACC it is an `EditError`.
      - `set_value` is an `EditError` on T, O and the five Y devices.
      - `set_model_param` values are verified by item 8.
      - The edits that branch on `isinstance(TransmissionLine)` cover `LumpedLine` by inheritance.
  14. **The X-M8 checklist** (xyce-plan.md section 8.2; best-effort additions under [decision 0024](0024-the-1-0-public-api.md) item 11): the node classes `LumpedLine`, `IdealDelay`, `LinearDevice`, `AcceleratedMass` and `Memristor` and their exports; their `ELEMENT_NAMES` entries; and the `Y<type>!<name>` designator form for the usage docs. X-M6 adds no `Literal` value and no `DiagnosticCode` member.
  15. **Not decided here:** the excluded Y-types and their synonym keys (`YPGBR`, `YPowerGridBranch`; point 31), and U, are X-M7's (X-D6). Plan section 8.1's third X-M6 site, `_rules_lines.py:175` (U's `l=`), is unreachable on xyce and moves to X-M7. Where section 5.1 is silent, the B tasks decide and record it. *Decided at X-M7 ([decision 0034](0034-xyce-digital-devices-and-exclusions.md)):* U is read, the excluded types and their synonym keys are its item 9's, and section 8.1's third site is not reached (its item 7).
- **Consequences:**
  - `xyce.lark` gains T's closed list, O's rule, the two-field Y designator (`Y_TYPE`, a gap, `WORD`, joined by the transformer) and the five Y rules; `formula_xyce.lark`'s `IDENT` takes `!`; the loader's letter test gains type-level entries; `xyce-devices.json` no longer plans T, O and the five types.
  - `model/_rules_lines.py` (`_T_UNLISTED[_XYCE]`, the per-dialect messages), `model/_rules_statements.py`, the Y rules (in `model/_rules_special.py` or a new module), `model/nodes.py` (with exports), `model/model-types.json` and the new per-parameter table, `document/index.py`, `document/models.py`, `document/diagnostics.py`, `edit/_ops_elements.py` and `edit/_ops_remove.py` change, with their xyce tables.
  - Spec entries (among them `XY-TLL-001`, `XY-LTR-001`, `XY-MOD-001` and names.md N8), corpus files with manifests, solver tests and the rows above cover each construct.
