# M23 task list — non-strict mode

> **Status:** COMPLETE (2026-12-25; [PR 71](https://github.com/xdylanm/netlistmod/pull/71))
> **Follows:** [v1.3-plan.md](../../v1.3-plan.md) section 5. **Decision:** [0041](../../../decisions/0041-non-strict-mode.md) (accepted 2026-12-25).
> **Governed by:** [architecture.md](../../../architecture.md) §2, §6, §7, §10, §11, §17, §18; decisions [0002](../../../decisions/0002-grammar-structure-policy.md), [0003](../../../decisions/0003-grammar-composition-and-opaque-regions.md), [0007](../../../decisions/0007-edit-lifecycle-and-edit-semantics.md), [0013](../../../decisions/0013-stimulus-specs.md), [0024](../../../decisions/0024-the-1-0-public-api.md), [0039](../../../decisions/0039-per-user-parser-cache.md).

## 1. Scope

- **In (#59):** the keyword `strict=`, `Netlist.strict`, `Netlist.to_strict()`, `NON_STRICT_SYNTAX`, the mode's two forms (no `.end`; source functions without parentheses), and `set_model`'s default in non-strict mode.
- **Not in M23:** any change to `core.lark`, `ngspice.lark`, `ltspice.lark` or `xyce.lark`; comments between `+` lines and `noiseless` (M24); library files (M25); any other form a solver tolerates.

## 2. Rules for the implementer

- Work in the order of section 5. Write each task's tests first and see them fail.
- The strict grammars do not change. Every existing test passes unedited, except those a task names.
- Messages in section 4 are exact. Messages in `src/` never cite a decision or an architecture section (a test checks it). Spec ids are allowed.
- No `re` in `document/`, `edit/` or `model/`. Never launch a solver from `src/`.
- Per-dialect behaviour goes in a table keyed by `Dialect` with an entry for every dialect, never a default.
- Never read Xyce source or its installed headers, and commit nothing Xyce produces.
- If a probe or an existing test contradicts this document, stop and report it. Do not weaken a test.

## 3. Probe results (2026-12-25; ngspice 47, LTspice 26.1.1, Xyce 7.10)

### 3.1 No `.end`

Each last line was run with `.end`, without `.end`, and without `.end` or a final line end.

| Last line | ngspice | LTspice | Xyce |
|---|---|---|---|
| an element, `.op`, `.model`, `.param`, `.ends`, `.ends s`; a trailing comment; a comment line; only blanks; an open `+`; a `+` line; a function without parentheses; CRLF | same | same | same (not a function: ngspice and LTspice only) |
| a `.control` block | same | — | — |
| `.ac`, `.dc`, `.options`, `.meas`, `.step`, `.save`, `.temp`, `.ic` | not probed | same | not probed |
| **`.tran 1u 1m` without a line end** | same | **stops** ("Expected end of line here"), also with a blank, `; c` or `startup` after it; with a line end it runs | same |
| only a title | no circuit, with or without `.end` | the same | the same |

### 3.2 Functions without parentheses

Transient waveforms compared with the parenthesised form, on V and I. xyce already reads its functions this way.

| Form | ngspice | LTspice | Library, non-strict |
|---|---|---|---|
| PULSE, SIN, SINE, EXP, SFFM, PWL; ngspice also AM | same | same | read |
| TRNOISE, TRRANDOM (ngspice; random, so only that they run) | runs | — | read |
| separators: blanks, `0,1`, `0 , 1`; braces, quotes, signs, lower case; LTspice `1k5` | same | same | read |
| `+` after the name or between arguments; a comment there or at the end; ngspice `\\` | same | same | read |
| a value, DC, AC, AC with a phase, before | same | same | read |
| PWL with `r=0`, `r = 0`, `td=1u` after | same | — | read |
| PWL with one value | same | **stops in parentheses**, runs without | ngspice reads; LTspice refuses |
| V: `Rser=`, `Cpar=` before or after; `Trigger=`, `tripdv=`, `tripdt=` after; I: `load` after | — | same | read |
| `(` in place of the blanks, or inserted after a comment or a `+` line | same | same | what `to_strict()` writes |
| a comma after the name; a trailing comma; a bare name as an argument | runs | **stops** | refused |
| DC or AC after; `portnum`, `z0`, `DISTOF1` after (ngspice); PWL scale factors, `REPEAT` (LTspice) | runs | runs | refused |
| `I… Trigger=` | — | stops in both forms | read, as strict mode does |

### 3.3 The prototype

A scratch prototype of section 4 gave these results:

- Each fragment builds with its overlay under `strict=True` (ngspice 7 s, LTspice and xyce 3 s). A fragment may also `%override` a terminal the overlay already overrides. The lexers have the same terminals as the strict ones, and pass the lookaround and block-state checks of `test_contracts.py`.
- Loading a saved parser and parsing a small netlist takes 0.13 s in either mode.
- For all 470 corpus netlists that load, cutting `.end` and then the last line end gives the same items and signature, and `to_strict()` gives back a strict netlist.
- Every distinct corpus statement (2296) was read as an unterminated last line, also followed by a blank, `; c`, `+` and `+ ; c`. Each gives what it gives with a line end and `.end`, or is refused in both.
- The document, edit, grammar, round-trip and architecture tests pass with it, except the checks that T2, T5 and T9 update (the message change of `_MISSING_END` was not in it).

## 4. Settled design

### 4.1 The mode is one value

New `src/netlistmod/grammar/mode.py`:

```python
@dataclass(frozen=True, slots=True)
class ReadMode:
    """How a source is read: every parse and re-parse of a netlist carries this one value."""

    dialect: Dialect
    rkm: bool = False
    strict: bool = True
```

- It is internal: not in `netlistmod.__all__`. M25 adds its start rule here; M24 needs no new field.
- `model/transform.py`: `parse(source, dialect, *, rkm=False, strict=True)` stays public and returns `parse_as(source, ReadMode(dialect, rkm, strict))`. `parse_as(source, mode)` has today's body and calls `parse_tree(source, mode.dialect, strict=mode.strict)`.
- `document/document.py`: the slot `_mode` replaces `_dialect` and `_rkm`. `load`, `from_text` and `from_source` take `strict: bool = True` after `rkm`; so does `__init__`, in both `Netlist` classes. New read-only property `strict`. `repr` does not change.
- `edit/`: the three re-parses use `parse_as`: `apply_plan` (its `dialect` and `rkm` parameters become `mode: ReadMode`), `classify_text` and `_list_values` (both with `netlist._mode`). `Netlist.apply` and `verify` pass `self._mode`; `_derive` keeps the mode.

### 4.2 The grammar and the loader

The three new fragments, in `src/netlistmod/grammar/`. A fragment is appended to its overlay's text, so it is not a grammar by itself.

`ngspice-relaxed.lark`:

```lark
// The forms non-strict mode reads besides the ngspice overlay (decision 0041). The text is
// appended to ngspice.lark, so it extends and overrides that grammar's own rules; it is not a
// grammar by itself.

// The netlist may end without `.end`, and the end of the text then counts as a line end. The
// three terminals are the overlay's own, with a lookahead for a line end widened to the end of
// the text: without that they read what they leave to another terminal before a line end, a
// `\\` that ends the last line and a brace or quote that does not close on it.
// spec: NG-NST-001
%override start: first_line line* end_stmt?
%override TEXT.2: /(?:[^ \t\r\n;$'"\/\\]|\/(?!\/)|\\(?!\\(?:\r?\n|$)))(?:[^\r\n;$'"\/\\]|\/(?!\/)|\\(?!\\(?:\r?\n|$))|\r(?!\n))*/
%override B_PIECE.4: /(?![A-Za-z_][A-Za-z0-9_]*[ \t]*=(?!=))(?!(?:\{[^{}\r\n]*\}|'[^'\r\n]*')[ \t]*(?:\r?\n|$|[;$]|\/\/|(?:,(?:[ \t]|\r?\n[ \t]*\+|(?:[;$]|\/\/)[^\r\n]*(?=\r?\n[ \t]*\+)|\\\\\r?\n)*)?[A-Za-z_][A-Za-z0-9_]*[ \t]*=(?!=)))(?:(?:[^ \t\r\n;$'\"\/\\,]|,(?!(?:[ \t]|\r?\n[ \t]*\+|(?:[;$]|\/\/)[^\r\n]*(?=\r?\n[ \t]*\+)|\\\\\r?\n)*[A-Za-z_][A-Za-z0-9_]*[ \t]*=(?!=))|\/(?!\/)|\\(?!\\(?:\r?\n|$)))|[ \t]+(?!(?:,(?:[ \t]|\r?\n[ \t]*\+|(?:[;$]|\/\/)[^\r\n]*(?=\r?\n[ \t]*\+)|\\\\\r?\n)*)?[A-Za-z_][A-Za-z0-9_]*[ \t]*=(?!=))(?=(?:[^ \t\r\n;$'\"\/\\]|\/(?!\/)|\\(?!\\(?:\r?\n|$)))))+/i
%override OPEN_FORMULA.5: /(?:\{[^{}\r\n]*|'[^'\r\n]*)(?![^\r\n]|\r[^\n])(?:\r?\n[ \t]*\+[^\r\n]*)*/

// A source function without its parentheses, up to the end of the line. bare_fn holds the first
// argument, because after the name a blank starts either the list or the argument.
// spec: NG-NST-002
%extend voltage_source: V_NAME node node _bare
%extend current_source: I_NAME node node _bare
_bare: _bare_fn | dc_spec _bare_d | ac_spec _bare_am
_bare_d: _bare_fn | ac_spec _bare_am
_bare_am: _bare_fn | value _bare_fn
_bare_fn: bare_fn _bare_args | bare_pwl _bare_pairs
_bare_args: bare_arg _bare_args | _line_end
_bare_pairs: bare_arg _bare_pairs | fn_param _bare_params | _line_end
_bare_params: fn_param _bare_params | _line_end
bare_fn: (SEP | CSEP | BS_CONT) (PULSE_KW | EXP_KW | SFFM_KW | SIN_KW | SINE_KW | AM_KW | TRNOISE_KW | TRRANDOM_KW) bare_first
       | (SEP | TRAILING_COMMENT | BS_CONT) bare_fn
bare_pwl: (SEP | CSEP | BS_CONT) PWL_KW bare_first
        | (SEP | TRAILING_COMMENT | BS_CONT) bare_pwl
bare_first: (SEP | BS_CONT) (NUMBER | BRACE_FORMULA | QUOTE_FORMULA)
          | (SEP | TRAILING_COMMENT | BS_CONT) bare_first
bare_arg: (SEP | CSEP | BS_CONT) (NUMBER | BRACE_FORMULA | QUOTE_FORMULA)
        | (SEP | TRAILING_COMMENT | BS_CONT) bare_arg
```

`ltspice-relaxed.lark`:

```lark
// The forms non-strict mode reads besides the LTspice overlay (decision 0041). The text is
// appended to ltspice.lark, so it extends and overrides that grammar's own rules; it is not a
// grammar by itself.

// The netlist may end without `.end`.
// spec: LT-NST-001
%override start: first_line line* end_stmt?

// A source function without its parentheses, up to the end of the line. bare_fn holds the first
// argument, because after the name a blank starts either the list or the argument. The parameters
// the line itself takes may follow the arguments; DC, AC and a scale factor may not.
// spec: LT-NST-002
%extend _v0: _bare_v
%extend _vq: _bare_v
%extend _ld: _bare_v
%extend _ldq: _bare_v
%extend _ldam: _bare_v
%extend _lda: _bare_v
%extend _lam: _bare_v
%extend _la: _bare_v
%extend _qd: _bare_v
%extend _qdam: _bare_v
%extend _qda: _bare_v
%extend _qam: _bare_v
%extend _qa: _bare_v
%extend current_source: I_NAME node node _bare_i
%extend _id: _bare_i
%extend _idam: _bare_i
%extend _ida: _bare_i
%extend _iam: _bare_i
%extend _ia: _bare_i
_bare_v: bare_fn _bare_v_args | bare_pwl bare_arg _bare_v_args
_bare_v_args: bare_arg _bare_v_args | (v_param | trigger_param) _bare_v_params | _line_end
_bare_v_params: (v_param | trigger_param) _bare_v_params | _line_end
_bare_i: bare_fn _bare_i_args | bare_pwl bare_arg _bare_i_args
_bare_i_args: bare_arg _bare_i_args | (trigger_param | load_flag) _bare_i_params | _line_end
_bare_i_params: (trigger_param | load_flag) _bare_i_params | _line_end
bare_fn: SEP (PULSE_KW | EXP_KW | SFFM_KW | SIN_KW | SINE_KW) bare_first
       | (SEP | TRAILING_COMMENT) bare_fn
bare_pwl: SEP PWL_KW bare_first
        | (SEP | TRAILING_COMMENT) bare_pwl
bare_first: SEP (NUMBER | EMBEDDED | BRACE_FORMULA | QUOTE_FORMULA)
          | (SEP | TRAILING_COMMENT) bare_first
bare_arg: (SEP | CSEP) (NUMBER | EMBEDDED | BRACE_FORMULA | QUOTE_FORMULA)
        | (SEP | TRAILING_COMMENT) bare_arg
```

`xyce-relaxed.lark`:

```lark
// The forms non-strict mode reads besides the xyce overlay (decision 0041). The text is appended
// to xyce.lark, so it extends and overrides that grammar's own rules; it is not a grammar by
// itself.

// The netlist may end without `.END`.
// spec: XY-NST-001
%override start: first_line lead* (statement line*)? end_stmt?
```

`_parser_cache.py`:

- `cache_key(grammar, relaxed=None)` also hashes `relaxed or ""`. It hashes every `.lark` file of the package already.
- `load_parser(grammar, relaxed=None)`. The file name starts with the fragment's stem, `ngspice-relaxed-py314-…`, so neither parser deletes the other as stale.
- `_build(grammar)` stays as it is (a test replaces it with a one-argument function). New:

```python
def _build_relaxed(grammar: str, relaxed: str) -> Lark:
    loader = FromPackageLoader(PACKAGE, ("",))  # lark.load_grammar
    path, overlay = loader(None, grammar)
    _, fragment = loader(None, relaxed)
    return Lark(f"{overlay}\n{fragment}", source_path=path, import_paths=[loader], **PARSER_OPTIONS)
```

`loader.py`:

- `RELAXED_GRAMMARS: Final[dict[Dialect, str]]`.
- `build_parser(dialect, strict=True)`. In strict mode call it with one argument, so `lru_cache` keeps one entry, and nothing non-strict is built or read.
- `parse_tree(source, dialect, *, strict=True)`. When the error is at the end of input and `strict` is false, it first tries `_end_last_line`:

```python
def _end_last_line(source: SourceText, error: UnexpectedToken) -> Tree[Token] | None:
    """The tree of a text whose last line has no line end, or ``None`` if more than that is
    missing. The parser says which line end it waits for; the token given is empty, at the end."""
    text = source.text
    if not text or text.endswith("\n"):
        return None
    parser = error.interactive_parser
    waiting = parser.accepts()
    for name in ("LINE_END", "NL"):
        if name in waiting:
            end = len(text)
            line, column = source.position(end)
            token = Token(name, "", end, line, column, line, column, end)
            attempt = parser.copy(deepcopy_values=False)  # a deep copy loses Token.end_pos
            attempt.feed_token(token)
            if _END_OF_INPUT not in attempt.accepts():
                return None
            return attempt.feed_eof(token)
    return None
```

  `interactive_parser` may be `None` and its methods are untyped: guard and annotate as `_missing_after_line_end` does. The empty token keeps every span inside the text. An empty text stays refused.

**Strict messages.** Only the reasons change; both are found without the non-strict parser, and no error of a non-strict parse carries them.

- `_MISSING_END` becomes ``the netlist must end with `.end`, which is missing; strict=False reads it without``.
- A function whose arguments start without a parenthesis: ``the arguments of `SIN` go in parentheses; strict=False also reads them without, at the end of the line``, with ``("`(`",)`` as `expected`, at the first argument. In `_map_error`, only for a strict parse, just before `_named_refusal`: `LPAR` is in `error.expected`; the last value on the stack that is not a `SEP`, `TRAILING_COMMENT` or `BS_CONT` token is one of the dialect's function keywords (a per-dialect table: ngspice the nine of the fragment, LTspice six, xyce none), with at least one such token after it; and at the error stands what a number or delimited-expression terminal of the strict grammar reads. LTspice's `PWL` gets the reason without `; strict=False …`, since non-strict mode refuses it with one value. `SIN foo 1` keeps today's message. The missing-`.end` reason is left out for a non-strict parse and for an empty text.

### 4.3 Nodes

- `SourceSpec` gains a last field, `non_strict: bool = False`: the arguments are written without the parentheses that strict mode wants. It is never true on xyce, for `EXTERNAL`, or for LTspice's `PWL file=`.
- `name`, `args`, `params` and `span` are as for the parenthesised form; `span` ends with the last argument or parameter.
- `model/_tree.py`: `_BareArg(value)`. `model/_rules_sources.py`: methods `bare_fn` (alias `bare_pwl`) and `bare_arg` (alias `bare_first`). `_source_parts` adds each `_BareArg` to the stimulus's `args` and extends its span. `_with_param` also accepts a `_BareArg` before the parameter.
- A netlist without `.end` has no `End` item. An unterminated last line has a span that ends at `len(text)`.

### 4.4 Finding the forms, and the diagnostic

New `src/netlistmod/document/non_strict.py`, the one place that finds forms. `diagnostics.py` and `to_strict()` both use it, so they cannot disagree. It reads typed nodes only.

```python
@dataclass(frozen=True, slots=True)
class NonStrictForm:
    kind: Literal["missing_end", "bare_function"]
    span: Span
    message: str
    spec: SourceSpec | None = None


def non_strict_forms(index: Index, source: SourceText) -> Iterator[NonStrictForm]: ...
```

`DiagnosticCode.NON_STRICT_SYNTAX`, last in the enum, severity `warning`, one for each form, subcircuit bodies included:

| Form | Span | Message |
|---|---|---|
| function | `SourceSpec.span` | ``the arguments of `SIN` are written without parentheses (NG-NST-002); to_strict() adds them`` |
| no `.end` | empty, at `len(text)` | ``the netlist has no `.end` (NG-NST-001); to_strict() adds it`` |

The function is named as written, and the id is the dialect's. A strict netlist never has the code. A non-strict one without a form does not either.

### 4.5 `to_strict()`

`def to_strict(self) -> Netlist` on the public `Netlist` only, not on `Batch`. New `edit/_ops_strict.py` with `strict_plan(netlist) -> EditPlan`.

- A strict netlist returns itself.
- Function: `(` before the first argument, in place of the blanks there (see below the table), and `)` after the last. No `.end`: insert `.end` and a line end at the end of the text, with a slot check that it is one `End`.
- The plan goes through `apply_plan` with `ReadMode(self.dialect, self.rkm)`, the same baseline and path. So `to_strict().save()` writes to the loaded file.
- Each form gives edits or a reason. All reasons are collected into one `EditError`: `the netlist has no strict form: line 3: <reason>; line 7: <reason>`. No M23 form has a reason; the test replaces the function that gives them.

| Before | `to_strict()` |
|---|---|
| `V1 a 0 DC 3 SIN 0 1 1k` | `V1 a 0 DC 3 SIN(0 1 1k)` |
| `V1 a 0 3 AC 1 90 SIN 0,1 , 1k` | `V1 a 0 3 AC 1 90 SIN(0,1 , 1k)` |
| `V1 a 0 PWL 0 0 1m 1 r=0 td=1u` (ngspice) | `V1 a 0 PWL(0 0 1m 1) r=0 td=1u` |
| `V1 a 0 SIN 0 1k5 Rser=1` (LTspice) | `V1 a 0 SIN(0 1k5) Rser=1` |
| `V1 a 0 SIN` / `+ 0 1 ; c` / `+ {x} ; d` | `V1 a 0 SIN` / `+ (0 1 ; c` / `+ {x}) ; d` |
| `…R1 a 0 1k` (end of file) | `…R1 a 0 1k⏎.end⏎` |
| `…R1 a 0 1k⏎+` (end of file) | `…R1 a 0 1k⏎+⏎.end⏎` |
| `t` | `t⏎.end⏎` |

Issue #59 writes the result as `SIN(0 1 1k)`. So when only blanks on one line stand between the name and the first argument, the `(` replaces them. Across a comment, a `+` line or ngspice's `\\` it is inserted right before the argument and nothing is removed. The solver tests cover both.

### 4.6 Edits without `.end`

- `placement.insertion_point`: `before_end` is `len(text)` when there is no `End`.
- `Edit` gains a last field, `own_line: bool = False`: the text is whole lines. Every insertion of lines sets it: `_line_insertion`, `set_param_statement`, `add_model_statement`, and `.end` above. Their text always ends with a line end.
- `EditPlan.ordered()` sorts by `(start, not empty, own_line, not leads, index)`. An insertion into the last line (`tc1=1`) thus goes before lines added at the same offset.
- `plan.end_last_line(source, plan) -> EditPlan`, the first step of `apply_plan`: if lines are added at the end of the text, and the text after all other edits does not end with `\n`, add one edit with only a line end there (`leads=True, own_line=True`). It returns the plan itself otherwise, and always for a strict netlist.
- `conventions.terminator_before`: on a line without a line end, take the one of the line before it, else `\n`. Add `END_KEYWORD = ".end"`.

| Text (end of file) | Edit | Result |
|---|---|---|
| `R1 a 0 1k` | `directives.add(".op")` | `R1 a 0 1k⏎.op⏎` |
| `R1 a 0 1k⏎` | the same | `R1 a 0 1k⏎.op⏎` |
| `R1 a 0 1k ; c`, `* c`, `.ends`, or an open `+` | the same | the line, `⏎.op⏎` |
| `R1 a 0 1k` | batch: `set_value("R1", "2k")`, `set_param("R1", "tc1", "1")`, add `.op`, `add_model_statement("m", "D")` | `R1 a 0 2k tc1=1⏎.op⏎.model m D⏎` |
| `R1 a 0 1k⏎.op` | `directives.add(…, placement=Placement.after(last line))` | `R1 a 0 1k⏎.op⏎.save v(a)⏎` |
| `R1 a 0 1k⏎.op` | `Placement.before(last line)`, `AFTER_TITLE`, `AFTER_LAST_PARAM`, `params.set`, `add_include` | the last line stays without a line end |
| `R1 a 0 1k⏎.op` | remove `.op` | `R1 a 0 1k⏎` |
| `R1 a 0 1k⏎.op` | replace `.op` by `.ac dec 5 1 1k` | `R1 a 0 1k⏎.ac dec 5 1 1k⏎` |
| `R1 a 0 1k⏎.op` | batch: remove `.op`, add `.tran 1u 1m`, in either order | `R1 a 0 1k⏎.tran 1u 1m⏎` |

With CRLF, `⏎` is CRLF. Editing a value adds no line end, and no edit adds `.end`.

### 4.7 Edits of a function without parentheses

No new code: the edits work on spans, and the result is parsed in the netlist's mode.

| Before (non-strict) | Edit | After |
|---|---|---|
| `V1 a 0 DC 3 SIN 0 1 1k` | `set_stimulus_arg` 2 `2k`, 3 `0`, 4 `0`, 5 `30` | `V1 a 0 DC 3 SIN 0 1 2k 0 0 30` |
| `V1 a 0 SIN 0,1,1k` | argument 3, `7` | `V1 a 0 SIN 0,1,1k, 7` |
| `V1 a 0 PWL 0 0 1m 1 r=0` | argument 4, `7` | `V1 a 0 PWL 0 0 1m 1 7 r=0` |
| `V1 a 0 DC 3 SIN 0 1 1k` | `set_dc` `5`; `set_ac` `1`; `remove_stimulus` | `DC 5 SIN …`; `DC 3 AC 1 SIN …`; `DC 3` |
| the same | `set_stimulus` `PULSE 0 1 1u`, or `PULSE(0 1 1u)` | the text as given |
| the same | `set_stimulus` `PULSE 0 1 1u AC 1` | `EditError` |
| the same, strict (`to_strict()` first) | `set_stimulus` `PULSE 0 1 1u` | `EditError` with the strict message of 4.2 |

### 4.8 `set_model`

`allow_external: bool | None = None` in `_ops_elements.set_model` and `api._Operations.set_model`. An undefined model is allowed when it is `True`, or when it is `None` and `netlist.strict` is false. The error text does not change.

| | `None` | `True` | `False` |
|---|---|---|---|
| strict | `EditError` | allowed | `EditError` |
| non-strict | allowed | allowed | `EditError` |

Allowed means that the result has `UNRESOLVED_MODEL`. A visible model of a wrong type is refused in every cell.

## 5. Tasks

[x] **T1 — The mode value.** `grammar/mode.py`, `model/transform.py`, `document/document.py`, `edit/api.py`, `edit/verify.py`, `edit/_ops_directives.py`, `edit/_ops_statements.py`. Behaviour does not change yet, except the new `strict` property.
  - `tests/architecture/test_contracts.py`, new: no module of `document/` or `edit/` imports or calls `parse` or `parse_tree`; every `parse_as` call there passes a name or attribute that is `mode` or `_mode`, or (in `document.py` `from_source`) a `ReadMode` with all three fields; and `edit/` builds a `ReadMode` only in `api.py`. Prove it with a deliberate violation, as the import-linter test does.
  - `tests/document/test_netlist.py`: `strict` is `True` by default on the three constructors.

[x] **T2 — The fragments and the loader** (4.2). The three `.lark` files, `_parser_cache.py`, `loader.py`.
  - `tests/architecture/test_contracts.py`: `test_every_package_grammar_builds_in_strict_mode` builds each `*-relaxed.lark` with its overlay, and fails on a fragment that `RELAXED_GRAMMARS` does not list. The lookaround test and the block-state test also run for the non-strict parsers.
  - `tests/grammar/test_parser_cache.py`: the key and the file name differ between the modes; saving one keeps the other; a strict parse creates no `-relaxed-` file and does not call `_build_relaxed`.
  - `tests/architecture/test_packaged_grammar.py`: add the three files, and parse a netlist without `.end` with `strict=False` from the installed wheel.
  - Update the message in `tests/grammar/ngspice/test_structure.py::test_missing_end_reports_reason_at_source_end`. Test both new messages in `tests/grammar/test_parse_messages.py`, with the first argument on a `+` line, after DC and AC, and in braces.

[x] **T3 — The form without `.end`.** New `tests/grammar/test_non_strict_end.py`, the three dialects.
  - Accept: the last lines of 3.1, each with and without its line end. The items equal those of the text with `.end`, without the `End`; no span lies outside the text.
  - Refuse: an empty text, an unfinished line (`R1 a 0`), an open `.subckt` or `.control`, text after `.end`, `.end junk` where strict mode refuses it.
  - `tests/roundtrip/test_roundtrip.py`: for every corpus netlist that loads, cut `.end` and what follows, then also the last line end: byte-exact, same items and signature. A final empty line disappears with its line end; compare the items without it.
  - Of the corpus files strict mode refuses, `strict=False` reads exactly three, and a test pins that: `structure_rejects/missing_end.cir` (ngspice, xyce) and `structure_rejects/title_only.cir` (ngspice).

[x] **T4 — Functions without parentheses** (4.3). `model/_tree.py`, `_rules_sources.py`, `nodes.py`. New `tests/grammar/test_non_strict_functions.py`, on V and I of both dialects.
  - Accept: every row of 3.2 marked "read"; `args`, `params`, `span`, `non_strict` and the comments equal those of the parenthesised form, apart from offsets.
  - Refuse, in both modes: every "refused" row, `SIN`, `SIN 0 (1)`, `SIN 0 1 1k)`, `SIN 0 1 PULSE 0 1`, `PULSE 0 1 r=0`, `PWL 0 0 1 1 m=2`, a parameter of the other dialect.
  - For xyce, `strict=False` gives the same `ParseResult` as strict mode on every corpus file. For the other two, the same on every file that strict mode reads.

[x] **T5 — Diagnostics** (4.4). `document/non_strict.py`, `diagnostics.py`. New `tests/document/test_non_strict.py`: exact messages, span, line and column, severity; two functions and no `.end` give three, in source order; one in a subcircuit body; CRLF; none in strict mode. `test_every_diagnostic_code_occurs_in_the_corpus`: exempt the code and name the new file.

[x] **T6 — Edits** (4.6, 4.7, 4.8). `plan.py`, `verify.py`, `conventions.py`, `placement.py`, `_ops_directives.py`, `_ops_statements.py`, `_ops_elements.py`, `api.py`. New `tests/edits/test_non_strict_edits.py`.
  - Both tables, as golden before and after texts, with LF and CRLF, on the three dialects where they apply. The slot checks hold with the added line end: a wrong directive kind is still refused.
  - The `set_model` table, on `Netlist` and `Batch`.
  - Every method keeps the mode: loop over the public edit methods and check `result.strict`.

[x] **T7 — `to_strict()`** (4.5). `edit/_ops_strict.py`, `operations.py` (import and `__all__`), `api.py`. In `tests/edits/test_to_strict.py`:
  - The table, on each dialect; a strict netlist returns itself; the original does not change; a second call changes nothing; `path`, encoding and BOM stay; `save()` and `verify()`.
  - A model that is not defined stays, with its diagnostic.
  - Two forms without a strict form (patched) give one `EditError` with both lines, in source order.
  - Every corpus netlist cut as in T3: `to_strict()` loads in strict mode with the same signature.
  - Property tests in `test_edit_properties.py` and `test_xyce_edit_properties.py`: the generators also give netlists without `.end` and without parentheses. An edit then `to_strict()` has the baseline's signature, and putting back what each inserted character stands for gives the text back.

[x] **T8 — Solver tests.** Call LTspice once before using threads: its hidden desktop is not safe to create from two.
  - New `tests/solver/test_ngspice_non_strict.py`, `test_ltspice_non_strict.py`, `test_xyce_non_strict.py`: each accepted row of section 3, as written and after `to_strict()`, with the same result; compare the transient plot, not the operating point. TRNOISE and TRRANDOM only have to run.
  - LTspice's `.tran` as an unterminated last line stops, and runs after `to_strict()`.
  - One edited netlist without `.end` for each solver, with a line added at the end.

[x] **T9 — Spec entries and documentation.**
  - `docs/grammars/<dialect>/specs/`: `NG-NST-001`, `NG-NST-002`, `LT-NST-001`, `LT-NST-002`, `XY-NST-001`. `grammar` lists every rule under the marker, `start` included. `manual_ref` is that of the dialect's `*-END-001` or `*-FUN-001`. `status: validated`; `tests` names the accept tests of T3 or T4 and the solver tests; `notes`: read in non-strict mode only, decision 0041. Add the fragments to the three grammar lists of `tests/architecture/test_spec_coverage.py`, and regenerate the README tables with `python -m tests.support.spec_coverage <dialect>`.
  - New `docs/usage/non-strict.md`, executed (add it to `EXECUTED` in `tests/test_usage_docs.py`): when to use the mode; a table with the columns Form, Dialects, Spec entry, Strict mode, Non-strict write, `to_strict()` writes; the diagnostics; `to_strict()` and `save()`; the `set_model` rule; what stays refused.
  - `tests/test_docs.py`, new: the spec ids marked in the `*-relaxed.lark` files are exactly those in the table of `non-strict.md`, one row for each form, with no empty cell.
  - Link the guide from decision 0041 item 2, where it is named as text. `docs/usage/README.md`: the guide, and in "The parser cache" that the first `strict=False` parse builds a second parser. `docs/usage/errors.md`: a `NON_STRICT_SYNTAX` section, and the two messages under `ParseError` if an example shows them. `docs/usage/editing.md`: `allow_external`, and `BEFORE_END` without `.end`. `README.md`: one sentence with the link.
  - `docs/architecture.md`: P5, §4 (the new files), §6.3 rules 2 and 3, §7.2 (`set_model`), §11.3 rule 2, §17, §18 (removing a form is major), §19 decision 21. Each links decision 0041. Rule 3: M23 changes nothing about `+` lines, but one may be the unterminated last line in non-strict mode.
  - A note at the amended item of decisions 0007, 0009, 0012, 0013, 0039 and 0040 that links 0041. Nothing else in them changes.
  - `docs/grammars/*/discrepancies.md`: the rows for a missing `.end` (three) and for `PULSE 0 1 1u` (two) also say "read with `strict=False`", with the spec id. New LTspice row: an unterminated last `.tran`.
  - `docs/design/elements.md` (`SourceSpec.non_strict`), `document-layer.md` (`strict`, the constructors, the code), `edit-layer.md` (`Edit.own_line`, the order, `to_strict`, `set_model`, `BEFORE_END`).
  - `CHANGELOG.md`, 1.3.0. Added: `strict=`, `Netlist.strict`, `to_strict()`, `NON_STRICT_SYNTAX`, `SourceSpec.non_strict`, `Edit.own_line` (the last three best-effort). Changed: `set_model`'s default, with "no change in strict mode"; the two messages. The section's first sentence names #59 and decision 0041.

[x] **T10 — Verification** (section 7), and this list's log.

## 6. Exit criteria

- For every form: the unedited round trip is byte-exact; `to_strict()` output loads in strict mode with the same signature; the solver gives the same result before and after it.
- An edit of a strict netlist never yields a non-strict form, and an edit of a non-strict one keeps its mode.
- `core.lark` and the three overlays are unchanged. Every existing test passes, except the edits T2 and T5 name. A strict user builds and loads no new parser.
- Every form has a row in `non-strict.md`, and a test fails without it.
- Decision 0041 is ready for the maintainer to accept.

## 7. Verification

From the worktree root, with `.env` loaded and the main checkout's interpreter (`../../../.venv/Scripts/python.exe`) and `PYTHONPATH="src;."` exported:

```
python -m ruff check
python -m ruff format --check
python -m mypy
python -m mypy --strict docs/usage/examples
python -m mypy --strict tests/support tests/solver tests/conftest.py tests/test_ngspice_raw_reader.py tests/test_ltspice_raw_reader.py tests/test_xyce_raw_reader.py tests/test_corpus_manifests.py tests/test_usage_docs.py tests/test_docs.py
python -m pytest --no-cov -q tests/document tests/edits tests/architecture tests/test_docs.py tests/test_usage_docs.py tests/test_corpus_manifests.py
python -m pytest --no-cov -q tests/grammar tests/roundtrip
python -m pytest --no-cov -q -m solver <the solver files changed>
git diff --stat main -- src/netlistmod/grammar/core.lark src/netlistmod/grammar/ngspice.lark src/netlistmod/grammar/ltspice.lark src/netlistmod/grammar/xyce.lark
```

The last command prints nothing. The first run after a `.lark` change builds the parsers again (about 25 s). `test_contracts.py` runs `lint-imports`. The full suite runs after M24.

## 8. Findings and log

- **2026-12-25, planning.** Section 3 and the tables of section 4 are the output of the solvers and of the prototype.
- **Later forms (not M23).** Solvers also run the refused rows of 3.2 that say "runs" for their dialect. Each could join the list in a minor release.
- **2026-12-25, implementation.** What differs from the plan, or was found while doing it:
  - **A one-value PWL on LTspice (review).** LTspice 26.1.1 runs `PWL 0`, `PWL 1` and `PWL 1u`, but stops on `PWL(0)`, `PWL(1)` and `PWL(1u)` ("Expected PWL exp..."), so the non-strict grammar takes two arguments at least (`bare_pwl bare_arg`). LTspice stops on any odd number of three or more in both forms, so those stay accepted; ngspice stops on one value in both forms.
  - A last line of only blanks without a line end is not a `BlankLine` item: the blanks end the span of the item before it, so the items are not equal to those with `.end` (T3).
  - A text of one line end (an empty title) is accepted in non-strict mode, as `\n.end\n` is in strict mode. Only the empty text is refused.
  - `SIN 1`, one argument, stops ngspice (V and I) and LTspice (I) with and without parentheses; the solver tests assert both stop.
  - `plan.end_last_line` is not conditional on the mode, since `to_strict()` applies its plan in a strict mode; it returns the plan itself whenever a strict netlist could be edited.
  - `ruff format` had not been run on the code blocks of this document; it is now.
  - **A last line without its line end (review).** ngspice's `TEXT`, `B_PIECE` and `OPEN_FORMULA` look ahead for a line end and, at the end of the text, read what they leave to another terminal before one (a last `\\`, an unclosed `{` or `'`). The ngspice fragment overrides the three with the end of the text counted as a line end; a test holds each to the overlay's own apart from that lookahead. `OPEN_FORMULA` uses `(?![^\r\n]|\r[^\n])`, since `$` there would take it out of Lark's collision check.
