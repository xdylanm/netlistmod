# M22 task list — statement and parameter edits

> **Status:** COMPLETE (2026-12-25; [PR 66](https://github.com/xdylanm/netlistmod/pull/66))
> **Follows:** [v1.3-plan.md](../../v1.3-plan.md) section 4. **Decision:** [0040](../../../decisions/0040-statement-and-instance-parameter-edits.md) (accepted 2026-12-25).
> **Governed by:** [architecture.md](../../../architecture.md) §2, §7, §10, §17; [decision 0007](../../../decisions/0007-edit-lifecycle-and-edit-semantics.md), [0010](../../../decisions/0010-phase-1-close-out.md) item 5, [0019](../../../decisions/0019-transmission-lines.md) item 11, [0024](../../../decisions/0024-the-1-0-public-api.md).

## 1. Scope

- **In:** `remove_param` on X lines (#58); the false `UNRESOLVED_PARAM` on LTspice and xyce (#65) and the new `MISSING_INSTANCE_PARAM`; `remove_param_statement` (#56); `add_model_statement`, `remove_model_statement`, and `set_model` to an undefined model (#57). All on `Netlist` and `Batch`, on the three dialects.
- **Not in M22:** non-strict mode (M23), library files (M25), grammar changes (no `.lark` file changes), any change to ngspice's diagnostics, removing a `.func` or a `.subckt` default, writing model flags or `ako:`.

## 2. Rules for the implementer

- Work in the order of section 5. Write each task's tests first and see them fail.
- Messages in section 4 are exact. Messages in `src/` never cite a decision or an architecture section (a test checks it).
- No `re` in `document/`, `edit/` or `model/`. Never launch a solver from `src/`.
- Per-dialect behaviour goes in a table keyed by `Dialect` with an entry for every dialect, never a default.
- If a probe or an existing test contradicts this document, stop and report it. Do not weaken a test.

## 3. Probe results (2026-12-25; ngspice 47, LTspice 26.1.1, Xyce 7.10)

`s` is a subcircuit `R1 x y {p}` with no default for `p`, and 1 V drives it through 1k: `v(b)` is 0.75 for `p=3k` and 0.6 for two such instances. **Bold** marks what drives a rule.

| # | Circuit | ngspice | LTspice | Xyce |
|---|---|---|---|---|
| 1 | `X1 b 0 s p=3k` (also `P=3k`, and beside another default) | **stops** | **0.75** | **0.75** |
| 2 | `X1 b 0 s` | stops | stops | stops |
| 3 | global `.param p=3k`, not passed | 0.75 | 0.75 | 0.75 |
| 4 | global `.param p=1k`, `p=3k` passed | stops | 0.75 | 0.75 |
| 5 | passed on: X1 gives `p` to `outer`, whose X2 gives `q={p}` or `p={p}` to `inner` | stops | 0.75 | 0.75 |
| 6 | as 5, X1 lacks `p` | stops | stops | stops |
| 7 | X1 gives `p` to `outer`; its X2 lacks `p`; `inner` is top-level | stops | **stops** | **stops** |
| 8 | the caller has a default or a `.param p`; `inner` is top-level | 0.75 | **stops** | **stops** |
| 9 | `inner` nested in `outer`, X1 gives `p` to `outer` (also three levels) | stops | **0.75** | **0.75** |
| 10 | `inner` nested in `outer`, X1 lacks `p`, X2 gives it | stops | 0.75 | 0.75 |
| 11 | X1 gives `p=3k`, then X2 lacks it | stops | stops | **0.6: X2 silently takes 3k** |
| 12 | X2 lacks `p`, then X1 gives it | stops | stops | stops |
| 13 | no instance, or only one inside an uncalled definition | 0.75 | 0.75 | 0.75 |
| 14 | default `q={p}`: `p` passed | stops | 0.75 | 0.75 |
| 15 | default `q={p}`: `q` passed, `p` not | 0.75 | **stops** | **0.75** |
| 16 | body `.param q={p}` unused, `p` not passed | stops | stops | stops |
| 17 | body `.model` that reads `p`, unused, `p` not passed | 0.75 | stops | 0.75 |
| 18 | `{if(1,3k,p)}`, `p` not passed | stops | 0.75 | stops |
| 19 | an `.include` defines `p`, not passed | 0.75 | 0.75 | 0.75 |
| 20 | body `.func` that reads `p`: passed / not passed | — | — | 0.75 / stops |
| 21 | `params:` with nothing after it | — | 0.75 | 0.75 |
| 22 | `X1 b 0 s ; c` / `+ q=3k`, and `.param ; c` / `+ b=3k` | runs | runs | runs |
| 23 | `.model dm D`, `.model dm D(is=1e-14 n=1.5)`, and one just before `.ends` | runs | runs | runs |
| 24 | a removed `.param` or `.model` that is still used | stops | stops | stops |

Rows 7 to 9: LTspice and Xyce look a name up where the definition stands (lexical); ngspice where it is called.

## 4. Settled design

### 4.1 Diagnostics (#65, #58)

New module `src/netlistmod/document/instance_params.py`, used by `diagnostics.py`. Two per-dialect tables: whether an instance's parameter defines a name without a default (LTspice, xyce), and whether a default's expression is left unread when that default is passed (xyce only).

- **Open reads of a scope** (definitions only): its references with `kind == "param"`, `target is None`, no `:` in the name (an xyce accessor), and not in `index.sweep_targets`. An unresolved `function` is not one.
- **Which scope made a reference:** `Reference.scope` is a path, and a repeated definition name gives two scopes with one path. So `Index` keeps `scope_references: Mapping[Scope, tuple[Reference, ...]]`, filled in the `_collect` loop.
- **Instances of a definition:** every `SubcktInstance` of every scope, grouped by `definition_scope(scope, element.subckt.name)` (the scope object, so a second definition of a name has none).
- **An X line passes a read** when it has a parameter of the same folded name. On xyce a read inside a default `q=…` (the reference's owner is the definition and its span lies in that `ParamAssignment`) is also satisfied by passing `q`.
- **Names that define nothing:** a third per-dialect table. On xyce `m=` on an X line is the multiplier and defines nothing in the body, so a read of `m` keeps `UNRESOLVED_PARAM` and gets no `MISSING_INSTANCE_PARAM`. LTspice reads it. ngspice has no entry to apply.
- **Supplied:** an enclosing definition has at least one instance and all of them pass the name; or this definition has at least one instance and all of them pass the read. Only the lexical `parent` chain is walked, so recursion ends.
- **Effect.** A supplied read: no diagnostic. Otherwise the read keeps `UNRESOLVED_PARAM` exactly as now. If no enclosing definition supplies the name, each direct instance that does not pass it gets one `MISSING_INSTANCE_PARAM` for each folded name, spelled as in the first read.
- `Reference.target` stays `None`, and the references are unchanged.

`DiagnosticCode.MISSING_INSTANCE_PARAM` goes last in the enum. Span: the X line's `subckt.span`. Severity `warning`; `info` when a scope of the definition's chain `may_define_elsewhere`. Message, on one line:

- `` `X2` does not pass `p`, which subcircuit `s` reads without a default (searched: subcircuit `s`, top level)``, then
- LTspice: `; LTspice 26.1.1 stops on it`
- xyce: `; Xyce 7.10 stops on it, or silently uses the value that an earlier instance of the subcircuit passes`
- info, on both, instead of the solver's part: ``; it may be defined in an `.include` or `.lib` file or an opaque block, which is not read``

Use `scope.describe()` and the existing `_SOLVER` names. Expected codes for the rows of section 3 on LTspice and xyce (U = `UNRESOLVED_PARAM`, M = `MISSING_INSTANCE_PARAM`): none for 1, 3, 4, 5, 9, 10 and 14; M on the X line and U in the body for 2, 11, 12, 16, 17 and 18; for 6, M on X1 and U on X2's `{p}`; for 7 and 8, M on X2 and U in `inner`; for 13, U only when nothing calls the definition, M and U when an uncalled definition does; for 15, M and U on LTspice, none on xyce; for 19, M and U as `info`.

### 4.2 `remove_param` on an X line (#58)

Drop the refusal in `edit/_ops_remove.py` and add `SubcktInstance` to `takes`. `_removal` keeps its rules, with two additions about commas. A comma is one in the source between two fields, outside comments, on the same line or across line breaks. The list starts after `params:` when the line has one, else after the subcircuit's name.

- When the parameter is the first of its list and **the gap to the next field holds a comma**, that comma goes: with the separator after the field when the field and the comma share a line, else on its own, keeping the line break and any comments.
- When the parameter is not the first, the gap before it holds a comma, and no field follows it or another comma does (the comma after it survives the removal), the comma before it goes in the same way. So `X1 a b s q=4,` / `+ p=3` gives `X1 a b s q=4`.
- Removals on other lines do not change.

A comma removed on its own takes the blanks after it, unless it ends a line. In one batch, removing two parameters may then overlap (`p=1` / `+ , q=2`, remove both): an `EditError`; use separate calls.

This needs the span of `params:`: `SubcktInstance.params_keyword_span: Span | None = None` (last field), from `_ParamsMarker(span)` through `_XRest` in `model/_tree.py` and `model/_rules_elements.py`. `_field_spans` then sees it as a field, which is also what keeps `params:` in place.

| Line (remove `p`) | Result |
|---|---|
| `X1 a b s p=3 q=4` | `X1 a b s q=4` |
| `X1 a b s q=4 p=3` | `X1 a b s q=4` |
| `X1 a b s P = 3   q=4` | `X1 a b s   q=4` |
| `X1 a b s p=3 ; note` | `X1 a b s ; note` |
| `X1 a b s` / `+ p=3` / `+ q=4` | `X1 a b s` / `+ q=4` |
| `X1 a b s` / `+ p=3 q=4` | `X1 a b s` / `+ q=4` |
| `X1 a b s q=4` / `+ p=3 ; c` | `X1 a b s q=4 ; c` |
| LTspice `X1 a b s p=3, q=4` | `X1 a b s q=4` |
| LTspice `X1 a b s params: p=3, q=4` | `X1 a b s params: q=4` |
| LTspice `X1 a b s params: q=4, p=3` | `X1 a b s params: q=4` |
| LTspice, xyce `X1 a b s params: p=3` | `X1 a b s params:` |
| LTspice, xyce `X1 a b s params:` / `+ p=3 ; c` | `X1 a b s params: ; c` |
| LTspice `X1 a b s p=3,` / `+ q=4` | `X1 a b s` / `+ q=4` |
| LTspice `X1 a b s p=3` / `+ , q=4` | `X1 a b s` / `+ q=4` |
| LTspice `X1 a b s q=4,` / `+ p=3` | `X1 a b s q=4` |

ngspice and xyce refuse a comma there at load. Errors: ``` `X1` has no parameter `p` ``` and ``remove_param X1 p: parameter `p` is repeated; the edit has no single target`` (both exist; xyce refuses a repeat at load).

### 4.3 `remove_param_statement` (#56)

`remove_param_statement(name, *, scope=(), in_definition=False)`, in `edit/_ops_statements.py`. Checks in this order, in the given scope only:

1. `resolve_scope` (existing errors).
2. A function of that scope: ``remove_param_statement a: `a` is a function defined in top level, not a parameter; the library does not edit functions, so edit its line by hand``
3. Not in `scope.params`: ``no parameter `a` in top level``
4. More than one entry (defaults and `.GLOBAL_PARAM` count): ``remove_param_statement a: parameter `a` is defined 2 times in top level; the edit has no single target``
5. A `.subckt` default, by identity: ``` `a` is a default on the `.subckt` line of subcircuit `s`, not a `.param` line; params.set changes its value ```

Then find the `ParamStatement` that holds the assignment, by identity. If it has no other assignment and no function, remove `statement.span` (its `+` lines and comments go too). Otherwise use `_removal_edit(_removal(…))`, extended to `ParamStatement`: the keyword counts as a field (its span is `span.start` plus `len(keyword)`), the list starts after it, and the comma rules of 4.2 apply.

| Statement (remove `a`) | Result |
|---|---|
| `.param a=1`, `.param a=1 ; c`, `.param a=1` / `+` | line gone |
| `.param a=1 b=2` and `.param b=2 a=1` | `.param b=2` |
| `.PARAM b=2 a={b*2} c=3` | `.PARAM b=2 c=3` |
| `.param` / `+ a=1` / `+ b=2` | `.param` / `+ b=2` |
| `.param b=2 ; k` / `+ a=1 ; note` | `.param b=2 ; k ; note` |
| `.param a=1 ; c1` / `+ b=2 ; c2` | `.param ; c1` / `+ b=2 ; c2` |
| xyce `.param a=1, b=2` | `.param b=2` |
| xyce `.param b=2, a=1, c=3` | `.param b=2, c=3` |
| xyce `.param a=1 f(x)={x}` | `.param f(x)={x}` |
| xyce `.global_param a=1` | line gone |
| LTspice, xyce `.param a=1,` / `+ r=3` | `.param` / `+ r=3` |
| LTspice, xyce `.param` / `+ a=1,` / `+ r=3` | `.param` / `+ r=3` |
| LTspice, xyce `.param b=2,` / `+ a=1` | `.param b=2` |

### 4.4 `add_model_statement` (#57)

`add_model_statement(name, model_type, params: Mapping[str, str] | None = None, *, scope=(), in_definition=False, placement: Placement | None = None)`.

- **Text:** `.model NAME TYPE(p1=v1 p2=v2)` in the mapping's order; `.model NAME TYPE` for `None` or an empty mapping. Add `MODEL_KEYWORD` and `model_line(name, model_type, params)` (no terminator) to `edit/conventions.py`; the edit appends `terminator_before(source, point)`.
- **Check of the strings:** parse the line with `classify_text(netlist, (text,), "add_model_statement")`. The item must be a `ModelStatement` whose name, type, parameter names in order and the exact text of each value equal the arguments, with no flags and no comments. Otherwise: ``add_model_statement: `TEXT` does not re-parse as model `dm` of type `D` with the parameters given; pass a name, a type and each value as one field``. This refuses `"D n=1"`, `"D(is=1)"`, `"VDMOS pchan"`, `{"is": "1e-14 n=2"}`, `{"is": " 1"}` and a line break; text that does not parse gives `classify_text`'s error.
- **Name already in that scope** (folded): ``add_model_statement: model `DX` is already defined in top level; set_model_param edits it and remove_model_statement removes it``. An enclosing scope's name is allowed.
- **Order:** scope, then the strings, then the name.
- **Placement:** `None` is after the last `.model` of the scope, else `.end`'s start (top level) or `definition.ends.span.start` (a body). Anything else goes through `insertion_point(placement, netlist, found.path)`, whose errors stay (`BEFORE_END` and `AFTER_TITLE` in a body). No new public `Placement`.
- **Slot check:** `SlotCheck((ModelStatement,), "one `.model` line")`.
- **Batch key:** `upsert_target(…, "add_model_statement", scope, name)`, so a second add of the name in a batch is an `EditError`.

### 4.5 `remove_model_statement` (#57)

`remove_model_statement(name, *, scope=(), in_definition=False)`: removes `statement.span`. Unknown: ``no model `zz` in top level``. Twice: ``remove_model_statement DX: model `DX` is defined 2 times in top level; the edit has no single target``. An xyce set of bins: `_refuse_bin_set`, which gets an argument for its last part; here ``` `nch` names a set of binned models (`nch.1`, `nch.2`), not one model; remove each bin by its full name ```, and `set_model_param`'s text is unchanged.

### 4.6 `set_model` (#57)

In the last branch (model not found) of `set_model` in `edit/_ops_elements.py`, only `allow_external` decides:

- No `.include`: ``model `zz` is not defined (searched: top level); pass allow_external=True to set it without a type check``
- With one: ``model `zz` is not defined (searched: top level); it may be defined in an `.include` or `.lib` file or an opaque block, which is not read; pass allow_external=True to set it without a type check``

Everything before that branch stays: the type check of a visible model, the refusal of a number as a name, and the forms that take no model.

### 4.7 Directive messages

In `edit/_ops_directives.py`:

- `directives.add(".model …")`: `…, not a directive; use add_model_statement`
- `directives.remove`/`replace` of a `.param` line: `…, not a directive; params.set edits a parameter and remove_param_statement removes one`; of a `.model` line: `…, not a directive; set_model_param edits a model and remove_model_statement removes it`

### 4.8 Batches

Each operation sees the netlist the batch was opened on. To test and document:

| In one batch | Result |
|---|---|
| remove `a` and `b` of `.param a=1 b=2 c=3`; `p` and `q` of an X line | works |
| remove every assignment of a `.param` with several | `EditError` (`.param` alone does not parse); use separate calls |
| the same with commas between | `EditError`, overlapping edits |
| LTspice: remove `p` and `q` of `X1 … p=2 q=2, r=3` or `.param p=0 q=1, r=3` (a comma left first) | `EditError` from verification; use separate calls |
| remove `a` and `params.set("a", …)` | `EditError`, overlapping edits |
| add a model and `set_model` to it | needs `allow_external=True`; the result has no `UNRESOLVED_MODEL` |
| remove a model and add the same name | `EditError`, already defined; use separate calls |
| remove `dx` and add `dz` | works |

## 5. Tasks

[x] **T1 — `params_keyword_span`.** `model/_tree.py`, `model/_rules_elements.py`, `model/nodes.py`. Tests: in `tests/grammar/ltspice/` and `tests/grammar/xyce/`, the span slices to `params:` as written (also on a `+` line) and is `None` without it, and on ngspice.

[x] **T2 — Diagnostics.** `document/index.py`, `document/instance_params.py` (new), `document/diagnostics.py`; list the module in architecture §4.
  - New `tests/document/test_instance_params.py`: the rows of section 3 that parse, on the three dialects (ngspice: unchanged codes, never M); exact messages, span and severity; two missing names on one X line; one name read twice gives one warning; a repeated definition name; a recursive uncalled definition; an xyce `.func` body and an accessor.
  - Solver tests, LTspice and xyce: rows 1, 2, 5 to 9, 11, 13 and 15 with the diagnostics beside the voltages (`tests/solver/test_ltspice_solver_document.py`, `tests/solver/test_xyce_instance_param_probes.py`); ngspice row 1 stops.
  - `tests/document/test_document_corpus.py::test_every_diagnostic_code_occurs_in_the_corpus`: add the code to the exemptions, since it is never reported on ngspice, and name the new test file in the comment.

[x] **T3 — `remove_param` on X.** `edit/_ops_remove.py`. Tests: the table of 4.2 on each dialect; remove the `X1 a 0 sub k=1` refusal from `tests/edits/test_line_edits.py`; a removal that leaves `MISSING_INSTANCE_PARAM`; a second removal is an `EditError`.

[x] **T4 — `remove_param_statement`.** `edit/_ops_statements.py`, `_ops_remove.py`, `_ops_common.py`, `operations.py` (import and `__all__`), `api.py`. Tests in `tests/edits/test_edit_statements.py` (own table; `_CASES` asserts idempotence, which a removal does not have) and `tests/edits/test_xyce_edits.py`: 4.3's table and errors, a body with `in_definition=True`, CRLF.

[x] **T5 — `add_model_statement`, `remove_model_statement`.** The same files and `edit/conventions.py`. Tests: 4.4 and 4.5, every refusal, CRLF, no final newline after `.end`, a body with and without a `.model`, each placement, a name that masks an outer model, `ako:` references left behind (LTspice), a statement with `+` lines and comments.

[x] **T6 — `set_model` and the directive messages.** `_ops_elements.py`, `_ops_directives.py`. Change the tests that pin the old behaviour, and only these: `tests/edits/test_edit_elements.py::test_external_model_needs_an_include_and_the_flag`, `tests/document/test_opaque_names_and_argument_types.py::test_set_model_refuses_a_name_with_no_opaque_source` (now a `warning` with the argument, an `EditError` without), `tests/edits/test_edit_directives.py::test_directive_operation_errors` (two rows), `tests/edits/test_edit_negative.py::test_adding_a_model_says_there_is_no_api_for_it` (rename it).

[x] **T7 — Contracts, golden and properties.**
  - `tests/edits/test_edit_negative.py`: add the three methods to `_IN_DEFINITION`.
  - Golden cases in `tests/corpus/ngspice/edits_golden/` and `tests/corpus/ltspice/edits_golden/`: remove an X parameter, remove a parameter from a shared `.param` and a whole line, add a model with and without parameters, remove a continued model, and a batch. Write the expected files by hand, add their SHA-256 to the manifest, and add the three names to `test_the_cases_cover_every_operation`. xyce golden diffs are inline in `test_xyce_edits.py`.
  - Properties (`test_edit_properties.py`, `test_xyce_edit_properties.py`): the new operations in the generators; `add_model_statement` then `remove_model_statement` gives the original text; so does `params.set` of a new name then `remove_param_statement`; a second removal is an `EditError`.
  - Batches: the table of 4.8.

[x] **T8 — Solver tests of edited netlists.** In `tests/solver/test_ngspice_edit_results.py`, `test_ltspice_edit_results.py` and `test_xyce_edit_results.py`, each with the unedited result as well: remove an X parameter with a default (the default applies); the same with `params:` emptied (LTspice, xyce); remove one of two `.param` assignments; add a model and point a device at it; replace a model by remove and add. One case for each solver where removing a model still in use stops it, beside `UNRESOLVED_MODEL`.

[x] **T9 — Documentation.**
  - `CHANGELOG.md`: a 1.3.0 section, unreleased, on top. Added: the three methods, `MISSING_INSTANCE_PARAM`, `SubcktInstance.params_keyword_span`. Changed: `remove_param` on X, `set_model`. Fixed: #65.
  - `docs/architecture.md`: §4 (T2's module), §7.1 (`.param` and `.model` lines addable and removable), §7.2 (`set_model`, `.param`, `.model`, `remove_param` bullets), §17 (code and severity), §21 resolved question 2. Each links decision 0040.
  - Decisions 0007 and 0019: a note at the amended item that links 0040. Nothing else in them changes.
  - `docs/design/document-layer.md` §4; `docs/design/elements.md` (`SubcktInstance`); `docs/design/edit-layer.md` §1 (idempotence, batch keys), §2 tables, §5 coverage, §7 and §8.
  - `docs/usage/editing.md`: the "neither added nor removed" paragraph and its example, the `allow_external` text, and an example of each new method (they are executed). `docs/usage/errors.md`: a `MISSING_INSTANCE_PARAM` section, and a sentence in `UNRESOLVED_PARAM`. `README.md` if it lists the edits.
  - `docs/grammars/ltspice/scoping.md`: S8 becomes: an unknown name defines a parameter of the instance, which the body may read; a name nothing reads is ignored. `docs/grammars/xyce/scoping.md`: a new S15 with the same rule and rows 11 and 15. Both name their solver tests and update "Validated on". The ngspice file does not change.

[x] **T10 — Verification** (section 7), and this list's log.

## 6. Exit criteria

- The operations work on the three dialects, on `Netlist` and `Batch`, with golden, negative and property tests, and the solvers run the edited netlists.
- ngspice's diagnostics are unchanged, and every existing test passes except those T3 and T6 name.
- No `.lark` file changed. Decision 0040 is ready for the maintainer to accept.

## 7. Verification

From the worktree root, with `.env` loaded and the main checkout's interpreter (`../../../.venv/Scripts/python.exe`) and `PYTHONPATH="src;."`:

```
python -m ruff check
python -m ruff format --check
python -m mypy
python -m mypy --strict docs/usage/examples
python -m mypy --strict tests/support tests/solver tests/conftest.py tests/test_ngspice_raw_reader.py tests/test_ltspice_raw_reader.py tests/test_xyce_raw_reader.py tests/test_corpus_manifests.py tests/test_usage_docs.py tests/test_docs.py
python -m pytest --no-cov -q tests/document tests/edits tests/architecture tests/test_docs.py tests/test_usage_docs.py tests/test_corpus_manifests.py
python -m pytest --no-cov -q tests/grammar tests/roundtrip
python -m pytest --no-cov -q -m solver <the solver files changed>
```

`tests/architecture/test_contracts.py` runs `lint-imports`. The full suite runs after M24.

## 8. Findings and log

- **2026-12-25, planning.** A scratch prototype of section 4 passed the document, edit and architecture tests, except those T2, T3, T6, T7 and T9 change, and gave the results of the tables above.
- **Outside M22, not acted on (ngspice).** ngspice 47 looks a body's name up in the caller's scope (row 8), so the library's `UNRESOLVED_PARAM` is false there, and a global that the caller masks resolves to the wrong definition. It also stops when a parameter is passed to a `.subckt` without defaults, even one nothing reads, while rule S8 of its `scoping.md` says an unknown name is ignored.
- **Unexplained (Xyce).** Two definitions named `s`, one nested in `outer` and one at the top level: Xyce 7.10 stops, and LTspice runs the nested one. The library follows the scope rule.
- **2026-12-25, implementation.** T1 to T10 done as planned, except:
  - The xyce cases of T2 are in `tests/document/test_xyce_missing_instance_params.py`: the folder
    runs any other module once for ngspice and once for LTspice.
  - `remove_param_statement`'s refusal of a function is xyce's only: ngspice and LTspice scopes
    hold no functions ([decision 0035](../../../decisions/0035-xyce-public-dialect.md) item 2), so there
    a `.func` name is "no parameter".
  - The solver cases of row 13 add `R9 b 0 3k`, without which nothing loads the node.
  - The generators of the property tests apply an addition only when the name is absent and a
    removal only when it is present, so the existing idempotence property covers them.
  - `test_set_model_refuses_a_name_with_no_opaque_source` is now `..._warns_of_...`, and the
    LTspice golden cover test lists the new operations too.
- **2026-12-25, review.** A comma across a line break was left behind, on which LTspice stops: the
  comma rules of 4.2 and 4.3 no longer ask for the same line. On xyce an X line's `m=` defines
  nothing (4.1). `instance_params` looked at every instance for every read; it now folds each
  line's names once and caches the lines that lack a name.
- **2026-12-25, recheck.** A batch removing two neighbours left the comma after the second first
  in the list, which LTspice loads and stops on. Verification now refuses that for a statement
  that lost a parameter (`verify.check_first_comma`). This includes a single removal from a line
  that already had such a comma.
