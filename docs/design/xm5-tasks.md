# X-M5 task list — xyce controlled and behavioural sources, switches

> **Status:** DRAFT (2026-11-28; for the maintainer's review)
> **Follows:** [X-M4](./archive/xyce/xm4-tasks.md) (merged as #34) and decisions [0026](../decisions/0026-the-xyce-dialect.md) to [0031](../decisions/0031-xyce-transistors.md). Plan: [xyce-plan.md](./xyce-plan.md) sections 3, 5, 8 and 8.1. Governed by [architecture.md](../architecture.md) (§2, §6, §7, §9.3, §10, §11, §12) and decisions [0015](../decisions/0015-controlled-sources.md), [0016](../decisions/0016-behavioral-expressions.md) and [0017](../decisions/0017-tables-polynomials-and-transfer-functions.md).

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

- [ ] **A1 — E, F, G, H.** The manual against decisions 0015 and 0017 and today's ngspice and LTspice rules: the gain form (F and H's brace gain), `POLY(n)` (counts, coefficients, the controlling sources), `VALUE=`/`VOL=`/`CUR=` on E and G, `TABLE` (braced and unbraced, pair syntax), instance parameters (open or closed), what controls F and H (V, P, other elements). Probes for what the manual leaves unclear; options with a recommendation.
- [ ] **A2 — B and the expression scan.** `V=` and `I=`, `tablefile("f")`, other B parameters; `set_expression` on B, E and G. Which names in an xyce device expression are references and what they resolve to, against decision 0016 and X-M1's formula grammar:
  1. a node in `V()` (`B1 out 0 V={V(in)*2}`): an `UNRESOLVED_NODE` when nothing connects it;
  2. a node into an instance (`E1 out 0 VALUE={V(X1:mid)}`): `NODE_INTO_INSTANCE`, as on device lines;
  3. a branch current (`I(V1)`, `H1 out 0 VALUE={I(P1)*2}`): an element reference, and X-M3's P outcome;
  4. a device accessor (`G1 out 0 VALUE={R1:R*1m}`): today a false `UNRESOLVED_PARAM` in a `.param`;
  5. a `.FUNC` call (`B1 out 0 V={f(V(in))}`): confirm X-M1's resolution;
  6. reserved names (`time`, `temp`, `hertz`, …) that are not parameters;
  7. S's `CONTROL={…}`: 1 to 4 there.

  Probes; options with a recommendation.
- [ ] **A3 — S, W and the switch models.** The VSWITCH and the generic SWITCH forms of S, W's form, `ON`/`OFF`, `CONTROL=`, the model types and their parameters, what controls W, against decision 0015; the edits (`set_expression` on `CONTROL=`, `set_model`). Probes; options with a recommendation.

### Stage 2

- [ ] **B1 — Decision record** for the G1 decisions.
- [ ] **B2 — E, F, G and H** in `xyce.lark` and the controlled-source rules.
- [ ] **B3 — B and the expression scan.**
- [ ] **B4 — S and W,** with the switch model types.
- [ ] **B5 — The document and edit layers:** the section 8.1 sites, `_CONTROL_RUNS[_XYCE]`, the expression and model edits.
- [ ] **B6 — Evidence:** spec entries, corpus files with manifests, solver tests, discrepancy rows, `devices.md` and `xyce-devices.json`, the README status table, the X-M8 checklist.

## 5. Findings and log

### 5.1 G1 decisions

(Filled in at Stage 1.)

### 5.2 Log

- 2026-11-28: task list written; X-M4 merged as #34.
- 2026-11-28: the maintainer kept X-M5 as one pull request (the plan sizes it L); A2 answers the expression-scan points 1 to 7; A1 to A3 relocate the section 8.1 sites; A3 finds W's manual section.
