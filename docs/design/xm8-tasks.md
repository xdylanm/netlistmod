# X-M8 task list — xyce completeness audit and review

> **Status:** DRAFT (2026-12-07)
> **Follows:** [X-M7](./archive/xyce/xm7-tasks.md) (merged as #41) and decisions [0026](../decisions/0026-the-xyce-dialect.md) to [0034](../decisions/0034-xyce-digital-devices-and-exclusions.md). Plan: [xyce-plan.md](./xyce-plan.md) sections 8 and 8.2. Modelled on [M18](./archive/phase-2/m18-tasks.md) (the audit) and [M19](./archive/phase-2/m19-tasks.md) (the review package). Governed by [architecture.md](../architecture.md) (§2, §6.4, §6.7, §9.2, §9.3, §10, §11, §12, §17, §18) and the 1.0 contract of [decision 0024](../decisions/0024-the-1-0-public-api.md).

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

**Exit:** every audit finding is fixed with a test, recorded as a limit, or set aside with the maintainer's agreement; the maintainer has passed the review package; `Dialect.XYCE` is public and documented; the signature snapshot changes only by the additions of section 8.2, and the compatibility test passes; the full run with ngspice, LTspice and Xyce passes from a clean clone, and CI is green.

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

- [ ] **T0 — Branch, baseline and briefs.** Branch `xm8-audit-review` from `11f911e`; the baseline run of section 4.1 with three solvers; the stage 1 briefs.

### Stage 1 — audits (read-only, in parallel)

- [ ] **A1 — Grammar completeness and value specifications.**
  1. Each device, statement and structure row of plan sections 3 to 5 against the grammar: read, refused (with its spec entry) or excluded; the closed dot-command list (decision 0028) against [xyce-ref] §2.1.
  2. Value slots and numbers against the manual (`numbers.md`, the `XY-NUM` and `XY-VAL` entries): scale factors, bare expressions (X-D5), comma lists, logical values, paths, `{}` and `'…'`.
  3. The `UnsupportedConstruct` paths in `src/` that an xyce load reaches, each with its reason; the `ParseError` hints for unlisted Y types.
  4. The section 8.1 sites: each closed, or marked "not reached" with its reason.
  5. The xyce lookaround terminals of `UNCHECKED_TERMINALS` (`tests/architecture/test_contracts.py`), reviewed as M18 decision 8, with a table for `docs/grammars/xyce/README.md`.
  6. Per-dialect tables: every table keyed by dialect has an xyce entry or a stated default (architecture §9.3 step 1).
- [ ] **A2 — Evidence and spec coverage.**
  1. The 80 xyce spec entries (74 `validated`, 6 `observed`): each with tests that exist and run; each `observed` entry saying why the manual does not decide; `validated_on` and citations.
  2. The 190 `discrepancies.md` rows: each cited test exists and asserts what the row says; categories by decision 0029; no row contradicted by a later milestone's probes; counts in the README.
  3. The 18 corpus families: manifests, sha256, byte-exact round trip, `.gitattributes`, CRLF twins; each device group of plan section 3 with an accept file and a reject file; per-file provenance (decision 8).
  4. The property tests and the Hypothesis oracle (`tests/grammar/test_broad_oracle.py`, `tests/grammar/ngspice/test_element_oracle.py`, the `tests/edits/*_properties.py` files): none runs on xyce; what extending them would take, by test.
  5. The solver tests: each spec entry and row cited by a solver test that runs with `--require-solver xyce`; the known hangs (`.INITCOND` without arguments, the POLY forms) handled as such.
- [ ] **A3 — The public API and section 8.2.**
  1. Each item of section 8.2 against the code: the name exists, is exported where it says, and is harmless on ngspice and LTspice (empty or `None`); the signature snapshot and the compatibility test.
  2. The internal names of decision 6: their readers inside and outside the package, and a proposal for each.
  3. The held `docs/usage/errors.md` paragraphs and the `edit/api.py` docstrings: still true against the code, with their final text.
  4. The "two constructs" and "v1" wording (section 8.2, X-M7 item) and every "hidden until X-M8" comment, docstring and test: the list stage 3 changes.
  5. What making `XYCE` a member touches: `dialects.py` (the class body order, `from_name`, pickling), the registry, `test_hidden_dialects.py`, `test_contracts.py`, the grammar README's hidden-phase paragraph, the examples' `--dialect` choices.
- [ ] **A4 — Documents and records, read as a new xyce user.**
  1. The README, `docs/usage/` and the examples: what an xyce user needs that is missing (each element and its designator form, the edits, the diagnostics), held for stage 3.
  2. `docs/grammars/xyce/` (README, devices, names, numbers, scoping, discrepancies): consistent with each other and the code.
  3. Architecture §§4, 6.7, 9.2, 9.3, 12, 17; `testing.md`; `provenance.md`; `AGENTS.md`; decisions 0026 to 0034: against the code, for wording written during the hidden phase.
  4. The CHANGELOG: it has no `Unreleased` section since 1.0.0; what the xyce entry needs (from section 8.2).
  5. The limits that remain: the `library-limit` and `manual-error` rows, the documented gaps of each task list, open questions in architecture §21; each with its state. This list becomes the package's limits section.

### G1

- [ ] **G1 — Findings and decisions.** Section 5.1; the maintainer's decisions; the stage 2 tasks.

### Stage 2 — fixes (from G1)

- [ ] **B1 — Decision record** 0035 (decision 7), if G1 confirms it.
- [ ] **B2 and on —** defined at G1. Expected from what is known now: the xyce lookaround table (A1.5); the property tests and the oracle on xyce (A2.4), as far as G1 accepts.

### R1

- [ ] **R1 — Independent review** of stages 1 and 2.

### G3 — the review package

- [ ] **T1 — Clean-clone run** with ngspice, LTspice and Xyce required (decision 9).
- [ ] **T2 — `docs/design/xyce-review.md`:** the coverage report; spec and row totals by status and category, linked to the generated tables (as M19 decision 8); the gate checklist with its evidence; the remaining limits (A4.5) for the maintainer's decision; the API additions (section 8.2) with decision 6's outcome; a hands-on script for the maintainer's own Xyce netlists, reading and editing them.
- [ ] **T3 — The maintainer's review.** Passed, or findings that return to stage 2.

### Stage 3 — going public (after T3)

- [ ] **C1 — `Dialect.XYCE`:** the member, `_XYCE` its alias, the guard tests removed, `from_name` and the examples, the signature snapshot (decision 0026 item 4).
- [ ] **C2 — Documents:** the usage guides, the held `errors.md` paragraphs, the `edit/api.py` docstrings, the README, the grammar README's hidden-phase text, the "v1" wording (A3.4, A4.1).
- [ ] **C3 — The CHANGELOG:** an `Unreleased` section with the xyce dialect and the additions of section 8.2 as release notes; no version change (the release is the maintainer's).
- [ ] **C4 — Final run** with the three solvers; the plan's section 8.2 ticked; the pull request, READY FOR REVIEW.

### 4.1 Starting point (2026-12-07, `11f911e`, `main`)

- **Version:** `1.0.0`, released; tags `v1.0.0`, `v0.10.0`, `v0.9.0`. The CHANGELOG's top entry is `1.0.0`.
- **Decisions:** 0001 to 0034, all accepted.
- **xyce:** hidden (`netlistmod.dialects._XYCE`). 80 spec entries (74 `validated`, 6 `observed`, none `documented`); 190 `discrepancies.md` rows; 18 corpus families (a `_basic` and a `_rejects` for each of structure, elements, statements, directives, sources, transistors, controlled, lines and digital); in `xyce-devices.json` no key `planned` and 58 `excluded`.
- **Not on xyce:** no property test or Hypothesis oracle runs on it.
- **Last full run** (X-M7, 2026-12-07): the solver tests with three solvers required, 5254 passed; the other tests 13443 passed, 2 skipped, coverage 99.30%.

## 5. Findings and log

### 5.1 G1 findings and decisions

(Written at G1.)

### 5.2 Log

- 2026-12-07: task list written; X-M7 merged as #41.
