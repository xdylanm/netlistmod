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

- [ ] **A1 — U and DIG.**
  1. The type: the closed list, folding, `NOT`; `(N)` mandatory on AND, NAND, OR and NOR, optional on the rest; blanks around and inside the parentheses; `N` against the node count, and as an expression.
  2. The nodes: the count each type fixes, the power and ground nodes, and what Xyce does with a node too many or too few; whether the count alone tells where the model stands (decision 0014's boundary rule); the model being required.
  3. Instance parameters: `IC1=`, `IC2=` and the `IC=TRUE,FALSE` list (a comma, an exception to the instance-value rules), `T` and `F`, numbers; the logical values of decision 0033 item 8; other parameters (`M=`, `TEMP=`); `IC2=` on a gate with one output.
  4. The model: type DIG, its parameters, `VREF`/`VLO`/`VHI` (the manual says warned and ignored), another model type, a numeric name; `.OPTIONS DEVICE DIGINITSTATE` (§2.1.25).
  5. The document layer: the node class (the gate type, node roles, and whether it has one class), the signature, `I()` and accessors, F/H/W control, `.STEP`.
  6. The edits: `set_model`, `set_param`, `remove_param`, `set_value`, `set_model_param`. Relocate the section 8.1 site.

  Against ngspice's U rules and decisions 0014, 0019, 0020 and 0033. Probes; options with a recommendation.
- [ ] **A2 — X-D6, the exclusions.** For each group (Y digital, YPDE, power grid, YNEURONPOP/YMIL/YMIN):
  1. the manual's form and what Xyce does with it;
  2. what reading it would take (the plan calls the power-grid types "niche", and Y digital's nodes depend on the model card);
  3. read or exclude, and for an exclusion: the message, the `xyce-devices.json` status and milestone (decision 0020 items 1, 10 and 11), the spec entry, and the tests and corpus rejects that name X-M7 today;
  4. `devices.md`, and every test or check that assumes a `planned` xyce key. `test_no_device_letter_is_planned` leaves xyce out only while it is hidden, so an excluded key left `planned` fails at X-M8.

  Probes; options with a recommendation.

### Stage 2

- [ ] **B1 — Decision record** for X-D6 and the G1 decisions.
- [ ] **B2 — U and DIG** in `xyce.lark`, the model layer and `model-types.json`.
- [ ] **B3 — The exclusions** (X-D6).
- [ ] **B4 — The document and edit layers:** the section 8.1 site, the model and parameter edits, references to a U device.
- [ ] **B5 — Evidence:** spec entries, corpus files with manifests, solver tests, discrepancy rows, `devices.md` and `xyce-devices.json`, the README status table, the X-M8 checklist.

## 5. Findings and log

### 5.1 G1 decisions

Open until Stage 1 is done.

### 5.2 Log

- 2026-12-02: task list written; X-M6 merged as #39.
