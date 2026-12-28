# The edit layer

> **Status:** ACTIVE — living reference, kept current with the code; began as the M6 design note (D2 of
> [m6-tasks.md](./archive/phase-1/m6-tasks.md)). [Decision 0007](../decisions/0007-edit-lifecycle-and-edit-semantics.md)
> and [decision 0009](../decisions/0009-ltspice-dialect.md) record why. Builds on
> [elements.md](./elements.md) (element sub-spans), [statements.md](./statements.md) (statement
> sub-spans) and [document-layer.md](./document-layer.md) (`Netlist`, `Lines`, scopes, signature).

## 1. Layering and lifecycle

- `document/` does not import `edit/` (import-linter). `netlistmod.edit.Netlist` subclasses
  the read-only `netlistmod.document.document.Netlist` and adds the edit methods (a facade by
  inheritance, not a protocol); `netlistmod.Netlist` is the editable class, and the only one
  exported (the subpackages are internal). The base class's constructors return `Self`, so
  `Netlist.load(...)` builds the editable class.
- `Library` ([decision 0043](../decisions/0043-library-files.md)) is a sibling of `Netlist`: both extend an internal base (`_Editable` in
  `api.py`, over the document class) that holds every operation, so neither is a subclass of the
  other. `Batch` is generic in the document it edits, with `Netlist` as the default.
- A `Section` ([decision 0044](../decisions/0044-library-sections.md)) has the same operations (`_Operations`), computed against the section and
  applied to the library, so each returns a new `Library`. `Library.batch()` gives a
  `LibraryBatch`, whose own operations are about the lines outside the sections and whose
  `section(name)` gives a `SectionBatch` with those of one section; all go into one plan.
- Package layout (architecture §4): `plan.py` (`Edit`, `EditPlan`, `SlotCheck`, and the internal splice `apply_edits`),
  `conventions.py` (decision 0007 item 4), `placement.py` (`Placement`, `insertion_point`),
  `verify.py` (`apply_plan` and the checks), `operations.py` (one plan builder per operation, kept by family in `_ops_*.py` since M13 and imported from `operations.py`)
  and `api.py` (`Netlist`, `Batch`, `ParamTable`, `DirectiveEditor`). `operations.py` is an
  addition to the layout of task 3.1: it keeps the plan builders apart from the classes that
  expose them.
- **Immutable and eager.** An edit method builds edits against the current text, applies them
  through `apply`, and returns a new `Netlist` that carries the original load's signature
  (`baseline`) and file path (`path`). A failing edit raises; the netlist is unchanged.
  Idempotence for a removal (`remove_param`, `remove_model_param`, `remove_stimulus`,
  `remove_param_statement`, `remove_model_statement`) means
  that repeating it on its result raises `EditError` and writes nothing. On LTspice, a removal
  (`remove_param`, `remove_model_param`, `remove_stimulus`, `set_switch_state(d, None)`,
  `remove_param_statement` of one of several assignments) that
  would leave the statement's last `+` line holding only a comment, with no field after the
  removed one, joins the comments after the last remaining field to that field's line, one
  blank apart, and the emptied `+` lines go (`V1 a 0 ; c` / `+ SIN(0 1) ; d` becomes
  `V1 a 0 ; c ; d`): LTspice stops on such a line (M18 D2 and D7b). ngspice runs it, so its
  removals are unchanged.
- **Batches.** `with nl.batch() as b: …` collects the edits of several operations, each
  computed against `nl`; on a clean exit they are applied as one plan (`b.result`). A failure
  in an operation or the verification leaves nothing applied. `b.plan` shows the edits so far.
  Because each operation sees `nl` and not the batch so far, a second upsert of one target is an
  `EditError` naming the target, raised when it is submitted, whether or not the target exists
  yet (decision 0010 item 5). Nothing is merged and last-wins does not apply. The key is the
  operation family, the scope and the folded target: element and parameter name (`set_param`,
  `set_instance_param`), model and parameter name (`set_model_param`), parameter name
  (`params.set`), model name (`add_model_statement`), element (`set_dc`, `set_ac`), directive kind or `.step` quantity
  (`directives.set`), and include path as written (`add_include`). Different new parameters on
  one line stay valid, and so does one name in two scopes. `set_value`, `set_formula` and
  `set_model` are not keyed: a repeat fails when the plan is applied, as overlapping edits or a
  result that does not parse.
- **What a batch cannot do** (decision 0010 item 5; decision 0040). Removing every assignment of
  a `.param` that has several is an `EditError` (`.param` alone does not parse; with commas the
  removals overlap), as is removing and setting one parameter. Adding a model and pointing a
  device at it needs `allow_external=True`, and the result has no `UNRESOLVED_MODEL`. Removing a
  model and adding the same name is refused (already defined). Each is done in separate calls.
  Removing neighbours separated by a comma can be refused too: each removal is computed on the
  unedited line, so together they can overlap, or leave a comma before the first parameter,
  which verification refuses (LTspice loads it and stops).
- **A removal that is refused.** A parameter alone on its `+` line with a trailing comment,
  after a comma (`p=1,` / `+ q=2 ; c` / `+ r=3`, remove `q`), is an `EditError`: the comment
  would move behind that comma. Edit the line by hand, or remove the comment first.
- **Stale handles.** Operations that take a `Line` (or its item) look it up by identity in the
  netlist being edited; one from another netlist is an `EditError`.

## 2. API

`ScopePath` is a tuple of subcircuit names, `()` for the top level. Every element operation
takes the keyword-only `scope: ScopePath = ()` and `in_definition: bool = False`; a non-empty `scope` without
`in_definition=True` is an `EditError` (P11), and so is `in_definition=True` with `scope=()`
(the top level is not a definition). `scope` is the path: a `Scope` object is a `TypeError`
that says to pass `Scope.path`, and a `str` a `TypeError` that says to write a one-name tuple.
Elements are found in their own scope only; an unknown scope, an unknown designator and a
repeated designator are `EditError`s. On a
`Netlist` every operation returns a new `Netlist`; on a `Batch` it returns `None`. `placement`
is keyword-only too (`add_include`, `directives.add`, `params.set`).

### Element operations

| Method | Applies to | Slot edited (sub-span) | Insertion when absent | Errors (`EditError` unless noted) |
|---|---|---|---|---|
| `set_value(d, value)` | R, C, L | `value.span` (for `r=1k`: `1k`) | after the last node, or on ngspice after the model when there is one: ` value` (decision 0036) | no value slot: D, Q, M, J, Z, S, W, X and B; K: use `set_coupling`; T, U, Y, P, ngspice N, LTspice A and `@`: use `set_param`; O and ngspice A: use `set_model_param`; a C written with its charge `q=`: use `set_expression` (beside it ngspice 47 ignores a plain value and runs one in braces or quotes as the charge, with no warning; issue #45) |
| | E, F, G, H | `value.span` (the gain) | — (the gain is mandatory) | a line written without a gain (an expression, POLY, a table or the gates): use `set_expression`, `set_poly_coefficients` or `set_table`, as the message names |
| | V, I | `dc.span` | — (replace only; never adds `DC`) | no DC value: use `set_dc` |
| `set_formula(d, text)` | as `set_value` | as `set_value`, text `{text}` | as `set_value` | as `set_value` |
| `set_param(d, name, value)` | R, C, L, D, Q, M, J, Z, B; `m=` on an ngspice F or G; `window=`, `nfft=` and `mtol=` on an LTspice E or G written with `Laplace=`; T, U, Y and P (decision 0019: a T keeps its spelling of `Z0=` or `Zo=`, and `IC=` is set as a whole list); ngspice N, LTspice A and `@` (decision 0020: an `@` list is set whole, and refused with a comment inside it; `refnode=` and `intnode=` take a net name) | `params[i].value.span`; `area` on J and Z edits or adds the positional `area.span` (right after the model) unless the line writes `area=`, and on an ngspice Q it is a parameter; a value keyword (`r`, `resistance`, `c`, `capacitance`, `l`, `inductance`) edits `value.span` when the value is written that way | after the last field: ` name=value`; on an LTspice B line with `laplace=`, after the last field before `laplace=`, except `window=`, `nfft=` and `mtol=`, which follow it (decision 0017 item 4) | X: use `set_instance_param`; V, I, K: no parameters; O: its values are in its LTRA model; on LTspice, `Laplace` on an E or G line, whose `Laplace=` is the form (use `set_expression`); ngspice A: its values are on its `.model`; `&`: no parameters; `@`'s `zm`: not editable; value keyword on a positional value: use `set_value`; `q` on an ngspice C: the charge form, not a parameter (use `set_expression` on a line written `q=`; ngspice 47 ignores a second `q=`, and runs a `q=` beside a value or a model as the charge; issue #45); repeated name; a result that breaks a line's rules (`TD=` beside `F=`, `m=` on Y) through verification |
| `set_model(d, model, allow_external=None)` | R, C, L, D, Q, M, J, Z, S, W, O, U, Y, P; ngspice A and N (decision 0020: any type that is not built in) | `model.span` | R, C, L without a model: ` model` right after the nodes; a name that starts with a digit on an ngspice R with a plain number, after the number (decision 0036 items 5 and 8) | model type not allowed for the letter (table in `model/model-types.json`); an LTspice A line's function (not a model, not editable); model not visible, without `allow_external=True` in a strict netlist, or with `allow_external=False` in either (decision 0040 item 7, decision 0041 item 9); an ngspice L written `l=1u` (ngspice stops on a model there); an ngspice C written with a charge `q=` (ngspice 47 ignores a model there; issue #28) |
| `set_expression(d, text)` | B; the expression forms of E, F, G and H; ngspice TABLE and FREQ's expression and LTspice's `Laplace=` formula; C's charge, L's flux; an R, C or L formula value | `expression.span`, `charge.span`, `flux.span` or `value.span`, with its delimiters kept (`{…}`, `'…'` or none); on ngspice and LTspice, a bare expression that holds a comment over `+` lines is an `EditError` that names it (decision 0042) | — | a gain (use `set_value`); a value that is not a formula (use `set_formula`); a line with no expression, including the four-node TABLE, `table=`, POLY and the gates, which name `set_table` or `set_poly_coefficients` (decisions 0016 item 7 and 0017) |
| `set_table(d, points)` | an ngspice TABLE, FREQ or gate line; an LTspice `table=` | each value's span when the number of points is the same; otherwise `table.span`, rewritten in the layout already there (`"pairs"` or `"flat"`), reusing as written the text between the first two values, between the first two points and after the first `(`; with several lines, one new point on each continuation line with the first one's prefix | — | not a table form (POLY: `set_poly_coefficients`); a point of the wrong width (two values, three for FREQ); fewer points than the form takes (two for a gate or `table=`, one for ngspice TABLE and FREQ; exactly two for a gate); a value that is not a number on an ngspice TABLE; a count change over a comment among the points, or over lines that do not each hold one point (decision 0017 item 6). A FREQ table that ngspice stops on (first frequency of several characters right after the `(`) is refused through verification |
| `set_poly_coefficients(d, values)` | a POLY line of E, F, G or H | each coefficient's span when the count is the same; otherwise the run from the first to the last, joined with the separator already between them | — | not a POLY line; fewer coefficients than the dialect takes (two on ngspice, one on LTspice); a comment among the coefficients, or a continuation line in the run, when the count changes (decision 0017 item 6) |
| `set_switch_state(d, state: Literal["on", "off"] \| None)` | S, W | `flags[0].span`, with an LTspice value (`off=1`) | after the model: ` on` or ` off`; `None` removes the state and the gap before it | not a switch; a state other than `on`, `off` or `None` (decision 0015 item 10) |
| `remove_param(d, name)` | every line on which `set_param` sets a named parameter: R, C, L, D, Q, M, J, Z, B, `m=` on ngspice F and G, ngspice V's port parameters, LTspice V and I, T, U, Y and P, ngspice N, LTspice A and `@` | deletes `params[i].span` with a separator chosen from where the field sits on its physical line: after another field, the separator before it; first on its line with more after it, the separator after it; alone on its line, the line break before it (a comment after the field moves to the end of the line before); a list (`IC=`, `tc=`) goes whole; `z0` and `zo` name one T parameter. On an X line a comma does not stay where the parameter was, even across a line break: the first parameter of the list (after `params:`, else after the subcircuit's name) takes the comma after it, and a later one takes the comma before it when nothing but a comma would follow that. The line break and comments stay; `params:` stays when its last parameter goes (decision 0040 item 2). In one batch, removing two parameters whose comma starts a `+` line overlaps and is an `EditError`. Verification refuses a result in which an X line or `.param` that lost a parameter has a comma before its first one. Comment and blank lines between `+` lines stay; on an ngspice element line a comma that ends the line before goes with the parameter (decision 0042) | — | O: no parameters; on LTspice, `Laplace` on an E or G line written with `Laplace=` (its form: use `set_expression`); a value keyword (`r=1k`: use `remove_value`); a positional area; a flag; a parameter the line does not have; a repeated name; a required parameter (T's `Z0=` and length, U's `l=`) through verification (decision 0019 item 11) |
| `remove_model(d)` | R, C, L with a model and a value or a charge (decision 0038 item 3) | deletes the model name and the separator before it, as `remove_param` chooses it; `l=` and `w=` stay | — | no model; no value and no charge (the line needs its model); on ngspice a parameter between the model and `q=` or a keyword value; not R, C or L |
| `remove_value(d)` | R, C, L with a model | deletes `value.span` (the separator before it stays); a value after the model goes with that separator and its keyword | — | no value; no model (the line would have neither); not R, C or L |
| `set_dc(d, value)` | V, I | `dc.span` | after the last node: ` DC value` | not a source |
| `set_ac(d, mag, phase=None)` | V, I | `ac.magnitude.span`, and `ac.phase.span` when `phase` is given | after the DC part (or nodes): ` AC mag [phase]`; a missing phase after the magnitude: ` phase` | not a source |
| `set_coupling(d, value)` | K | `value.span` | — | not a K line |
| `set_instance_param(d, name, value)` | X | `params[i].value.span` | after the last field: ` name=value` | not an X line; repeated name |

"The last field" is the field ending last among the nodes, value, model, parameters, flags,
subcircuit name and AC part, on whichever physical line it is (decision 0007 item 5). The text
goes right after it, so a trailing comment or a continuation stays after the new field.

### Statement operations

| Method | Edit | Insertion | Errors |
|---|---|---|---|
| `params.set(name, value, *, scope=(), in_definition=False, placement=None)` | the value of the **last** assignment of `name` in `scope` (defaults count; on xyce the first, section 8) | `.param name=value` + terminator at `placement` (default `None`: after the last `.param` of `scope`, as `AFTER_LAST_PARAM`; a sentinel because the default depends on `scope`) | scope rules; on ngspice a bare expression (`2*3`) is an `EditError`, whose cause is the `ParseError` suggesting braces; LTspice accepts it |
| `set_model_param(model, name, value, *, scope=(), in_definition=False)` | the value of parameter `name` of the first `.model model` in `scope`; a CPL matrix is replaced as a whole list (`"50n 10n 50n"`), and a code model's vector as a whole with its brackets (`"[2 1]"`, decision 0020); over a comment inside it (`+` lines), a list of as many values replaces each value in place, so the comment stays (review R3, as decision 0017 item 6); LTRA's flags stay as written | after the last parameter (inside `( … )`); in empty parentheses right after `open_paren_span`: `name=value`; without parentheses after the type: ` name=value` | no such model in `scope`; repeated parameter; a CPL matrix with a comment inside it, given another number of values |
| `remove_model_param(model, name, *, scope=(), in_definition=False)` | deletes parameter `name` of the first `.model model` in `scope`, with the separator chosen as for `remove_param`; the first parameter inside `( … )` goes with the separator after it, a field first on its `+` line before the `)` leaves `+ )`, and the last one leaves `()`; a CPL matrix goes whole | —; a comma beside the parameter goes with it, with or without parentheses, and LTspice's flag `noiseless` is removed like a parameter (decision 0042) | no such model; no such parameter; a flag (not removable); a repeated parameter; a CPL matrix with a comment inside it, which the removal would lose (decision 0019 item 11, reviews R1 and R3) |
| `remove_param_statement(name, *, scope=(), in_definition=False)` | deletes the assignment of `name`, with the separator chosen as for `remove_param` (the keyword counts as a field, and the comma rules of an X line apply, across line breaks too); the whole statement, with its `+` lines and comments, when it has no other assignment and no function | — | a function of the scope; no such parameter; assigned more than once in the scope (defaults and `.GLOBAL_PARAM` count); a `.subckt` default (decision 0040 item 3) |
| `add_model_statement(name, model_type, params=None, *, scope=(), in_definition=False, placement=None)` | inserts `.model name type(p1=v1 p2=v2)`, or `.model name type` without parameters, plus the terminator; the line is parsed first, and must hold exactly the fields given, with no flag or comment; the type and parameters are not validated | after the last `.model` of the scope, else before its `.end` or `.ends`; `placement` as for `params.set` | an argument that does not re-parse as that one field; a name already defined in the scope (an enclosing scope's is allowed, and masked); placement errors (decision 0040 item 4) |
| `remove_model_statement(name, *, scope=(), in_definition=False)` | deletes the statement | — | no such model in `scope`; defined twice there; the name of an xyce set of bins (decision 0040 item 5) |

`params` is still the read-only mapping of top-level parameters (a `ParamTable`, which is a
`Mapping`); `set` is its only addition.

### Directive operations (`netlist.directives`, a `DirectiveEditor`)

| Method | Edit | Errors |
|---|---|---|
| `add(text, *, placement=BEFORE_END)` | insert `text` + terminator | text classification below; placement errors |
| `replace(line, text)` | replace the whole `line.span` with `text` + the line's terminator | line targets below |
| `remove(line)` | delete `line.span` | as `replace` |
| `set(text)` | singleton kinds (`.tran`, `.ac`, `.dc`, `.op`, `.temp`): `replace` the one line of the kind, or `add` before `.end`. LTspice `.step`: the same, by swept quantity; xyce `.STEP` by its folded quantity (section 8) | two or more lines of the kind (or quantity); a repeatable kind |
| `add_include(path, *, placement=AFTER_TITLE)` (on the netlist) | insert `.include "path"` + terminator | an include with the same statement text; a path that does not parse (a `"` or a line break) |

**Text.** `text` is one physical line (a `str`) or a sequence of physical lines (a continued
statement or a block, `[".tran 1u 10m", "+ 0 1u"]`); written, the lines are joined with the
terminator of the insertion point (or of the replaced line). It is parsed as the body of a probe
netlist (`* probe` / lines / `.end`, the first line a comment so that a library reads it too) with the netlist's mode, and must be exactly one
item on exactly those lines: a `Directive`, an `UnknownDirective`, a whole `.control` or `.if`
block (`OpaqueBlock`) or a `.lib` statement. An element, `.subckt` or `.global` is a
`TopologyError`; an `.include` is an `EditError` pointing to `add_include`; a `.param`,
`.model`, `.title`, comment, blank, several items, a syntax error, or a `str` holding a line
break (the message says to pass a list) is an `EditError`. `set` accepts only the singleton
kinds.

**Line targets** (`replace`, `remove`): a top-level directive, unknown dot-command, `.control`
or `.if` block, or `.include`/`.lib` statement, taken whole. An element, definition or `.global`
is a `TopologyError`; a `.param`, `.model`, title, `.end`, blank or comment line, or a line
inside a definition, is an `EditError`. Removing an include removes whatever it defined from
the solver's view; that is not verified (§7.8).

### Placement

| Placement | Top level | Inside a definition (`.param` only) |
|---|---|---|
| `AFTER_TITLE` | after the title line | `EditError` |
| `AFTER_LAST_PARAM` | after the last top-level `.param`, else after the title | after the body's last `.param`, else after the header |
| `BEFORE_END` | before the `.end` line; without one (non-strict mode, or a library), at the end of the text | `EditError` |
| `before(line)` | before `line` (not the title) | before a line of that body |
| `after(line)` | after `line` (not `.end`) | after a line of that body |

An anchor that is not a line of the target sequence (another netlist, another scope) is an
`EditError`. All points are physical-line boundaries; nothing is inserted after `.end`.

A library has no title: `AFTER_TITLE`, the default of `add_include`, is the start of the file, before any
comment, and so is `AFTER_LAST_PARAM` without a `.param`.

Callers use the three constants and `Placement.before(line)` / `Placement.after(line)`, not the
constructor. Constructing a `Placement` directly is checked at once: an unknown kind, `"before"`
or `"after"` without a `Line` as anchor, and a constant's kind with an anchor are each a
`ValueError`.

### Sections of a library

- An edit in a section whose name another section has is an `EditError`.
- `Placement.AFTER_TITLE` is the start of the section, `Placement.BEFORE_END` its end, right
  before the `.endl` line; a section cannot stand in a section.
- A library operation reaches only the lines outside the sections. A name or a line that only a
  section holds is refused, and the message names `library.section()`; `params.set` of a name
  defined only in sections is refused rather than added outside them.
- On xyce `verify.check_shadowed` refuses a parameter written into a section where Xyce reads a
  definition outside the sections in its place (decision 0044 item 12), judged on the edited text.
- A section is added, replaced or removed whole, with `library.directives`, and may then hold any
  topology, as an opaque item may.

### Netlist-only members

| Member | Notes |
|---|---|
| `batch() -> Batch` | section 1 |
| `apply(plan: EditPlan \| Iterable[Edit]) -> Netlist` | full verification; an empty plan returns the netlist itself |
| `verify() -> None` | re-parse and compare with the baseline |
| `save(path=None) -> None` | `verify()`, then `SourceText.write` (atomic, original encoding and BOM); `path` defaults to the loaded file; `EditError` without either |
| `baseline: TopologySignature` | the signature of the original load |
| `path: Path \| None` | the loaded file |

### Plans

`Edit(span, text, reason="", slots=(), leads=False, own_line=False)`; `SlotCheck(kinds, description, start=0, end=None,
delimiter=None)` names the part `text[start:end]` that must re-parse as a node of one of `kinds`;
with `delimiter` set, that node must have that delimiter (a `Formula.delimiter`: `{`, `'`, `"`
or empty).
`own_line` says that the text is whole lines, ending with a line end; every insertion of lines sets it.
`EditPlan(edits)` keeps submission order; `ordered()` sorts by start, puts an insertion before
a replacement at the same offset, and at one point puts whole lines after text that joins the line
before them, then one with `leads` (such as an R, C or L value) first, otherwise keeps their order. It raises
`EditError` for overlapping edits (two replacements sharing a character, or an insertion
strictly inside a replacement). `apply` is the only public way to apply a plan. Internally,
`plan.apply_edits(text, plan) -> str` splices; it never mutates, and it neither parses nor
verifies (it is not exported).

### Non-strict netlists

Every re-parse is in the netlist's mode (`ReadMode`: dialect, `rkm`, `strict`, `library`), and an edit keeps the mode ([decision 0041](../decisions/0041-non-strict-mode.md)). A netlist without `.end`, and a library in either mode, may also end without a line end. `plan.end_last_line`, the first step of `apply_plan`, then ends that line when lines are added after it, with the line end of the line before it, else `\n`. Editing a value adds none, and no edit adds `.end`. A function written without parentheses is edited on its spans like any other, and keeps its form; `set_stimulus` writes the text given.

`to_strict()` (on `Netlist` only) returns a strict netlist, itself if it is one. `_ops_strict.strict_plan` puts `(` before the first argument of each such function, in place of the blanks there, or right before the argument when a comment or a `+` line lies between, and `)` after the last; it adds `.end` and a line end. The plan goes through `apply_plan` in strict mode with the same baseline and path. A form with no strict form gives a reason, and the reasons are raised together as one `EditError`; none of today's forms does.

## 3. Verification

`verify.apply_plan` runs, in order (decision 0007 item 8):

1. the splice (`apply_edits`; overlap and out-of-range spans are `EditError`s), then the
   opaque check: no edit may cut into an opaque item (`.control`/`.if` block,
   `.include`/`.lib` statement) of the original text. An edit leaves it alone or covers it
   whole; otherwise `TopologyViolation`. The signature excludes opaque content, so without this
   check a plan passed to `apply` could edit inside a block (found while writing T10; narrowed
   to partial edits in review round 1). It runs before the re-parse, so a cut block is reported
   as such even when the remains do not parse;
2. the re-parse with the same dialect, `rkm` and `strict` (`to_strict()` passes a strict mode); a `ParseError` or `UnsupportedConstruct` is
   wrapped in an `EditError` (its message names the operations and includes the parse error,
   which for RKM text names `rkm=True`);
3. the signature against the baseline: `TopologyViolation` naming the first differing entry,
   or the first added or removed one;
4. the outside-text check: each stretch between edits, at its shifted position, equals the
   original (`TopologyViolation` otherwise); always on;
5. the slot checks: a node of the expected kind with exactly the slot's span must exist in the
   new parse, otherwise `EditError` ("does not re-parse as a value").

For a library with sections two more checks run. The `.lib` and `.endl` lines of a section are
never changed alone: an edit leaves them or covers the section whole (`TopologyViolation`,
with step 1). And each section that no edit covers whole must still be there, with its name and
its signature, and no section may appear that no edit wrote whole (after step 3).

A comma that a batch of removals would leave first on an X line, a `.param` or a `.model` is
refused by step 2, since the grammar refuses it (decision 0042).

Directive text is classified (section 2) **before** the plan is applied, so a line that would
change the topology is reported as the `TopologyError` of the misused API rather than a
`TopologyViolation`.

All errors derive from `SpiceNetlistError`. `EditError`, `TopologyError` and `TopologyViolation` are as above; `ParseError` and `UnsupportedConstruct` come from the parse; `EncodingError` comes from `save` when the text does not fit the file's encoding. The file is then left unchanged.

## 4. Settled points (T3–T5)

| Point | Choice | Basis |
|---|---|---|
| `set_value` on a source with `dc_keyword=False` | replaces the value as written; without a DC value, `EditError` (use `set_dc`) | task T3 "replace only; never add `DC`" |
| `set_value` on a `K` line | `EditError` pointing to `set_coupling` | task T3 |
| `set_param` with a value keyword name | edits the value if written `r=…`, else `EditError` (use `set_value`) | a second `r=` would be read as a parameter next to a positional value |
| RKM text with `rkm=False` | `EditError` wrapping the `ParseError`, whose message names `rkm=True` | decision 0004 |
| `params.set` with a bare expression | `EditError` wrapping the `ParseError`, which says to write braces or single quotes | decision 0005 |
| String values | written as given; the caller writes the quotes | decision 18 (no validation or rewriting of values) |
| `DC`/`AC` keyword case | uppercase, as the manual writes them; dot-commands lowercase | decision 0007 item 4; behaviour table |
| Repeated designator, instance or model parameter | `EditError` (no single target) | P5: an edit that is not provably the intended one raises |
| `set_model` without a current model | adds the name right after the nodes (R, C, L; decision 0036); `remove_value` drops the value | review round 1: switching to the semiconductor form, where a value overrides the geometry (ngspice 47) |
| `.model` with empty parentheses | the parameter goes right after `(`, from the new `open_paren_span` | review round 1; the span comes from the parse (P13) |
| Directive text over several physical lines | a sequence of lines, joined with the file's terminator; a `str` with a line break is an `EditError` | review round 1; the library never splits the caller's text, so line endings stay consistent |
| Duplicate `.include` | identical statement text (`raw`) | the path is not parsed out of an opaque statement |

## 5. Coverage

### §7.2 allowed operations → methods

| §7.2 operation | Method | Tests |
|---|---|---|
| set a numeric value / replace it with a formula | `set_value`, `set_formula` | `tests/edits/test_edit_elements.py`, golden cases |
| set or add an instance parameter | `set_param`, `set_instance_param` | `test_edit_elements.py`, golden |
| set an element's model name | `set_model` | `test_edit_elements.py`, golden |
| add or set a `.param`; edit `.model` parameters | `params.set`, `set_model_param` | `test_edit_statements.py`, golden |
| remove a `.param`; add or remove a `.model` | `remove_param_statement`, `add_model_statement`, `remove_model_statement` | `test_edit_statements.py`, `test_xyce_edits.py`, golden |
| edit source stimulus specs | `set_dc`, `set_ac`, `set_stimulus`, `set_stimulus_arg`, `remove_stimulus` | `test_edit_elements.py`, `test_edit_stimulus.py`, golden |
| `K` coupling value | `set_coupling` | `test_edit_elements.py`, golden |
| add, replace or remove directives with placement | `directives.add/replace/remove/set`, `Placement` | `test_edit_directives.py`, golden |
| add an `.include` of a harness file | `add_include` | `test_edit_directives.py`, golden |

### §7.3 forbidden operations → no API / error

| §7.3 operation | How it is prevented | Negative test (`tests/edits/test_edit_negative.py`) |
|---|---|---|
| add, remove or reorder elements | no API; `apply(plan)` → `TopologyViolation`; `directives.add/remove/replace` of an element → `TopologyError` | `test_crafted_plans_that_change_topology_raise`, `test_directive_api_rejects_topology` |
| change a node | no API; crafted plan → `TopologyViolation` | crafted plans |
| change an element type or designator | no API; crafted plan → `TopologyViolation` | crafted plans |
| rename a net | no API; crafted plan → `TopologyViolation` | crafted plans |
| add or remove `.subckt` definitions, change their ports | no API; crafted plan → `TopologyViolation`; `directives.remove` of a definition → `TopologyError` | crafted plans, `test_directive_api_rejects_topology` |
| edit the contents of an opaque item | no API; a crafted plan that cuts into one → `TopologyViolation` (opaque check). Whole items may be added, removed or replaced (review round 1) | crafted plans, `test_whole_opaque_items_may_be_added_or_removed` |
| remove `.global` | `directives.remove` → `TopologyError`; crafted plan → `TopologyViolation` | crafted plans, `test_directive_api_rejects_topology` |

Other tests: `test_edit_plan.py` (T1, with a Hypothesis reference splice), `test_edit_verify.py`
(T2), `test_edit_lifecycle.py` (T6), `test_edit_golden.py` (T8; corpus
`tests/corpus/ngspice/edits_golden/`), `test_edit_properties.py` (T9) and
`tests/solver/test_ngspice_solver_edits.py` (T11).

## 6. `MODEL_TYPE_MISMATCH`

A warning at the model name of an R, C, L, D, Q, M, J, Z, S or W line whose model resolves
(decision 0006 rules) to a `.model` with a type not allowed for the element: R → `R`, C → `C`,
L → `L`, D → `D`, Q → `NPN`/`PNP`, M → `NMOS`/`PMOS`/`VDMOS`, J → `NJF`/`PJF`, Z → `NMF`/`PMF`,
S → `SW`, W → `CSW` (decision 0015 item 8), compared
case-insensitively ([ngspice-manual] §2.5 Table 2.3; §3.3.2, §3.3.7, §3.3.10, §7.2 to §7.7). On
LTspice Z also takes `NIGBT` and `PIGBT` (decision 0014 item 8). The table is data,
`src/netlistmod/model/model-types.json`, with a section per dialect, read by
`netlistmod.model.model_types` and checked by `netlistmod.document.models`; `set_model` uses the
same table. ngspice's A and N take any type the table does not list (decision 0020 item 6), and
the parser keeps a code model's vectors, booleans and strings off the types it does list. An unresolved model gives the
`UNRESOLVED_MODEL` diagnostic instead. Tests: `tests/document/test_diagnostics.py`, and the
`every_diagnostic.cir` fixture of `document_basic` (lines 26–27).

## 7. LTspice

The conventions, verification and placement are the same (decision 0009 item 17). The operations differ only where the dialect does:

- `set_param` also edits V and I parameters, the area of a D or Q line (positional, or written `area=`), and a flag's value in place (`off` becomes `off=1`). An `area` on an M line is an `EditError`: LTspice's M has no area.
- `set_model_param` after a bare `pchan` or `nchan` adds the parameter after the flag, as on ngspice.
- `set_model`, `remove_value` and `remove_model` on an R, C or L line are an `EditError`: LTspice has no such model.
- `rkm=True` is a `ValueError`; embedded decimals need no option.
- `set_param` on E, F, G, H, S or W is an `EditError`: none of them takes a parameter (decision 0015 item 7).
- `set_stimulus` puts a new function before `Rser` and `Cpar`, after the DC and AC parts. Those parameters and the trigger parameters are the line's, so they stay when the function changes. A `set_stimulus_arg` name finds them too.
- `remove_param` on an X line may leave `params:` with nothing after it, which LTspice runs, and
  takes a comma with the first parameter (decision 0040 item 2). `add_model_statement` writes no
  `ako:`; removing a model that an `ako:` model names leaves `UNRESOLVED_MODEL`.
- `directives.add` and `set` parse their text with the LTspice grammar, so the blocks `.control` and `.if` are refused. A whole `.lib` block is accepted on both dialects (decision 0012).

`tests/edits` runs on ngspice and LTspice, with `tests/support/dialects.py` marking the cases only one dialect reads; its `test_xyce_*` modules run on xyce, and `tests/support/dialect_runs.py` names each dialect once.

## 8. Xyce

The xyce dialect (`Dialect.XYCE`, decision 0035 item 1) has the same API, conventions,
verification and placement. The dialect branches of the operations are tables keyed by dialect
(`_RCL_FORMS`, `_POSITIONAL_AREAS`, `_PORT_PARAMS`, `_LTSPICE_FORMS` and
`_JOIN_TRAILING_COMMENTS` in `edit/_ops_common.py`, and the index's `_FIRST_PARAM_WINS`, which
`edit/_ops_statements.py` reads), so a dialect without an entry fails loudly. What differs (decision
0027 items 1, 3, 5 and 9; xm1-tasks 5.1 points 9 to 11):

- **R, C and L write the model right after the nodes, then the value** (positional or `R=`,
  `C=`, `L=`). `set_value` on a line without a value inserts it after the model (the geometry
  forms: an R with a model and `L=`; a C with `L=`); on a C written with a charge `Q=` it is
  an `EditError` (use `set_expression`). `set_model` inserts the model right after the nodes, also
  beside a value written `R=`, `C=` or `L=`; the types are xyce's own (R: `R`, `RES`; C: `C`,
  `CAP`; L: `L`, `IND`).
- **`remove_model`** removes the name and the separator before it, as on ngspice; Xyce 7.10 then
  ignores `L=` and `W=` (decision 0038 item 3).
- **`remove_value`** removes the whole field and the separator before it (as `remove_param`
  chooses it), with its keyword when the value is written `R=…` (the keyword's span is
  `value_keyword_span`, kept by the parse). It is refused on L, which has no form without a
  value; on R unless the line keeps its model and `L=` (`W=` is optional: Xyce then takes the
  model's `DEFW`; point 10 as corrected at R1); on C unless it keeps `L=`, with or without a model
  (xm1-tasks 5.1 point 30; Xyce computes the value then). `remove_param` refuses to take `L=` from
  a line that has no value and needs it.
- **`set_param`**: `R`, `C` and `L` edit the value written that way; `q` on a C is refused,
  by `set_param` and `remove_param` alike, since the charge `Q=` is a form of the line, not a
  parameter: `set_expression` changes a charge the line writes (R1 review); a D's `area` is positional,
  right after the model, unless the line writes `AREA=`; V and I take no parameters (no port
  parameters on Xyce's V).
- **Removing and adding statements** (decision 0040). `remove_param_statement` removes a
  `.GLOBAL_PARAM` assignment as a `.PARAM` one (both count as assignments of the name), and refuses
  a function, on a `.FUNC` or `.PARAM` line; commas between assignments go with the removed one.
  `remove_model_statement` refuses the name of a set of bins: each bin is removed by its full name.
- **`params.set`** edits the **first** assignment of the name, the one Xyce 7.10 uses (scoping.md
  S3): a `.PARAM` before a `.GLOBAL_PARAM` of the same name, a `PARAMS:` default before a body
  `.PARAM`. A `.GLOBAL_PARAM` value is edited in place; a new line is always a `.param`. A name
  that a visible `.FUNC` or `.PARAM` function defines is an `EditError`: the library does not
  edit functions, and `directives.*` refuses a `.FUNC` or `.GLOBAL_PARAM` line.
- **Inserted statement text** (`directives.*`, `add_include`) that holds an indented line is an
  `EditError` (decision 0027 item 1): Xyce would read it as a comment. The refusal reads the parse
  of the text, an `IndentedLine` item or an indented line inside a continued statement
  (`ParseResult.indented_comments`), so an indented `*` or `;` comment line may stand in it. A
  later `+` line may be indented.
- **`.PREPROCESS REPLACEGROUND`** is topology (P4): `directives.add`, `replace` and `remove` raise
  `TopologyError` on it, and its value is in the signature.
- `add_include` writes `.include "path"`, the long spelling; a `.LIB` call (`LibCall`, an
  `OpaqueStatement`) is added, replaced and removed as an opaque statement.
- Removal takes ngspice's plain path: comments over emptied `+` lines stay where they are, since
  Xyce runs such a line (xm1-tasks 5.1 point 3).
- **Directives** (decision 0028; xm2-tasks 5.1 points 15, 16 and 23): `directives.add`,
  `replace` and `remove` take every xyce directive whole: `.TRAN` (with `NOOP`, `UIC` and a
  schedule), `.AC`, `.DC`, `.OP`, `.OPTIONS` and `.OPTION SCALE=`, `.IC`, `.DCVOLT`, `.NODESET`,
  `.MEAS`, `.STEP`, the closed list's `UnknownDirective` lines (`.PRINT`, `.SAVE`, `.NOISE`,
  `.FFT`, `.PREPROCESS ADDRESISTORS` and the rest, with their `+` lines), and the `.DATA …
  .ENDDATA` table (`DataTable`, an `OpaqueBlock`). There is no `set_option`. `SINGLETON_DIRECTIVES`
  is unchanged: `set` upserts `.TRAN`, `.AC`, `.DC` and `.OP`, and two `.DC` lines (which Xyce joins
  into one sweep) make it ambiguous; `.IC`, `.MEAS`, `.DATA` and the closed list are repeatable.
  `set` of a `.STEP` replaces the line that sweeps the same quantity, by the document layer's
  folded key (`step_quantity`): `R2` and `R2:R` are one quantity, `V1` and `V1:DCV0` too, unless
  a parameter of that name exists, which Xyce looks up first; a `DATA=` step is keyed by its
  table. Text the grammar refuses (a dot-command not on the closed list, `.STEP param`,
  `.OPTIONS` without a package, a second `.PREPROCESS ADDRESISTORS` of a kind) is an `EditError`
  with the grammar's message and hint; an anchor in a body is refused, since directives go to the
  top level, and a body `.IC`, `.DCVOLT` or `.NODESET` is not replaced or removed (directive
  operations edit top-level lines only).

- **Transistors** (X-M4 B4; decision 0031 item 9; per-dialect tables `_NAMED_AREA_ADDED` and
  `_NO_AREA` in `_ops_common.py`): `set_param(…, "area", …)` on Q, J and Z replaces an area where
  it is written (positional, right after the model, or `area=`) and otherwise adds `area=v` at
  the end of the line, since `area=` runs beside any parameter and after `off` while Xyce stops on
  most positional areas followed by parameters (G1 point 21); on M it is an `EditError` (a Xyce
  MOSFET has no area). `remove_param` refuses a positional area and removes `area=`, `IC=` (whole)
  and `TNODEOUT=` as parameters; `set_param("ic", …)` replaces the whole list, and the reparse
  checks its count; `TNODEOUT=` is an ordinary parameter (G1 point 24 (b)). `set_model` on an M
  takes the name of a set of bins (`nch` for `nch.1`, `nch.2`), resolved as the index resolves it
  (`index.model_set`), and refuses a set with a bin of another type; its type messages say that
  Xyce stops, with the VDMOS hint on M (`models.model_type_outcome`). `set_model_param` on a set
  name is an `EditError` that asks for the bin. `tests/edits/test_xyce_transistor_edits.py`
  holds their golden diffs and refusals.
- **Dependent and behavioural sources, switches** (X-M5 B5; decision 0032 items 2 to 4 and 8 to
  10; per-dialect tables `_DEPENDENT_PARAMS` and `_BARE_ENDS_AT_BLANK` in `_ops_common.py`,
  `_MIN_COEFFICIENTS`, `_NUMBER_COEFFICIENTS` and `_TABLE_VALUES` in `_ops_nonlinear.py`):
  `set_param` on E, F, G and H takes the closed list of the form (linear G and G `VALUE=`/`CUR=`
  `M=`; E `VALUE=`/`VOL=` `RCCONST=` and `SMOOTHBSRC=`; nothing on F, H, TABLE, POLY or linear E),
  so `M=` on F is an `EditError`, unlike ngspice; B's parameters are checked by the reparse. S and
  W take no parameters; `control` on S points to `set_expression`, and no operation adds or
  removes `CONTROL=` or changes W's source. `set_poly_coefficients` writes numbers only, at least
  one; `set_table` writes `(x,y)` pairs whose values are numbers, `{...}` or `'...'`.
  `set_expression` reaches S's `CONTROL=` and, on any bare xyce expression, refuses new text with
  a blank (a bare expression ends there). `set_value` on B is an `EditError` naming
  `set_expression`; B's quantity is not editable. `set_model` takes VSWITCH, ISWITCH or SWITCH on
  every switch form; `set_switch_state` puts a new state right after the model, before
  `CONTROL=`. `tests/edits/test_xyce_controlled_edits.py` holds their golden diffs and refusals.

- **Transmission lines and Y devices** (X-M6 B5; decision 0033 items 2, 8, 9 and 13; the
  class-keyed tables `_VALUES_IN_MODEL` in `_ops_common.py` and `_NO_MODEL` in `_ops_elements.py`,
  since only an xyce parse produces the Y classes): every operation that takes a designator takes a
  Y device's `Y<type>!<name>` in any case; a designator with a blank is an `EditError` naming the
  `!` form. `set_param` on T is the generic assignment: the reparse refuses
  names outside `Z0 ZO TD F NL` (`IC=` with its hint) and a second length, so a switch from `TD=`
  to `F=` sets one and removes the other in one `batch()`. `set_param` and `remove_param` on
  YTRANSLINE (through the `TransmissionLine` branches, as `LumpedLine`), YDELAY, YACC and YMEMRISTOR
  follow their closed lists and decision 0033 item 8's logical values, which the reparse checks
  (`T`, `F` and other words refused); removing YTRANSLINE's `LEN=` or YDELAY's `TD=` is refused by
  it. YLIN, like O, takes no parameter: `set_param`, `remove_param` and `set_value` name
  `set_model_param` or `remove_model_param` and its LIN model. `set_model` takes LTRA on O,
  TRANSLINE on YTRANSLINE, LIN on YLIN and MEMRISTOR on YMEMRISTOR, a wrong type saying that Xyce
  stops (`_MISMATCH_STOPS`); on YDELAY and YACC it is an `EditError` citing the manual. `set_value`
  is an `EditError` on all seven. `set_model_param` writes a path (bare, a `"…"` string, or a number,
  which reads as the path it spells) or a logical value, verified by the reparse (a path in `'…'`
  or `{…}`, `T`/`F`, a word in a numeric parameter refused); a path with a blank that is not in
  double quotes is an `EditError` telling the caller to quote it, never quoted for it (X-M6 R1;
  P11). Renaming is not an operation (section 5;
  architecture §7.3): a crafted plan that changes a Y device's name is a `TopologyViolation`, and one that
  changes its type makes another device. A `+` line between the type and the name is inside the
  designator's span, so removals and insertions find the fields across it.
  `tests/edits/test_xyce_line_edits.py` holds their golden diffs and refusals.
- **Digital U** (X-M7 B4; decision 0034 items 3, 4, 6 and 7): every operation that takes a
  designator takes Xyce's name, `U<type>!<name>` and `!<N>` when N is written, in any case; the
  name on the line (`U1`) is an `EditError` with the designators of that scope's U lines that
  write it. `set_param` and `remove_param` on `IC1`, `IC2` and `IC` are the generic assignment and
  removal: an `IC=` list is replaced or removed whole (`set_param(…, "IC", "TRUE,FALSE")`), and the
  reparse checks the closed list, the values and IC2 on a type with one output. `set_model` takes
  DIG, a wrong type saying that Xyce stops (`_MISMATCH_STOPS`); `set_value` is an `EditError` naming
  `set_param`; `set_model_param` is unchanged. No operation changes the type, N or the name: the
  designator carries all three, so a crafted plan that changes one (the case included) is a
  `TopologyViolation`, or an `EditError` when the line no longer parses, while blanks around `(N)`
  are no change. The designator's span runs to the type or the `)`, over `+` lines and comments.
  `tests/edits/test_xyce_digital_edits.py` holds their golden diffs and refusals.

`tests/edits/test_xyce_edits.py` holds the golden diffs and refusals, and
`tests/solver/test_xyce_edit_results.py` checks that edited netlists still run in Xyce with the
expected value.
