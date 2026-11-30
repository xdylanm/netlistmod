# X-M6 task list — xyce transmission lines and Y-types

> **Status:** DRAFT (2026-11-29)
> **Follows:** [X-M5](./archive/xyce/xm5-tasks.md) (merged as #37) and decisions [0026](../decisions/0026-the-xyce-dialect.md) to [0032](../decisions/0032-xyce-controlled-sources-and-switches.md). Plan: [xyce-plan.md](./xyce-plan.md) sections 3, 5, 6 (X-D4), 8 and 8.1. Governed by [architecture.md](../architecture.md) (§2, §6, §7, §9.3, §10, §11, §12) and decisions [0019](../decisions/0019-transmission-lines.md) and [0020](../decisions/0020-special-and-mixed-signal-devices.md).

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

- [ ] **A1 — T and O.** The manual against decision 0019 and today's ngspice and LTspice rules: T's nodes, `Z0=`/`ZO=`, `TD=`, `F=` and `NL=` (which are required, which together, their repeats), other instance parameters (open or closed), the length rule (`_rules_lines.py`); O's nodes and its LTRA model, the model's parameters and type, and what Xyce does with other model types. The edits (`set_param`, `set_model`). Relocate the section 8.1 sites. Probes; options with a recommendation.
- [ ] **A2 — X-D4, the Y-type designator.** How Xyce reads `Y<type> <name>`:
  1. folding, and blanks or `+` lines between the type and the name;
  2. which names are unique: the same name under two types, a Y name equal to another element's;
  3. how other lines refer to a Y device: `X1:…` paths into an instance, `I()` in an expression, accessors, `.PRINT`, and whether `Y<type>!<name>` is accepted anywhere in a netlist;
  4. unknown types and the excluded types (refused today; X-M7 decides them).

  Against the names layer, `Net`/`Element` designators, the signature entries, the uniqueness check, `ELEMENT_NAMES`, `rename` and other edits that take a designator, and ngspice's `Y` (`TxlLine`). Options for X-D4 with a recommendation. Probes.
- [ ] **A3 — The five Y devices.** YTRANSLINE, YDELAY, YLIN, YACC and YMEMRISTOR: node counts (the manual's YLIN example against its rule, plan section 9 risk 6), the model (required or not, its type), instance and model parameters, YLIN's Touchstone file (a file reference, as PWL FILE and `tablefile`), against decisions 0019 and 0020; reuse or new nodes. Probes; options with a recommendation.

### Stage 2

- [ ] **B1 — Decision record** for X-D4 and the G1 decisions.
- [ ] **B2 — T and O** in `xyce.lark` and the line rules.
- [ ] **B3 — The Y-type designator (X-D4)** in the grammar, the names layer and the document's uniqueness and reference checks.
- [ ] **B4 — The five Y devices,** with their model types.
- [ ] **B5 — The document and edit layers:** the section 8.1 sites, the model and parameter edits, edits that take a Y designator.
- [ ] **B6 — Evidence:** spec entries, corpus files with manifests, solver tests, discrepancy rows, `devices.md` and `xyce-devices.json`, the README status table, the X-M8 checklist.

## 5. Findings and log

### 5.1 G1 decisions

(Filled in at Stage 1.)

### 5.2 Log

- 2026-11-29: task list written; X-M5 merged as #37.
