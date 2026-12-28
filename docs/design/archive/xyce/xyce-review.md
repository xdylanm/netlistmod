# xyce review package

> **Status:** COMPLETE (2026-12-08; [PR 42](https://github.com/xdylanm/netlistmod/pull/42)): passed by the maintainer (T3). T1 ran on 2026-12-08 from a clean clone of `6a2ee71`.
> **Part of:** [xm8-tasks.md](./xm8-tasks.md) (T2; gate G3). The plan is [xyce-plan.md](./xyce-plan.md) section 8. The record under review is [decision 0035](../../../decisions/0035-xyce-public-dialect.md) (`accepted` with the review). Modelled on the [v1 review package](../phase-2/v1-review.md).

## 1. Where things stand

| Item | State |
|---|---|
| Implementation (X-M0 to X-M7) | Complete: decisions 0026 to 0034; in `xyce-devices.json` no key is `planned`, 29 are `supported` and 58 `excluded` |
| Audits (X-M8 A1 to A4) | Done; findings and the maintainer's answers in [xm8-tasks.md](./xm8-tasks.md) section 5.1 |
| Fixes (B1 to B7) | Done and committed; the log is section 5.2 of the task list |
| Independent review (R1) | Done: findings R1.1 to R1.8, fixed in B7 or set aside |
| Final evidence (T1) | Done: section 2 |
| The dialect | Still hidden (`netlistmod.dialects._XYCE`); it goes public at stage 3 (C1 to C4) |
| Your review (T3) | **Passed** 2026-12-08: section 5.1 |

## 2. Results

T1, 2026-12-08: a clean clone of `6a2ee71` (all of stage 2 and B7) with a new environment from `uv sync --frozen`, on Windows with Python 3.14.3, ngspice 47, LTspice 26.1.1 and XyceNF 7.10, all three solvers required (xm8 decision 9). The run left the clone's working tree clean. Only records changed after it (this package and the task list), and `tests/test_docs.py` and `tests/architecture` were rerun on them.

| Check | Result |
|---|---|
| `pytest -m solver --require-solver ngspice --require-solver ltspice --require-solver xyce` | 5,284 passed |
| `pytest -m "not solver"` | 13,004 passed, 2 skipped (POSIX only) |
| Coverage | 99.30% (41 lines and 36 branches uncovered); the floor is 98% |
| `ruff check`, `ruff format --check` | Clean |
| `mypy` (configured `src/` scope); `mypy --strict` on the named tests and on `docs/usage/examples` | Clean |
| `lint-imports` | 1 contract kept |
| `pre-commit run --all-files` | Passed |
| Linux, and Python 3.13 | CI on the X-M8 pull request (no solver; decision 0011) |

The baseline was X-M7's run (5,254 solver tests; 13,443 others, 2 skipped, 99.30%). The other suite is smaller although X-M8 added tests: B4 removed 1,772 duplicate xyce runs, and R1 checked that no ngspice or LTspice test went with them.

## 3. Coverage

From T1. Modules not listed are at 100%.

| Module | Cover | Uncovered |
|---|---|---|
| `document/diagnostics.py` | 99% | 890–894, 1588 |
| `document/index.py` | 99% | 630–631 |
| `edit/_ops_common.py` | 99% | 410 |
| `edit/_ops_directives.py` | 98% | 140, 142 |
| `edit/_ops_elements.py` | 99% | branch 288→290 |
| `edit/api.py` | 99% | 46, 49 |
| `edit/verify.py` | 99% | branch 182→184 |
| `grammar/formula.py` | 89% | 54, 74, 76, 79, 93, 123 |
| `grammar/loader.py` | 97% | 606–607, 634–635, branch 714→724, 763, 804, branch 857→881, 988, 1059, 1063, branch 1098→1103, 1142 |
| `model/_rules_base.py` | 99% | 63 |
| `model/_rules_behavioral.py` | 99% | 98 |
| `model/_rules_controlled.py` | 99% | 140 |
| `model/_rules_nonlinear.py` | 99% | 472 |
| `model/_rules_sources.py` | 99% | branch 110→98 |
| `model/_rules_xyce.py` | 99% | 1081, branch 1127→1122 |
| `model/_rules_ydevices.py` | 99% | branch 279→272 |
| `model/_tree.py` | 98% | 295, 304 |
| `model/model_types.py` | 94% | 38 |
| `model/transform.py` | 95% | 91, 122 |
| `source.py` | 96% | 191, 211–212, 216, 228 |

Most of these lines are the ones v1's package accepted, moved by later edits: the abstract editing methods, the packaged-JSON shape checks (`formula.py`, `model_types.py`), a dialect without a grammar, the parser's internal faults (`_tree.py`, `transform.py`), the loader's message branches, the temporary-file paths of `source.py`, and the symlink save that only Linux CI covers. The lines added since v1, read by the lead but not probed for reachability, are defensive in the same way:
- the base hook for xyce's source fields (`_rules_base.py:63`);
- a B or controlled-source reason branch and a `CONTROL` scan step (`_rules_behavioral.py:98`, `_rules_controlled.py:140`);
- a refused `.IC` field already wrapped, and a condition loop's fall-through (`_rules_xyce.py`);
- a Y field of another type (`_rules_ydevices.py`);
- an element reached into through an included definition (`diagnostics.py:890–894`);
- a condition without a node (`diagnostics.py:1588`);
- a `.STEP` value that is not a plain number (`index.py:630–631`).

## 4. Spec and discrepancy coverage

The grammar README holds the generated "Validation status" table, with every entry's status, test counts and validation dates (decision 0021 item 8): **80 entries, 74 `validated`, 6 `observed`**, none `documented` or `disputed` ([table](../../../grammars/xyce/README.md#validation-status)). Every `observed` entry carries a `validation_note` saying why the manual does not decide (decision 0035 item 9). `validated_on` records the first validation.

[discrepancies.md](../../../grammars/xyce/discrepancies.md) holds **195 rows**. The counts below are from the [README's summary](../../../grammars/xyce/README.md); the categories are those of [decision 0029](../../../decisions/0029-xyce-discrepancy-categories.md).

| Section | Rows | `manual` | `imprecise` | `manual-error` | `library-limit` |
|---|---:|---:|---:|---:|---:|
| Forms Xyce runs and the library refuses | 92 | 73 | 19 | 0 | 0 |
| Forms the manual and Xyce accept and the library refuses | 9 | 0 | 0 | 0 | 9 |
| Forms the library reads and Xyce stops on or ignores | 43 | 10 | 0 | 0 | 33 |
| Forms the library reads or refuses as Xyce does, against the manual | 18 | 0 | 0 | 18 | 0 |
| Where the manual is silent or imprecise | 33 | 0 | 33 | 0 | 0 |
| **All** | **195** | **83** | **52** | **18** | **42** |

Every row cites a library test and a solver test, except the row on Xyce's `-r` abort and the row on the forms that hang Xyce (decision 0035 item 9, checked by `tests/architecture/test_xyce_discrepancies.py`). R1 removed the solver citation from each of the other 193 rows in turn, and the checker caught every one.

The corpus: 18 families under `tests/corpus/xyce/`, a `_basic` and a `_rejects` for each of structure, elements, statements, directives, sources, transistors, controlled, lines and digital. Each has a manifest with sha256 and byte-exact round trips. All were written in this project (author xdylanm, MIT; [provenance.md](../../../provenance.md)). None is a netlist of yours (section 5.1 point 2).

## 5. Limits for your decision

Collected by A4 (item 5) and brought up to date with B2, B3, B4, B6 and R1. "Decided" means a decision record or your answer at G1 already accepted it. The gate asks whether the whole list is acceptable for the public dialect.

### 5.1 Answered at T3 (2026-12-08)

1. **The limits list as a whole** (section 5.2): acceptable for making the dialect public. **Answer:** acceptable.
2. **Your own netlists** (xm8 decision 8; section 8): the corpus is authored here. **Answer:** the netlists of the tests are acceptable; no others are added. The hands-on script stands as written.
3. **Decision 0035** becomes `accepted` with your pass. **Answer:** agreed; it is accepted, with items 1 to 11 and B6's additions to item 8.

Also: the uncovered lines added since v1 (section 3) are accepted on the lead's reading; no reachability probes are run.

### 5.2 Decided, carried into the public dialect

**`library-limit` rows (42).** Each is a form where the library is stricter or less complete than Xyce, recorded and tested.

| Group | Rows | What it is | Source |
|---|---:|---|---|
| Strictness exceptions | 4 | A bare `AC`, a bare parameter name as a gain, a braced formula over a `+` line, U's `IC=` comma first on a `+` line; now listed in architecture §19 decision 21 | Decisions 0027, 0032, 0034; 0035 item 8 |
| Excluded Y types | 4 | Deprecated digital, power grid, YPDE and YEXT raise `UnsupportedConstruct`. The 34 undocumented types and YNEURONPOP have no row (no manual text); the list is not provably closed | Decision 0034 items 9 to 12 |
| Depth of a bare expression | 1 | More than three parentheses deep is refused, with a hint to write it in braces | Decision 0035 item 6 (B2) |
| Lists and node counts by model level | 5 | Union parameter lists; transistor nodes by LEVEL (warned: `NODE_COUNT_MISMATCH`); a model named as a node; a U node naming a DIG model; a Q on a LEVEL the levels table does not know | Decisions 0031, 0034; 0035 item 6 (B2) |
| Model values and ranges | 8 | DEC/OCT counts, PWL `R=`, `LEVEL=2`/`0`, LTRA contents, the MEMRISTOR level, LUMPS/TD/RLOAD, LIN without TSTONEFILE, model parameter names: not checked | Decisions 0030 to 0034 |
| Braced values | 1 | Inside `{}` and `'…'` the library reads no number, so `{1µ}` and `{1kfoo}` load and Xyce stops | Architecture §8; B3 |
| Directive bodies kept as text | 5 | `.save v(2)`, `_CONT`, the measure mode (warned), `.LIN` against the analysis, `.PRINT` outputs (warned) | Decisions 0028, 0029 |
| Files never read | 2 | A missing file; YLIN's nodes against its Touchstone file | §7.8; decision 0033 |
| Facts across lines or instances | 5 | `.LIN` port numbering, model-bin selection, `.PREPROCESS REMOVEUNUSED` (now in §7.8), `.STEP` of a device with no default, a swept parameter in U `IC=` | Decisions 0028, 0031, 0033, 0034 |
| Expression reads and instance paths | 6 | `.FUNC` body reads (now in §7.8), `V()`/`I()` where Xyce forbids them, `X1:Vq` (now in §7.8), `V(X1:p)`, `I()` of an element whose current Xyce does not read, device accessors; three are warned | Decisions 0027, 0032 |
| T and O in `.AC` | 1 | Read as a through-connection, with no diagnostic | Decision 0033 |

**`manual-error` rows (18).** Closed by decision 0029: where the manual and the binary disagree, the library follows the binary. Lexical (3): `//` and `$`, `[s]`, `µ`. Statements (6): a port is required on `.SUBCKT`, no comma in `PARAMS:`, a one-field `.LIB` opens a block, the `.DATA` name, the first repeated `.PARAM` wins (silently, on a default run), two `.OPTIONS OUTPUT` lines. Devices (9): a positional PAT repeat count, a bare `TNODEOUT`, MEXTRAM 504/505, TABLE with no pair, POLY with no coefficient, O's model required, O's `IC=`, `NOSTEPLIMIT`, T/F as a logical value.

**Other limits.**

| Limit | Source |
|---|---|
| Xyce's reading flags `-hspice-ext` and `-redefined_params` are not modelled; the library reads as a run with no flags does | Architecture §7.8 (your choice at B6); decision 0035 item 8 |
| The device oracles and the device, line, controlled and behavioural edit properties do not run on xyce; the broad oracle, an xyce element oracle and the edit and topology properties do | G1 question 9 (b); decision 0035 item 10 (B4) |
| Directive numbers with trailing letters are refused; Xyce stops on most of them too, but runs a later `.DATA` row and the `.PREPROCESS ADDRESISTORS` value (`imprecise`) | Decision 0035 item 6 (B2) |
| Nested braces are refused outside TABLE and B (`manual`) | Decision 0035 item 6 (B2) |
| Validation covers XyceNF 7.10 on Windows only; CI runs no solver | Decision 0011; xm8 decision 9 |
| Forms that may hang Xyce (odd `.IC` pairs, `.INITCOND` with no arguments, a bare `.PRINT`, `POLY({1})` and `POLY(k)`) are never run; the YMIL corpus test accepts Xyce's occasional crash | X-M7 R1; decision 0034 item 10 |
| Eleven directives are untyped (`UnknownDirective`); `.MEAS` and `.PRINT` bodies are text | Decisions 0028, 0029 |
| Included files and `.LIB` contents are not read; a node path into an instance stays its own net | §7.8 |
| The library-files later candidate of §21 would also cover xyce `.LIB` definition blocks (after 1.0) | §21 |
| The 12 xyce lookaround terminals are not collision-checked by strict mode; they are reviewed by hand and pinned, with a test that the README's table names exactly them | Decision 0021 item 7; B5 |
| Set aside at G1 and R1: A1.4, A1.14, A1.19's A/N reason, A1.21, A2.3.4, A4.8 | xm8-tasks section 5.1 |
| Until C1: the hidden dialect cannot be pickled, and the examples do not offer `--dialect xyce` | Decision 0026 item 4; C1, C2 |

## 6. The public API additions

Decision 0024 item 11 makes each a best-effort addition. Each is empty, `None` or never produced on ngspice and LTspice (A3 checked 650 ngspice and LTspice loads). The full list, with its origin by milestone, is [xyce-plan.md](./xyce-plan.md) section 8.2, ticked at C4 and copied into the CHANGELOG at C3. In outline:

- **New nodes and union members:** `IndentedLine`, `PreprocessDirective`, `FuncStatement`, `GlobalParamStatement`, `LibCall`, `DataTable`, `PrintDirective`, `PortSource`, and xyce's digital and Y-device nodes. `IcDirective` and `NodesetDirective` may stand in a body.
- **New fields:** `ParamStatement.functions`, `MutualCoupling.model`, `value_keyword_span` on R, C and L, the X-M2 directive fields, and `ParseResult.indented_comments` (G1 question 5, B7).
- **New `Literal` values and `DiagnosticCode` members:** the 13 xyce codes are now listed in architecture §17.
- **Decided at G1:**
  - `Scope.functions` becomes public, and `scope_functions` goes (question 2);
  - the nine union classes are exported from `netlistmod` and `netlistmod.model` at C1 (question 3);
  - `Scope.designator_hint` was renamed to `_designator_hint` in B2 (question 4);
  - `Scope._replace_ground`, `Scope._data`, `Index.sweep_targets`, `Index.condition_nodes`, `Index.model_bins`, `step_quantity`, `model_set`, `model_binning`, `model_type_outcome`, `xyce_levels` and `xyce_values` stay internal (question 2).
- **Release note for 1.0's nodes:** the seven node classes already exported since 1.0.0 get their note in the same CHANGELOG section.
- **Unchanged:** the signature snapshot's ngspice and LTspice entries. Xyce topology digests are added at C1 (question 15).

## 7. Gate checklist

Section 1's exit in [xm8-tasks.md](./xm8-tasks.md).

| Gate item | Evidence | State |
|---|---|---|
| Every audit finding is fixed with a test, recorded as a limit, or set aside with your agreement | xm8-tasks section 5.1 and the log; R1's completeness check | Met |
| Every construct has a spec entry and tests; every `observed` entry says why | Section 4; `tests/architecture/test_spec_coverage.py` | Met |
| Every discrepancy row is categorised and cites its tests | Section 4; `test_xyce_discrepancies.py` | Met |
| Round trip is byte-exact across the xyce corpus; edits change only their own lines | `tests/grammar/xyce/test_xyce_corpus.py`, `test_corpus_manifests.py`, `tests/edits/test_xyce_edit_properties.py`; T1 | Met |
| Property tests and an oracle run on xyce | B4; G1 question 9 (b) | Met (scope as decided) |
| ngspice and LTspice are unchanged | Signature snapshot; R1's collection diff and probes; T1 | Met |
| The full run with ngspice, LTspice and Xyce passes from a clean clone | Section 2 | Met (T1) |
| You have used the library on your own Xyce netlists | Section 5.1 point 2 | Met (the test netlists accepted in its place) |
| Remaining limits are documented and acceptable | Section 5 | Met (T3) |
| `Dialect.XYCE` is public and documented; the compatibility test passes with the accepted exports; CI is green | Stage 3 (C1 to C4) | Met |

## 8. Suggested hands-on script

This takes about an hour. Use copies of your netlists, under version control: Xyce decks with transistors, behavioural sources, subcircuits and `.PARAM`/`.FUNC`, and any `.DATA`, `.STEP` or Y devices you use. The corpus families above are the authored stand-ins.

While the dialect is hidden, it is reached as `netlistmod.dialects._XYCE`. The examples' `--dialect xyce` arrives at C1 and C2. Run the snippets from the repository root with `uv run --env-file .env python`.

1. **Load each netlist** and look at what it holds:
   ```python
   from netlistmod import Netlist
   from netlistmod.dialects import _XYCE

   n = Netlist.load("my_deck.cir", dialect=_XYCE)
   print(n.diagnostics)
   print(n.elements(), n.nets())
   print(n.connections("Q1"))
   ```
   A refusal is the most useful finding: note whether the message says what to do. The hints are new in X-M8 (`$`, `//`, `µ`, a bare expression in braces).
2. **Check an unedited save** gives the same bytes: `n.save("copy.cir")`, then compare the two files. Check that the nets and connections match the schematic.
3. **Edit a transistor or a model:** `set_model`, `set_param` (an area), `set_model_param` (a `BF`), then `save()` and read the `git diff`.
4. **Edit a behavioural circuit or a parameter:** `set_expression` on a B `V=` or an E `VALUE=`; set a `.PARAM`; read `n.expression_reads("B1")` before and after.
5. **Try to break it:** give `set_model` a model that does not exist, or change a controlling source. Each should refuse and write nothing.
6. **Run the saved file in Xyce** and compare with the original:
   ```powershell
   & $env:XYCE_EXE copy.cir
   ```
7. **Note anything awkward or wrong,** for section 5.1 points 1 and 2. A finding goes back to stage 2 before the dialect is made public.
