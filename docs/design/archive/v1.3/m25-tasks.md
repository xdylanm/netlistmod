# M25 task list — library files

> **Status:** COMPLETE (2026-12-27; [PR 74](https://github.com/xdylanm/netlistmod/pull/74))
> **Follows:** [v1.3-plan.md](../../v1.3-plan.md) section 7. **Issue:** [#54](https://github.com/xdylanm/netlistmod/issues/54). **Decision:** [0043](../../../decisions/0043-library-files.md) (accepted 2026-12-27).
> **Governed by:** [architecture.md](../../../architecture.md) §2, §5, §6, §7, §8, §10, §17, §21; decisions [0007](../../../decisions/0007-edit-lifecycle-and-edit-semantics.md), [0012](../../../decisions/0012-carried-limits.md) item 6, [0024](../../../decisions/0024-the-1-0-public-api.md) items 3 and 10, [0039](../../../decisions/0039-per-user-parser-cache.md), [0041](../../../decisions/0041-non-strict-mode.md).

## 1. Scope

- A public class `Library` that loads, edits and saves a library file: no title, `.end` optional.
- `.title` in a library, on xyce with the warning `TITLE_IGNORED`.
- The warning `TITLE_LOOKS_LIKE_STATEMENT` on a netlist whose line 1 starts with a dot-command.
- **Not in M25:** reading inside `.lib name` … `.endl` (M26), reading an included file, a `library=` argument on `parse()`, detecting what a file is.

## 2. Rules for the implementer

- Work in the order of section 5. Write each task's tests first and see them fail.
- Every netlist that loads today still loads with the same items, references and signature. The only new thing is the title warning. Only the existing tests that section 5 names may change. If another one fails, stop and report it.
- Messages in section 4 are exact. Messages in `src/` never cite a decision or an architecture section (a test checks it).
- Syntax lives in the `.lark` files. No `re` in `document/`, `edit/` or `model/`. Never launch a solver from `src/`.
- Per-dialect behaviour goes in a table keyed by `Dialect` with an entry for every dialect, never a default.
- Never read Xyce or spicelib source, and commit nothing a solver produces.
- The diffs in section 4 are from a working prototype that passes `ruff` and `mypy`. They are cut to one line of context and the file name stands in a `#` line, so `git apply` does not take them: apply them by hand.
- Solver tests compare results **and** look for errors in the log, never the exit code alone: LTspice exits 0 after a syntax error. Probe a refusal with a file that is otherwise valid, so that the right cause is blamed.
- Test file basenames are unique across `tests/` (there is no `__init__.py`). `python -m pytest --co -q tests` must collect without an error.
- Compare references and diagnostics, as well as items, with the code before the change.

## 3. Probe results (2026-12-26; ngspice 47, LTspice 26.1.1, Xyce 7.10)

### 3.1 The file, read by `.include "m.lib"`

"Runs" means that the netlist gives the node voltage of the netlist with the lines written in it.

| Library file | ngspice | LTspice | Xyce | `Library` |
|---|---|---|---|---|
| line 1 is `.subckt`, `.param`, `.model` or an element | a statement | a statement | a statement | a statement |
| line 1 is free text (`My library of parts`) | stops | stops | stops | refused, with a hint |
| line 1 is a `*` or `;` comment, or blank | runs | runs | runs | read; `;` on ngspice refused, as in a netlist |
| line 1 is an indented `.param` | runs | runs | a comment | as in a netlist |
| line 1 is a `+` line | joins the including netlist's last line | stops | stops | refused |
| a BOM first | runs | runs | **stops** | read, and kept (P3) |
| CRLF | runs | runs | runs | read |
| no last line end, after `.ends`, `.ends s`, `.param`, `.model`, `.op`, an element, a comment, `.title`, a lone `+` | runs | runs | runs | read |
| no last line end, after `.tran 1u 10u` | runs | **stops** | runs | read |
| empty; only comments; only blank lines; only blanks without a line end | runs | runs | runs | read |
| `.title` first or later | runs | runs | runs, with "Unrecognized dot line will be ignored" | read; xyce: `TITLE_IGNORED` |
| `.title`, then a `+` line | stops | runs | runs | refused |
| `.end` last, with blank lines after it | runs | runs | runs | read |
| a comment after `.end` | runs | runs | runs | refused (issue #54) |
| statements after `.end` | **still read** | not read | not read | refused |
| lines of the netlist after the `.include` of a file that ends in `.end` | read | read | read | — |
| `.control` block | runs, commands included | stops | stops | as in a netlist |
| `.op` in the library alone | runs | runs | runs | read |
| nested `.include`, also of a file with `.end` | runs | runs | runs | a statement; not opened |

`.lib "m.lib"` without a section runs on LTspice only; ngspice and Xyce stop.

### 3.2 A section, called with `.lib "m.lib" tt`

| Library file | ngspice | LTspice | Xyce |
|---|---|---|---|
| comments and blank lines around the sections; no last line end | runs | runs | runs |
| `.title` before or inside the section | runs | runs | runs, with a warning |
| `.end` after the section, or inside it | runs | runs | runs |
| `.end` before the called section | runs | stops | stops |
| free text before the section | runs | stops | stops |
| a statement outside the sections, which the call needs (section 8) | not read | not read | read |

So a line that an edit adds at the top level of a file with sections is not seen by a call on ngspice and LTspice. M25 does not refuse it; the guide says so.

### 3.3 Edited libraries

Sixteen edits, each run on each solver through an including netlist. All 48 gave the expected voltage: `params.set` and `directives.add` on an empty file, on comments alone, on blanks alone and on a file without a last line end; `directives.add` before an unterminated `.end`; `AFTER_TITLE`; `set_value` in a CRLF subcircuit; `add_include`; `add_model_statement` on an empty file and without a last line end; `set_model_param`; `remove_model_statement`; a body parameter; a batch of four edits; `to_strict()`.

### 3.4 The grammar: one parser with two starts, or two parsers

| | States, strict `start` / `library` / both | Build | Saved |
|---|---|---|---|
| ngspice | 3098 / 3086 / 3103 | 7.3 s / 7.1 s / 7.2 s | 1.07 / 1.07 / 1.08 MB |
| LTspice | 2397 / 2385 / 2402 | 2.6 s / 2.6 s / 2.7 s | 0.92 / 0.92 / 0.93 MB |
| xyce | 3237 / 3239 / 3262 | 2.7 s / 2.7 s / 2.9 s | 1.62 / 1.65 / 1.67 MB |

The non-strict parsers are alike. All 12 build under Lark's `strict=True` without a conflict, and load from the cache in 0.1 to 0.25 s.

**Two parsers**, although one costs no more today. In one LALR table the two starts share states. With M26's section terminal in it, two netlists that load today stop: a `.lib tt` block after an element, and a stray `.endl` on ngspice. With `start="library"` Lark drops the rules the start does not reach, so nothing added for libraries can reach a netlist, and a netlist user builds no more than today. The cost is a second build on the first `Library` load of a dialect.

M26 was tried on this design: with a fragment appended, as non-strict mode does, that reads the lines of a section as statements, the library parsers of all three dialects build in both modes, xyce too, and read two sections, a call inside a section, and `.title` in one.

### 3.5 The title warning

No file of the corpus gets it. 19 650 loads of generated first lines (three dialects, LF and CRLF; lone `\r`, blanks, punctuation, commands and near-commands) give the same title text, span and items as before.

### 3.6 The prototype

It covers all of section 4. `tests/grammar tests/roundtrip`: 8270 passed. `tests/document tests/edits tests/architecture tests/test_*.py`: 7954 passed. The failures are the ones section 5 names. `tests/solver`: the ngspice and shared files, 1679 passed; xyce, 2504 passed; LTspice was stopped after about 1000 tests, all passed, so T8 must run it whole.

- Over the corpus (1884 loads, by dialect and mode) items, references, signatures and diagnostics are those of the code before; the 13 differences are the new text of the missing-`.end` message.
- The 482 corpus netlists that load, less their title line, load as a `Library` with the same items and byte for byte, also without the last line end. No warning is new on any of them.
- Every `.lib` and `.inc` file of the corpus loads as a `Library`. The maintainer's own library loads on LTspice, the dialect it is written for, with no diagnostic, and round-trips.

## 4. Settled design

### 4.1 Public API

```python
class Library:  # exported from netlistmod
    @classmethod
    def load(cls, path, *, dialect, rkm=False, strict=True, fallback_encodings=...) -> Self
    @classmethod
    def from_text(cls, text, *, dialect, rkm=False, strict=True) -> Self
    @classmethod
    def from_source(cls, source, *, dialect, rkm=False, strict=True) -> Self
    # and every property and method of Netlist, with the same signature; each edit,
    # apply(), to_strict() and batch().result gives a Library
```

- `DiagnosticCode.TITLE_LOOKS_LIKE_STATEMENT` and `DiagnosticCode.TITLE_IGNORED` (best-effort, as every code is).
- `Title.command_span: Span | None = None` (a best-effort field).
- `Batch` is generic in the document it edits. Its type parameter has a default, so the annotation `Batch` still means a batch on a `Netlist`, also under `mypy --strict`.
- `Library` and `Netlist` are siblings; neither is a subclass of the other. No public signature of `Netlist` changes. `parse()` gets no `library=`.
- Equality is identity and pickling is a `TypeError`, as for `Netlist` today.

What `Netlist` has that means something else on a `Library`:

| Member | On a `Library` |
|---|---|
| `Placement.AFTER_TITLE`, also the default of `add_include` | the start of the file, before any comment |
| `Placement.AFTER_LAST_PARAM` without a `.param` | the start of the file |
| `Placement.BEFORE_END` without `.end` | the end of the file; a last line without a line end gets one |
| `to_strict()` | rewrites the forms of the lines; adds no `.end` |
| `directives` | kept: analyses in an included file run on all three solvers |
| `set_model` to an unknown model | `EditError` as today; `allow_external=True` sets it |

### 4.2 Diagnostics

The top level of a library may be completed by the netlist that includes it, so it counts as a scope that "may define elsewhere".

| Finding | Netlist | Library |
|---|---|---|
| `UNRESOLVED_*` and `MISSING_INSTANCE_PARAM` for a name looked up through the top level | warning | info |
| `UNRESOLVED_ELEMENT` or `UNRESOLVED_NODE` for a name looked up only in a subcircuit's body | warning | warning |
| xyce `MEASURE_MODE_MISMATCH` because there is no analysis | warning | none |
| a missing `.end` with `strict=False` | `NON_STRICT_SYNTAX` | none |
| `.title` on xyce | `ParseError` | `TITLE_IGNORED`, warning |

The ending of the message in a library: `; it may be defined in the netlist that includes this library, or in another file or an opaque block, which is not read` (`connected` for a node).

The two new ones, both warnings:

- On the dot-command of line 1: ``line 1 is the title, so its `.model` is not read as a statement; if this file is a library, load it with Library, and otherwise put a title line before it``.
- On the `.title` keyword: ``Xyce does not know `.title`: it ignores this line, with a warning``.

### 4.3 Errors

| Input | Error |
|---|---|
| `Netlist`, strict, no `.end` | ``the netlist must end with `.end`, which is missing; strict=False reads it without, and Library loads a library file`` |
| `Library`, a `ParseError` on line 1, unless the line starts with `.`, `+`, `;`, `$` or `//` | the reason, then `. A library file has no title line: load a netlist with Netlist`; alone, it starts with a small `a` |
| `Library`, text after `.end` | ``the library ends at `.end`: only blank lines may follow it`` |
| an edit that does not parse; `to_strict()`; `save()` without a path; `after(.end)` | as today, with `library` for `netlist` |

An `UnsupportedConstruct` on line 1 (ngspice `U1 lib of parts`) gets no hint. A title that reads as a statement (`Demo of a thing` is a diode) loads: the caller chose `Library`, and the guide says so.

### 4.4 Grammar

`core.lark`, `ltspice.lark`, `xyce.lark`:

```diff
# grammar/core.lark
@@ -29,4 +29,10 @@ start: first_line line* end_stmt

+// A library file: no title, so line 1 is a line like any other, and `.end` may be missing. It is a
+// start rule of its own, built as a parser of its own.
+// spec: NG-LBF-001
+library: line* end_stmt?
+
 // spec: NG-TTL-001
 first_line: TITLE_KW TITLE_ARG? LINE_END    -> explicit_title
+          | TITLE_COMMAND TITLE_TEXT? LINE_END -> command_title
           | TITLE_TEXT LINE_END             -> implicit_title
@@ -104,2 +110,7 @@ TITLE_TEXT.2: /(?:[^\r\n]|\r(?!\n))+/

+// A title that starts with a dot-command, which the document layer reports: the file may be a
+// library. Each overlay lists its dialect's commands.
+// spec: NG-TTL-002
+TITLE_COMMAND.4: /\.(?:model|subckt|param|include|lib)(?![A-Za-z0-9_-])/i
+
 // spec: NG-COM-001
# grammar/ltspice.lark
@@ -9,5 +9,5 @@

-%import .core (start, first_line, line, body_line, statement, top_statement, title_stmt)
+%import .core (start, library, first_line, line, body_line, statement, top_statement, title_stmt)
 %import .core (unknown_stmt, rest, line_rest, end_stmt, trailer)
-%import .core (WS, LINE_END, CONT, NL, TITLE_KW, TITLE_ARG, TITLE_TEXT, COMMENT_LINE)
+%import .core (WS, LINE_END, CONT, NL, TITLE_KW, TITLE_ARG, TITLE_TEXT, TITLE_COMMAND, COMMENT_LINE)
 %import .core (TRAILING_COMMENT, TEXT, QUOTED, END_KW, DOT_NAME)
@@ -44,2 +44,6 @@

+// The dot-commands that TITLE_LOOKS_LIKE_STATEMENT reports on line 1.
+// spec: LT-TTL-002
+%override TITLE_COMMAND.4: /\.(?:endmachine|loadstate|savestate|backanno|savebias|include|machine|measure|nodeset|options|global|option|subckt|model|noise|param|endl|ends|four|func|meas|save|step|temp|tran|wave|end|fra|inc|lib|net|opt|ac|dc|ic|op|tf)(?![A-Za-z0-9_-])/i
+
 // Element lines of the phase 1 letters; each later letter extends `body_line` beside its own
# grammar/xyce.lark
@@ -41,3 +41,4 @@

-%import .core (end_stmt, trailer, eol, global_stmt)
+%import .core (end_stmt, trailer, eol, global_stmt, title_stmt)
+%import .core (TITLE_KW, TITLE_ARG, TITLE_COMMAND)
 %import .core (WS, LINE_END, CONT, NL, TITLE_TEXT, COMMENT_LINE, END_KW, DOT_NAME)
@@ -54,2 +55,6 @@

+// The dot-commands that TITLE_LOOKS_LIKE_STATEMENT reports on line 1: the closed list.
+// spec: XY-TTL-002
+%override TITLE_COMMAND.4: /\.(?:embeddedsampling|global_param|preprocess|sampling|enddata|include|measure|nodeset|options|dcvolt|global|option|result|subckt|model|noise|param|print|data|endl|ends|four|func|incl|meas|save|sens|step|tran|end|fft|inc|lib|lin|pce|ac|dc|hb|ic|op)(?![^ \t\r\n;])/i
+
 // The lines before the first statement are `lead` lines, which a `+` line cannot follow.
@@ -58,2 +63,7 @@ start: first_line lead* (statement line*)? end_stmt

+// A library file: no title, so line 1 is a line like any other, and `.END` may be missing. Only
+// here is `.title` read: Xyce warns that it does not know it and ignores it.
+// spec: XY-LBF-001
+library: (lead | title_stmt)* (statement (line | title_stmt)*)? end_stmt?
+
 // The first line is always the title, even when it is blank or looks like a statement: Xyce has
@@ -62,2 +72,3 @@ start: first_line lead* (statement line*)? end_stmt
 first_line: TITLE_TEXT LINE_END             -> implicit_title
+          | TITLE_COMMAND TITLE_TEXT? LINE_END -> command_title
           | LINE_END                        -> empty_title
```

`ngspice.lark`:

```diff
# grammar/ngspice.lark
@@ -6,5 +6,5 @@

-%import .core (start, first_line, line, body_line, statement, top_statement, title_stmt)
+%import .core (start, library, first_line, line, body_line, statement, top_statement, title_stmt)
 %import .core (unknown_stmt, rest, line_rest, end_stmt, trailer)
-%import .core (WS, LINE_END, CONT, NL, TITLE_KW, TITLE_ARG, TITLE_TEXT, COMMENT_LINE)
+%import .core (WS, LINE_END, CONT, NL, TITLE_KW, TITLE_ARG, TITLE_TEXT, TITLE_COMMAND, COMMENT_LINE)
 %import .core (TRAILING_COMMENT, TEXT, QUOTED, END_KW, DOT_NAME)
@@ -41,2 +41,6 @@

+// The dot-commands that TITLE_LOOKS_LIKE_STATEMENT reports on line 1: those the manual names.
+// spec: NG-TTL-002
+%override TITLE_COMMAND.4: /\.(?:sndparam|sndprint|control|csparam|include|incpslt|measure|nodeset|options|elseif|global|option|subckt|disto|endif|model|noise|param|print|probe|width|else|endc|endl|ends|four|func|meas|plot|save|sens|temp|tran|end|inc|lib|pss|ac|dc|ic|if|op|pz|sp|tf)(?![A-Za-z0-9_-])/i
+
 // Element lines of the phase 1 letters (M3, decision 0004); each later letter extends
```

**Also move three terminals.** The lines `%override TEXT.2:`, `%override B_PIECE.4:` and `%override OPEN_FORMULA.5:` of `ngspice-relaxed.lark` replace `TEXT`, `B_PIECE` and `OPEN_FORMULA` in `ngspice.lark` (`B_PIECE` and `OPEN_FORMULA` lose the word `%override` there), and leave the fragment. They take the end of the text as a line end, which a strict library needs too. The comment in the fragment becomes ``// The netlist may end without `.end`, and the end of the text then counts as a line end.`` A strict netlist reads as before, since it ends with `.end`; one refusal moves: `title` / `.foo a \\` at the end of the text is refused at column 8, as it is with a line end, not 10.

`TITLE_COMMAND TITLE_TEXT?`, not `TITLE_ARG?`: `TITLE_ARG` does not start with a lone `\r`, so `.model\r x` would no longer load as a title.

The lists: ngspice, the commands that manual 47 names ([ngspice-manual] §2.4 to §2.15, §11.2 to §11.6), with `.inc`, `.endl`, `.incpslt` and the sound commands; LTspice and xyce, every command of the overlay. `.title` is in none.

### 4.5 The parsers and the loader

`grammar/mode.py`, `grammar/_parser_cache.py`, `grammar/loader.py`:

```diff
# grammar/_parser_cache.py
@@ -28,2 +28,7 @@ PARSER_OPTIONS: Final[dict[str, Any]] = {

+def _options(library: bool) -> dict[str, Any]:
+    """The options of a parser: a library file has a start rule, and so a parser, of its own."""
+    return {**PARSER_OPTIONS, "start": "library"} if library else PARSER_OPTIONS
+
+
 def cache_dir() -> Path | None:
@@ -43,6 +48,6 @@ def cache_dir() -> Path | None:

-def cache_key(grammar: str, relaxed: str | None = None) -> str:
+def cache_key(grammar: str, relaxed: str | None = None, *, library: bool = False) -> str:
     """The digest a saved parser of ``grammar`` must match (decision 0039 item 2)."""
     digest = hashlib.sha256()
-    options = repr(sorted(PARSER_OPTIONS.items()))
+    options = repr(sorted(_options(library).items()))
     for part in (grammar, relaxed or "", options, lark.__version__, _python()):
@@ -62,3 +67,3 @@ def cache_key(grammar: str, relaxed: str | None = None) -> str:

-def load_parser(grammar: str, relaxed: str | None = None) -> Lark:
+def load_parser(grammar: str, relaxed: str | None = None, *, library: bool = False) -> Lark:
     """Load the saved parser of a packaged grammar, or build it strictly and save it.
@@ -66,8 +71,10 @@ def load_parser(grammar: str, relaxed: str | None = None) -> Lark:
     ``relaxed`` names the fragment appended to ``grammar`` for non-strict mode; that parser is
-    saved under the fragment's name."""
+    saved under the fragment's name. ``library=True`` gives the parser of a library file, saved
+    under its own name."""
     folder = cache_dir()
     if folder is None:
-        return _build(grammar) if relaxed is None else _build_relaxed(grammar, relaxed)
-    prefix = f"{Path(relaxed or grammar).stem}-py{_python()}-"
-    path = folder / f"{prefix}{cache_key(grammar, relaxed)}{_SUFFIX}"
+        return _build_any(grammar, relaxed, library)
+    stem = Path(relaxed or grammar).stem + ("-library" if library else "")
+    prefix = f"{stem}-py{_python()}-"
+    path = folder / f"{prefix}{cache_key(grammar, relaxed, library=library)}{_SUFFIX}"
     try:
@@ -77,3 +84,3 @@ def load_parser(grammar: str, relaxed: str | None = None) -> Lark:
         pass
-    parser = _build(grammar) if relaxed is None else _build_relaxed(grammar, relaxed)
+    parser = _build_any(grammar, relaxed, library)
     _save(parser, folder, path, prefix)
@@ -82,7 +89,13 @@ def load_parser(grammar: str, relaxed: str | None = None) -> Lark:

-def _build(grammar: str) -> Lark:
-    return Lark.open_from_package(PACKAGE, grammar, **PARSER_OPTIONS)
+def _build_any(grammar: str, relaxed: str | None, library: bool) -> Lark:
+    if relaxed is None:
+        return _build(grammar, library=library)
+    return _build_relaxed(grammar, relaxed, library=library)
+
+
+def _build(grammar: str, *, library: bool = False) -> Lark:
+    return Lark.open_from_package(PACKAGE, grammar, **_options(library))


-def _build_relaxed(grammar: str, relaxed: str) -> Lark:
+def _build_relaxed(grammar: str, relaxed: str, *, library: bool = False) -> Lark:
     """The parser of an overlay with a fragment appended: the fragment extends and overrides the
@@ -92,3 +105,4 @@ def _build_relaxed(grammar: str, relaxed: str) -> Lark:
     _, fragment = loader(None, relaxed)
-    return Lark(f"{overlay}\n{fragment}", source_path=path, import_paths=[loader], **PARSER_OPTIONS)
+    text = f"{overlay}\n{fragment}"
+    return Lark(text, source_path=path, import_paths=[loader], **_options(library))

# grammar/loader.py
@@ -18,2 +18,3 @@ from netlistmod.errors import ParseError, UnsupportedConstruct
 from netlistmod.grammar._parser_cache import load_parser
+from netlistmod.grammar.mode import ReadMode
 from netlistmod.source import SourceText
@@ -81,2 +82,3 @@ _TERMINAL_NAMES: Final[dict[str, str]] = {
     "TITLE_ARG": "title text",
+    "TITLE_COMMAND": "title text",
     "COMMENT_LINE": "comment line (`*`)",
@@ -540,5 +542,10 @@ _COMMA_REASONS: Final[dict[Dialect, str | None]] = {
 }
-_MISSING_END = "the netlist must end with `.end`, which is missing; strict=False reads it without"
+_MISSING_END = (
+    "the netlist must end with `.end`, which is missing; strict=False reads it without, and "
+    "Library loads a library file"
+)
 _INCOMPLETE_LINE = "this line ends too early"
-_AFTER_END = "the netlist ends at `.end`: only blank lines may follow it"
+_AFTER_END = "the {noun} ends at `.end`: only blank lines may follow it"
+# What is added to the refusal of line 1 of a library file.
+_NO_TITLE = "a library file has no title line: load a netlist with Netlist"
 # May stand after any field, so they do not tell a reader what a line that ended early is missing.
@@ -649,6 +656,7 @@ _NOT_PROMISED: Final[dict[Dialect, frozenset[str]]] = {
 @lru_cache(maxsize=None)
-def build_parser(dialect: Dialect, strict: bool = True) -> Lark:
+def build_parser(dialect: Dialect, strict: bool = True, library: bool = False) -> Lark:
     """Build or retrieve the LALR parser for ``dialect`` (saved per user: decision 0039): the
     strict grammar's, or with ``strict=False`` that grammar with the dialect's non-strict forms.
-    Both are built under Lark's ``strict=True``."""
+    ``library=True`` gives the parser of a library file, of the same grammar with another start
+    rule. All are built under Lark's ``strict=True``."""
     if not isinstance(dialect, Dialect):
@@ -660,11 +668,14 @@ def build_parser(dialect: Dialect, strict: bool = True) -> Lark:
     if strict:
-        return load_parser(grammar_files[-1])
-    return load_parser(grammar_files[-1], RELAXED_GRAMMARS[dialect])
+        return load_parser(grammar_files[-1], library=library)
+    return load_parser(grammar_files[-1], RELAXED_GRAMMARS[dialect], library=library)


-def parse_tree(source: SourceText, dialect: Dialect, *, strict: bool = True) -> Tree[Token]:
+def parse_tree(
+    source: SourceText, dialect: Dialect, *, strict: bool = True, library: bool = False
+) -> Tree[Token]:
     """Parse source into a positioned Lark tree using an explicit dialect.

-    With ``strict=False`` the dialect's non-strict forms are read too, and the last line may
-    lack its line end.
+    ``library=True`` reads a library file: no title, and ``.end`` may be missing. With
+    ``strict=False`` the dialect's non-strict forms are read too. There, and in a library file,
+    the last line may lack its line end.

@@ -674,3 +685,7 @@ def parse_tree(source: SourceText, dialect: Dialect, *, strict: bool = True) ->
     """
-    parser = build_parser(dialect) if strict else build_parser(dialect, strict=False)
+    # `build_parser` checks this too, but its cache takes a `str` for the dialect it equals.
+    if not isinstance(dialect, Dialect):
+        raise ValueError(f"Unknown dialect {dialect!r}")
+    mode = ReadMode(dialect, strict=strict, library=library)
+    parser = build_parser(dialect, strict, library)
     try:
@@ -679,3 +694,3 @@ def parse_tree(source: SourceText, dialect: Dialect, *, strict: bool = True) ->
         at_end = error.token.type == _END_OF_INPUT
-        if at_end and not strict:
+        if at_end and (library or not strict):
             tree = _end_last_line(source, error)
@@ -684,8 +699,8 @@ def parse_tree(source: SourceText, dialect: Dialect, *, strict: bool = True) ->
         offset = len(source.text) if at_end else int(error.token.start_pos or 0)
-        refused = _map_error(source, dialect, offset, error.expected, error, strict)
-        raise with_dialect_hint(source, dialect, refused) from error
+        refused = _map_error(source, dialect, offset, error.expected, error, mode)
+        raise with_hints(source, mode, refused) from error
     except UnexpectedCharacters as error:
         offset = int(error.pos_in_stream or 0)
-        refused = _map_error(source, dialect, offset, error.allowed or (), error, strict)
-        raise with_dialect_hint(source, dialect, refused) from error
+        refused = _map_error(source, dialect, offset, error.allowed or (), error, mode)
+        raise with_hints(source, mode, refused) from error

@@ -717,2 +732,21 @@ def _end_last_line(source: SourceText, error: UnexpectedToken) -> Tree[Token] |

+def with_hints(
+    source: SourceText, mode: ReadMode, error: ParseError | UnsupportedConstruct
+) -> ParseError | UnsupportedConstruct:
+    """``error`` with the dialect's hint and, on line 1 of a library file, the note that it has
+    no title. A line that starts with a `.` is no title that someone wrote."""
+    hinted = with_dialect_hint(source, mode.dialect, error)
+    if (
+        not mode.library
+        or not isinstance(hinted, ParseError)
+        or hinted.line != 1
+        or source.text.lstrip(" \t").startswith((".", "+"))
+    ):
+        return hinted
+    reason = (
+        f"{hinted.reason}. {_NO_TITLE[0].upper()}{_NO_TITLE[1:]}" if hinted.reason else _NO_TITLE
+    )
+    return ParseError(hinted.line, hinted.column, hinted.excerpt, hinted.expected, reason)
+
+
 def with_dialect_hint(
@@ -908,5 +942,6 @@ def _map_error(
     error: UnexpectedToken | UnexpectedCharacters,
-    strict: bool,
+    mode: ReadMode,
 ) -> ParseError | UnsupportedConstruct:
     """The refusal to raise. Only a strict one may say what ``strict=False`` would read."""
+    strict = mode.strict
     expected = _expected_names(expected_terminals, dialect)
@@ -986,3 +1021,5 @@ def _map_error(
         if _after_end(error, expected_terminals):
-            return ParseError(line, column, source.excerpt(offset), expected, _AFTER_END)
+            return ParseError(
+                line, column, source.excerpt(offset), expected, _AFTER_END.format(noun=mode.noun)
+            )
         if letter in _TYPED_LETTERS[dialect]:
# grammar/mode.py
@@ -1,2 +1,2 @@
-"""How a source is read: one value that every parse and re-parse of a netlist carries."""
+"""How a source is read: one value that every parse and re-parse of a document carries."""

@@ -11,3 +11,4 @@ from netlistmod.dialects import Dialect
 class ReadMode:
-    """The dialect, whether RKM values are read, and whether only the strict grammar is used."""
+    """The dialect, whether RKM values are read, whether only the strict grammar is used, and
+    whether the source is a library file: no title, and `.end` optional."""

@@ -16 +17,7 @@ class ReadMode:
     strict: bool = True
+    library: bool = False
+
+    @property
+    def noun(self) -> str:
+        """What messages call the source."""
+        return "library" if self.library else "netlist"
```

- A saved library parser is `<stem>-library-py<version>-<key>.lark-parser`, so saving one never deletes a netlist's.
- **A trap.** `build_parser` is cached with `lru_cache`, and `Dialect` is a `StrEnum`: with three positional arguments the cache takes `"ngspice"` for `Dialect.NGSPICE`, and the `ValueError` for a `str` is skipped. `parse_tree` therefore checks the type itself.

### 4.6 The tree and the document

```diff
# document/diagnostics.py
@@ -68,2 +68,4 @@ from netlistmod.model.nodes import (
     SubcktInstance,
+    Title,
+    TitleDirective,
     TopLevelItem,
@@ -130,2 +132,4 @@ class DiagnosticCode(StrEnum):
     NON_STRICT_SYNTAX = "NON_STRICT_SYNTAX"
+    TITLE_LOOKS_LIKE_STATEMENT = "TITLE_LOOKS_LIKE_STATEMENT"
+    TITLE_IGNORED = "TITLE_IGNORED"

@@ -263,2 +267,10 @@ _PARAM_REPEATS: dict[Dialect, tuple[Severity, str]] = {

+# Whether the solver reads a `.title` line after line 1.
+_READS_TITLE: dict[Dialect, bool] = {
+    Dialect.NGSPICE: True,
+    Dialect.LTSPICE: True,
+    _XYCE: False,
+}
+
+
 def collect_diagnostics(
@@ -302,2 +314,24 @@ def collect_diagnostics(
                 )
+        if isinstance(item, Title) and item.command_span is not None:
+            name = source.text[item.command_span.start : item.command_span.end]
+            found.append(
+                (
+                    DiagnosticCode.TITLE_LOOKS_LIKE_STATEMENT,
+                    "warning",
+                    f"line 1 is the title, so its `{name}` is not read as a statement; if this "
+                    "file is a library, load it with Library, and otherwise put a title line "
+                    "before it",
+                    item.command_span,
+                )
+            )
+        if isinstance(item, TitleDirective) and not _READS_TITLE[index.dialect]:
+            found.append(
+                (
+                    DiagnosticCode.TITLE_IGNORED,
+                    "warning",
+                    f"{_SOLVER[index.dialect]} does not know `.title`: it ignores this line, with "
+                    "a warning",
+                    Span(item.span.start, item.span.start + len(".title")),
+                )
+            )
         if isinstance(item, LibCall) and len(item.entries) > 1:
@@ -454,6 +488,3 @@ def _reference_findings(
             severity = "info"
-            message += (
-                "; it may be defined in an `.include` or `.lib` file or an opaque block, which "
-                "is not read"
-            )
+            message += _elsewhere(index, "defined")
         message += _model_place_note(index, scope, reference)
@@ -605,6 +636,3 @@ def _missing_param_finding(index: Index, entry: MissingParam) -> Finding:
         severity = "info"
-        message += (
-            "; it may be defined in an `.include` or `.lib` file or an opaque block, which is "
-            "not read"
-        )
+        message += _elsewhere(index, "defined")
     else:
@@ -614,2 +642,14 @@ def _missing_param_finding(index: Index, entry: MissingParam) -> Finding:

+def _elsewhere(index: Index, done: str) -> str:
+    """The end of a finding on a name that text the library does not read may define."""
+    if index.library:
+        return (
+            f"; it may be {done} in the netlist that includes this library, or in another file or "
+            "an opaque block, which is not read"
+        )
+    return (
+        f"; it may be {done} in an `.include` or `.lib` file or an opaque block, which is not read"
+    )
+
+
 def _model_place_note(index: Index, scope: Scope, reference: Reference) -> str:
@@ -1441,2 +1481,4 @@ def _measure_findings(index: Index, runs: tuple[Line, str] | None, solver: str)
     root = index.root
+    if index.library and runs is None:
+        return []  # the netlist that includes the library has the analysis
     fft = any(
@@ -1613,6 +1655,3 @@ def _condition_findings(index: Index, scope: Scope, reference: Reference) -> lis
             severity = "info"
-            message += (
-                "; it may be connected in an `.include` or `.lib` file or an opaque block, "
-                "which is not read"
-            )
+            message += _elsewhere(index, "connected")
         return [(DiagnosticCode.UNRESOLVED_NODE, severity, message, reference.span)]
# document/document.py
@@ -12,3 +12,3 @@ import os
 from collections.abc import Mapping, Sequence
-from typing import Self
+from typing import ClassVar, Self

@@ -54,2 +54,3 @@ class Netlist:

+    _library: ClassVar[bool] = False
     __slots__ = ("_diagnostics", "_index", "_mode", "_result", "_source", "_topology")
@@ -68,4 +69,4 @@ class Netlist:
         self._result = result
-        self._mode = ReadMode(dialect, rkm, strict)
-        self._index = Index(result.items, source, result.dialect)
+        self._mode = ReadMode(dialect, rkm, strict, self._library)
+        self._index = Index(result.items, source, result.dialect, library=self._library)
         self._topology = TopologyView(self._index)
@@ -101,3 +102,3 @@ class Netlist:
         """Parse a :class:`SourceText`."""
-        result = parse_as(source, ReadMode(dialect, rkm, strict))
+        result = parse_as(source, ReadMode(dialect, rkm, strict, cls._library))
         return cls(source, result, dialect=dialect, rkm=rkm, strict=strict)
@@ -279,2 +280,2 @@ class Netlist:
         """Show the dialect and size."""
-        return f"Netlist({self.dialect.value}, {len(self.lines)} lines)"
+        return f"{type(self).__name__}({self.dialect.value}, {len(self.lines)} lines)"
# document/index.py
@@ -395,3 +395,4 @@ class Scope:
         """Whether this scope holds an opaque item that may define names its tables do not show:
-        an ``.include`` or ``.lib`` statement, or an ``.if`` or ``.lib`` block (§7.8)."""
+        an ``.include`` or ``.lib`` statement, or an ``.if`` or ``.lib`` block (§7.8). So does
+        the top level of a library file, which the netlist that includes it completes."""
         return self._may_define_elsewhere
@@ -486,6 +487,13 @@ class Index:
     def __init__(
-        self, items: tuple[TopLevelItem, ...], source: SourceText, dialect: Dialect
+        self,
+        items: tuple[TopLevelItem, ...],
+        source: SourceText,
+        dialect: Dialect,
+        *,
+        library: bool = False,
     ) -> None:
-        """Build lines, scopes and references for a parsed netlist."""
+        """Build lines, scopes and references for a parsed netlist, or for a library file, whose
+        top level is part of the netlist that includes it."""
         self.dialect = dialect
+        self.library = library
         self.lines = build_lines(items, (), source, dialect)
@@ -500,2 +508,4 @@ class Index:
         )
+        if library:
+            self.root._may_define_elsewhere = True
         self.scopes = tuple(self.root.walk())
# document/non_strict.py
@@ -66,3 +66,3 @@ def non_strict_forms(index: Index, source: SourceText) -> Iterator[NonStrictForm
                     )
-    if index.lines.find(End) is None:
+    if not index.library and index.lines.find(End) is None:
         end = len(source.text)
# model/_rules_structure.py
@@ -79,2 +79,22 @@ class StructureRules(_Rules):
     def start(self, children: list[Any]) -> ParseResult:
+        items, cursor = self._tiled(children)
+        # Ignored whitespace after the last token (for example ``.end`` plus spaces and no
+        # newline) belongs to the last item.
+        text = self._source.text
+        if cursor < len(text):
+            items[-1] = replace(items[-1], span=Span(items[-1].span.start, len(text)))
+        return self._result(items)
+
+    def library(self, children: list[Any]) -> ParseResult:
+        items, cursor = self._tiled(children)
+        # Blanks after the last line end are a line of their own: the file may hold nothing else.
+        text = self._source.text
+        if cursor < len(text) and (not cursor or text[cursor - 1] == "\n"):
+            items.append(BlankLine(Span(cursor, len(text))))
+        elif cursor < len(text):
+            items[-1] = replace(items[-1], span=Span(items[-1].span.start, len(text)))
+        return self._result(items)
+
+    def _tiled(self, children: list[Any]) -> tuple[list[TopLevelItem], int]:
+        """The items, each from the end of the one before it, and where the last one ends."""
         items: list[TopLevelItem] = []
@@ -85,7 +105,5 @@ class StructureRules(_Rules):
                 cursor = item.end
-        # Ignored whitespace after the last token (for example ``.end`` plus spaces and no
-        # newline) belongs to the last item.
-        text = self._source.text
-        if cursor < len(text):
-            items[-1] = replace(items[-1], span=Span(items[-1].span.start, len(text)))
+        return items, cursor
+
+    def _result(self, items: list[TopLevelItem]) -> ParseResult:
         directives = _preprocess_directives(tuple(items))
@@ -103,2 +121,8 @@ class StructureRules(_Rules):

+    def command_title(self, children: list[Token]) -> _Item:
+        command = children[0]
+        start, end = command.start_pos or 0, children[-1].start_pos or 0
+        text = self._source.text[start:end]
+        return _Item(_end(children), lambda span: Title(text, False, span, _span(command)))
+
     def empty_title(self, children: list[Token]) -> _Item:
@@ -173,2 +197,4 @@ class StructureRules(_Rules):

+    core__command_title = command_title
+
     core__empty_title = empty_title
# model/nodes.py
@@ -28,3 +28,5 @@ class Title:

-    The whole title text is a single token; ``;``, ``$`` and ``//`` do not start a comment in it.
+    ``;``, ``$`` and ``//`` do not start a comment in it. ``command_span`` is the dot-command an
+    implicit title starts with, as in ``.model D1 D``: the file may be a library, which has no
+    title. ``None`` for any other title.
     """
@@ -34,2 +36,3 @@ class Title:
     span: Span
+    command_span: Span | None = None

# model/transform.py
@@ -34,3 +34,3 @@ from netlistmod.dialects import _XYCE, Dialect
 from netlistmod.errors import ParseError, UnsupportedConstruct
-from netlistmod.grammar.loader import parse_tree, with_dialect_hint
+from netlistmod.grammar.loader import parse_tree, with_hints
 from netlistmod.grammar.mode import ReadMode
@@ -197,3 +197,3 @@ def parse_as(source: SourceText, mode: ReadMode) -> ParseResult:
         raise ValueError(f"rkm=True applies only to ngspice: {refusal}")
-    tree = parse_tree(source, dialect, strict=mode.strict)
+    tree = parse_tree(source, dialect, strict=mode.strict, library=mode.library)
     try:
@@ -206,3 +206,3 @@ def parse_as(source: SourceText, mode: ReadMode) -> ParseResult:
         if isinstance(error.orig_exc, ParseError | UnsupportedConstruct):
-            raise with_dialect_hint(source, dialect, error.orig_exc) from None
+            raise with_hints(source, mode, error.orig_exc) from None
         if isinstance(error.orig_exc, RecursionError):
```

### 4.7 Edits

```diff
# edit/_ops_directives.py
@@ -68,3 +68,5 @@ def classify_text(netlist: Netlist, lines: tuple[str, ...], what: str) -> TopLev
     newline = conventions.DEFAULT_TERMINATOR
-    probe = SourceText(f"probe{newline}{newline.join(lines)}{newline}.end{newline}")
+    probe = SourceText(
+        f"{conventions.PROBE_LINE}{newline}{newline.join(lines)}{newline}.end{newline}"
+    )
     try:
@@ -87,3 +89,3 @@ def classify_text(netlist: Netlist, lines: tuple[str, ...], what: str) -> TopLev
         return body[0]  # rejected by the caller as topology, whatever its length
-    last = len(lines) + 1  # the probe's title is line 1
+    last = len(lines) + 1  # the probe's own line is line 1
     if (
# edit/_ops_statements.py
@@ -191,3 +191,3 @@ def _list_values(
     newline = conventions.DEFAULT_TERMINATOR
-    head = f"probe{newline}.model probe {model_type} {name}="
+    head = f"{conventions.PROBE_LINE}{newline}.model probe {model_type} {name}="
     probe = SourceText(f"{head}{value}{newline}.end{newline}")
@@ -273,3 +273,3 @@ def add_model_statement(
     item = classify_text(netlist, (text,), what)
-    lead = len("probe") + len(conventions.DEFAULT_TERMINATOR)  # classify_text's title line
+    lead = len(conventions.PROBE_LINE) + len(conventions.DEFAULT_TERMINATOR)  # classify_text's
     if (
# edit/_ops_strict.py
@@ -32,3 +32,3 @@ def strict_plan(netlist: Netlist) -> EditPlan:
     if refused:
-        raise EditError("the netlist has no strict form: " + "; ".join(refused))
+        raise EditError(f"the {netlist._mode.noun} has no strict form: " + "; ".join(refused))
     return EditPlan(edits)
# edit/api.py
@@ -13,5 +13,6 @@ import os
 from collections.abc import Iterable, Iterator, Mapping, Sequence
+from dataclasses import replace
 from pathlib import Path
 from types import TracebackType
-from typing import Generic, Literal, Self, TypeVar
+from typing import Any, Generic, Literal, Self, TypeVar

@@ -26,3 +27,2 @@ from netlistmod.edit.verify import apply_plan
 from netlistmod.errors import EditError
-from netlistmod.grammar.mode import ReadMode
 from netlistmod.model.nodes import ParseResult
@@ -32,2 +32,4 @@ from netlistmod.source import DEFAULT_FALLBACKS, SourceText
 _R = TypeVar("_R")
+# The document an edit returns.
+_D = TypeVar("_D", bound="_Editable[Any]", default="Netlist")

@@ -45,3 +47,3 @@ class _Operations(Generic[_R]):

-    def _target(self) -> Netlist:
+    def _target(self) -> ReadOnlyNetlist:
         raise NotImplementedError
@@ -743,10 +745,5 @@ class DirectiveEditor(Generic[_R]):

-class Netlist(ReadOnlyNetlist, _Operations["Netlist"]):
-    """A parsed netlist that can be edited; build it with ``load``, ``from_text`` or
-    ``from_source``.
-
-    Every edit method returns a **new** netlist, re-parsed and verified against the topology
-    signature taken when the original file was loaded (decision 0007). Lines and nodes belong
-    to the netlist they came from: look them up again in the netlist being edited.
-    """
+class _Editable(ReadOnlyNetlist, _Operations[_D], Generic[_D]):
+    """What :class:`Netlist` and :class:`Library` share: loading, editing and saving. ``_D`` is
+    the class itself, which every edit returns."""

@@ -798,3 +795,3 @@ class Netlist(ReadOnlyNetlist, _Operations["Netlist"]):
     @property
-    def params(self) -> ParamTable[Netlist]:
+    def params(self) -> ParamTable[_D]:
         """Top-level parameters by folded name; ``params.set`` upserts one."""
@@ -803,3 +800,3 @@ class Netlist(ReadOnlyNetlist, _Operations["Netlist"]):
     @property
-    def directives(self) -> DirectiveEditor[Netlist]:
+    def directives(self) -> DirectiveEditor[_D]:
         """Add, replace, remove and upsert directives."""
@@ -807,3 +804,3 @@ class Netlist(ReadOnlyNetlist, _Operations["Netlist"]):

-    def batch(self) -> Batch:
+    def batch(self) -> Batch[_D]:
         """Collect several operations into one plan, applied with one verification.
@@ -814,5 +811,5 @@ class Netlist(ReadOnlyNetlist, _Operations["Netlist"]):
         """
-        return Batch(self)
+        return Batch(self._target())

-    def apply(self, plan: EditPlan | Iterable[Edit]) -> Netlist:
+    def apply(self, plan: EditPlan | Iterable[Edit]) -> _D:
         """Apply a plan with the full verification (decision 0007 item 8); a new netlist.
@@ -824,3 +821,3 @@ class Netlist(ReadOnlyNetlist, _Operations["Netlist"]):
         if not plan.edits:
-            return self
+            return self._target()
         return apply_plan(
@@ -834,3 +831,3 @@ class Netlist(ReadOnlyNetlist, _Operations["Netlist"]):

-    def to_strict(self) -> Netlist:
+    def to_strict(self) -> _D:
         """The netlist in strict form, a new netlist; itself if it was read in strict mode.
@@ -845,3 +842,3 @@ class Netlist(ReadOnlyNetlist, _Operations["Netlist"]):
         if self.strict:
-            return self
+            return self._target()
         return apply_plan(
@@ -850,3 +847,3 @@ class Netlist(ReadOnlyNetlist, _Operations["Netlist"]):
             operations.strict_plan(self),
-            mode=ReadMode(self.dialect, self.rkm),
+            mode=replace(self._mode, strict=True),
             baseline=self._baseline,
@@ -878,3 +875,5 @@ class Netlist(ReadOnlyNetlist, _Operations["Netlist"]):
         if target is None:
-            raise EditError("save() needs a path: this netlist was not loaded from a file")
+            raise EditError(
+                f"save() needs a path: this {self._mode.noun} was not loaded from a file"
+            )
         self.verify()
@@ -882,6 +881,4 @@ class Netlist(ReadOnlyNetlist, _Operations["Netlist"]):

-    def _derive(
-        self, source: SourceText, result: ParseResult, strict: bool | None = None
-    ) -> Netlist:
-        return Netlist(
+    def _derive(self, source: SourceText, result: ParseResult, strict: bool | None = None) -> _D:
+        return self._document()(
             source,
@@ -895,2 +892,26 @@ class Netlist(ReadOnlyNetlist, _Operations["Netlist"]):

+    def _document(self) -> type[_D]:
+        raise NotImplementedError
+
+    def _target(self) -> _D:
+        raise NotImplementedError
+
+    def _submit(self, edits: Sequence[Edit], target: UpsertTarget | None = None) -> _D:
+        return self.apply(EditPlan(edits))
+
+
+class Netlist(_Editable["Netlist"]):
+    """A parsed netlist that can be edited; build it with ``load``, ``from_text`` or
+    ``from_source``.
+
+    Every edit method returns a **new** netlist, re-parsed and verified against the topology
+    signature taken when the original file was loaded (decision 0007). Lines and nodes belong
+    to the netlist they came from: look them up again in the netlist being edited.
+    """
+
+    __slots__ = ()
+
+    def _document(self) -> type[Netlist]:
+        return Netlist
+
     def _target(self) -> Netlist:
@@ -898,7 +919,28 @@ class Netlist(ReadOnlyNetlist, _Operations["Netlist"]):

-    def _submit(self, edits: Sequence[Edit], target: UpsertTarget | None = None) -> Netlist:
-        return self.apply(EditPlan(edits))

+class Library(_Editable["Library"]):
+    """A library file that can be edited: models, subcircuits and parameters that netlists
+    include. Build it with ``load``, ``from_text`` or ``from_source``.
+
+    It is read and edited as a :class:`Netlist` is, with these differences. The file has no title:
+    line 1 is a line like any other. ``.end`` may be missing, and is never added. A name that the
+    file does not define may be defined by the netlist that includes it, so an ``UNRESOLVED_*``
+    diagnostic for one is information, not a warning. ``Placement.AFTER_TITLE`` is the start of
+    the file, and ``Placement.BEFORE_END`` its end when there is no ``.end``.

-class Batch(_Operations[None]):
+    A ``Library`` is not a ``Netlist``: ``isinstance`` tells them apart. A ``.lib name`` ...
+    ``.endl`` section is read as one ``OpaqueBlock``.
+    """
+
+    __slots__ = ()
+    _library = True
+
+    def _document(self) -> type[Library]:
+        return Library
+
+    def _target(self) -> Library:
+        return self
+
+
+class Batch(_Operations[None], Generic[_D]):
     """Operations collected into one plan (decision 0007 item 1).
@@ -913,3 +955,3 @@ class Batch(_Operations[None]):

-    def __init__(self, netlist: Netlist) -> None:
+    def __init__(self, netlist: _D) -> None:
         """Open a batch on ``netlist``; prefer :meth:`Netlist.batch`."""
@@ -918,3 +960,3 @@ class Batch(_Operations[None]):
         self._targets: set[UpsertTarget] = set()
-        self._result: Netlist | None = None
+        self._result: _D | None = None
         self._closed = False
@@ -952,3 +994,3 @@ class Batch(_Operations[None]):
     @property
-    def result(self) -> Netlist:
+    def result(self) -> _D:
         """The edited netlist; ``EditError`` until the batch has been applied."""
@@ -958,3 +1000,3 @@ class Batch(_Operations[None]):

-    def _target(self) -> Netlist:
+    def _target(self) -> ReadOnlyNetlist:
         return self._netlist
# edit/conventions.py
@@ -24,2 +24,4 @@ INCLUDE_KEYWORD: Final = ".include"
 END_KEYWORD: Final = ".end"
+# Line 1 of a text parsed only to read what follows it: a title, and in a library a comment.
+PROBE_LINE: Final = "* probe"
 DC_KEYWORD: Final = "DC"
# edit/placement.py
@@ -26,3 +26,3 @@ class Placement:

-    - ``AFTER_TITLE``: right after the title line.
+    - ``AFTER_TITLE``: right after the title line. A library has no title: the start of the file.
     - ``AFTER_LAST_PARAM``: after the last top-level ``.param`` line, or after the title when
@@ -31,3 +31,3 @@ class Placement:
     - ``BEFORE_END``: right before the ``.end`` line, or the end of the file when there is none
-      (non-strict mode).
+      (non-strict mode, or a library).
     - ``before(line)`` / ``after(line)``: next to a line of the netlist being edited (a line
@@ -99,6 +99,6 @@ def insertion_point(placement: Placement, netlist: Netlist, scope: ScopePath = (
     if placement.kind == "after_title":
-        return _title(lines).span.end
+        return _after_title(lines)
     if placement.kind == "after_last_param":
         params = lines.find_all(ParamStatement)
-        return params[-1].span.end if params else _title(lines).span.end
+        return params[-1].span.end if params else _after_title(lines)
     if placement.kind == "before_end":
@@ -113,3 +113,3 @@ def insertion_point(placement: Placement, netlist: Netlist, scope: ScopePath = (
     if isinstance(anchor.item, End):
-        raise EditError("cannot insert after `.end`: the netlist ends there")
+        raise EditError(f"cannot insert after `.end`: the {netlist._mode.noun} ends there")
     return anchor.span.end
@@ -155,5 +155,5 @@ def _anchor(placement: Placement, lines: Lines, where: str) -> Line:

-def _title(lines: Lines) -> Line:
-    title = lines[0]
-    assert isinstance(title.item, Title)  # the grammar makes the first line the title
-    return title
+def _after_title(lines: Lines) -> int:
+    """The end of the title line, or the start of a library, which has none."""
+    first = lines[0] if len(lines) else None
+    return first.span.end if first is not None and isinstance(first.item, Title) else 0
# edit/plan.py
@@ -113,3 +113,4 @@ def end_last_line(source: SourceText, plan: EditPlan) -> EditPlan:
     """``plan`` with a terminator before the lines it adds at the end of a text whose last line
-    has none (non-strict mode: a strict netlist ends with ``.end``, and no line goes after it)."""
+    has none (non-strict mode and library files: a strict netlist ends with ``.end``, and no
+    line goes after it). An empty text has no last line."""
     end = len(source.text)
@@ -118,2 +119,4 @@ def end_last_line(source: SourceText, plan: EditPlan) -> EditPlan:
         return plan
+    if not apply_edits(source.text, others):
+        return plan
     terminator = conventions.terminator_before(source, end)
# edit/verify.py
@@ -77,3 +77,3 @@ def apply_plan(
             hint = "\nIf the removals were in one batch, use a separate call for each removal."
-        raise EditError(f"the edited netlist does not parse{context}: {error}{hint}") from error
+        raise EditError(f"the edited {mode.noun} does not parse{context}: {error}{hint}") from error
     netlist = build(edited, result)
```

Also `Library` in `__all__` and the imports of `edit/__init__.py` and `netlistmod/__init__.py`.

The line `* probe` is a title in a netlist's probe and a comment in a library's, so one probe text serves both.

| Library | Edit | Result |
|---|---|---|
| (empty) | `add_include("f")`, `directives.add(".op")` | `.include "f"` / `.op` |
| two blanks, no line end | the same | `.include "f"` / two blanks / `.op` |
| `* c` | the same | `.include "f"` / `* c` / `.op` |
| `* c` / `.end` | the same | `.include "f"` / `* c` / `.op` / `.end` |
| `.end` | the same | `.include "f"` / `.op` / `.end`, still without a last line end |
| `.param p=1` / `.param q=2` | `params.set("r", "3")` | the line after `q`, both with a line end |
| `.model D1 D(Is=1e-14)` CRLF … `.ends` | `params.set("p", "1")` | `.param p=1` first, with CRLF |

### 4.8 What M26 builds on

A fragment `<dialect>-library.lark` appended to the overlay for the library parsers only, as `<dialect>-relaxed.lark` is for non-strict mode, reads the lines of a section as statements. The netlist parsers, `ReadMode`, the cache names and `Library` stay as they are. Until then a section in a `Library` is an `OpaqueBlock`, and decision 0043 calls that reading provisional.

## 5. Tasks

[x] **T1 — The grammar and the parsers** (4.4, 4.5).
  - New `tests/grammar/test_library_files.py`, on every dialect, strict and not, through `parse_as` with a `ReadMode`: each "`Library`" cell of 3.1, with the item types; the spans tile the text; a file without its last line end has the items of the file with it; each error of 4.3 with line, column and reason; every netlist of the corpus, less line 1, has the items it has in the netlist.
  - New `tests/grammar/test_title_commands.py`: for each command of each list, line 1 is an implicit `Title` with the text of the line and a `command_span`, with nothing, blanks, a tab, arguments, `;`, a lone `\r` and CRLF after it. No `command_span`: `.title`, `.foo`, `.models`, `.5 V supply`, `.model.x` on xyce, a leading `*`. On LTspice and xyce, a test derives the command list from the overlay's terminals and compares it with the pattern, so a new command cannot be forgotten.
  - `tests/grammar/test_parser_cache.py`: a library parser has its own key and file, and saving it leaves the netlist's; a netlist parse builds no library parser. The fakes of `_build` and `_build_relaxed` in `test_the_non_strict_parser_has_its_own_key_and_file` and `test_a_strict_parser_builds_and_saves_nothing_non_strict` take `library`.
  - `tests/architecture/test_contracts.py`: `_PARSERS` gains the library parsers. In them `TITLE_TEXT` is not reached, and on xyce `TITLE_ARG` is: change the expected sets of `test_terminals_outside_strict_collision_checking_are_known` so. `_statement_starts` feeds `* c\n` to a library parser. `test_every_package_grammar_builds_in_strict_mode` also builds each with `start="library"`. `test_every_reparse_carries_the_read_mode`: `_dropped_read_modes` wants four arguments.
  - Changed: `tests/grammar/ngspice/test_structure.py::test_backslash_continuation_rejects_lines_that_cannot_continue` (the case at the end of the text: column 8); `::test_missing_end_reports_reason_at_source_end` and `tests/grammar/test_parse_messages.py::test_a_complete_line_with_no_end_is_still_a_missing_end` (the message).
  - Dropped: `tests/grammar/test_non_strict_end.py::test_the_widened_terminals_are_the_overlays_own_otherwise`: there is one copy now.

[x] **T2 — The document** (4.2, 4.6).
  - New `tests/document/test_library_document.py`: the table of 4.2 on each dialect, with severity, message and span; `repr`; `strict` and `rkm`; no `NON_STRICT_SYNTAX` for a missing `.end`, but one for each function without parentheses; `TITLE_IGNORED` on xyce for `.title` first, later and without text, and not on the others.
  - `tests/document/test_diagnostics.py`: `TITLE_LOOKS_LIKE_STATEMENT` on each dialect; not on any accept file of the corpus but the new one of T4.
  - `tests/document/test_document_corpus.py::test_every_diagnostic_code_occurs_in_the_corpus`: `TITLE_IGNORED` joins the excluded codes, with its reason in the comment.

[x] **T3 — `Library` and edits** (4.1, 4.7).
  - `tests/test_package.py::test_public_exports_and_version`: `Library`.
  - New `tests/edits/test_library_edits.py`, on every dialect, LF and CRLF: the table of 4.7; every placement, `before` the first line and `after` a last line without a line end included; `after(.end)`; every operation returns a `Library`; a batch; `to_strict()` adds no `.end` and stays a `Library`; `load`, edit and `save` keep the BOM and every other byte; `save()` without a path; a section can be replaced or removed whole, the others stay byte-identical, and an edit that cuts into one is a `TopologyViolation`; `isinstance` both ways; removing the only line gives an empty library that can be edited again.
  - The property tests of `tests/edits/test_edit_properties.py` also run on the generated body as a `Library`.
  - `docs/usage/examples` and a typing test, `tests/test_library_typing.py`, run under `mypy --strict` on: `Library.params.set`, `.directives.add`, `.set_value` and `.batch().result` are `Library`; `def f(b: Batch) -> Netlist: return b.result` type-checks.

[x] **T4 — Fixtures and round trips.** Authored, in the form of the other families (origin, license, author, date, hashes).
  - `tests/corpus/<dialect>/library_files/` for each dialect: `parts.lib` (comments, `.param`, `.model`, two `.subckt`, no last line end), `titled.lib` (CRLF, `.title` first, `.end` and blank lines last), `corners.lib` (sections `tt` and `ff`, comments between them; xyce names each `.endl`), `edited_parts.lib` (the golden result of a batch on `parts.lib`). The `.lib` suffix keeps them out of the `.cir` sweeps.
  - `tests/corpus/ngspice/document_basic/title_is_a_statement.cir`: `.param rload=2k` / `* c` / `.param rload=1k` / `V1 in 0 1` / `R1 in 0 {rload}` / `.op` / `.end`, with its manifest entry: one diagnostic, `["TITLE_LOOKS_LIKE_STATEMENT", "warning", 1, 1]`. Regenerate the snapshots that list the family.
  - New `tests/roundtrip/test_library_roundtrip.py`: every file of `library_files`, and every `.lib` and `.inc` of the corpus, byte for byte.

[x] **T5 — Solver tests.** New `tests/solver/test_library_runs.py`, on each solver, with the netlist of 3.1 (`V1 a 0 1`, `R0 a b 1k`, the include, a 3k load; v(b) = 0.75):
  - each row of 3.1 and 3.2, the stops too, with the cause in the log. ngspice can hang on bad input: every call has the harness's time limit;
  - the edits of 3.3; `edited_parts.lib` and `corners.lib` with one section replaced whole (`directives.replace`), each section called;
  - `.title` in a library: the Xyce warning, and none on the others.

[x] **T6 — Spec entries.** `docs/grammars/<dialect>/specs/`, `status: validated`, date 2026-12-26 or later:
  - `NG-LBF-001`, `LT-LBF-001`, `XY-LBF-001`: a library file (`library`; on LTspice as `core_rules`). References: [ngspice-manual] §2.8 and §2.10, the sections that `LT-STR-001`, `XY-INC-001` and `XY-LIB-001` cite. The xyce entry covers `.title`.
  - `NG-TTL-002`, `LT-TTL-002`, `XY-TTL-002`: `TITLE_COMMAND`, a title that starts with a dot-command.
  - Regenerate each "Validation status" table. `NG-NST-001` no longer owns the three terminals of 4.4: check what the spec test asks for.
  - `discrepancies.md`, each dialect: text after `.end` in a library is refused although it is ignored, or read (ngspice). ngspice: a file that starts with a `+` line. xyce: a BOM stops Xyce. LTspice: an included file whose last line is `.tran …` without a line end stops.

[x] **T7 — Documentation.**
  - New guide `docs/usage/library-files.md`, in `EXECUTED` of `tests/test_usage_docs.py` and in `docs/usage/README.md`: load, edit and save; what a library is and why the caller must say so; the table of 4.1; the diagnostics of 4.2; what a wrong choice looks like both ways, a title that reads as a statement included; `strict=`; sections, which are kept as text and whose files take no new line at the top level (3.2), and that this reading may change in a later minor release; the limits (`.end`, BOM on Xyce, LTspice's `.tran`, `.GLOBAL` and `.PREPROCESS` of the including netlist are not seen).
  - `docs/usage/errors.md`: `### \`TITLE_LOOKS_LIKE_STATEMENT\`` and `### \`TITLE_IGNORED\``; the missing-`.end` example. `non-strict.md`: a library without `.end` needs no `strict=False`. `structural-parse.md`: line 1. `editing.md`: placements. `README.md`: one line.
  - `docs/design/`: `document-layer.md` (`Library`, the two codes, the top level of a library), `edit-layer.md` (the shared base, placements, probes, `end_last_line`), `statements.md` (`Title.command_span`). `tests/architecture/test_design_notes.py` says what is missing.
  - `docs/architecture.md`: §3, §7.2 and §7.8 (libraries), §17 (the two codes), §21 (the candidate is now sections alone). Each links decision 0043. A note at decision 0012 item 6 and decision 0024 item 10.
  - `CHANGELOG.md`, 1.3.0. Added: `Library` (#54), the two codes, `Title.command_span`. Changed: a netlist whose line 1 starts with a dot-command has a warning; the missing-`.end` message names `Library`; `Batch` is generic, with a default. `docs/provenance.md`: the fixtures.

[x] **T8 — Verification** (section 7), and this list's log.

## 6. Exit criteria

- The maintainer's own library loads as a `Library` on its dialect, round-trips byte for byte and can be edited (local check with `OPENJELLYBEAN_LIB`; nothing of it is committed).
- A netlist that includes an edited library gives the expected result on each solver.
- Items, references, signatures and diagnostics of every corpus netlist are unchanged, except on the new fixture.
- A netlist load builds and saves the parsers it did before, and no other.
- Only the tests named in section 5 changed. Decision 0043 is ready for the maintainer to accept.

## 7. Verification

From the worktree root, with `.env` loaded, the main checkout's interpreter (`../../../.venv/Scripts/python.exe`) and `PYTHONPATH="src;."` exported:

```
python -m ruff check
python -m ruff format --check
python -m mypy
python -m mypy --strict docs/usage/examples
python -m mypy --strict tests/support tests/solver tests/conftest.py tests/test_ngspice_raw_reader.py tests/test_ltspice_raw_reader.py tests/test_xyce_raw_reader.py tests/test_corpus_manifests.py tests/test_usage_docs.py tests/test_docs.py tests/test_library_typing.py
python -m pytest --co -q tests
python -m pytest --no-cov -q tests/grammar tests/roundtrip
python -m pytest --no-cov -q tests/document tests/edits tests/architecture tests/test_docs.py tests/test_usage_docs.py tests/test_corpus_manifests.py tests/test_package.py
python -m pytest --no-cov -q tests/solver
```

The first run after a `.lark` change builds up to 12 parsers (about 55 s). LTspice under load can return an empty log: repeat such a run alone. The coordinator runs the full suite at the end, with `--require-solver` for each solver.

## 8. Findings and log

- **2026-12-26, planning.** Section 3 is the output of the solvers and of the prototype.
- **Known limit.** On xyce, `ANALYSIS_IGNORED` and its relatives judge the analyses of the library alone; the including netlist may hold another. A library with two analyses is not a case we have seen.
- **2026-12-26, outside the sections.** The row of 3.2 and the matching line of [v1.3-plan.md](../../v1.3-plan.md) section 2 were wrong: ngspice and LTspice do not stop on a statement outside the sections, they do not read it in a call. The planning probe used a parameter that the section needed. An unused statement there runs on all three; a parameter, model or subcircuit there that the netlist or the section needs stops ngspice and LTspice and is found by Xyce; an element there is read by Xyce alone. The table, the line under it, decision 0043's consequence and the guide now say so.
- **2026-12-26, `;` on line 1.** The `Library` cell of 3.1 says that a `;` comment on line 1 is read. On ngspice the grammar refuses a whole `;`, `$` or `//` line in a netlist too, so a library refuses it as a netlist does. Review: the line-1 hint is not given for `;`, `$` or `//`; where the refusal has no reason of its own, it says that a whole-line comment starts with `*`.
- **2026-12-26, refusals that move.** 4.4 names one. It is a class: every refusal from `TEXT`, `B_PIECE` or `OPEN_FORMULA` at the end of the text, on strict ngspice. A `\\` there is refused two columns earlier, and an open `{` or `\'` expects only the end of the line, both as with a line end. One such message changes from "unterminated `.subckt`" to the `\\` error. No load result changed over 47 100 parses of the corpus and mutated texts, compared with the parent commit.
- **2026-12-26, tests changed beyond section 5.** `tests/grammar/xyce/test_xyce_corpus.py` and `tests/test_corpus_manifests.py` list the corpus families and now know `library_files`; `tests/edits/test_xyce_edit_properties.py` also runs its checks on a `Library`. `tests/document/signature_snapshot.json` was not regenerated: a new corpus file needs no entry there.
- **2026-12-26, one more file.** `tests/solver/test_xyce_library_probes.py`: the xyce discrepancy rows must cite a `test_xyce_*` solver test.
- **2026-12-26, messages.** An edit that does not parse says "as a library line" in a library.
- **2026-12-26, line 1 without a line end.** `Netlist.from_text(".end")`, and another command of the lists of 4.4 alone on line 1 without a line end, is refused as before and now says `Expected: end of line, title text`.
