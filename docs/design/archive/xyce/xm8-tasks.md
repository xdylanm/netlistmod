# X-M8 task list — xyce completeness audit and review

> **Status:** COMPLETE (2026-12-08; [PR 42](https://github.com/xdylanm/netlistmod/pull/42))
> **Follows:** [X-M7](./xm7-tasks.md) (merged as #41) and decisions [0026](../../../decisions/0026-the-xyce-dialect.md) to [0034](../../../decisions/0034-xyce-digital-devices-and-exclusions.md). Plan: [xyce-plan.md](./xyce-plan.md) sections 8 and 8.2. Modelled on [M18](../phase-2/m18-tasks.md) (the audit) and [M19](../phase-2/m19-tasks.md) (the review package). Governed by [architecture.md](../../../architecture.md) (§2, §6.4, §6.7, §9.2, §9.3, §10, §11, §12, §17, §18) and the 1.0 contract of [decision 0024](../../../decisions/0024-the-1-0-public-api.md).

## 1. Scope

X-M8 adds no construct. It checks the hidden xyce dialect against the plan and the architecture, fixes what the check finds, gathers the evidence for a review, and, once the maintainer passes that review, makes the dialect public (decision 0026 item 4). As in M18 and M19, most of the work is reading, and the fixes are not known until the audits report, so the list runs in stages with gates (section 3).

- **In (plan X-M8: "as M18 and M19"):**
  - **Value specifications (§6.4):** the manual's ranges against the grammar, and every construct of plan sections 3 to 5 read, refused or excluded, with its reason.
  - **Architecture checks:** no device key `planned`; every `UnsupportedConstruct` path justified; the plan's section 8.1 sites all closed; the xyce lookaround terminals reviewed (as M18 decision 8); no per-dialect table missing an xyce entry.
  - **Evidence:** spec coverage (every construct with tests; each `observed` entry saying why the manual does not decide); the 190 `discrepancies.md` rows against their tests and categories (decision 0029); the corpus families with manifests and provenance; the property tests and the Hypothesis oracle, which do not run on xyce today.
  - **The public API (section 8.2):** each best-effort addition of X-M0 to X-M7 checked against the code; each internal name made public or kept internal; the held `errors.md` paragraphs and `edit/api.py` docstrings; the "two constructs" and "v1" wording.
  - **The review package:** `docs/design/xyce-review.md`, with the evidence, the remaining limits, and a hands-on script for the maintainer's own Xyce netlists.
  - **Going public** (after the review): `Dialect.XYCE`, `_XYCE` an alias for it, the guard tests removed, the user documents describing xyce, and the release notes in the CHANGELOG.
- **Not in X-M8:**
  - new constructs, and the 58 excluded Y types, which stay `UnsupportedConstruct` (decision 0034);
  - ngspice and LTspice behaviour, except a defect the audits find there, which is triaged at G1;
  - a release, which the maintainer decides apart from the milestone.

**Exit:** every audit finding is fixed with a test, recorded as a limit, or set aside with the maintainer's agreement; the maintainer has passed the review package; `Dialect.XYCE` is public and documented; the signature snapshot's ngspice and LTspice entries are unchanged, and the compatibility test passes with the exports G1 accepts; the full run with ngspice, LTspice and Xyce passes from a clean clone, and CI is green.

## 2. Decisions

Decisions 1 to 4 set how the milestone runs and are the lead's, as in X-M7, M18 and M19. Decisions 5 to 9 are **proposed** for the maintainer, each with a recommendation; the maintainer may decide them now or at G1.

1. **Roles.** The lead owns this document, writes the briefs, reviews every report and diff, runs the checks and commits. Reviewers (stage 1, R1) read and run read-only checks, with scratch probes on the solvers outside the repository. Developers (stage 2, stage 3) change only the files their brief names, add tests first or with each change, and do not commit. One commit per completed task.
2. **Report format.** As M18 decision 3: a one-line verdict (`complete`, `complete with findings` or `blocked`), then a table of item, evidence (file:line, test, probe), verdict (`ok`, `gap`, `stale`, `defect`, `question`) and proposed action (`fix in X-M8`, `document as a limit`, `set aside`).
3. **Provenance** as decision 0026 items 2 and 3: Xyce source and headers are never read; the manuals are paraphrased and cited by section and page; nothing Xyce produces is committed.
4. **Source changes.** Unlike M19, X-M8 changes `src/`: going public does (`dialects.py`), and so may the fixes. Each `defect` a reviewer finds gets a reproducer in section 5.1 and is triaged at G1: fixed in X-M8 (with a decision record if it changes behaviour) or recorded as a limit. ngspice and LTspice change only by such a triage.
5. **(For the maintainer) When the dialect goes public.** Decision 0026 item 4: "only after the X-M8 review".
   - (a) **recommended:** one pull request. Stages 1 and 2 and R1 run with the dialect hidden; the review package goes to the maintainer at gate G3; only after the maintainer passes it does stage 3 make `XYCE` public, on the same branch, before READY FOR REVIEW. One record, one merge, and `main` never holds a reviewed but hidden dialect.
   - (b) two pull requests: X-M8 (audit, fixes, package) merges with the dialect hidden; X-M8.1 makes it public. Smaller diffs, but a release between them would ship the audited dialect still hidden.
6. **(For the maintainer) The internal names of section 8.2** (`Scope._functions`, `Scope._replace_ground`, `Scope._data`, `Index.sweep_targets`, `Index.condition_nodes`, `Index.model_bins`, `step_quantity`, `model_set`, `model_binning`, `model_type_outcome`, `xyce_levels`, `xyce_values`, `indented_comments`). **Recommended:** A3 tabulates each with its readers and a proposal, and the maintainer decides them at G1. The default is to keep a name internal unless a user reading or editing an xyce netlist needs it; a name made public is a best-effort addition (decision 0024 item 11).
7. **(For the maintainer) A decision record.** **Recommended:** one record, `0035`, written in stage 2 and accepted with the review: `XYCE` a member, `_XYCE` its alias, the guards removed (decision 0026 item 4); the names of decision 6; the amendments of architecture §6.7 and §17 and decision 0021 item 11 that decision 0034's Consequences hold for X-M8 (the exclusions are no longer "two constructs of v1"); and any normative change G1 accepts.
8. **(For the maintainer) Corpus origin.** Every xyce corpus file was written in this project; none is a Xyce netlist of the maintainer's. **Recommended:** as M18 decision 13, accept the authored files for each device group, with A2 listing the groups and any form no file holds; the maintainer may supply real netlists for the hands-on script instead (G3). The manual's examples are not copied (§11.3 rule 4).
9. **(For the maintainer) The evidence.** **Recommended:** as M19 decision 10, the final run is on Windows with Python 3.14, ngspice 47, LTspice 26.1.1 and XyceNF 7.10, with all three solvers required, from a clean clone of the commit under review. CI covers Linux and Python 3.13 without solvers (decision 0011).

## 3. Stages and gates

1. **Stage 0 — set-up** (lead): the branch, the baseline run (section 4, T0), the stage 1 briefs.
2. **Stage 1 — audits** (A1 to A4, read-only, in parallel). Nothing in the repository changes.
3. **G1 —** the lead checks each finding (each `gap` and `defect` by reproduction, a sample of `ok` rows by spot check), writes section 5.1, and turns the stage 2 list into tasks. Findings that change behaviour, the plan or a decision go to the maintainer, with decisions 5 to 9 if still open.
4. **Stage 2 — fixes** (B tasks, from G1). Developers run in parallel only on disjoint files; grammar and rule changes run one after another. Each is accepted at G2 (the diff, its tests, the fast checks) or sent back with numbered changes.
5. **R1 —** an independent review of stages 1 and 2; findings are fixed or recorded.
6. **G3 — the review package:** the clean-clone run with three solvers, `docs/design/xyce-review.md`, then the maintainer's review. Stage 3 starts only when the maintainer passes it.
7. **Stage 3 — going public** (C tasks).
8. **The pull request,** READY FOR REVIEW, after a final full run.

## 4. Tasks

Every task that changes a file ends with the checks green, run as `uv run --env-file .env python -m <tool>`: `ruff check`, `ruff format --check`, `mypy` (the package, and `--strict` on the named tests and the usage examples), `lint-imports`, `pre-commit run --all-files`, and the tests the task names. Nothing is resolved silently (§15, §21).

### Stage 0

- [x] **T0 — Branch, baseline and briefs.** Branch `xm8-audit-review` from `11f911e`; the stage 1 briefs. The baseline is X-M7's full run (section 4.1): `src/` and `tests/` are unchanged between the tree it ran on and `11f911e` (the maintainer, 2026-12-07).

### Stage 1 — audits (read-only, in parallel)

- [x] **A1 — Grammar completeness and value specifications.**
  1. Each device, statement and structure row of plan sections 3 to 5 against the grammar: read, refused (with its spec entry) or excluded; the closed dot-command list (decision 0028) against [xyce-ref] §2.1.
  2. Value slots and numbers against the manual (`numbers.md`, the `XY-NUM` and `XY-VAL` entries): scale factors, bare expressions (X-D5), comma lists, logical values, paths, `{}` and `'…'`.
  3. The `UnsupportedConstruct` paths in `src/` that an xyce load reaches, each with its reason; the `ParseError` hints for unlisted Y types.
  4. The section 8.1 sites: each closed, or marked "not reached" with its reason.
  5. The xyce lookaround terminals of `UNCHECKED_TERMINALS` (`tests/architecture/test_contracts.py`), reviewed as M18 decision 8, with a table for `docs/grammars/xyce/README.md`.
  6. Per-dialect tables: every table keyed by dialect has an xyce entry or a stated default (architecture §9.3 step 1).
- [x] **A2 — Evidence and spec coverage.**
  1. The 80 xyce spec entries (74 `validated`, 6 `observed`): each with tests that exist and run; each `observed` entry saying why the manual does not decide; `validated_on` and citations.
  2. The 190 `discrepancies.md` rows: each cited test exists and asserts what the row says; categories by decision 0029; no row contradicted by a later milestone's probes; counts in the README.
  3. The 18 corpus families: manifests, sha256, byte-exact round trip, `.gitattributes`, CRLF twins; each device group of plan section 3 with an accept file and a reject file; per-file provenance (decision 8).
  4. The property tests and the Hypothesis oracle (`tests/grammar/test_broad_oracle.py`, `tests/grammar/ngspice/test_element_oracle.py`, the `tests/edits/*_properties.py` files): none runs on xyce; what extending them would take, by test.
  5. The solver tests: each spec entry and row cited by a solver test that runs with `--require-solver xyce`; the known hangs (`.INITCOND` without arguments, the POLY forms) handled as such.
- [x] **A3 — The public API and section 8.2.**
  1. Each item of section 8.2 against the code: the name exists, is exported where it says, and is harmless on ngspice and LTspice (empty or `None`); the signature snapshot and the compatibility test.
  2. The internal names of decision 6: their readers inside and outside the package, and a proposal for each.
  3. The held `docs/usage/errors.md` paragraphs and the `edit/api.py` docstrings: still true against the code, with their final text.
  4. The "two constructs" and "v1" wording (section 8.2, X-M7 item) and every "hidden until X-M8" comment, docstring and test: the list stage 3 changes.
  5. What making `XYCE` a member touches: `dialects.py` (the class body order, `from_name`, pickling), the registry, `test_hidden_dialects.py`, `test_contracts.py`, the grammar README's hidden-phase paragraph, the examples' `--dialect` choices.
- [x] **A4 — Documents and records, read as a new xyce user.**
  1. The README, `docs/usage/` and the examples: what an xyce user needs that is missing (each element and its designator form, the edits, the diagnostics), held for stage 3.
  2. `docs/grammars/xyce/` (README, devices, names, numbers, scoping, discrepancies): consistent with each other and the code.
  3. Architecture §§4, 6.7, 9.2, 9.3, 12, 17; `testing.md`; `provenance.md`; `AGENTS.md`; decisions 0026 to 0034: against the code, for wording written during the hidden phase.
  4. The CHANGELOG: it has no `Unreleased` section since 1.0.0; what the xyce entry needs (from section 8.2).
  5. The limits that remain: the `library-limit` and `manual-error` rows, the documented gaps of each task list, open questions in architecture §21; each with its state. This list becomes the package's limits section.

### G1

- [x] **G1 — Findings and decisions.** Section 5.1; the maintainer's decisions; the stage 2 tasks.

### Stage 2 — fixes (from G1)

- [x] **B1 — Decision record** [0035](../../../decisions/0035-xyce-public-dialect.md) (decision 7), `proposed` until the X-M8 review.
- [x] **B2 to B6 —** as section 5.1 "Stage 2, as proposed" (log, section 5.2).
- [x] **B7 — R1's fixes** (section 5.2, 2026-12-08): `ParseResult.indented_comments` (question 5); the depth, `µ` and `$` hints; a solver docstring; architecture §6.3 rule 10, §6.4 and §19 decision 21 (decision 0035 item 8), reviewed with the maintainer.

### R1

- [x] **R1 — Independent review** of stages 1 and 2 (findings R1.1 to R1.8, section 5.2).

### G3 — the review package

- [x] **T1 — Clean-clone run** with ngspice, LTspice and Xyce required (decision 9).
- [x] **T2 — [`docs/design/xyce-review.md`](./xyce-review.md):** the coverage report; spec and row totals by status and category, linked to the generated tables (as M19 decision 8); the gate checklist with its evidence; the remaining limits (A4.5) for the maintainer's decision; the API additions (section 8.2) with decision 6's outcome; a hands-on script for the maintainer's own Xyce netlists, reading and editing them.
- [x] **T3 — The maintainer's review.** Passed, or findings that return to stage 2.

### Stage 3 — going public (after T3)

- [x] **C1 — `Dialect.XYCE`:** the member, `_XYCE` its alias, the guard tests removed, `from_name` and the examples, the signature snapshot (decision 0026 item 4).
- [x] **C2 — Documents:** the hidden-phase wording of architecture §4, §6.5 and §9.1 to §9.3 (decision 0035 item 8; R1.2); the usage guides, the held `errors.md` paragraphs, the `edit/api.py` docstrings, the README, the grammar README's hidden-phase text, the "v1" wording (A3.4, A4.1).
- [x] **C3 — The CHANGELOG:** an `Unreleased` section with the xyce dialect and the additions of section 8.2 as release notes; no version change (the release is the maintainer's).
- [x] **C4 — Final run** with the three solvers; the plan's section 8.2 ticked; the pull request, READY FOR REVIEW.

### 4.1 Starting point (2026-12-07, `11f911e`, `main`)

- **Version:** `1.0.0`, released; tags `v1.0.0`, `v0.10.0`, `v0.9.0`. The CHANGELOG's top entry is `1.0.0`.
- **Decisions:** 0001 to 0034, all accepted.
- **xyce:** hidden (`netlistmod.dialects._XYCE`). 80 spec entries (74 `validated`, 6 `observed`, none `documented`); 190 `discrepancies.md` rows; 18 corpus families (a `_basic` and a `_rejects` for each of structure, elements, statements, directives, sources, transistors, controlled, lines and digital); in `xyce-devices.json` no key `planned` and 58 `excluded`.
- **Property tests on xyce:** one Hypothesis property test runs on it (`tests/edits/test_xyce_edits.py`, `test_allowed_edits_keep_everything_else`); no dialect-parametrised property test or oracle does (corrected at G1, A2 4.1).
- **Last full run** (X-M7, 2026-12-07): the solver tests with three solvers required, 5254 passed; the other tests 13443 passed, 2 skipped, coverage 99.30%.

## 5. Findings and log

### 5.1 G1 findings and decisions

Four reports (A1: 356 probes, 300 of them also run on XyceNF 7.10; A2: the full xyce solver set, 2422 passed, and 48 rows read against their tests; A3: 650 ngspice and LTspice loads, 70 diagnostic and 75 edit cases on xyce; A4: the documents). Scratchpads `xm8-a1` to `xm8-a4`; the lead's reproductions in `xm8-g1`. Point numbers are A*n*.*m*, the report and its row.

**Confirmed by the lead** (reproduced 2026-12-07): A1.7 (`.tran 1nfoo 1u` refused, Xyce runs it; *corrected at B2: a full run stops, see section 5.2*), A1.8 (`R1 n 0 {1k+{b}}` refused, Xyce runs it), A1.9 (a bare expression four parentheses deep refused, Xyce runs it), A1.6 (`.model qm NPN level=10` and a Q on it load without a finding, Xyce stops), A1.19 (`YDL_PARAM_KW` printed in an "Expected:" list), A4.1 (`V(X1:a)` is an `UNRESOLVED_NODE` warning and `V(X1:m)` a `NODE_INTO_INSTANCE` warning, not the "info" `names.md` says), A3.1.6 (the nine classes are not in `netlistmod.__all__`), A3.1.18 (`Scope.designator_hint` is public), A2.4.2 (each `test_xyce_*` module under `tests/edits` and `tests/document` is collected as `[ngspice]` and `[ltspice]`), A4.24 (`docs/provenance.md` names no xyce family), A2.4.3 and A3.5 (`test_broad_oracle.py:180` parametrises over `list(Dialect)`).

**Found sound:** every device and statement row of the plan read, refused or excluded as Xyce does (A1.1, A1.4, A1.5, A1.12); no collision among the 12 unchecked terminals (A1.18); every dialect-keyed table has an xyce entry (A1.20); every spec and row citation collected, and the sampled rows assert what they say (A2.1, A2.2, A2.5); the corpus manifests, hashes and attributes (A2.3.1); the additions of section 8.2 empty, `None` or unreached on ngspice and LTspice (A3.1); the held `errors.md` paragraphs and `edit/api.py` texts still true, but for A3.3.2.

#### Questions for the maintainer

Each has a recommendation; "as recommended" answers all of them.

1. **When the dialect goes public** (decision 5). Recommend (a), one pull request, stage 3 after the review.
2. **The internal names** (decision 6; A3's table). Recommend: `Scope._functions` becomes the public property `Scope.functions` (beside `params`, `models` and `subckts`; it needs `FunctionDefinition` exported), and `scope_functions` goes; every other name stays internal. `model.xyce_levels` and `model.xyce_values` are internal submodules (decision 0024 item 1) and leave the release notes.
3. **The nine classes in the public unions but not exported** (A3.1.6): `PortSource`, `DataTable`, `LibCall`, `GlobalParamStatement`, `FuncStatement`, `PrintDirective`, `IndentedLine`, `PreprocessDirective`, `FunctionDefinition`. A user cannot match them with `isinstance` from a public import. Recommend: export all nine from `netlistmod` and `netlistmod.model` at C1, as best-effort additions.
4. **`Scope.designator_hint`** (A3.1.18), public by name only, read only inside the package and in no release yet. Recommend: rename it `_designator_hint` in stage 2.
5. **`_IndentedParseResult`** (A3.1.19), the `ParseResult` subclass an xyce parse returns (`type(r) is ParseResult` is false on xyce only). Recommend: keep it internal and say in the usage guide that an xyce parse result may be a subclass; *alternative:* a defaulted public field `ParseResult.indented_comments`.
6. **A decision record** (decision 7). Recommend: 0035, also carrying the amendments decision 0027 made but the architecture never received (§6.3 rule 10 and §19 decision 21, A4.14) and an xyce paragraph in §6.4.
7. **Corpus origin** (decision 8; A2.3.7). Recommend: the authored files, with family-level provenance as for ngspice and LTspice.
8. **The evidence** (decision 9). Recommend as written.
9. **Property tests on xyce** (A2.4; A2's estimates). (a) the minimum: the broad oracle gets an xyce branch, the usage-docs tests a per-dialect expectation, the duplicate runs go (about half a day); (b) **recommended:** (a) plus an xyce element oracle and the edit and topology properties on xyce (about 2.5 days), since those test round-trip and minimal diffs (P3); the device oracles and the device, line, controlled and behavioural edit properties become a limit; (c) full parity (5 to 6 days).
10. **Directive numbers with trailing letters** (A1.7): `.tran 1nfoo 1u`, `.dc … 0.1foo`, `.ic v(n)=1foo`, `.step … 1kfoo`, `.data` values and the like run in Xyce (*corrected at B2: under `-norun` only; a full run stops on all but two forms, section 5.2*), and the library refuses them, with no row; `numbers.md` says Xyce refuses them too, and the `.DATA` message says "is not a number Xyce reads". Recommend: keep the refusal (P5), add the `refuses/runs` rows, correct `numbers.md`, reword the message.
11. **Nested braces and four-deep parentheses** (A1.8, A1.9): both refused, Xyce runs both. Recommend: keep the refusals; a `manual` row for nested braces (as row 113 for TABLE) and a `library-limit` row for the depth, with a line in `numbers.md` and a hint "write it in braces".
12. **A Q on an unknown LEVEL** (A1.6): loads silently, Xyce stops. Recommend: a `reads/stops` `library-limit` row (the levels table names the levels the library knows); no new diagnostic.
13. **The "Expected:" lists on xyce** (A1.19, X-M7 R1 nit 7): ngspice meanings for `P_NAME`, `U_NAME` and `CONTROL_KW`, and 26 terminals printed raw. Recommend: fix in X-M8 (the xyce entries of `_DIALECT_TERMINAL_NAMES`), with hints for `$`, `//` and `µ` (A4.12), which ngspice users will meet.
14. **The usage examples with `--dialect xyce`** (A4.30, A3.5): `edit_and_simulate.py` would run Xyce with LTspice's command line. Recommend: `read_only_demo.py` offers xyce (no solver); `edit_and_simulate.py` keeps ngspice and LTspice, with Xyce support a later candidate; *alternative:* add Xyce to it (`XYCE_EXE`, Xyce's command line and raw file).
15. **xyce in the signature snapshot** (A3.1.20). Recommend: add xyce topology digests at C1 (`_MODES[Dialect.XYCE]`); the exit criterion is reworded (section 1).
16. **The messages "out of scope for v1"** on the ngspice digital U and LTspice `.machine` (A3.4). Recommend: keep them (a message change for no gain); only docs and docstrings change.
17. **The hidden-dialect helper** (`_hidden_member`, A3.5). Recommend: remove it at C1; decision 0026 records the method for a later dialect.
18. **`validated_on`** (A2.1.3) records the first validation. Recommend: keep that meaning and say so in the grammar README.
19. **The Xyce clean-room rule in `AGENTS.md` and `CONTRIBUTING.md`** (A4.26), today only in §12 and decision 0026. Recommend: add it to both.
20. **Checker hardening** (A2.1.4, A2.2.8): a spec's solver test must be the dialect's, an `observed` entry needs a `validation_note`, and a row cites a library test and a solver test (rows 250 and 251 exempt). Recommend: yes, in stage 2.

#### The maintainer's answers (2026-12-07)

Answered: 1, 2, 3, 6 (the maintainer reviews record 0035 once written), 7 (author xdylanm, license MIT, as the manifests already say), 9 (b), 10, 11, 12, 13, 19 and 20 as recommended; 14 **otherwise:** Xyce is added to both `read_only_demo.py` and `edit_and_simulate.py`. The architecture changes (B1, B6, C2) are reviewed with the maintainer one by one. Then 4, 8 and 15 to 18 as recommended; 5 **otherwise:** the alternative, a defaulted public field `ParseResult.indented_comments` (empty on ngspice and LTspice) in place of the subclass `_IndentedParseResult`, a best-effort addition in record 0035 and the release notes. Also: the work of 14 is accepted (Xyce discovery, its command line and a raw reader inside `edit_and_simulate.py`); the node classes exported since 1.0.0 get their release note with X-M8, and no release is planned before it.

#### Stage 2, as proposed

Subject to the answers above; grammar and rule changes one after another, the rest in parallel on disjoint files.

- **B1 — Decision record 0035** (questions 1 to 6, 10 to 13, 16): going public, the names, the exports, the 0027 amendments, §6.4, and the amendments of §6.7, §17 and decision 0021 item 11 that decision 0034 left for X-M8 (the texts change at C2).
- **B2 — Grammar, messages and rows** (questions 10 to 13): the rows of A1.6 to A1.9 and their tests; the `.DATA` message; the "Expected:" names and the `$`, `//` and `µ` hints; the `continuation_line` wording (A1.13); the `designator_hint` rename (question 4).
- **B3 — Evidence** (question 20): a `reads/stops` `library-limit` row for a braced value Xyce stops on (`R1 n 0 {1µ}`, `.param p={2µ}`, `{1kfoo}`; the library does not check inside braces, architecture §8; the maintainer, 2026-12-07); a library-side test for row 202 (A2.2.3); row 115's never-run note (A2.2.4); H and I rejects (A2.3.5); a `statements_basic` CRLF twin (A2.3.2); the include fragments round-tripped inside wrappers, or a limit (A2.3.3); stale spec notes `XY-NUM-001` and `XY-LIB-001` (A2.1.5); the checker hardening.
- **B4 — Tests on xyce** (question 9): the duplicate runs (A2.4.2); the broad oracle and the usage-docs tests (A2.4.3); the element oracle and the edit and topology properties (A2.4 plan).
- **B5 — The xyce grammar docs:** `names.md` (A4.1, A4.9 an N9 row for the U designator, A4.10), `numbers.md` (A4.2, A4.3, A1.11), `scoping.md` (A4.4), `devices.md` (A4.9), the README's discrepancy summary with counts by section and category (A4.5, A2.2.7), its internal-classes paragraph (A4.7), its lookaround table from A1's draft with the checked terminals apart (A1.17, A4.6), `validated_on` (question 18); the plan's stale lines (A1.2, A1.3, A1.16, A4.28, and section 8.2's wording, A3.1.6, A3.1.7, A3.1.13, A3.1.16).
- **B6 — Architecture and records:** §4's layout (A4.13), §7.8's limits (A4.17), §10.3's Xyce discovery and harness (A4.19), §17's list of the 13 xyce codes (A4.21), §21 or a documented limit for `-hspice-ext` and `-redefined_params` (A4.22); `testing.md` (A4.23); `provenance.md`'s xyce families, an Xyce evidence policy and a test that every corpus family has a row (A4.24); `CONTRIBUTING.md` (A4.25) and question 19.

**Stage 3 additions** (from A3 and A4, beside C1 to C3): the exports (question 3) and `Scope.functions` (question 2); A3.3.2's corrected `.FUNC` sentence; A3.3.3's `MODEL_TYPE_MISMATCH` paragraph for O, YTRANSLINE, YLIN, YMEMRISTOR and U; A3.3.4's `rkm` row; the `edit/api.py` texts A3.3.6 to A3.3.12; `Transistor.area`'s docstring (A3.1.14); the dialects module's stale text (A3.5.y); the usage examples (question 14); the snapshot (question 15); the guides outlined by A4 (item 1) and the CHANGELOG outline (A4 item 4, the seven node classes already exported since 1.0.0 among them, A3.1.15).

**Set aside** (no change): A1.19's optional "not an Xyce letter" reason for A and N (R1.8; the "Expected:" list stands), A1.14 (`YPDE!d1` is a `ParseError`, not `UnsupportedConstruct`), A1.21 (wording on forms Xyce stops on), A2.3.4 (two manifests with CRLF), A4.8 (a by-construct summary of the grammar README; stage 3 may add one), A1.4 (§2.1.7 of [xyce-ref] is never cited; by its place between `.END` and `.FFT`, presumably `.ENDS`, which the grammar reads; to confirm in the manual).

**For the review package** (G3): A4's limits list (item 5: 39 `library-limit` rows in nine groups, 18 `manual-error` rows, the other limits O1 to O9), with the rows question 10 to 12 add.

### 5.2 Log

- 2026-12-07: task list written; X-M7 merged as #41.
- 2026-12-07: the maintainer: X-M7's full run stands as the baseline (T0); stage 1 started, A1 to A4 in parallel.
- 2026-12-07: stage 1 done: A1 (356 probes), A2, A3 and A4 complete with findings; the lead reproduced the gaps and defects (section 5.1, `scratchpad/xm8-g1`) and corrected section 1's exit and section 4.1. G1 questions 1 to 20 for the maintainer.
- 2026-12-07: the maintainer answered 1, 2, 3, 6, 7, 9 to 14, 19 and 20 (14 otherwise: Xyce in both examples); 4, 5, 8 and 15 to 18 wait for a confirmation.
- 2026-12-07: the maintainer answered the rest: 4, 8 and 15 to 18 as recommended, 5 otherwise (a public field `ParseResult.indented_comments`). G1 closed.
- 2026-12-07: B1 done: [decision 0035](../../../decisions/0035-xyce-public-dialect.md), `proposed` (items 1 to 11), reviewed by the maintainer. Left to later tasks: the category of the directive-number rows (B2, by decision 0029) and whether Xyce's reading flags are a section 21 candidate or a section 7.8 limit (B6, with the maintainer).
- 2026-12-07: B2 (in review): A1.7 and its G1 reproduction ran Xyce with `-norun`, which checks syntax only; a full run stops on most directive numbers with trailing letters (the library agrees), and only a later `.DATA` row and the `.PREPROCESS ADDRESISTORS` value run. Decision 0035 item 6 corrected in place (still `proposed`); A1's cases rerun with full runs to find any other such case (`scratchpad/xm8-g1/full`).
- 2026-12-07: A1's 356 cases rerun with full Xyce runs beside `-norun`: 15 outcomes differ, 11 of them the trailing-letter forms above; the other 4 (a YMEMRISTOR level 2 circuit with a singular matrix, an excluded YPGBR, and `.SAMPLING` and `.EMBEDDEDSAMPLING` without outputs) are circuits that do not converge or set no output, not readings. No other finding changes.
- 2026-12-07: B2 done (decision 0035 items 4, 6 and 7): four rows (directive numbers with trailing letters, the two forms Xyce runs, `refuses/ignores; refuses/runs`, `imprecise`; nested braces outside TABLE and B, `manual`; a bare expression more than three parentheses deep, `library-limit`, with a hint to write it in braces; a Q on a LEVEL the levels table does not know, `reads/stops`, `library-limit`); the xyce names of the parser's "Expected:" lists, with a test that none prints raw; hints for `$`, `//` and `µ`; the `.DATA`, `.OPTIONS` and `continuation_line` messages; `Scope._designator_hint`. Specs `XY-NUM-001`, `XY-VAL-001`, `XY-XTR-001` and `XY-COM-001` extended. Found: a braced value with `µ` or trailing letters loads and Xyce stops; the maintainer: a row in B3.
- 2026-12-07: B3 done (decision 0035 items 8 and 9): the braced-value row (`µ` or trailing letters in braces, `reads/stops`, `library-limit`); the `µ` row's library cell, row 202's library tests and the POLY(0) row ("never run") corrected; fixtures `controlled_rejects/h_value.cir`, `sources_rejects/i_fn_before_ac.cir` and `statements_basic/subckt_crlf.cir`, and an include-fragment test; notes on `XY-NUM-001` and `XY-LIB-001`. The checkers now require a `validation_note` on every `observed` entry, a dialect's own solver tests, and library and solver citations on each xyce row (the `-r` and hang rows exempt). The maintainer: notes on ngspice's `NG-NUM-004` and `NG-TXT-001` rather than an exemption. The YMIL corpus test accepts Xyce's crash (1 run in 30), as decision 0034 item 10 records.
- 2026-12-07: B4 done (decision 0035 item 10): `tests/support/dialect_runs.py` and per-dialect conftests in `tests/edits` and `tests/document` (duplicate xyce runs removed, 1778 to 889); an xyce branch in the broad oracle; per-dialect usage-doc tests; an xyce element oracle and xyce edit and topology property tests. Full suite: 18211 passed, 2 skipped, and the YMIL failure above; 839 xyce solver tests passed.
- 2026-12-08: B5 done: `names.md` (the reach-into-instance warnings; N9, the U designator, `observed`), `numbers.md` (where numbers and bare expressions stand; B2's and B3's rows), `scoping.md` (S3: a default Xyce run uses the first `.param` silently; S8 and S13 by decision 0035 item 2), `devices.md`; the README's row counts (195: 83 `manual`, 52 `imprecise`, 18 `manual-error`, 42 `library-limit`), internal-classes paragraph, `validated_on` meaning (question 18) and lookaround tables, the unchecked terminals apart, with a new test; the plan's stale lines and section 8.2's wording. The repeated-`.PARAM` row no longer cites a warning.
- 2026-12-08: B6 done: architecture §4, §7.8 (the `.FUNC` reads, controlling sources into an instance, `.PREPROCESS REMOVEUNUSED`, Xyce's reading flags), §10.3 and §17 (14 changes, approved one by one by the maintainer, who chose the §7.8 limit for the reading flags); decision 0035 item 8 extended (`dialect_runs.py`, decision 0011's "both solvers", `NODE_INTO_INSTANCE`); `testing.md`; `provenance.md` (the xyce families, an Xyce evidence policy, a test that every corpus family has a row); `CONTRIBUTING.md` and `AGENTS.md` (question 19).
- 2026-12-08: R1 (independent review of stages 1 and 2): complete with findings. Sound: ngspice and LTspice unchanged, the checkers catch every mutation tried (193 of 193 rows), no ngspice or LTspice test lost with the duplicate runs, the docs true against the library and full Xyce runs; non-solver suite 12976 passed, 2 skipped (99.30%), 2452 xyce solver tests passed. Findings: R1.1 question 5 never assigned; R1.2 §6.3 rule 10, §6.4 and §19 decision 21 left out of B6's brief, and C2 not naming the hidden-phase sections; R1.3 the depth hint outside bare-expression slots; R1.4 the `µ` hint inside names; R1.5 the `$` hint with a contradicting reason; R1.6 a stale solver docstring; R1.7 stale task-list text; R1.8 A1.19's A/N reason. The maintainer: all as proposed (B7; R1.2's sections added to C2; R1.7 annotated; R1.8 set aside).
- 2026-12-08: B7 done: `ParseResult.indented_comments`, a defaulted public field, replaces `_IndentedParseResult` (question 5; decision 0035 item 5); the depth hint only where a bare expression is read, the `µ` hint only after a number, a `$` or `//` hint in place of the refusal's reason; the solver docstring; architecture §6.3 rule 10, §6.4 and §19 decision 21 (decision 0035 item 8), approved by the maintainer one by one. Non-solver suite 18286 passed, 2 skipped (99.28%); 2452 xyce solver tests passed.
- 2026-12-08: T1 done: a clean clone of `6a2ee71`, Windows, Python 3.14.3, ngspice 47, LTspice 26.1.1, XyceNF 7.10, all three required: 5284 solver tests passed; the others 13004 passed, 2 skipped, coverage 99.30%; ruff, mypy, lint-imports and pre-commit clean; the clone left clean. T2 done: [xyce-review.md](./xyce-review.md), for the maintainer's review (T3).
- 2026-12-08: T3 passed: the limits of the package's section 5.2 acceptable; the test netlists accepted, no others added; decision 0035 accepted; the uncovered lines added since v1 accepted on the lead's reading, without reachability probes. Stage 3 starts.
- 2026-12-08: C1 done: `Dialect.XYCE` the third member, `_XYCE` its alias, `_hidden_member` and `test_hidden_dialects.py` removed (its behaviour tests moved to `tests/test_xyce_dialect.py`), `Scope.functions` in place of `scope_functions`, the nine classes exported, 41 xyce digests in the signature snapshot (ngspice and LTspice entries unchanged); the spec citations of the moved tests updated. Full run with the solvers: 18458 passed, 2 skipped, 99.30%. For C2: the usage examples now offer `--dialect xyce` but would run LTspice for it (decision 0035 item 10); the remaining hidden-phase texts listed by the developer.
- 2026-12-08: C2 done: the architecture changes 18 to 27 (§4, §6.1, §6.5, §6.7, §9.1 heading and xyce row, §9.2, §9.3 step 1, §17), approved by the maintainer; the grammar README, scoping.md S8 and the design notes lose the hidden-phase text; the README, the usage guides (an Xyce section each) and `errors.md` (the held paragraphs, the 13 xyce codes) cover xyce; the `edit/api.py` and `Transistor.area` docstrings; `edit_and_simulate.py` runs Xyce from a per-dialect table and `read_only_demo.py` offers xyce. Full run 18468 passed, 2 skipped, 99.30%; the example tests with the three solvers 12 passed.
- 2026-12-08: C3 done: the CHANGELOG's `Unreleased` section (the xyce dialect, every best-effort addition of plan section 8.2 and decision 0035 items 2 to 5, the seven node classes exported since 1.0.0; the shared grammars unchanged since `v1.0.0`). With it, architecture changes 28 (§7.8) and 29 (§11.3 rule 2), the two "hidden xyce" phrases C2 missed, approved by the maintainer.
- 2026-12-08: C4 done: the final run with ngspice, LTspice and Xyce required: the solver tests 5287 passed; the others 13181 passed, 2 skipped, coverage 99.30%; mypy (and `--strict` on the named tests and the examples), ruff, lint-imports and pre-commit clean. The plan's section 8.2 ticked. X-M8 READY FOR REVIEW.
