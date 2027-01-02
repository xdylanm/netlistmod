# Architecture

> **Status:** ACTIVE — the design authority for maintainers, contributors and coding agents; changed through [decision records](decisions/README.md)
> **License of this library:** MIT

## 0. How to use this document

- **Audience:** maintainers, contributors, and coding agents implementing the library.
- **Normative language:** MUST / SHOULD / MAY are used in the RFC 2119 sense. Sections 2 (Principles), 7 (Editing model), 10 (Testing), 11 (Reference manuals) and 12 (Licensing and provenance) are normative. The rest is descriptive.
- **Conflicts:** if code and this document disagree, one of them is wrong. Fix the code, or change this document through a decision record in `docs/decisions/`. Never diverge silently.
- **Level of detail:** this document states high-level principles and boundaries. Detailed functional requirements live in design documents under `docs/design/`, written as each part is implemented. Illustrative sketches (e.g. Section 16) are not requirements.
- **Prototype code:** the existing `.lark`/`.py` files are exploratory. They are not expected to match this document and may be used as a starting point.
- **Decisions and open items:** Section 19 lists confirmed decisions. Section 21 lists unresolved questions and items deferred to design and implementation. Agents MUST NOT silently resolve an item in Section 21; they raise it.

---

## 1. Purpose and scope

### 1.1 What the library is

A Python library that reads SPICE netlists, lets a caller **edit element values, properties and analysis directives in place**, and writes the netlist back with a **minimal diff**, while **guaranteeing the circuit topology and element types are unchanged**.

### 1.2 Typical workflow

```
schematic (KiCad / LTspice)
   │  netlist export (KiCad: manual or tool; LTspice: external export of .asc)
   ▼
netlist file (.cir / .net / .sp)
   │
   ▼
this library:  load  ->  edit values / params / directives  ->  save
   │
   ▼
edited netlist file  ->  solver run by the CALLER (ngspice / LTspice), never by this library
```

Examples of intended use: set `R22` to `2.2k`; replace `R1`'s literal value with `{Rx}` and add `.param Rx = 22k`; set up a `.tran` analysis; sweep a `.param` across many single-shot runs.

### 1.3 Goals

| ID | Goal |
|----|------|
| G1 | Parse netlists of supported dialects into a typed model; every node carries its source span. |
| G2 | Edit properties (values, formulas, instance parameters, `.param`, `.model` parameters, source stimulus specs) and analysis/control directives. |
| G3 | Byte-exact round-trip of unedited input; minimal diff for edited input. |
| G4 | Guarantee topology preservation, verified at write time. |
| G5 | Provide read-only queries: elements, nets, connectivity, and symbol tables (params, models, subcircuits). |
| G6 | Support **ngspice** and **LTspice** netlists in v1; make adding **qspice** and **xyce** a documented, mechanical process. |
| G7 | Trace every grammar construct to a reference manual and a test. |
| G8 | Be thoroughly documented for humans and for agents (`docs/`). |

### 1.4 Non-goals (explicit)

The library MUST NOT do the following, and agents MUST NOT add them without a decision record:

1. **Launch simulators.** Only the test suite does (Section 10.3).
2. **Read simulation outputs** (`.raw`, `.log`) or plot anything.
3. **Modify topology:** add, remove, reorder or reconnect elements; rename nets; change element types or designators; alter subcircuit port lists or structure. Test harnesses are built by a separate tool (Section 7.9).
4. **Parse or edit schematic formats** (`.asc`, `.qsch`, KiCad schematics). LTspice schematics are converted by an external export step.
5. **Convert between dialects** (v1). The architecture must not preclude it later (Section 9).
6. **Evaluate expressions** or do unit arithmetic. The simulator does that.
7. **Parse or edit `.control` / `.endc` scripting blocks.** They are preserved verbatim as opaque regions (Section 6.6).
8. **Validate model parameter sets** (e.g. whether a diode model's parameters are physically sensible).
9. **Create netlists from scratch.** Input is always an existing netlist.
10. **Provide a CLI or GUI** (v1).

### 1.5 Related projects

- **spicelib** (nunobrum, GPL-3.0): prior art and behavioral reference. It MUST NOT be copied from (Section 12).

---

## 2. Design principles (normative)

**P1 — Source text is the single source of truth.**
The library holds the original text exactly as read (decoded string plus encoding metadata). Every other representation is a view over it. There is no second copy of the netlist that can drift.

**P2 — Typed view, not a parallel tree.**
Typed nodes are immutable records holding parsed values and **source spans**. Editing never mutates a node. An edit produces an *edit plan* (a list of span replacements) applied to the source text, after which the document is re-parsed.

**P3 — Minimal diff, exact round-trip.**
Unedited text is never regenerated or reformatted. `load(x).save()` MUST equal `x` byte-for-byte, including line endings (including mixed), trailing whitespace, tabs, blank lines, a missing final newline, BOM and encoding.

**P4 — Topology is read-only.**
Node connections, element types and designators, and subcircuit structure cannot be changed through any public API. This is enforced three ways: API shape (no setter exists), a topology signature computed at load, and a write-time check that re-parses the output and compares signatures (Section 7).

**P5 — Strict by default; fail loudly.**
An element line the grammar does not recognise is an error with line, column and context, never a silent pass-through. Ambiguity in a grammar is a build failure (`strict=True`), never a silent default. Edits that are not provably safe raise. A caller may ask for non-strict mode (`strict=False`), which reads a closed list of documented forms besides the grammar and reports each as a diagnostic; `to_strict()` writes them the strict way. It is not a tolerant parser ([decision 0041](decisions/0041-non-strict-mode.md)).

The producer of a netlist is responsible for well-formed input: the library edits a netlist, it does not repair one. The grammar follows the language **as written in the reference manuals**. A construct a solver tolerates but the manual does not allow (for example a netlist without `.end`) is rejected, even though the solver would run it. Exceptions are explicit and recorded in a decision; Section 19, decision 21 lists those of v1 ([decision 0022](decisions/0022-v1-record-corrections.md) item 1).

**P6 — The grammar is a documented, checked artifact.**
Each supported construct has a spec entry citing the reference manual and linking to its tests. CI fails if a supported construct lacks tests.

**P7 — Dialects are separate grammars over a shared core.**
There is no "accept any dialect" grammar, because the same device letter can mean different things in different dialects. The caller MUST select the dialect explicitly: there is no default and no auto-detection.

**P8 — Documented behavior is validated, not assumed.**
The reference manuals define what the grammar accepts (P5); solvers validate what constructs mean. Any behavior the library relies on has a test; where practical it is also validated against the real solver. Where the manual and the solver disagree, the grammar follows the manual and the disagreement is recorded (Section 11.3).

**P9 — No simulator launching in `src/`.**
Enforced by an architecture test (Section 10.2, T7).

**P10 — Clean-room provenance.**
Tests and corpus are independently authored and tracked. No GPL-licensed material is copied (Section 12).

**P11 — Edits state their scope.**
Editing an element inside a subcircuit definition affects every instance. The API forces the caller to say which is meant (Section 7.4).

**P12 — Built for agents as well as humans.**
Small modules, explicit invariants, layering rules that can be checked mechanically, and documentation kept next to the code it describes.

**P13 — Syntax lives in the grammar.**
Every syntactic rule (what a line, comment, continuation, keyword, statement or block is) MUST be expressed in the `.lark` files. Python code MAY (a) build parsers, (b) convert a parse tree into typed nodes with spans, one transformer method per rule, without re-scanning source text, and (c) enrich errors (positions, expected tokens, classifying an unsupported element letter from the failure position). Python code MUST NOT recognise, split, classify or validate syntax with regular expressions or string scanning. A transformer MAY take a part out of one token the grammar has already matched in full, by removing a fixed delimiter or separating at one, when it makes no decision about syntax ([decision 0010](decisions/0010-phase-1-close-out.md)). This is checked mechanically where possible (for example, no `re` import under `src/netlistmod/model/`) and in review.

---

## 3. Architecture overview

```
 file bytes
    │  decode (BOM / encoding detection), newline="" (no translation)
    ▼
 SourceText  (str + encoding + bom)                       source.py
    │
    ▼
 [1] Parser    Lark LALR, contextual lexer,               grammar/
     per-dialect grammar, propagate_positions, strict
    │  parse tree with positions
    ▼
 [2] Transformer -> typed nodes with spans                model/
    │
    ▼
 [3] Document   ordered Lines, element/param/model/       document/
     subckt indexes, topology view + signature
    │
    ▼
 [4] Edit API   restricted operations -> EditPlan         edit/
    │  [(Span, replacement_text), ...]
    ▼
 [5] Apply + Verify   splice -> reparse -> compare        edit/
     topology signature -> new SourceText
    │
    ▼
 save (original encoding, line endings preserved)
```

**Layering rule:** a layer MAY import only from layers above it in this diagram (i.e. [4] may use [3], [2], [1]; never the reverse). An architecture test enforces this.

The document layer has two classes: `Netlist`, and `Library` for a file that a netlist includes ([decision 0043](decisions/0043-library-files.md)). They differ in the grammar's start rule and in what may be defined elsewhere.

**Why a re-parse after every edit set?** Parsing is cheap for the circuits in scope, and it makes the verifier independent of the splice logic. A bug in the splicer cannot silently produce a netlist that passes its own check.

---

## 4. Package layout

```
repo/
  pyproject.toml
  README.md
  AGENTS.md                  # short agent rules; points to docs/architecture.md
  CONTRIBUTING.md
  CHANGELOG.md
  LICENSE                    # MIT
  .gitattributes             # tests/corpus/** -text  (see Section 13)
  .pre-commit-config.yaml
  .github/                   # CI workflow and Dependabot
  src/netlistmod/
    __init__.py              # public API re-exports only
    py.typed
    errors.py
    source.py                # SourceText, Span
    dialects.py              # Dialect enum, name rules
    grammar/
      core.lark
      ngspice.lark
      ltspice.lark
      xyce.lark
      *-relaxed.lark         # what non-strict mode adds, appended to its overlay (decision 0041)
      mode.py                # ReadMode: how a source is read (decisions 0041, 0043)
      loader.py              # dialect registry and parser builder
      _parser_cache.py       # the per-user cache of built parsers (decision 0039)
      formula.lark           # formula expression syntax, for reference scans (decision 0006)
      formula.py             # parse_formula: the names a formula refers to
      formula_ltspice.lark   # the LTspice overlay of the formula grammar
      formula_xyce.lark      # the xyce overlay of the formula grammar
      *.json                 # data tables, such as the device matrices
    model/
      values.py              # NumericValue, Formula, ModelReference, ...
      nodes.py               # Component subclasses, statements
      transform.py           # Lark Transformer
      _tree.py, _rules_*.py  # its shared parts, and its rules by family (M13, decision 0014)
      model_types.py         # built-in model types and the open-type rule, read from model-types.json
      xyce_levels.py, xyce_values.py   # internal xyce tables, read from xyce-levels.json and xyce-values.json
    document/
      document.py            # Netlist
      lines.py               # Line, Lines (ordered, searchable)
      index.py               # scopes, element / param / model / subckt indexes, references
      topology.py            # TopologyView, signature
      names.py               # name folding and ground aliases (names.md)
      diagnostics.py         # Diagnostic, DiagnosticCode
      instance_params.py     # parameters that X lines pass or leave out (decision 0040)
      non_strict.py          # the forms strict mode refuses, found on typed nodes (decision 0041)
      models.py              # element-to-model-type checks, on model/model_types.py (decision 0020)
    edit/
      plan.py                # Edit, EditPlan; apply_edits (internal)
      api.py                 # restricted public editing operations
      operations.py          # one plan builder per operation
      _ops_*.py              # the builders by family; operations.py re-exports them
      placement.py           # directive placement strategies
      verify.py              # write-time verification
      conventions.py         # text conventions of inserted lines (decision 0007)
  tests/
    architecture/  document/  edits/  grammar/  roundtrip/  solver/   # by layer, with property and negative tests
    corpus/<dialect>/<family>/        # provenance-tracked fixtures
    test_*.py                         # cross-cutting tests: docs, manifests, package, raw readers, ...
    support/solvers.py                # solver discovery (tests only)
    support/ngspice.py, ltspice.py, xyce.py, raw.py   # solver harnesses and the raw reader (tests only)
    support/corpus.py, dialects.py, dialect_runs.py, spec_coverage.py   # corpus manifests, dialect helpers, spec-coverage report
  docs/
    architecture.md          # this file
    design/  usage/  usage/examples/  grammars/<dialect>/  testing.md  provenance.md  references.md  decisions/
  prototype/                 # exploratory; never imported by the package
```

---

## 5. Data model

### 5.1 Source and spans

- `SourceText` holds the decoded `str`, the detected encoding, and whether a BOM was present. Files MUST be read and written as bytes so there is no newline translation.
- `Span(start, end)` is **half-open, in characters of the decoded string** (not bytes). Zero-width spans (`start == end`) denote insertion points.
- The encoding recorded at load is used at save. Encoding detection order: BOM, then UTF-8, then a configurable fallback list (default includes `cp1252`, since LTspice netlists may contain a Windows-1252 `µ`). This policy MUST be validated against LTspice-generated fixtures.
- The confirmed fallback, BOM, and line-terminator policy is recorded in [decision 0001](decisions/0001-source-text-policy.md).

### 5.2 Node families

| Family | Examples | Notes |
|---|---|---|
| Element | `Resistor`, `Capacitor`, `Inductor`, `Diode`, `BipolarTransistor`, `Mosfet`, `Jfet`, `Mesfet` (base `Transistor`), `Vcvs`, `Vccs`, `Cccs`, `Ccvs` (base `ControlledSource`), `VoltageSwitch`, `CurrentSwitch` (base `Switch`), `BehavioralSource`, `LosslessLine`, `LossyLine`, `RcLine`, `TxlLine`, `CoupledLine` (base `TransmissionLine`), `CodeModelDevice`, `OsdiDevice`, `SpecialFunction`, `FrequencyAnalyzer`, `FraProbe`, `VoltageSource`, `CurrentSource`, `SubcktInstance`, `MutualCoupling` | Subclass `Component`. Carry designator, nodes, value slot(s), instance params, span. |
| Statement | `Title`, `TitleDirective`, `ParamStatement`, `ModelStatement`, `SubcktDefinition`, `GlobalDirective`, `End` | Dot-statements with structure the library understands. `SubcktDefinition` contains its body; body items tile the text between its header and its `.ends` line ([decision 0005](decisions/0005-statement-and-directive-grammar.md)). |
| Directive | `Directive` subclasses (`TranDirective`, `AcDirective`, `DcDirective`, `OpDirective`, `OptionsDirective`, `TempDirective`, `IcDirective`, `NodesetDirective`, `SaveDirective`, `MeasureDirective`, and on LTspice `StepDirective`) and `UnknownDirective(raw)` | Unknown dot-commands are preserved verbatim (see 6.5). Shapes and spans: [docs/design/statements.md](design/statements.md). |
| Opaque | `OpaqueBlock`, `OpaqueStatement` | `OpaqueBlock` is a `.control` … `.endc`, `.if` … `.endif` or `.lib name` … `.endl` block (`kind` `control`, `if` or `lib`); `OpaqueStatement` is an `.include` or `.lib` statement. Preserved verbatim, never edited. |

### 5.3 Value slots

A value slot is one of a **small closed family**; its kind determines which edits are legal.

```python
@dataclass(frozen=True)
class NumericValue:      text: str; span: Span; notation: "standard" | "rkm"; solver_mismatch: bool
                                                            # 1k, 2k7, 1e-6, 100R
@dataclass(frozen=True)
class Formula:           text: str; delimiter: str; span: Span   # {Rx*2}, "…", '…'
@dataclass(frozen=True)
class ModelReference:    model_name: str; span: Span
@dataclass(frozen=True)
class SourceSpec:        name: str; name_span: Span; args: tuple[Value]; params: tuple[ParamAssignment]; span: Span; forever: bool
                                                            # PULSE(0 1 1u), PWL(...) r=0, wavefile=x.wav
# A behavioural expression is a Formula; a bare one has delimiter "" (decision 0016)
```

The sketch shows the main kinds. The others are `ValueList`, `Identifier`, `Flag`, `AcSpec`, `ElementReference` and `SubcktReference` (`model/values.py`).

- `Resistor`/`Capacitor`/`Inductor`: `value: NumericValue | Formula | None`, `model: ModelReference | None`, `params: list[ParamAssignment]`. Both optional slots exist because ngspice allows a semiconductor-model form (`R1 a b rmodel w=2u l=10u`). On ngspice the model comes before the value; on an R it may also follow a plain number ([decision 0036](decisions/0036-ngspice-model-before-value.md)).
- `Resistor`/`Capacitor`/`Inductor` also record `value_keyword` when the value is written `r=1k` (and similar).
- `Capacitor.charge` and `Inductor.flux`: `Formula | None`, the behavioural forms (ngspice `q=`, LTspice `Q=` and `Flux=`); `value` is then `None` ([decision 0016](decisions/0016-behavioral-expressions.md)).
- `Diode`: `model: ModelReference` (mandatory), no numeric value.
- `BipolarTransistor` / `Mosfet` / `Jfet` / `Mesfet`, subclasses of `Transistor`: `model: ModelReference` (mandatory), `area: NumericValue | Formula | None` (a positional area), `flags`; `nodes` are the nodes as written ([decision 0014](decisions/0014-transistors.md)).
- `Vcvs` / `Vccs` / `Cccs` / `Ccvs`, subclasses of `ControlledSource`: `value: NumericValue | Formula | None` (the gain). E and G have four `nodes`, the output pair then the control pair; F and H have two `nodes` and `control: ElementReference`, the controlling source. `VoltageSwitch` / `CurrentSwitch`, subclasses of `Switch`: `model: ModelReference`, `flags` (`on` or `off`); S has four `nodes`, W two `nodes` and `control` ([decision 0015](decisions/0015-controlled-sources.md)). The expression forms (ngspice `vol=`, `cur=`, `value`; LTspice `value=`) set `expression: Formula` and `form` instead of `value`, which is then `None`; F and H have no `control` then ([decision 0016](decisions/0016-behavioral-expressions.md)).
- `BehavioralSource` (B): `quantity` (`v`, `i`, and on LTspice `r` or `p`), `expression: Formula`, `params` ([decision 0016](decisions/0016-behavioral-expressions.md)); on LTspice a trailing `laplace=` is a parameter whose value is the formula as written, with `window=`, `nfft=` and `mtol=` beside it ([decision 0017](decisions/0017-tables-polynomials-and-transfer-functions.md)).
- `ControlledSource` (E, F, G, H): `value` is the gain of a linear line and `None` otherwise; `form` names the other forms (`vol`, `cur`, `value`, `table`, `poly`, `laplace`, `freq`, `and`, `or`, `nand`, `nor`). `expression` is the formula the line writes, `table: Table | None` holds the points of TABLE, `table=`, FREQ and the gates (`Table`: `points`, `layout`, `format`, `span`; `TablePoint`: `values`, `span`), `dimension` is POLY's or a gate's `N`, and `coefficients` POLY's. `Cccs.control`, `Ccvs.control` and `CurrentSwitch.control` are `tuple[ElementReference, ...]`: one source for the linear form, N for POLY in line order, none for LTspice's `value=` (decision 0017).
- `LosslessLine` (T), `LossyLine` (O), `RcLine` (U), `TxlLine` (Y), `CoupledLine` (P), subclasses of `TransmissionLine`: every node is topology; O, U, Y and P have `model: ModelReference`; the named parameters (`Z0=`, `TD=`, `IC=` as a `ValueList`, `l=`, `len=`) are `params`; `port1`, `port2` and P's `conductors` are properties. A `.model`'s CPL matrix is a `ValueList`, and LTRA's flags are `ModelStatement.flags` ([decision 0019](decisions/0019-transmission-lines.md)).
- `CodeModelDevice` (ngspice A): `model`, and `ports`, a tuple of `CodeModelPort` (`vector`, `connections`, `span`, `port_type`) whose `CodeModelConnection`s hold `port_type`, `nodes`, `inverted`, `null` and `source` (a `%vnam`'s, a controlling reference); `nodes` is every node without `null` and the sources. `OsdiDevice` (N): `model`, parameters in `params`. `SpecialFunction` (LTspice A): `function`; `FrequencyAnalyzer` (`@`): `impedance`, `reference_net` and `intermediate_net` (node references, not terminals); `FraProbe` (`&`): `analyzer`. A code model's `.model` may hold a vector (a `ValueList` with its brackets), `TRUE`/`FALSE` (an `Identifier`) and a quoted string, on a type that is not built in ([decision 0020](decisions/0020-special-and-mixed-signal-devices.md)).
- `VoltageSource` / `CurrentSource`: `dc: NumericValue | Formula | None`, `dc_keyword: bool`, `ac: AcSpec | None` (`AcSpec(magnitude, phase, span)`), `stimulus: SourceSpec | None`, `distortion: tuple[SourceSpec, ...]` ([decision 0013](decisions/0013-stimulus-specs.md)).
- Node and value shapes are detailed in [docs/design/elements.md](design/elements.md).
- The type of a slot is the basis of edit validation: `set_value` on a `ModelReference` slot is an `EditError`.

### 5.4 Lines

A `Line` is one **logical** item: a statement with all its continuation lines and end-of-line comments (the node's `trailing_comments`), a blank line, a comment line, or a whole opaque block. Its span is the item span the parser tiles, so it covers the item including its terminator; `first_line`/`last_line` are the 1-based physical lines it spans, and `scope` is its definition scope. A subcircuit definition is one `Line` whose `body` is a nested `Lines`. `Lines` is the ordered, searchable sequence: `find`, `find_all`, `index_of` (identity-based), with `recursive=True` entering bodies, and anchor-relative points (`point_before`, `point_after`), which are zero-width spans at the line's span start and end, both physical-line boundaries; they insert nothing ([decision 0006](decisions/0006-document-layer-names-scope-and-diagnostics.md), renamed by [decision 0024](decisions/0024-the-1-0-public-api.md) item 6).

---

## 6. Grammar design

### 6.1 Files and composition

- `core.lark`: terminals and rules for what the supported dialects share (comments, title, `.end`, R/C/L/V/I/D and other letters with common form, `.param`, `.model`, `.subckt`, common directives). It compiles on its own. Where a terminal differs per dialect (names, comments, text), it holds the common subset and each overlay overrides it ([decision 0009](decisions/0009-ltspice-dialect.md)).
- `<dialect>.lark`: dialect overlay adding or overriding constructs (device letters with dialect-specific meaning, dialect-only directives, numeric-notation differences).
- `grammar/loader.py` owns the dialect-to-grammar registry; `dialects.py` defines the `Dialect` enum and the name rules both the model and the document layers use. While a dialect is being built it is hidden: `dialects.py` holds it as an unregistered `Dialect` instance that no public name binds, and the registry and the per-dialect tables key it like a member ([decision 0026](decisions/0026-the-xyce-dialect.md)). xyce was built so and is now the member `Dialect.XYCE`; its internal name `_XYCE` stays as an alias ([decision 0035](decisions/0035-xyce-public-dialect.md) item 1).
- Each dialect grammar is composed from core + overlay with Lark relative `%import` and MUST compile independently under `strict=True`.

### 6.2 Parser configuration

- **Lark, LALR, contextual lexer, `propagate_positions=True`, `strict=True`.**
- `strict=True` turns shift/reduce, reduce/reduce and terminal-collision problems into build errors. A grammar that only works because Lark resolves a conflict silently is a bug.
- A parser is saved in a per-user cache once its strict build succeeds, and later processes load it while the grammar files, options, Lark version and Python version are unchanged. CI and the test suite start from an empty cache, so they build every parser with every check ([decision 0039](decisions/0039-per-user-parser-cache.md)).
- Earley MAY be used for grammar exploration but MUST NOT ship. Lesson from the prototype: Earley parsed an input that LALR rejected because its dynamic lexer tolerates terminal overlap. That is not evidence the grammar is correct.

### 6.3 Lexical rules (learned in the prototype)

| # | Rule | Why |
|---|------|-----|
| 1 | `NEWLINE` is a real token; only *inline* whitespace is ignored (`%ignore WS_INLINE`). Statements are terminated by `NEWLINE`. | With all whitespace ignored, "end of statement" had to be guessed from token shape; LALR states merged and designator-like model names (e.g. `V0`, `D1N4148`) collided with statement starts. |
| 2 | Top-level shape: the first physical line is always the title; then body lines; `.end` is **required** and is the last statement; after it only blank lines. A missing newline after `.end` is tolerated. Non-strict mode also reads a netlist without `.end`, whose last line may then lack its newline ([decision 0041](decisions/0041-non-strict-mode.md)). For LTspice this is a deliberate exception to the reference, which lets `.end` be omitted ([decision 0009](decisions/0009-ltspice-dialect.md)). | The ngspice manual: the first line must be the title, and the last line must be `.end`. Anything else is a syntax error (P5). A final-newline alternative is spelled out explicitly: an empty optional newline is a shift/reduce conflict under `strict=True`. See [decision 0002](decisions/0002-grammar-structure-policy.md). |
| 3 | Continuation: `+` as the first non-blank character of the next line that is not a blank or comment line is an **ignored terminal**; two backslashes immediately before the line terminator are a token of the statement's text rule, so they are recognised only inside a continuable statement (an ignored terminal would silently drop a line holding only `\\`). On ngspice and LTspice, blank and comment lines may stand between a statement and its `+` line: a gap is read where a field separator stands, and each comment in it is one of the statement's trailing comments ([decision 0042](decisions/0042-comments-between-continuation-lines.md)). Nothing may intervene before a `\\` continuation. A `+` line after a title or `.end` line is a syntax error, also with comments between, and `.title`, `.lib` and `.include` cannot be continued. Non-strict mode changes none of this, but a `+` line may then be the unterminated last line ([decision 0041](decisions/0041-non-strict-mode.md)). | The manual (§2.4.5) says follow-up lines "have to follow immediately after each other"; both solvers join across comment and blank lines, so reading it is a recorded leniency. The ignored `+` terminal keeps statement rules free of continuation syntax while source spans stay correct. See [decision 0003](decisions/0003-grammar-composition-and-opaque-regions.md). |
| 4 | Keywords are **named terminals**, case-insensitive (`"…"i`), written as quoted strings rather than regexes where possible. | Anonymous literals are filtered from the tree; unescaped `.` in a regex is a wildcard (a prototype bug made `.param` collide with `CPARAM`). |
| 5 | In regex literals, `/` MUST be escaped and every literal closed. | An unclosed literal makes Lark report the error far from its cause. |
| 6 | Terminals that can match the same string MUST NOT be candidates in the same parser state unless disambiguated structurally. | Enforced by `strict=True`. |
| 7 | Free-text terminals (e.g. title text) MUST start with a non-whitespace character. | Otherwise they collide with the ignored-whitespace terminal. Spans recover the leading whitespace. |
| 8 | Delimited-expression terminals exclude their own delimiters (`\{[^{}]*\}`, not `[^"]*`). | Otherwise they swallow across multiple groups and lines. |
| 9 | Net names use a permissive class (word chars plus `/ . + -`). Identifiers are distinguished by grammar position, not by lexer class. | KiCad emits hierarchical names like `/Vout`. |
| 10 | Bare unquoted formulas (`R1 a b 1.1*Rx+1000`) are **not** accepted in a value slot, nor in an ngspice `.param`. A bare expression is read only where a decision gives it an end: a behavioural expression ([decision 0016](decisions/0016-behavioral-expressions.md) item 2; LTspice `Laplace=`, [decision 0017](decisions/0017-tables-polynomials-and-transfer-functions.md)) and an LTspice `.param` value ([decision 0009](decisions/0009-ltspice-dialect.md) item 12) ([decision 0022](decisions/0022-v1-record-corrections.md) item 4). On xyce a bare expression without blanks is also read as a `.param` or `.global_param` value, an instance `name=` value and a device expression (B `V=`/`I=`; E and G `VALUE=`, `VOL=`, `CUR=` and the TABLE expression; S `CONTROL=`). It ends at a blank, a comma outside parentheses, `;` or the line end; a blank inside it is a `ParseError` with a hint to use braces, and so is nesting deeper than three parentheses ([decision 0027](decisions/0027-xyce-structure-names-and-values.md) item 10, [decision 0032](decisions/0032-xyce-controlled-sources-and-switches.md) item 2, [decision 0035](decisions/0035-xyce-public-dialect.md) items 6 and 8). | A catch-all terminal would silently accept typos such as `1kk`. |
| 11 | Transformer methods for rules with adjacent optional slots MUST dispatch on node *type*, not position. | Positions shift when slots are absent. |
| 12 | Terminal priorities are used deliberately and commented in the grammar. Keywords share the priority of the generic name terminal so Lark re-types an exact match; block-scoped name terminals keep block terminators out of the top-level name. | Lark only collision-checks terminals of equal priority, so an accidental priority gap hides a conflict. |
| 13 | A lone `\r` is ordinary text only inside free-text terminals (written `\r(?!\n)`, so a CR right before a CRLF is text); `\r?\n` is the only terminator. Anywhere else a lone `\r` is a syntax error. | Preserves the source-layer rule that only LF and CRLF end a line ([decision 0001](decisions/0001-source-text-policy.md); [decision 0021](decisions/0021-completeness-audit.md) item 3). |
| 14 | On a transistor line, and on an ngspice P or N line, the model is the last name before the first area, flag or parameter ([decision 0019](decisions/0019-transmission-lines.md)); the overlay spells out the name sequences each letter's node counts allow. A field written as a number is a node before the model and an area after it, and a number or a flag keyword in the model's place is refused at its token. A field written as a number is never the model of any element line, whatever its letters ([decision 0021](decisions/0021-completeness-audit.md) item 1, [decision 0024](decisions/0024-the-1-0-public-api.md) item 7): that covers D, S and W, and the model after an ngspice R, C or L value, where it is refused at its token. A subcircuit name is not a model and is not checked. | Both solvers decide by looking up defined models, which the library cannot do for included files; syntax stays in the grammar (P13). See [decision 0014](decisions/0014-transistors.md). |

### 6.4 Numeric literals

- Standard form: number, optional scale suffix (`t g meg k mil m u n p f a`, plus the observed `µ`), case-insensitive, `meg` for mega. `m`/`M` is milli, always. Letters after a number are part of the value text (ngspice ignores them).
- **RKM notation** (`2k7` = 2.7k, `4n7`, `R47`): the ngspice manual accepts it only in LTspice-compatibility mode. The grammar has dedicated RKM terminals; the parser option `rkm` (default off) decides whether they are accepted, for R and C values only, and the node records `notation="rkm"`. Letters follow IEC 60062 (IEC 60062:2016): `M` in mid-value position is mega for R and milli for C. ngspice reads R `1M0` as milli and C `4F7` as femto even in compatibility mode; such values are marked (`RKM_SOLVER_MISMATCH`). See [decision 0004](decisions/0004-element-and-value-grammar.md) and `docs/grammars/ngspice/numbers.md`.
- **LTspice** reads an embedded decimal natively, in every value slot, with its own multipliers (`M` is always milli; `2R2` is 2.2; `R47` is a bare name, rejected). There is no option: `rkm=True` with `Dialect.LTSPICE` is a `ValueError`. The node records `notation="rkm"`. See [decision 0009](decisions/0009-ltspice-dialect.md) and `docs/grammars/ltspice/numbers.md`.
- **Xyce** reads the scale factors `T G Meg X K mil m u n p f` (`X` is 1e6; `M` is milli) and no `a`, which Xyce reads as amperes. After the scale factor comes a unit from a closed list, one for device fields and one for expressions (`observed`). Other letters after a number are refused. `µ` is refused too: Xyce 7.10 stops on it although the manual's table lists it (a `manual-error` row). Xyce has no RKM notation: `rkm=True` with the xyce dialect is a `ValueError`. See [decision 0027](decisions/0027-xyce-structure-names-and-values.md) item 8, [decision 0035](decisions/0035-xyce-public-dialect.md) item 8 and `docs/grammars/xyce/numbers.md`.
- By the end of phase 2 the grammar MUST cover the full range of value specifications in the ngspice manual (scale-factor table and numeric forms), each with a spec entry and tests.
- Interpretation of the numeric value is out of scope (non-goal 6); the library stores the text.

### 6.5 Directives

- Known directives get typed nodes (`.tran`, `.ac`, `.dc`, `.op`, `.options`/`.option`, `.temp`, `.ic`, `.nodeset`, `.save`, `.meas`/`.measure`; `.step` for LTspice). `.probe` stays an `UnknownDirective` in v1: it has its own sublanguage (decision 0005). These directives are top-level only; inside a `.subckt` body they are a `ParseError` (on xyce `.ic`, `.dcvolt` and `.nodeset` are allowed in a body, [decision 0028](decisions/0028-xyce-directives.md) item 2).
- `.include` and `.lib` statements are **opaque**: preserved verbatim, not resolved, not read, not indexed. The library may add an `.include` (Section 7.9) but never interprets one.
- The first physical line is always the `Title` (implicit unless it is a `.title` statement; the node records which). `.title` may also occur later and replaces the displayed title; both source nodes are retained. `.end` is required (Section 6.3, rule 2). See [decision 0002](decisions/0002-grammar-structure-policy.md).
- An **unknown dot-command** is preserved as `UnknownDirective(raw)` in ngspice: it is not topology, so preserving it is safe. LTspice stops at one and has a documented set, so its overlay has a **closed list**: the reference's untyped commands are `UnknownDirective`, anything else is a `ParseError`, and `.machine` is an `UnsupportedConstruct` ([decision 0009](decisions/0009-ltspice-dialect.md)). The xyce dialect has a closed list too ([decision 0028](decisions/0028-xyce-directives.md) item 1).
- An **unknown element letter** is an error (P5): an unparsed element would be a blind spot in the topology guarantee.

### 6.6 Opaque regions

`.control` ... `.endc` is matched as a single opaque block and preserved verbatim. It is not editable and not interpreted. (Rationale: it is a second language with its own dialect drift, and parametric work is done by running separate single-shot netlists.)

Conditional blocks (`.if` ... `.endif`) are likewise opaque: they are not parsed, and elements inside them are not indexed. A nested block has its own rule, so any line may follow its `.endif` ([decision 0021](decisions/0021-completeness-audit.md) item 2). Netlists whose topology depends on conditionals are out of scope (Section 7.8).

A `.lib name` … `.endl` block is opaque in a netlist. In a library file its lines are read as statements ([decision 0044](decisions/0044-library-sections.md)).

Opaque blocks are matched by grammar rules (nesting by recursion for `.if`), not by scanning. A `.control` or `.if` block after `.end` is a syntax error: the netlist ends at `.end`, even though ngspice would run a trailing `.control` block.

### 6.7 Device letters and dialects

A per-dialect matrix at `docs/grammars/<dialect>/devices.md` lists every device letter with its status: `supported`, `planned`, `error`, or `excluded` (a type the dialect has and the library will not read, refused with `UnsupportedConstruct`; [decision 0034](decisions/0034-xyce-digital-devices-and-exclusions.md) item 12). The same letter can mean different devices across dialects (e.g. `P`, `U`, `Y`), which is why a union grammar is not possible. Letters unique to a dialect (ngspice `N`; LTspice `@` and `&`; qspice's non-ASCII letters) live only in that dialect's overlay.

**Phasing.** Both phases are part of v1 (device letters per Section 19). Phase 1 is a gate: phase 2 starts only after the maintainer has confirmed the phase 1 result following a hands-on review. v1 is complete when every element type in the dialect's device matrix is **supported** and the full range of value specifications is covered (Section 6.4): by the end of phase 2, all ngspice and LTspice elements MUST be supported. While a letter was `planned`, a netlist containing it failed with `UnsupportedConstruct` (P5). Since M17 no letter is `planned`. `UnsupportedConstruct` is raised for three groups: the ngspice digital U and LTspice `.machine` ([decision 0020](decisions/0020-special-and-mixed-signal-devices.md) items 1 and 11), and the 58 Y types that `xyce-devices.json` marks `excluded` ([decision 0034](decisions/0034-xyce-digital-devices-and-exclusions.md) item 9). No key of any dialect is `planned`; the status and its loader path stay for a later dialect ([decision 0021](decisions/0021-completeness-audit.md) item 11, as amended by [decision 0035](decisions/0035-xyce-public-dialect.md) item 8).

---

## 7. Editing model (normative)

### 7.1 Statement classes

| Class | Contents | Permission |
|---|---|---|
| **Topology** | Element line structure: designator, element type, ordered node list; `.subckt` name, ports and body structure; `K` coupling targets; `.global` node declarations ([decision 0006](decisions/0006-document-layer-names-scope-and-diagnostics.md)) | Read-only |
| **Properties** | Numeric values, formulas, instance parameters, model name (same model type), `.param` definitions, `.model` parameters, source stimulus specs | Editable (`.param` and `.model` lines also addable and removable; [decision 0040](decisions/0040-statement-and-instance-parameter-edits.md)) |
| **Directives** | `.tran`, `.ac`, `.dc`, `.op`, `.options`, `.temp`, `.ic`, `.nodeset`, `.save`, `.meas`, `.step`, unknown dot-commands | Addable, replaceable, removable |
| **Opaque** | `.control` blocks, conditional blocks, `.lib` blocks of a netlist, `.include` / `.lib` statements | Contents untouchable; a whole item may be added, removed or replaced ([decision 0007](decisions/0007-edit-lifecycle-and-edit-semantics.md), amendment 1). An `.include` is added with `add_include` (Section 7.9) |

### 7.2 Allowed operations

The operations of this section are those of a `Netlist` and of a `Library`, a file that a netlist includes, with no title and an optional `.end` ([decision 0043](decisions/0043-library-files.md)). The caller chooses the class, since the text cannot tell. The two share their operations and checks and are not subclasses of each other.

- Set a numeric value, or replace it with a formula or parameter reference (`R1 a b 10k` → `R1 a b {Rx}`).
- Set or add an instance parameter on an existing element.
- Set an element's model name. The new model MUST resolve (via the symbol table) and MUST have the model type allowed for the element letter (R → `R`, C → `C`, L → `L`, D → `D`, Q → `NPN`/`PNP`, M → `NMOS`/`PMOS`/`VDMOS`, J → `NJF`/`PJF`, Z → `NMF`/`PMF`, and on LTspice also `NIGBT`/`PIGBT`; [decision 0014](decisions/0014-transistors.md); S → `SW`, W → `CSW`; [decision 0015](decisions/0015-controlled-sources.md); O → `LTRA`, U → `URC`, and on ngspice Y → `TXL`, P → `CPL`; [decision 0019](decisions/0019-transmission-lines.md); ngspice A and N → any type that is not built in; [decision 0020](decisions/0020-special-and-mixed-signal-devices.md)). An R, C or L line without a model may gain one after its value (on ngspice right after the nodes, the order it runs on all three; [decision 0036](decisions/0036-ngspice-model-before-value.md)), and its value may be removed when a model is present (the semiconductor form, where a value overrides the geometry). A model that does not resolve is an `EditError`, unless the caller passes `allow_external=True` (the default, `None`, means the same in a non-strict netlist; [decision 0041](decisions/0041-non-strict-mode.md)), with or without an `.include` or `.lib` in a searched scope; the edit is then made with the usual `UNRESOLVED_MODEL` diagnostic, info with such a source and otherwise a warning ([decision 0007](decisions/0007-edit-lifecycle-and-edit-semantics.md), [decision 0040](decisions/0040-statement-and-instance-parameter-edits.md)).
- Add or set a `.param` (upsert: the effective assignment of the name in the scope is replaced, otherwise a line is added); edit `.model` parameters.
- Remove a `.param` assignment with `remove_param_statement`; add a `.model` line with `add_model_statement`, or remove one with `remove_model_statement`. References left behind are diagnosed, not refused ([decision 0040](decisions/0040-statement-and-instance-parameter-edits.md)).
- Remove the model name of an R, C or L line that is complete without it (a value or a charge) with `remove_model` ([decision 0038](decisions/0038-ngspice-model-beside-the-charge.md)).
- Remove a named instance parameter with `remove_param`, or a `.model` parameter with `remove_model_param`; an X line's parameters are removed with `remove_param` too; flags, values and positional areas are not removed this way ([decision 0019](decisions/0019-transmission-lines.md), [decision 0040](decisions/0040-statement-and-instance-parameter-edits.md)).
- Set a switch's initial state (`on`, `off` or none) with `set_switch_state` ([decision 0015](decisions/0015-controlled-sources.md)).
- Replace the points of a TABLE, `table=`, FREQ or gate with `set_table`, and the coefficients of a POLY with `set_poly_coefficients` ([decision 0017](decisions/0017-tables-polynomials-and-transfer-functions.md)); the dimension, the control nodes and sources and a gate's inputs are topology and are not editable.
- Set a behavioural expression's text with `set_expression`, keeping its delimiters: B, the expression forms of E, F, G and H, C's charge, L's flux and an R, C or L formula value. The quantity and the form are not editable ([decision 0016](decisions/0016-behavioral-expressions.md)).
- Edit source stimulus specifications of existing sources: the DC value, the AC magnitude and phase, and the function, whole or one argument at a time, or remove it ([decision 0013](decisions/0013-stimulus-specs.md)).
- Add, replace or remove directives, with a placement strategy (`Placement.AFTER_TITLE`, `AFTER_LAST_PARAM`, `BEFORE_END`, `before(line)`, `after(line)`). `directives.set` upserts the singleton kinds (`.tran`, `.ac`, `.dc`, `.op`, `.temp`); the repeatable kinds are added, replaced or removed. Directive text may span several physical lines (a list of lines), joined with the file's line ending.
- Add, replace or remove a whole opaque item (`.control`, `.if` or `.lib` block, `.include` or `.lib` statement); its contents are never edited.
- Add an `.include` of a harness file as a directive.
- In a library file, edit the lines of a `.lib name` … `.endl` section as those of the file, through `Library.section()`; add, replace or remove a section whole. A section added or replaced whole may hold any topology, as an opaque item may ([decision 0044](decisions/0044-library-sections.md)).
- Inserted text follows the conventions of decision 0007 (line ending of the preceding line, lowercase dot-command keywords, `name=value`, nothing after `.end`). The API and the slots each operation edits: [docs/design/edit-layer.md](design/edit-layer.md).

### 7.3 Forbidden operations (raise `TopologyError` or have no API)

Adding, removing or reordering elements; changing any node of an element (in a library file, inside a section or outside one); changing an element's type or designator; renaming a net; adding or removing `.subckt` definitions or changing their ports; editing the contents of an opaque item (a change that cuts into one; whole items may be added or removed, Section 7.2).

### 7.4 Edit scope inside subcircuits

Elements inside `.subckt` are addressed by designator and definition scope (`scope=("amp",)`, a tuple of subcircuit names as in Section 8). An edit to the definition affects **every instance** and requires the explicit argument `in_definition=True`; a non-empty `scope` without it is an `EditError` ([decision 0007](decisions/0007-edit-lifecycle-and-edit-semantics.md)). The topology-safe per-instance alternative is an instance-parameter override on the `X` line (`X1 a b amp Rx=5k` where `.subckt amp` is defined elsewhere).

### 7.5 Edit plans

- An `Edit` is `(Span, replacement_text)` plus a reason string for diagnostics. An `EditPlan` is a list of edits.
- Application rules: edits are sorted by position; they MUST NOT overlap; zero-width insertions are allowed; multiple insertions at the same position keep their submission order; offsets always refer to the **original** text; the original `SourceText` is never mutated.
- Typical uses: value replacement (non-zero-width span), directive insertion (zero-width span at an anchor line boundary).
- Editing is immutable and eager ([decision 0007](decisions/0007-edit-lifecycle-and-edit-semantics.md)): each operation builds a plan against the current text, applies and verifies it, and returns a new `Netlist`. `Netlist.batch()` collects several operations into **one** plan with one re-parse and verification, all or nothing. Two edits to the same span in one plan are an `EditError`. Since each operation in a batch is computed against the netlist the batch was opened on, a second upsert of one target in a batch is also an `EditError`, raised when it is submitted, whether or not the target exists yet; nothing is merged and last-wins does not apply ([decision 0010](decisions/0010-phase-1-close-out.md) item 5). `Netlist.apply(plan)` applies a caller's plan with the same verification.

### 7.6 Write-time verification

On every applied plan, and again on `save()` (and on request via `verify()`):

1. Apply the plan to the original text.
2. Re-parse the result with the same dialect and `rkm` option. A parse failure is an `EditError` carrying the `ParseError`, and nothing is written.
3. Compute the topology signature of the result and compare with the signature taken when the original file was loaded. Any difference raises `TopologyViolation`. No edit may cut into an opaque item (`.control`/`.if`/`.lib` block, `.include`/`.lib` statement; [decision 0012](decisions/0012-carried-limits.md) item 1) of the original text: an edit leaves it alone or covers it whole (`TopologyViolation`; checked right after the splice, since the signature does not cover opaque content).
4. Check that all text outside edited spans is identical to the original. This check is always on.
   For a library with sections, each section that no edit covers whole must still be there with its name and its topology signature, no section may appear that no edit wrote whole, and no edit changes a section's `.lib` or `.endl` line alone ([decision 0044](decisions/0044-library-sections.md)).
5. Slot check: each edited slot re-parses as a node of the expected kind whose text is exactly the replacement. This verifies where an edit landed (`1k 2k` as a value would add a model); it does not validate the caller's value ([decision 0007](decisions/0007-edit-lifecycle-and-edit-semantics.md)).

`save()` encodes in the original encoding (`EncodingError` before anything is written) and writes atomically.

### 7.7 Topology signature

The signature is a canonical, hashable, ordered value built from typed nodes, using the **exact text** of every topology token (not the case-folded names): for every element, `(scope_path, designator, element_type, ordered_nodes)`; for every subcircuit, `(name, ordered_ports)`; for every subcircuit instance, its connections and referenced subcircuit name; for every `K` line, its inductor references; for every F, H and W line, a `control` entry for each controlling source, in line order: one for the linear form, N for POLY, none for an expression form ([decision 0015](decisions/0015-controlled-sources.md) item 3, [decision 0017](decisions/0017-tables-polynomials-and-transfer-functions.md) item 2); for every ngspice A line, a `ports` entry (each port's position, vector flag and type, and each connection's type, nodes and `null`) and a `control` entry for each `%vnam` source ([decision 0020](decisions/0020-special-and-mixed-signal-devices.md) item 4); and the `.global` node set ([decision 0022](decisions/0022-v1-record-corrections.md) item 2). Comments, whitespace, values, params, other directives and the contents of opaque blocks are excluded. Exact text is stricter than net identity, so a change that only alters case is caught at save. It has a stable `digest()` (SHA-256 of a canonical encoding) so it can be logged and compared across runs ([decision 0006](decisions/0006-document-layer-names-scope-and-diagnostics.md); encoding in [document-layer.md](design/document-layer.md)).

### 7.8 Known limits (documented, not solved)

- **Expressions can hide connectivity.** A behavioral source formula such as `V(n1)*2` depends on nets not in the element's node list. The library guarantees node-list topology only: the reads stay out of the signature, and `Netlist.expression_reads` reports them, with `UNRESOLVED_NODE` for a node no element connects to ([decision 0016](decisions/0016-behavioral-expressions.md)). An xyce `.FUNC` body gives no reads: Xyce resolves its `V()` and `I()` at each call, in the caller's scope ([decision 0032](decisions/0032-xyce-controlled-sources-and-switches.md) item 7).
- **`.include` / `.lib` content is outside the parsed file.** These statements are opaque and never resolved or read. Topology, symbol tables and reference resolution cover the main file only; references to models, subcircuits or params defined in included files are not visible to the library. What an added or removed `.include`/`.lib` changes, and what an added or removed `.if` block contains, is not verified.
- **`.lib name` … `.endl` blocks are opaque.** Their contents are not read and are not topology ([decision 0012](decisions/0012-carried-limits.md)). Solvers read such a block only from a library file, and a `Library` reads its lines ([decision 0044](decisions/0044-library-sections.md)). There a section's names are looked up in that section alone, so a name that the lines outside the sections or another section define is reported as info, although a solver may find it.
- **The netlist that includes a library is not read.** A library's top level may be completed by it, so a name looked up through the top level and not found is info; its `.global` nodes and, on xyce, its `.PREPROCESS` lines are not seen ([decision 0043](decisions/0043-library-files.md)).
- **Conditional blocks are opaque.** Netlists in which `.if`/`.else`/`.endif` changes topology are explicitly out of scope; the topology guarantee does not extend into conditional blocks.
- **LTspice and Xyce node names can reach into an instance.** LTspice connects a node named `<instance>:<node>` to that node inside the instance, which the reference does not document; Xyce does so for an internal node of the instance's definition (`X1:m`, `X1:X2:m`), as its manual describes. The library keeps such a name as a net of its own, so the topology view and the signature do not show the join. A `NODE_INTO_INSTANCE` diagnostic flags it ([decision 0009](decisions/0009-ltspice-dialect.md); `docs/grammars/ltspice/names.md` N11; for xyce, [decision 0027](decisions/0027-xyce-structure-names-and-values.md) item 4 and `docs/grammars/xyce/names.md` N7).
- **LTspice and Xyce controlling sources can reach into an instance.** LTspice reads an F, H or W controlling source named `<instance>:<source>` as that source inside the instance; Xyce does so too, and in `I(X1:Vq)`. The library keeps the name as text and reports `UNRESOLVED_ELEMENT` as info ([decision 0015](decisions/0015-controlled-sources.md); on xyce, when the instance holds that V, [decision 0032](decisions/0032-xyce-controlled-sources-and-switches.md) item 5).
- **An omitted transistor substrate is implicit.** A 3-node Q connects its substrate to ground in ngspice ("When unspecified, ground is used"). A MOSFET is not affected: a 3-node M is a VDMOS, which has no bulk, and a 3-node NMOS or PMOS line stops ngspice. The signature and the topology view record only the written nodes ([decision 0014](decisions/0014-transistors.md)).
- **Xyce's `.PREPROCESS REMOVEUNUSED` is not modelled.** Xyce removes each listed device whose terminals are one node. The library reads the line as an untyped directive, and the topology view and the signature keep every device as written ([decision 0031](decisions/0031-xyce-transistors.md) item 10).
- **Xyce's reading flags are not modelled.** The library reads an xyce netlist as Xyce does with no command-line flags: `a` is not a scale factor, only `:` separates instance paths, and a repeated `.param` resolves to its first definition (`docs/grammars/xyce/scoping.md` S3). A netlist meant for `-hspice-ext` or `-redefined_params` may read differently in Xyce ([decision 0035](decisions/0035-xyce-public-dialect.md) item 8).
- **Replacement text is not validated.** In v1 the caller is responsible for the validity of the text it supplies. The library may take on more validation as the grammar matures.

### 7.9 Test harnesses

Adding sources, loads or probes changes the circuit and is out of scope. A separate tool prepares a harness (a file referring to existing net names); this library permits adding an `.include` directive that pulls it in (and adding, removing or replacing whole opaque items, Section 7.2). What such an item brings in is outside the check of 7.6.

---

## 8. Semantic layer (v1 scope: symbol tables and read-only queries)

In scope:

- **Element index** by designator and definition scope. The index addresses definition scopes, not expanded instances: a scope is a tuple of subcircuit names (`()` for the top level, `("amp",)`, `("amp", "inner")`). There is no string path form and no instance-expanded view ([decision 0006](decisions/0006-document-layer-names-scope-and-diagnostics.md)).
- **Symbol tables:** `params`, `models`, `subckts` with lookup by name.
- **Reference resolution** (read-only): element → model; subcircuit instance → definition; formula → parameter names. Parameter-name extraction from a formula is a best-effort identifier scan, not an evaluator; function names are excluded using a per-dialect list; limits are documented.
- **Topology queries:** `nets()`, `elements_on_net(net)`, `connections(designator)`, subcircuit ports. These let external tools (e.g. the harness tool, the controller's consistency checks) validate against the netlist without writing their own parser.
- **Diagnostics:** unresolved model/subckt/param references, duplicate definitions, dialect-gated syntax. Diagnostics are data, not exceptions.
- **Names and net identity:** case sensitivity of designators, models, params and subcircuits, and the identity of nets (including ground aliases), are defined per dialect in `docs/grammars/<dialect>/names.md`: ASCII lower-casing for ngspice, Unicode case folding after NFC for LTspice ([decision 0009](decisions/0009-ltspice-dialect.md)). The parse result carries the dialect. All queries use these rules; the topology signature uses the exact text of each token (Section 7.7, decision 0006).
- **Scoping:** parameter scoping rules are defined per dialect in `docs/grammars/<dialect>/scoping.md`. Simulators are reported to differ here; the behavior MUST be validated against the solver before being relied on. Until then v1 documents a simple scope model and its limitations. For ngspice (validated on ngspice 47): models and subcircuits are local to the definition that contains them and visible in nested definitions (manual §2.6.1, which the solver follows where §2.11.4 calls them global); a reference is resolved in its own scope, then each enclosing scope, independent of file order.

Out of scope: expression evaluation, unit arithmetic, hierarchy flattening, model-parameter validation.

---

## 9. Dialect support

### 9.1 Targets

| Dialect | Input | Notes |
|---|---|---|
| **ngspice** | `.cir`, `.sp`, `.net`, KiCad-exported netlists | Primary target. Reference: ngspice manual, SPICE3 manual. |
| **LTspice** | `.net` / `.cir` netlists | Netlists **only**. `.asc` schematics are converted by an external LTspice netlist-export step; the library never reads `.asc`. Reference: `analogdevicesinc/ltspice-reference`. |
| **xyce** | `.cir` netlists for Xyce | Added after 1.0 ([decision 0026](decisions/0026-the-xyce-dialect.md), [decision 0035](decisions/0035-xyce-public-dialect.md)). References: the Xyce Reference Guide and Users' Guide 7.10 (`[xyce-ref]`, `[xyce-ug]`). Solver: XyceNF 7.10, validated on Windows. |

LTspice generates a netlist from the command line with `-netlist`, verified on Windows (LTspice 26.1.1) and documented in `docs/usage/ltspice-export.md`; a local test re-exports each fixture ([decision 0009](decisions/0009-ltspice-dialect.md)). Linux and macOS are not verified. Edits made to the exported netlist do not flow back to the `.asc`.

### 9.2 Planned

**qspice**, from spicelib's dialect list. Its device letters collide with other dialects, so it is a separate overlay, as xyce is. Its plan is [qspice-plan.md](design/qspice-plan.md) (DRAFT); xyce's was [xyce-plan.md](design/archive/xyce/xyce-plan.md).

### 9.3 Adding a dialect (checklist)

1. Add a registry entry and, while the dialect is built, a hidden `Dialect` instance in `dialects.py`, reachable only by an internal name and guarded by an architecture test; every per-dialect table that a load of the dialect reaches gets an entry, so a missing one fails loudly. The public enum member is added after the dialect's completeness review, and the internal name stays as its alias ([decision 0026](decisions/0026-the-xyce-dialect.md) item 4; xyce: [decision 0035](decisions/0035-xyce-public-dialect.md) item 1).
2. Create `grammar/<dialect>.lark` (overlay on `core.lark`); build under `strict=True`.
3. Create `docs/grammars/<dialect>/` with `devices.md`, `names.md`, `scoping.md`, `numbers.md`, and one spec entry per construct.
4. Add dialect-specific nodes only where semantics differ; reuse common nodes otherwise.
5. Add corpus fixtures with provenance, and tests for every spec entry.
6. Add solver-backed tests if the solver is obtainable (optional).
7. Update `CHANGELOG.md` and the supported-dialects table in the README.

---

## 10. Testing strategy (normative)

### 10.1 Principles

- The **majority of coverage is solver-free.** Most assertions are about text: the output netlist has exactly the expected diff.
- Solver runs are an **additional validation layer** for more complex edits and for validating documented behaviors.
- Every supported construct has at least one accept test. Every forbidden operation has a negative test.

### 10.2 Tiers

| Tier | Scope | Examples |
|---|---|---|
| T1 Unit | values, spans, transformer | span arithmetic; `2k7` stored verbatim |
| T2 Grammar conformance | spec entry ↔ tests | accept and reject examples per construct, per dialect |
| T3 Round-trip | byte-exact identity | CRLF, mixed endings, missing final newline, BOM, tabs, trailing whitespace, blank lines, non-ASCII `µ`, continuations |
| T4 Edit (golden diff) | input + operation → expected output | assert only the intended lines changed, via diff |
| T5 Property-based (Hypothesis) | invariants over generated netlists | round-trip identity; any sequence of allowed edits preserves the topology signature; edits are idempotent |
| T6 Negative | forbidden or malformed | forbidden ops raise; unknown element letter errors with position; wrong-type value edits raise |
| T7 Architecture | structure of `src/` | no `subprocess`/`os.system` imports; layering respected (e.g. `import-linter`); every `.lark` builds with `strict=True`; no GPL dependency in runtime requirements |
| T8 Solver-backed (optional) | acceptance and results | Section 10.3 |
| T9 Differential (optional, dev-only) | compare against spicelib on inputs authored here | Section 12 |

### 10.3 Solver-backed tests

- **Location:** solver-launching code lives only under `tests/` (`tests/support/solvers.py`).
- **Discovery:** environment variable (`NGSPICE_EXE`, `LTSPICE_EXE`, `XYCE_EXE`), then `PATH`, then platform default install locations.
- **Markers:** `@pytest.mark.solver("ngspice")` / `("ltspice")` / `("xyce")`. If the solver is absent the test skips with a clear reason. `--require-solver <name>` turns a missing solver into a failure for jobs that are supposed to have it.
- **What they check:** (a) solver accepts the netlist; (b) results move as expected after an edit (e.g. a divider ratio against its closed form); (c) an unedited round-trip yields identical results; (d) each documented behavior that is marked solver-validated.
- **Hygiene:** temporary directory per run, batch mode only, timeout, no GUI. Record solver name and version with every result; spec entries record which versions a behavior was validated on. The test session header names each discovered solver with its version and path.
- **Harness** (decision 0008): ngspice tests run through `tests/support/ngspice.py`, which always writes a raw file (`-r`) and reads results from it; a file without an analysis line gets an `.op` line, added with the edit API.
- **LTspice harness** ([decision 0009](decisions/0009-ltspice-dialect.md)): tests run through `tests/support/ltspice.py`, which uses `-b -ascii`; the raw reader is shared (`tests/support/raw.py`). LTspice raw files, logs and timings are never committed. For (c), raw files are compared without `Title:` (the absolute path) and `Date:`. A manifest's `solver` field may also be `{"warning": "<text>"}`, the one message a run may write as a `file(line):` line.
- **Xyce harness** ([decision 0026](decisions/0026-the-xyce-dialect.md) item 3): tests run through `tests/support/xyce.py`, which writes an ASCII raw file (`-r … -a`, read by `tests/support/raw.py`) or, for the analyses on which `-r` aborts Xyce, the `.prn` file of the `.print` lines. Forms that may hang Xyce are never run. Xyce raw files and logs are never committed.
- **Fixtures** (decision 0008): (a) and (c) run every accept fixture of the corpus. A fixture's manifest entry may carry a `solver` field: `{"skip": "<reason>"}`, or `{"stubs": {"<include path>": "<stub>"}}` and/or `{"harness": "<stub>"}`; stub files stand in for includes kept outside the repository and are wired in with the edit API. For (c), a fixture and its unedited `load(...).save(...)` copy must give identical raw files except the `Date:` line.
- **Environment:** LTspice-backed tests run locally on a Windows machine with LTspice installed. **CI installs no solver in v1,** so the solver tests skip there, and the local run with each solver stays required ([decision 0011](decisions/0011-ci-and-release-scope.md)). LTspice-generated netlist fixtures are committed so the LTspice grammar is fully testable offline.
- **Optional:** version-stamped observation files committed from solver runs, so offline CI can compare against recordings, refreshed by a scheduled job.

### 10.4 Coverage requirements

- 100% of constructs marked `supported` in the spec entries have at least one accept test outside `tests/solver/`, and each test reference names a `def` (checked in CI; the refusal entries are the exception). An accept test is recognised by its name: one with no `reject`, `refus` or `unsupported` in it, a heuristic that does not read the assertions. Each grammar README's "Validation status" table reports every entry's status and test counts ([decision 0021](decisions/0021-completeness-audit.md) item 8).
- Line coverage target: see Section 19.
- Solver-validated status is tracked per spec entry; it is not a coverage gate in v1.

### 10.5 Corpus and provenance

Fixtures live in `tests/corpus/<dialect>/<family>/`, each family with a manifest recording origin (authored here, export of an own KiCad project, LTspice export of an own circuit, derived from a manual), license, author and date. See Section 12. The family `solver_stubs` holds stand-ins for include files kept outside the repository and solver output samples (`raw/`); stubs are only included by a solver, never parsed by the library (decision 0008).

---

## 11. Reference manuals and validation (normative)

### 11.1 References

| Dialect | Reference |
|---|---|
| ngspice | [ngspice manual (HTML)](https://ngspice.sourceforge.io/docs/ngspice-html-manual/manual.xhtml); [PDF](https://ngspice.sourceforge.io/docs/ngspice-manual.pdf). Cited as `[ngspice-manual] §<section> "<title>"`; edition and access date in `docs/references.md`. |
| SPICE3 (background) | https://www.macspice.com/ug/sec1.html |
| LTspice | https://github.com/analogdevicesinc/ltspice-reference. Cited as `[ltspice-ref] <FILE>.md "<heading>"`; commit and access date in `docs/references.md` ([decision 0009](decisions/0009-ltspice-dialect.md)). |

### 11.2 Spec entries

Each supported construct has an entry under `docs/grammars/<dialect>/` with front matter and a short paraphrased description:

```yaml
id: NG-NUM-004
dialect: ngspice
construct: RKM numeric notation (2k7, 100R)
manual_ref: ngspice manual, numeric/RKM section (record exact section)
status: documented        # documented | observed | validated | disputed
validated_on: []          # [{solver: ngspice, version: ..., date: ...}]
tests: [tests/grammar/ngspice/test_numbers.py::test_rkm_*]
notes: accepted by ngspice only in LTspice-compatibility mode (per manual); verify
```

Status meanings (decision 0008), checked by `tests/architecture/test_spec_coverage.py`:

- `validated`: the manual describes the construct, and the solver reads every form the library **accepts** the way the library models it. Forms the library rejects but the solver tolerates are rows in `discrepancies.md`; they do not change the status. Needs `validated_on` and a `tests/solver/` test.
- `observed`: the manual is silent, and the library's behavior rests on the solver (§11.3 rule 3). Needs `validated_on` and a `tests/solver/` test.
- `disputed`: the solver reads a form the library accepts differently from the library's model, and the library does not flag it. Needs a `discrepancies.md` row naming the id.
- `documented`: no solver evidence. Needs a `validation_note:` saying why the solver cannot decide.

The text inside an opaque item (`.control`, `.if` and `.lib` blocks, including the `.if` condition, and `.include`/`.lib` statements) is not part of the library's model (decision 0007 amendment 1: opaque contents are a black box). How the solver reads that text does not decide the status, and a difference goes in `discrepancies.md`. Opaque items are not checked: a netlist that is well-formed for the library but fails in the solver because of opaque text is the netlist's error, not the library's.

`validated_on` items are appended when an entry is re-validated, never replaced. Rule tables (`names.md`, `scoping.md`) follow the same rules, with one `Validated on:` line per document.

### 11.3 Rules

1. A manual statement is a hypothesis. The library relies on a behavior only after a test exists for it.
2. Where the manual and the solver disagree, record both in `docs/grammars/<dialect>/discrepancies.md`. The grammar follows the manual (strict reading); solver leniency is not accepted, and is recorded so users can be told why a file the solver runs is rejected. Non-strict mode reads some of these forms; one is added only after a solver has run it with the same result as its strict form ([decision 0041](decisions/0041-non-strict-mode.md)). Where the manual is silent, behavior observed from the solver may be encoded only as a spec entry marked `observed` (rule 3). The LTspice references are thinner than the ngspice manual, so more LTspice behavior will rest on `observed` entries. On xyce each difference has a category that says which side the library follows, the manual or the solver ([decision 0029](decisions/0029-xyce-discrepancy-categories.md)). On ngspice its `manual-error` category, where the manual documents a form the solver refuses and the library follows the solver, applies to the model order of R, C and L ([decision 0036](decisions/0036-ngspice-model-before-value.md)) and to commas up to the model ([decision 0037](decisions/0037-ngspice-commas-near-the-model.md)).
3. If the solver accepts something the manual does not mention, mark it `observed` and include it only with a test.
4. Spec entries cite manual sections; they paraphrase and do not paste tables or long passages (copyright, and the repository is MIT).

---

## 12. Licensing and provenance (normative)

- **License:** MIT. Runtime dependencies MUST be permissively licensed (Lark is MIT; verify when pinning).
- **spicelib is GPL-3.0.** No code, test files, or fixtures may be copied or closely adapted from it. spicelib's issue titles and changelog may be used as *facts* about which cases matter (e.g. RKM values, KiCad `.title`, hierarchical net names); its test sources MUST NOT be read for the purpose of reproducing them.
- **Allowed sources:** content authored in this repository; exports from the maintainer's own KiCad projects; LTspice exports of circuits authored here; behaviors observed from solvers; paraphrased manual content with citations.
- **Needs verification before use:** any file from ngspice or LTspice distributions (licenses are mixed per directory/file). `analogdevicesinc/ltspice-reference` is Apache-2.0 (verified 2026-10-31).
- **The ngspice manual is CC-BY-SA 4.0.** ShareAlike applies to adaptations of the manual, so its tables, examples and passages are not copied into the repository. Spec entries cite sections and state facts in the project's own words (§11.3 rule 4), which keeps the MIT-licensed repository outside ShareAlike.
- **LTspice evidence** ([decision 0009](decisions/0009-ltspice-dialect.md)): only syntax facts are recorded. LTspice raw files, logs, and timing or performance numbers are never committed; the built-in LTspice Help is not cited or copied.
- **Xyce** ([decision 0026](decisions/0026-the-xyce-dialect.md)) is GPLv3: its source code, including the headers installed with it, is never read. Its manuals, `[xyce-ref]` and `[xyce-ug]`, are cited by section and page and paraphrased. Running the binary is allowed; its raw files and logs are made at test time and not committed.
- **QSPICE's built-in help** ([decision 0025](decisions/0025-qspice-help-as-reference.md)) is the qspice manual, cited by topic and paraphrased, with quotations of a few words at most. The help and extracts from it are never committed or distributed, and QSPICE's raw files, logs and timing numbers are not committed.
- **Optional oracle:** spicelib MAY be installed as a dev-only dependency group for differential tests (T9). It MUST NOT appear in runtime requirements or published extras, its code MUST NOT be vendored, and T9 tests skip when it is absent.
- **Contributors and agents:** `CONTRIBUTING.md` and `AGENTS.md` MUST state that GPL-derived code or tests are not accepted and that sources are declared in the corpus manifest. Clean-room discipline is process hygiene and an audit trail, not a legal guarantee; training-data exposure of agents cannot be fully excluded. Consider a legal review of this policy.
- `docs/provenance.md` records the policy and each fixture family's origin.

---

## 13. Project infrastructure

- **Python:** minimum version per Section 19. Full type annotations; `py.typed` shipped.
- **Packaging:** `pyproject.toml` (PEP 621), `src/` layout, Lark `.lark` files included as package data. Versioning: SemVer; the version is set in `pyproject.toml`, and the release workflow refuses a tag that does not match it ([decision 0018](decisions/0018-pypi-publication.md) item 3).
- **Dev environment:** `uv` with the committed lockfile `uv.lock`.
- **Lint/format:** `ruff`. **Types:** `mypy --strict` (or pyright). **Tests:** `pytest`, `pytest-cov`, `hypothesis`.
- **Pre-commit hooks:** ruff, ruff-format, mypy, YAML/TOML checks, merge-conflict check. Hooks that rewrite whitespace or line endings (`trailing-whitespace`, `end-of-file-fixer`, `mixed-line-ending`) MUST exclude `tests/corpus/` and golden files, because those files intentionally contain trailing whitespace, CRLF, and missing final newlines.
- **`.gitattributes`:** `tests/corpus/** -text` (and golden outputs) so Git never converts line endings in fixtures.
- **GitHub Actions** ([decision 0011](decisions/0011-ci-and-release-scope.md)):
  - lint + type check;
  - test matrix across Linux and Windows and supported Python versions, which includes the strict grammar build, spec-coverage, docs link and coverage checks;
  - Dependabot for actions and dependencies.
- **Merging:** one pull request per milestone, merged after review and only when CI is green. A ruleset protects `main`: changes arrive by pull request, and the CI jobs must pass before a merge ([decision 0023](decisions/0023-v1-beta-release.md) item 3).
- **Not in v1:** macOS and a solver in CI.
- **Releases:** a release workflow publishes a GitHub Release to PyPI through Trusted Publishing ([decision 0018](decisions/0018-pypi-publication.md)); the first was the `0.5.0` alpha. What a version number promises is in §18.
- **LTspice:** no CI job in v1; local procedure documented in `docs/testing.md`.

---

## 14. Documentation plan

```
docs/
  architecture.md          this file
  design/                  deeper design notes (edit plans, topology signature, lexing); README.md indexes them; archive/ holds completed work records
  usage/                   quick start, editing recipes, LTspice export, error reference
  grammars/<dialect>/      devices.md, names.md, numbers.md, scoping.md, discrepancies.md, spec entries
  testing.md               tiers, running solver tests locally, writing golden tests
  provenance.md            licensing policy, corpus origins
  references.md            editions, commits and access dates of the cited references
  decisions/               short decision records (NNNN-title.md)
```

Rules: documentation changes ship in the same change as the code; usage examples are executed in CI (doctest or `pytest --doctest-glob`); public API has docstrings; a decision record is required for any change to a normative section.

---

## 15. Agent working agreement (source for `AGENTS.md`)

1. Read `docs/architecture.md` before changing code; follow the layering rule.
2. Never weaken an invariant (round-trip, topology, strict grammar) to make a test pass; raise it instead.
3. Build every grammar with `strict=True`; a conflict is a defect.
4. Every new construct needs a spec entry, tests, and a manual citation.
5. Do not read or reproduce GPL-licensed sources (including spicelib tests); declare fixture origins.
6. Do not add solver launching to `src/`.
7. Do not resolve items in Section 21 silently.
8. If the project uses OpenSpec, `openspec/config.yaml` should point to this document for project-level principles.

---

## 16. Public API

The public API is specified in [docs/design/edit-layer.md](design/edit-layer.md) (editing; [decision 0007](decisions/0007-edit-lifecycle-and-edit-semantics.md)) and [docs/design/document-layer.md](design/document-layer.md) (loading and queries). Its runnable examples are in the usage guides, chiefly [docs/usage/editing.md](usage/editing.md), which `tests/test_usage_docs.py` executes. Every edit method returns a new, verified `Netlist`. What is public, and what SemVer covers, is in §18.

---

## 17. Errors and diagnostics

```
SpiceNetlistError
├── ParseError            (line, column, source excerpt with caret)
├── UnsupportedConstruct  (known to exist in the dialect, not read: the ngspice digital U, LTspice .machine and the excluded xyce Y types)
├── EditError             (invalid edit: wrong value kind, unresolved model, ambiguous scope)
├── TopologyError         (operation not permitted)
├── TopologyViolation     (write-time check failed; nothing written)
└── EncodingError         (source bytes could not be decoded or text could not be encoded)
```

Diagnostics (non-fatal, code + location): `UNRESOLVED_MODEL`, `UNRESOLVED_SUBCKT`, `UNRESOLVED_PARAM`, `UNRESOLVED_ELEMENT`, `DUPLICATE_DEFINITION`, `DUPLICATE_ELEMENT`, `SUBCKT_PORT_MISMATCH`, `PARAM_USED_BEFORE_DEFINITION`, `MODEL_TYPE_MISMATCH` (an element's resolved model has a type not allowed for its letter; warning; [decision 0007](decisions/0007-edit-lifecycle-and-edit-semantics.md)), `ENDS_NAME_MISMATCH`, `DIALECT_GATED_SYNTAX`, `RKM_SOLVER_MISMATCH` (an RKM value the solver reads differently from IEC 60062; [decision 0004](decisions/0004-element-and-value-grammar.md)), `UNTYPED_DIRECTIVE_PRESERVED` ([decision 0012](decisions/0012-carried-limits.md)), `NODE_INTO_INSTANCE` (an LTspice or Xyce node name that reaches into an instance; [decision 0009](decisions/0009-ltspice-dialect.md), [decision 0027](decisions/0027-xyce-structure-names-and-values.md) item 4), `CONTROL_SOURCE_MISMATCH` (an F, H or W controlling source that is not a V; warning; [decision 0015](decisions/0015-controlled-sources.md) item 5, listed by [decision 0022](decisions/0022-v1-record-corrections.md) item 3), `UNRESOLVED_NODE` (an expression reads a node no element connects to; [decision 0016](decisions/0016-behavioral-expressions.md)), `FRA_PROBE_IN_IMPEDANCE_MODE` and `FRA_RANGE_MISSING` (LTspice `&` and `@` lines that LTspice stops on; [decision 0021](decisions/0021-completeness-audit.md) item 5), `DIGIT_LEADING_MODEL` (an ngspice R whose model starts with a digit, which ngspice uses only after a plain number; warning; [decision 0036](decisions/0036-ngspice-model-before-value.md) item 8), `MODEL_IGNORED` (a model beside an ngspice C's charge `q=`, which ngspice ignores; warning; [decision 0038](decisions/0038-ngspice-model-beside-the-charge.md) item 1). On xyce only ([decision 0035](decisions/0035-xyce-public-dialect.md) item 8): `INDENTED_LINE_IGNORED` (an indented line, which Xyce reads as a comment; [decision 0027](decisions/0027-xyce-structure-names-and-values.md) item 1), `LIB_EXTRA_ENTRIES` (a `.LIB` call naming more than one entry, of which Xyce loads the first; info; decision 0027 item 7), `NUMERIC_MODEL_NAME` (a `.model` whose name reads as a number; decision 0027 item 5), `UNRESOLVED_DATA` (a `DATA=` field that names no `.DATA` table), `ANALYSIS_IGNORED`, `STEPPED_ANALYSIS_FIELD`, `STEP_IGNORED`, `STEPS_WITH_OP`, `IC_WITH_NODESET`, `MEASURE_MODE_MISMATCH` and `CONDITION_IGNORED` (directives Xyce does not run or apply as written; [decision 0028](decisions/0028-xyce-directives.md) items 6, 8 and 9), `PRINT_TYPE_MISMATCH` (a `.PRINT` type that disagrees with the analysis; [decision 0029](decisions/0029-xyce-discrepancy-categories.md) item 5) and `NODE_COUNT_MISMATCH` (a Q, M, J or Z line whose node count the LEVEL of its model does not take; [decision 0031](decisions/0031-xyce-transistors.md) item 5). On LTspice and xyce only: `MISSING_INSTANCE_PARAM` (an `X` line leaves out a parameter that its subcircuit reads without a default; on its subcircuit name; warning, info when the definition's scopes have an unread source; [decision 0040](decisions/0040-statement-and-instance-parameter-edits.md) item 1). `TITLE_LOOKS_LIKE_STATEMENT` (a netlist whose line 1 starts with a dot-command of the dialect other than `.title`; on the command; warning) and `TITLE_IGNORED` (`.title` in an xyce library, which Xyce ignores; warning) come with library files ([decision 0043](decisions/0043-library-files.md)); `ENDL_NAME_MISMATCH` (the `.endl` name of a library section differs from its opening name; info) with library sections ([decision 0044](decisions/0044-library-sections.md)).

In a non-strict netlist only, `NON_STRICT_SYNTAX` marks each form that strict mode refuses (warning; [decision 0041](decisions/0041-non-strict-mode.md)).

A `Diagnostic` is a frozen record `(code, severity, message, span, line, column)`; `severity` is `"warning"` or `"info"`. `Netlist.diagnostics` is computed once at load, in source order, and diagnostics are never raised. Severities ([decision 0006](decisions/0006-document-layer-names-scope-and-diagnostics.md)): `DUPLICATE_DEFINITION` is info for a repeated `.param` and a warning for a repeated `.model` or `.subckt`; `NODE_INTO_INSTANCE` is info when the definition is in an include, otherwise a warning; `ENDS_NAME_MISMATCH`, `DIALECT_GATED_SYNTAX` and `UNTYPED_DIRECTIVE_PRESERVED` are info; an `UNRESOLVED_*` diagnostic is info when an opaque `.include` or `.lib` statement or an opaque `.if` or `.lib` block (not a `.control` block) stands in one of the scopes searched, since the name may be defined there ([decision 0012](decisions/0012-carried-limits.md) item 5), or when the name reaches into a subcircuit instance of its scope, which the solver reads and the library does not resolve (LTspice `X1:Vq`, [decision 0015](decisions/0015-controlled-sources.md) item 4; the expression reads of [decision 0016](decisions/0016-behavioral-expressions.md) item 6), otherwise a warning ([decision 0022](decisions/0022-v1-record-corrections.md) item 5); the rest are warnings.

---

## 18. Compatibility and versioning

From 1.0.0 the project follows SemVer ([decision 0024](decisions/0024-the-1-0-public-api.md)); every change is listed in `CHANGELOG.md`.
Removing a form from non-strict mode needs a major version ([decision 0041](decisions/0041-non-strict-mode.md)).

- **Public API:** the names in `netlistmod.__all__`, with the documented attributes, methods and parameters of those objects. Submodules are internal, even where a name has no underscore; import from `netlistmod`.
- **Covered:** public names; the signatures of public functions, classes and methods (parameter names, keyword-only parameters, defaults); the exception classes, their hierarchy and the class raised for a documented condition. A change to these needs a major version.
- **Best-effort, not covered:** dataclass fields and their types, diagnostics (codes, severities and when they are reported), the topology signature's entries and `digest()`, the exact text an edit inserts, type annotations, message text, `repr` and `str`. A change is listed in the CHANGELOG.
- **Growth:** a minor release may add `Dialect` members, node classes, members of the public unions (`TopLevelItem`, `BodyItem` and others) and values of `Literal` vocabularies; exhaustive matches keep a default case (decision 0024 item 11).
- **Grammar:** the grammar follows the reference editions in `docs/references.md` (P5).
  - **Minor:** accepting a new form, or reading one that raised `UnsupportedConstruct`. Refusing a form the reference does not allow is a correction; it ships in a minor release (never a patch), listed as "Refused".
  - **Major:** refusing a form the reference allows, changing the node type of a correct reading, or removing an exception of §19 decision 21.
  - **Misreads:** fixing one is minor and listed.
- **Deprecation:** a public name or behaviour to be removed raises `DeprecationWarning` for at least one minor release, with its replacement in the CHANGELOG, and is removed only in the next major.
- **Python:** every CPython release from 3.11 in bugfix or security support, tested on Linux and Windows. A version is added in a minor release, and dropped only after its end of life, in a minor release, with `requires-python` raised.
- **Solvers:** `validated_on` in each spec entry records where a behaviour was checked. It is evidence, not a support promise. A new solver version is re-validated by appending to it; a difference is a `discrepancies.md` row, and changes the grammar only under the rule above.

---

## 19. Confirmed decisions

| # | Issue | Decision |
|---|---|---|
| 1 | Package and import name | `netlistmod` |
| 2 | Minimum Python version | 3.11 ([decision 0045](decisions/0045-python-3-11.md)) |
| 3 | Build backend / dev tooling | hatchling + uv |
| 4 | Type checker | mypy `--strict` |
| 5 | Grammar composition mechanism | implementer's choice (Lark `%import` vs. concatenation), subject to strict build per dialect |
| 6 | Device-letter phasing | Phase 1: R, C, L, V, I, D, X, K plus common directives. Phase 2: Q, J, M, E, F, G, H, B, S, W, T, plus the remaining ngspice letters A (XSPICE code models), N, O, P, U, Y, Z and every LTspice device letter not in phase 1 (the LTspice matrix is written in M8). By the end of phase 2 all ngspice and LTspice elements MUST be supported. Both phases are v1; phase 2 starts after the maintainer's hands-on review of phase 1. |
| 7 | Empty `.title` | Accept (title text optional) |
| 8 | Handling of RKM `M` ambiguity | add compatibility mode option to interpret values for R and C per RKM with automatic fallback to standard SPICE notation. |
| 9 | `.control` blocks | Opaque, preserved verbatim |
| 10 | Unknown dot-commands | Preserved as `UnknownDirective` |
| 11 | Line-coverage target | 90% |
| 12 | Scoping model for `.param` in subcircuits | Document a simple model; validate per dialect against the solver |
| 13 | Handling of `.include`/`.lib` | Opaque statements in v1: not resolved, read or indexed. Conditional blocks are also opaque; topology-changing conditionals are out of scope |
| 14 | ngspice job in CI | None; CI installs no solver ([decision 0011](decisions/0011-ci-and-release-scope.md)) |
| 15 | Docs site generator | Plain Markdown in `docs/` |
| 16 | Name case sensitivity and net identity | Defined per dialect in `docs/grammars/<dialect>/names.md` |
| 17 | Dialect selection | Always explicit from the caller; no default, no auto-detection |
| 18 | Validation of caller-supplied replacement text | None in v1 (caller's responsibility). The write-time slot check (Section 7.6, step 5) verifies only that the text lands as a slot of the intended kind ([decision 0007](decisions/0007-edit-lifecycle-and-edit-semantics.md)) |
| 19 | ngspice structural source policy | Strict, per the manual: the first line is always the title (flagged implicit or explicit); `.title` later replaces the displayed title; `.end` is required and last, with only blank lines after it; a missing final newline after `.end` is tolerated; `.control` after `.end` is rejected. See [decision 0002](decisions/0002-grammar-structure-policy.md). |
| 20 | Grammar composition and registry | Dialect overlays import `core.lark`; `grammar/loader.py` owns the registry; all syntax, including continuations and opaque blocks, is expressed in the grammar (P13). See [decision 0003](decisions/0003-grammar-composition-and-opaque-regions.md). |
| 21 | Strictness policy | The grammar follows the reference manuals; solver leniency is not accepted (P5, P8, §11.3). The exceptions in v1, each recorded: the RKM mode option (decision 8); ngspice `SINE` read as `SIN` ([decision 0013](decisions/0013-stimulus-specs.md) item 3); `Z0` and `Zo` as one parameter ([decision 0019](decisions/0019-transmission-lines.md) item 3); the 13 LTspice A function names that LTspice's symbols write ([decision 0020](decisions/0020-special-and-mixed-signal-devices.md) item 3); and, stricter than the reference, LTspice's required `.end` ([decision 0009](decisions/0009-ltspice-dialect.md) item 4, [decision 0012](decisions/0012-carried-limits.md) item 3) and a number as a model name on LTspice, which LTspice and its reference accept ([decision 0014](decisions/0014-transistors.md) item 4, [decision 0024](decisions/0024-the-1-0-public-api.md) item 7); and an ngspice C or L model after its value, or an R model after a formula, the manual's order, which ngspice stops on (`manual-error`; [decision 0036](decisions/0036-ngspice-model-before-value.md) item 2); and an ngspice comma between fields up to a model or subcircuit name and right after it, which the manual allows anywhere (`manual-error`; [decision 0037](decisions/0037-ngspice-commas-near-the-model.md)). On xyce, each refusing a form the manual allows (a `library-limit` row; [decision 0035](decisions/0035-xyce-public-dialect.md) item 8): a bare `AC` on V, I and P, with the hint "write `AC 0`" ([decision 0027](decisions/0027-xyce-structure-names-and-values.md) item 6, [decision 0030](decisions/0030-xyce-stimulus-and-port.md)); a bare parameter name as the gain of E, F, G and H ([decision 0032](decisions/0032-xyce-controlled-sources-and-switches.md) item 1); a braced or quoted formula over a `+` line (decision 0032 item 2); and U's `IC=` list with its comma first on a `+` line, or with a comment after the comma ([decision 0034](decisions/0034-xyce-digital-devices-and-exclusions.md) item 4). And comment and blank lines between a statement and its `+` line on ngspice and LTspice, which the manual does not allow ([decision 0042](decisions/0042-comments-between-continuation-lines.md)). A form the manual is silent on is an `observed` spec entry (§11.3 rule 3), not an exception. Further exceptions need a decision record ([decision 0022](decisions/0022-v1-record-corrections.md) item 1). Strict mode stays the default; non-strict mode reads a closed list of forms ([decision 0041](decisions/0041-non-strict-mode.md)). |
| 22 | Continuation and comments | Continuation is `+` or, on ngspice, a trailing double backslash; comment and blank lines may stand before a `+` line on ngspice and LTspice ([decision 0042](decisions/0042-comments-between-continuation-lines.md)); `.title`, `.lib` and `.include` cannot be continued. End-of-line comment delimiters are `;`, `$` and `//` (a standalone `;`, `$` or `//` line is rejected; `.end` takes no trailing comment). All per the ngspice manual §2.4.4 and §2.4.5 (strict reading). |

---

## 20. Known risks

- **Continuation lines** join across intervening comments and blank lines in ngspice 47 and LTspice 26.1.1, and the library reads that ([decision 0042](decisions/0042-comments-between-continuation-lines.md)); solver and property tests cover it and span tiling. A split inside a field across such lines is refused.
- **Scoping rules** differ between simulators; the ngspice rules are validated on ngspice 47 (`scoping.md`), LTspice's are validated on LTspice 26.1.1 (`docs/grammars/ltspice/scoping.md`).
- **Hidden connectivity** in behavioral expressions can defeat the topology guarantee (documented limit).
- **Encoding:** verified for LTspice 26.1.1 (exports are UTF-8 without a BOM; see `docs/usage/ltspice-export.md` and decision 0001). Re-verify on LTspice upgrades and on KiCad exports.
- **LTspice CLI export** is verified on Windows with LTspice 26.1.1 (`docs/usage/ltspice-export.md`, [decision 0009](decisions/0009-ltspice-dialect.md)); a re-export test shows version drift.
- **Agent contamination:** training exposure to GPL code cannot be excluded; process controls and review are the mitigation.
- **Grammar surface** grows with every dialect; the spec-entry checker and strict builds are the control.
- **Conditional blocks.** The M2 parser preserves nested `.if` blocks opaquely. The valid `.if (1)` … `.endif` form is accepted by ngspice 47; the earlier `.if 1` probe was invalid and is superseded by decision 0002.

---

## 21. Unresolved questions and deferred items

**Resolved questions (kept for the record)**

Both questions below, raised before the edit layer was designed, are resolved by [decision 0007](decisions/0007-edit-lifecycle-and-edit-semantics.md) (M6); they are kept for the record.

1. ~~**Edit lifecycle.**~~ Resolved: immutable and eager, with batches. Section 3 says the document is re-parsed "after every edit set" and Section 7.6 verifies on `save()`. Open points:
   - Are edits staged (applied only at save or an explicit commit) or applied eagerly?
   - Can the caller read back after an edit (e.g. `references_to_param` right after `params.add`)?
   - What happens to element handles after a re-parse?
   - What is the boundary of an "edit set"?
   - How are two edits to the same span handled (error or last-wins), given that edits MUST NOT overlap?
2. ~~**Model references vs. includes.**~~ Resolved. Setting a model requires the new model to resolve (Section 7.2), but models defined in `.include`/`.lib` files are not visible (Section 7.8). Should `set_model` then fail, warn, or be allowed with a diagnostic? The diagnostics half is resolved by [decision 0006](decisions/0006-document-layer-names-scope-and-diagnostics.md) (an `UNRESOLVED_*` diagnostic is info when an `.include` or `.lib` is in scope); the `set_model` half is resolved by [decision 0007](decisions/0007-edit-lifecycle-and-edit-semantics.md) as amended by [decision 0040](decisions/0040-statement-and-instance-parameter-edits.md) (`EditError`, or `allow_external=True`).

**Later candidates, not in v1**

- ~~**Library sections.**~~ Resolved: a `Library` reads and edits the lines inside a `.lib name` … `.endl` section ([decision 0044](decisions/0044-library-sections.md)).

**Deferred to design documents and implementation (resolve with tests)**

- ~~Text conventions for inserted lines (EOL style, EOF without newline, keyword case, `.param` form) and placement semantics.~~ Resolved by [decision 0007](decisions/0007-edit-lifecycle-and-edit-semantics.md).
- ~~Matching and upsert semantics of directive and `.param` operations (singleton vs. repeatable directives, existing names, subcircuit scope).~~ Resolved by [decision 0007](decisions/0007-edit-lifecycle-and-edit-semantics.md).
- ~~The line model for continuation lines, interleaved comments and anchor-relative insertion.~~ Resolved by [decision 0006](decisions/0006-document-layer-names-scope-and-diagnostics.md) (Section 5.4).
- ~~Hierarchical addressing and scope selection for subcircuit elements (Section 16 is illustrative only).~~ The read-only part (definition-scope tuples) is resolved by [decision 0006](decisions/0006-document-layer-names-scope-and-diagnostics.md); the edit argument is resolved by [decision 0007](decisions/0007-edit-lifecycle-and-edit-semantics.md) (`scope=` plus `in_definition=True`, Section 7.4); there is no string path form.
- ~~Interaction of the RKM mode option (a parser argument) with the grammar and diagnostics.~~ Resolved by [decision 0004](decisions/0004-element-and-value-grammar.md).
- ~~The diagnostics API (delivery and severity).~~ Resolved by [decision 0006](decisions/0006-document-layer-names-scope-and-diagnostics.md) (Section 17).
