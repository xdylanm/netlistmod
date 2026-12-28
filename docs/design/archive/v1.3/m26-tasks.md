# M26 task list — library sections

> **Status:** COMPLETE (2026-12-27; [PR 76](https://github.com/xdylanm/netlistmod/pull/76))
> **Follows:** [v1.3-plan.md](./v1.3-plan.md) section 8, and M25 ([m25-tasks.md](./m25-tasks.md)). **Decision:** [0044](../../../decisions/0044-library-sections.md) (accepted).
> **Governed by:** [architecture.md](../../../architecture.md) §2, §6, §7, §8, §10, §17, §21; decisions [0007](../../../decisions/0007-edit-lifecycle-and-edit-semantics.md), [0024](../../../decisions/0024-the-1-0-public-api.md), [0039](../../../decisions/0039-per-user-parser-cache.md), [0041](../../../decisions/0041-non-strict-mode.md), [0043](../../../decisions/0043-library-files.md).

## 1. Scope

- The library parsers read the lines of `.lib name` … `.endl [name]` as statements, on all three dialects, strict and not. The netlist parsers keep the opaque block.
- `library.section("ss")` gives a `Section`: the read and edit methods, limited to that section. An edit returns a new `Library`.
- A batch can edit several sections in one plan.
- Diagnostics: a section name used twice, and `.endl` with another name.
- **Not in M26:** an operation that adds, renames or copies a section (it can be added, replaced or removed whole, as text); reading the file that a call names; looking a name up across sections; an option that keeps sections as text.

## 2. Rules for the implementer

- Work in the order of section 5. Write each task's tests first and see them fail.
- Every netlist loads with the same items, references, signature and diagnostics. A library without sections does too, with one exception (`.PREPROCESS`, section 4.8). Only the existing tests that section 5 names may change. If another one fails, stop and report it.
- Messages in section 4 are exact. Messages in `src/` never cite a decision or an architecture section (a test checks it).
- Syntax lives in the `.lark` files. No `re` in `document/`, `edit/` or `model/`. No Lark priority may be added to make a conflict go away. Never launch a solver from `src/`.
- Per-dialect behaviour goes in a table keyed by `Dialect` with an entry for every dialect, never a default.
- Never read Xyce or spicelib source or Xyce's installed headers, and commit nothing a solver produces. `OPENJELLYBEAN_LIB` is a private file: quote and commit nothing of it.
- The diffs in section 4 are from a working prototype that passes `ruff` and `mypy`. They are cut to one line of context and the file name stands in a `#` line, so `git apply` does not take them: apply them by hand.
- A solver test judges by the node voltage **and** the log, never by the exit code: LTspice exits 0 after a syntax error.
- Probe a refusal with a file that is otherwise valid, and check a claim about a solver with a control case that runs. Two claims of this plan's first draft were wrong until a control was run.
- Compare references and diagnostics, as well as items, with the parent commit. In the prototype the items were right while each unresolved parameter of a section was reported twice.
- An error's hint must lead out: the call it names must not raise an error that leads back.
- Test file basenames are unique across `tests/` (there is no `__init__.py`). `python -m pytest --co -q tests` must collect without an error.
- Run the type checks as CI does (section 7). A new test file that relies on `assert_type` joins the strict list of `.github/workflows/ci.yml` and of section 7.

## 3. Probe results (2026-12-26; ngspice 47, LTspice 26.1.1, Xyce 7.10)

"Runs" means that the node voltage is the expected one and the log has no error. "Library" is what M26 does. The netlist is `V1 a 0 1`, `R0 a b 1k`, `.lib "m.lib" tt` and a 3k load that needs the section (v(b) = 0.75).

### 3.1 The opening and closing lines

| Form | ngspice | LTspice | Xyce | Library |
|---|---|---|---|---|
| case of `.LIB`, `.ENDL` and the name differs | runs | runs | runs | read; names fold |
| blanks around the name; a name such as `1.8v-tt_a` | runs | runs | runs | read |
| indented `.lib` | runs | runs | a comment, then stops | read; xyce: `IndentedLine`s |
| `.endl` without a name | runs | runs | stops | read; xyce refuses, as in M25 |
| `.endl` with another name | runs | runs | stops | read, `ENDL_NAME_MISMATCH`; xyce refuses |
| `.endl tt foo` | runs | stops | runs, warning | refused |
| `.lib "tt"` … `.endl tt` | runs (drops the quotes) | stops (a file) | stops | ngspice reads it as `tt`; the others refuse |
| `.lib "tt"` … `.endl "tt"`, called with `"tt"` | runs | stops | runs (the quotes are part of the name) | ngspice `tt`; LTspice refuses; xyce `"tt"` |
| `.lib tt` … `.endl "tt"` | runs | runs | stops | ngspice, LTspice read (LTspice: `ENDL_NAME_MISMATCH`); xyce refuses |
| `;` comment after the opening name | stops | stops | runs | read |
| `$` comment there | stops | stops | stops | ngspice, LTspice read; xyce refuses |
| `;` or `$` comment after `.endl tt` | runs | runs | runs (`$`: warning) | read; xyce refuses `$` |
| `;` or `$` glued to the name (`.lib tt;c`), called `tt` | stops: the name is `tt;c` | stops | — | ngspice, LTspice refuse |
| `;` or `$` glued on the `.endl` line | runs | runs | — | read; LTspice refuses `$` |
| `.lib` / `+ tt` | stops | runs | runs | ngspice, LTspice refuse; xyce as in M25 |
| a lone `+` right after the opening line | runs | runs | runs | read |
| a comment, then a lone `+`, after the opening line | runs | runs | runs | ngspice, LTspice refuse; xyce reads |
| `+ .param a=1` as the first line | stops | stops | stops | refused |
| empty section; only comments; CRLF; no line end after `.endl tt` | runs | runs | runs | read |

### 3.2 The structure of the file

| Form | ngspice | LTspice | Xyce | Library |
|---|---|---|---|---|
| last section without `.endl` | stops | runs | runs | refused; in a file without a section LTspice reads a one-field `.lib` with no `.endl` after it as a file statement, as in a netlist |
| no `.endl` before the next section, first one called | stops | stops | runs | refused |
| the same, second one called | runs | stops | stops | refused |
| nested section, outer one called | stops | stops | runs | refused |
| nested section, inner one called | runs | stops | stops | refused |
| `.endl` that closes nothing, before the section | runs | stops | stops | refused |
| `.subckt` opened in a section and closed after it | stops | stops | runs | refused |
| a section inside a `.subckt` | runs | stops | stops | refused |
| `.lib file` (one unquoted field) before a section | runs | stops | stops | refused |
| `.lib "file"` before a section | runs | runs | stops | LTspice reads it; the others refuse |
| `.lib file` after the last section | runs | runs: it opens a section there | runs | refused |
| `.lib "file"` after a section | — | a file: it opens no section | — | LTspice reads it |
| a name used twice (or `tt` and `TT`) | reads the first | reads both | reads both | read, `DUPLICATE_DEFINITION` |
| … and both define the same parameter | the first | stops | the first | |
| … and both define the same subcircuit | the first | stops | stops | |
| a name used twice, not called | runs | runs | runs | |

### 3.3 What a section holds

| In the called section | ngspice | LTspice | Xyce | Library |
|---|---|---|---|---|
| `.param`, `.model`, `.subckt`, `.include`, `.func`, `.options`, `.temp`, `.global`, analyses, comment and blank lines, also between `+` lines | runs | runs | runs (warns on `.options`, `.temp`) | read |
| an element line | runs | **ignored** | runs | read |
| `.title` | runs | runs | runs, warning | read; xyce `TITLE_IGNORED` |
| `.end` as its last line | runs | runs | runs | **refused** |
| `.control` block | runs | stops | stops | ngspice: an `OpaqueBlock`; the others refuse |
| `.if` block | as in a netlist | stops | ignores the `.if` lines, with warnings, and reads every branch | ngspice: an `OpaqueBlock`; the others refuse |
| `.lib "file" name` (a call) | runs | runs | runs | an opaque statement; xyce `LibCall` |
| `.lib "file"` (one quoted field) | stops | runs | stops | LTspice reads it; the others refuse |
| a `;` line | runs | runs | runs | ngspice refuses, as in a netlist |
| a `$` line | runs | stops | stops | refused, as in a netlist |
| a `#` line | runs | runs | stops | refused, as in a netlist |
| `.protect` | stops | stops | runs, warning | ngspice: an untyped directive; the others refuse |
| `.prot` | runs | stops | runs, warning | as `.protect` |
| `.alter`, `.data`, an unknown command | stops | stops | warns or runs | ngspice: untyped; xyce reads `.data`; else refused |

**In a section that is not called:** LTspice stops on a line that it cannot read. ngspice and Xyce do not look at it. An unclosed `.subckt` there runs on all three. ngspice opens the files of its `.include` lines, and stops when one is missing.

### 3.4 What a section sees

- A section finds the names of the netlist, and of the sections that it or the netlist calls, in any order, on all three.
- The lines outside the sections are read on a call by Xyce alone. There, a `.param` outside and before the section wins over the section's; over the section's `.global_param` also a `.param` after it and a `.global_param` before it do. A second `.model` or `.subckt` of one name, inside and outside, stops Xyce.
- `common`, called from `ss` and `tt`, with both of those called in one netlist: LTspice runs; ngspice runs with a warning; Xyce stops if `common` defines a subcircuit.
- Xyce ignores `.PREPROCESS REPLACEGROUND TRUE` in a file that a netlist reads with `.include` or `.lib`, in a section or not, for the file and for the netlist. In the netlist it acts on the file too. M25 took the line of a library as effective; section 4.8 corrects it.

### 3.5 Edited libraries

A `corners` file (`ss`, `tt`, `ff`, each calling `common`), in LF and CRLF, with 13 cases: no edit; `params.set` of an old and a new name; `set_value` in a subcircuit; `set_model_param`; a model replaced; `remove_model_param`; an edit of `common`; `add_include`; a section copied under a new name as text, then edited; a section replaced whole; another section removed; a batch over three corners. Each was called for the edited section and for an unedited one, on each solver: 162 runs, all with the expected voltage and no error.

### 3.6 The grammar

| Library parser | States, strict / non-strict | Build | M25 |
|---|---|---|---|
| ngspice | 3081 / 3174 | 7.3 s | 3086, 7.1 s |
| LTspice | 2379 / 2478 | 2.7 s | 2385, 2.6 s |
| xyce | 3234 / 3234 | 3.0 s | 3239, 2.7 s |

All six build under Lark's `strict=True` without a conflict. The netlist parsers are built from the same text as before.

A library of 20 sections with 200 models each loads in 2.0 to 2.7 s. An edit in one section re-parses the file, as every edit does, and takes 2.8 to 3.4 s.

### 3.7 The prototype

It covers all of section 4. Run against the existing suites it fails only the tests that section 5 names:

- `tests/grammar tests/roundtrip`: 9364 passed, 13 failed. `tests/document tests/edits`: 5331 passed, 4 failed. `tests/architecture` and the documentation, package and typing tests: 2725 passed, 16 failed. `tests/solver/test_library_runs.py` and `test_xyce_library_probes.py` pass. The rest of `tests/solver` was not run.
- 1910 corpus netlist loads (three dialects, strict and not): items, references, signatures, diagnostics and error messages equal the parent commit's.
- 980 corpus files, wrapped in a section between two others: items, references, signature and diagnostics are those of the file as a library without sections, and 9376 edits give the same text. The 10 edits that differ only take the line end of the wrapper in files with mixed line ends. 14 files are refused: LTspice files with `.lib file`, unquoted, before a section, on which LTspice stops (3.2).
- The maintainer's own library has no section. It loads and round-trips as before.

## 4. Settled design

### 4.1 Public API

```python
class Library:
    @property
    def sections(self) -> Mapping[str, tuple[Section, ...]]  # folded name; source order
    def section(self, name: str) -> Section                  # KeyError if none
    def batch(self) -> LibraryBatch

class Section:              # exported; made by Library only
    name: str               # as written
    item: LibSection        # for library.directives.replace / remove
    text: str               # from `.lib` to the end of the `.endl` line
    # every read query of a Netlist: dialect, rkm, strict, source, slice(), lines, scope(),
    # scopes, elements(), element(), nets(), references, topology, signature(), diagnostics ...
    # every edit operation, params and directives included; each returns a new Library

class LibraryBatch(Batch[Library]):   # exported
    def section(self, name: str) -> SectionBatch

class SectionBatch:         # exported; every edit operation, returning None

class LibSection:           # a node, member of TopLevelItem
    name: str; name_span: Span; end_name: Identifier | None
    body: tuple[TopLevelItem, ...]
    header_span: Span; end_span: Span; span: Span
```

- `DiagnosticCode.ENDL_NAME_MISMATCH` (best-effort, as every code is).
- Not on `Section`: `load`, `from_text`, `from_source`, `save`, `to_bytes`, `parse_result`, `apply`, `batch`, `to_strict`, `verify`, `path`, `baseline`. They belong to the library.

```python
library = Library.load("corners.lib", dialect=Dialect.NGSPICE)
slow = library.section("ss")
slow.params["rload"][0].value.text  # '4k'
library = slow.params.set("rload", "5k")  # a new Library
library = library.section("tt").set_model_param("dm", "is", "2e-14")

with library.batch() as batch:  # the same model in every corner
    for name in ("ss", "tt", "ff"):
        batch.section(name).set_model_param("dm", "n", "1.1")
library = batch.result
```

| Question | Answer |
|---|---|
| The same view twice | `library.section("ss") is library.section("SS")`; the views are made at load |
| Equality, pickling | identity, and a `TypeError`, as for `Netlist` |
| A stale view | belongs to the library it came from. An edit through it gives that library with the edit, as an edit of an old `Netlist` does |
| Chaining | `library.section("ss").set_value(...).section("ss").set_value(...)`; or a batch |
| `scope=` | relative to the section: `()` is the section, `("load",)` a subcircuit in it |
| Spans | refer to the text of the whole library |

### 4.2 What belongs to the library, and what to a section

| Member of `Library` | Covers |
|---|---|
| `text`, `source`, `to_bytes()`, `save()`, `to_strict()`, `apply()`, `diagnostics` | the whole file |
| `parse_result.items`, `lines` | the top level; a section is one `Line` with a `LibSection` item and `body` `None` |
| `params`, `models`, `elements()`, `element()`, `scope()`, `scopes`, `references`, `nets()`, `topology`, `signature()` | the lines outside the sections |
| the edit operations | the lines outside the sections; `directives` also take a whole section |

`section.diagnostics` are those of `library.diagnostics` that start inside the section.

**Names are looked up in the section alone,** on every dialect. Names are not looked up in the lines outside the sections, although Xyce reads them, nor in a section that this one calls. Not found is `info`, as at the top level of a library.

**Placements in a section:**

| Placement | In a section |
|---|---|
| `AFTER_TITLE`, also the default of `add_include` | right after the `.lib` line |
| `AFTER_LAST_PARAM` without a `.param` | right after the `.lib` line |
| `BEFORE_END` | right before the `.endl` line |
| `before(line)`, `after(line)` | a line of this section |

### 4.3 A statement that the grammar does not read

**The library is refused,** with the line and column, as for a line outside the sections. M25 loaded such a file, with the section as text. Decision 0044 item 2 gives the reasons. Two differences a user of M25 can meet:

| In a section | M25 | M26 |
|---|---|---|
| any statement that a netlist refuses | loaded | `ParseError` or `UnsupportedConstruct` there |
| `.end` | loaded | `ParseError`, although all three solvers run it as the last line of a section |

M25 is not released, so no released behaviour changes.

### 4.4 Diagnostics

| Code | Severity | On | Message |
|---|---|---|---|
| `DUPLICATE_DEFINITION` | warning | the later name | ``section `TT` is defined again (line 1 has it); <what the solver does>, and an edit in either is refused`` |
| `ENDL_NAME_MISMATCH` | info | the name after `.endl`, ngspice and LTspice | ```.endl ff` closes section `tt`; ngspice does not check the name`` |

What the solver does: `ngspice reads only the first when a netlist calls it`; `LTspice reads every one when a netlist calls it, and stops on a name that two of them define`; `Xyce reads every one when a netlist calls it, and stops on a subcircuit that two of them define`.

The end of an `UNRESOLVED_*` message (`connected` for a node):

- in a section: `; it may be defined in the netlist that calls this section, or in another section, file or opaque block, which is not read with it`;
- outside, in a file with sections: `; it may be defined in the netlist that includes this library, or in a section, another file or an opaque block, which is not read with it`.

`Scope.describe()`, which messages use: ``section `ss` ``, ``subcircuit `load` of section `ss` ``, and in a file with sections `top level (outside the sections)`.

### 4.5 Errors

| Input | Error |
|---|---|
| `library.section("zz")` | ``KeyError``: ``no section 'zz' in this library; its sections are `ss`, `tt` `` or `…; it has none` |
| an edit in a section whose name is used twice | `EditError`: ``section `tt` is defined 2 times in this library (lines 1 and 4), so the section to edit is ambiguous; library.directives.remove(item) removes one of them whole`` |
| `library.params.set` of a name defined only in sections | `EditError`: ``params.set: `rr` is not defined at the top level (outside the sections), but in section `ss`, section `tt`; library.section() edits it there`` |
| a library operation on an element, model, parameter or subcircuit that only sections hold | as today, then ``; it is in section `tt`, which library.section() edits`` |
| xyce: an edit that writes a parameter into a section where Xyce reads one outside instead (3.4) | `EditError`: ``section `tt`: the edit of `p` would have no effect: Xyce reads the definition outside the sections, on line 1, in its place; library.params.set('p', ...) sets that one; nothing was written`` |
| ngspice, LTspice: `;` or `$` right after the name on the opening line | `ParseError`: ``ngspice reads `tt;c` as one section name, the comment sign with it; put the comment on a line of its own`` |
| `.end` in a section | `ParseError` at the `.end`: ``` `.end` cannot stand in a section: close the section with `.endl`, and keep `.end` for the end of the file ``` |
| a line of a section given to a library operation, as target or anchor | today's message, then ``; it is in section `tt`, which library.section() edits`` |
| a section added in a section | `EditError`: ``directives.add: a section cannot stand in section `tt`; add it to the library, outside the sections`` |
| `apply()` of an edit that touches a `.lib` or `.endl` line of a section and does not cover the section | `TopologyViolation`: ``an edit changes the line '.lib tt' of section `tt`; a section is added, replaced or removed whole; nothing was written`` (the edit's reason, if it has one, in place of `an edit`) |
| `apply()` that changes the topology of a section | `TopologyViolation`, as outside |
| `.endl` that closes nothing | `ParseError`: ``this `.endl` closes no section: sections are `.lib name` ... `.endl`, not nested`` |
| ngspice: a one-field `.lib` that no `.endl` closes | `ParseError`: ``this line opens a section, and no `.endl` closes it before the next section or the end of the file; ngspice reads a whole file with `.include` `` |
| LTspice: an unquoted one-field `.lib`, not closed before the next section, or anywhere in a file with a section | `ParseError`: ``this line opens a section, and no `.endl` closes it before the next section or the end of the file; LTspice reads a file here only when its name is in quotes`` |
| `.endl` in an open `.subckt` | `ParseError` at the `.subckt`: ``unterminated `.subckt` block: `.ends` is missing before the end of the section`` |
| a section in a `.subckt` | `ParseError`: ``a section cannot stand in a subcircuit definition (`.subckt` ... `.ends`)`` |
| xyce: a section in a section | `ParseError`: `a section cannot stand in another section; close the first one before it` |

An `.endl` right after a `.subckt` line with no statement between them gets the general message of a refused line, on every dialect. That is a known limit of the prototype; improve it only if it needs no new terminal.

### 4.6 Grammar

One new fragment for each dialect, appended to the overlay for the library parsers alone, after the non-strict fragment where there is one. The names are those of `<overlay stem>-library.lark`.

`src/netlistmod/grammar/ngspice-library.lark`:

```
// What only a library file has besides the ngspice overlay (decision 0044). The text is appended to
// ngspice.lark for the library parsers alone, so it extends and overrides that grammar's own rules;
// it is not a grammar by itself, and the netlist parsers never read it.

// A section, `.lib name` ... `.endl [name]`: its lines are statements. It stands at the top level of
// the file only: the transformer refuses one in a subcircuit body. The terminals of `.lib` tell a
// section's opening line from the other `.lib` lines.
// spec: NG-LBS-001
%override lib_block: section_open line* section_close -> section
section_open: LIB_BLOCK_KW section_name TRAILING_COMMENT? NL
section_close: ENDL_KW section_name? TRAILING_COMMENT? NL
section_name: SECTION_NAME | QUOTED_SECTION
SECTION_NAME.2: /[^ \t\r\n;$]+/
QUOTED_SECTION.3: /"[^" \t\r\n;$]+"|'[^' \t\r\n;$]+'/
%override LIB_BLOCK_KW.6: /\.lib(?=[ \t]+[^ \t\r\n;$]+[ \t]*(?:(?:[;$]|\/\/)[^\r\n]*)?\r?\n(?:(?![ \t]*\.(?:end(?![a-z0-9_-])|lib[ \t]+[^ \t\r\n;$]+[ \t]*(?:(?:[;$]|\/\/)[^\r\n]*)?\r?\n))(?:[^\r\n]|\r(?!\n))*\r?\n)*?[ \t]*\.endl(?![a-z0-9_-]))/i

// Forms recognised only so that the transformer refuses them by name: a one-field `.lib` that no
// `.endl` closes, and an `.endl` that closes nothing.
// spec: NG-LBS-001
%override library: (line | stray_endl)* end_stmt?
%extend statement: unclosed_section
unclosed_section: UNCLOSED_LIB_KW rest NL
stray_endl: ENDL_KW rest NL
UNCLOSED_LIB_KW.5: /\.lib(?=[ \t]+[^ \t\r\n;$]+[ \t]*(?:(?:[;$]|\/\/)[^\r\n]*)?(?:\r?\n|\Z))/i
%override DOT_NAME.4: /\.(?!(?:endc|endif|else|elseif|ends|endl)(?![a-z0-9_-]))[a-z][a-z0-9_-]*/i
```

`src/netlistmod/grammar/ltspice-library.lark`:

```
// What only a library file has besides the LTspice overlay (decision 0044). The text is appended to
// ltspice.lark for the library parsers alone, so it extends and overrides that grammar's own rules;
// it is not a grammar by itself, and the netlist parsers never read it.

// A section, `.lib name` ... `.endl [name]`: its lines are statements. It stands at the top level of
// the file only: the transformer refuses one in a subcircuit body. LTspice takes a quoted field as a
// file, so such a `.lib` neither opens a section nor ends the search for the `.endl` of one.
// spec: LT-LBS-001
%override lib_block: section_open line* section_close -> section
section_open: LIB_BLOCK_KW section_name TRAILING_COMMENT? NL
section_close: ENDL_KW section_name? TRAILING_COMMENT? NL
section_name: SECTION_NAME
SECTION_NAME.2: /[^ \t\r\n;$]+/
%override LIB_BLOCK_KW.6: /\.lib(?=[ \t]+(?!["'])[^ \t\r\n;$]+[ \t]*(?:(?:[;$]|\/\/)[^\r\n]*)?\r?\n(?:(?![ \t]*\.(?:end(?![a-z0-9_-])|lib[ \t]+(?!["'])[^ \t\r\n;$]+[ \t]*(?:(?:[;$]|\/\/)[^\r\n]*)?\r?\n))(?:[^\r\n]|\r(?!\n))*\r?\n)*?[ \t]*\.endl(?![a-z0-9_-]))/i

// Forms recognised only so that the transformer refuses them by name: a `.lib` with one unquoted
// field that no `.endl` closes before the next section, and an `.endl` that closes nothing. With no
// `.endl` after it at all, such a `.lib` is read as a file (lib_stmt), and the transformer refuses
// it in a file that has a section.
// spec: LT-LBS-001
%override library: (line | stray_endl)* end_stmt?
%extend statement: unclosed_section
unclosed_section: UNCLOSED_LIB_KW rest NL
stray_endl: ENDL_KW rest NL
UNCLOSED_LIB_KW.5: /\.lib(?=[ \t]+(?!["'])[^ \t\r\n;$]+[ \t]*(?:(?:[;$]|\/\/)[^\r\n]*)?\r?\n(?:(?:[^\r\n]|\r(?!\n))*\r?\n)*?[ \t]*\.endl(?![a-z0-9_-]))/i
```

`src/netlistmod/grammar/xyce-library.lark`:

```
// What only a library file has besides the xyce overlay (decision 0044). The text is appended to
// xyce.lark for the library parsers alone, so it extends and overrides that grammar's own rules; it
// is not a grammar by itself, and the netlist parsers never read it.

// A library entry, `.LIB name` ... `.ENDL name`: its lines are statements. It stands at the top level
// of the file only: the transformer refuses one in a subcircuit body or in another entry. A `+` line
// before its first statement would join the `.LIB` line, so those lines are `lead` lines.
// spec: XY-LBS-001
%override lib_section: lib_open (lead | title_stmt)* (statement (line | title_stmt)*)? lib_close -> lib_entry
```

- `LIB_BLOCK_KW` is the overlay's terminal. On ngspice only its priority changes, to stand above `UNCLOSED_LIB_KW`. On LTspice a quoted field also no longer opens a section, nor ends the search for the `.endl` of one.
- The `DOT_NAME` override on ngspice takes `.endl` out of the unknown commands, so that a stray one is refused by name. In a netlist it stays an untyped directive.
- On xyce the entry is an alias, `lib_entry`, because the transformer method `lib_section` makes the opaque block of a netlist.

### 4.7 The parsers, the loader and the tree

```diff
# grammar/_parser_cache.py
@@ -90,13 +90,14 @@
 def _build_any(grammar: str, relaxed: str | None, library: bool) -> Lark:
-    if relaxed is None:
-        return _build(grammar, library=library)
-    return _build_relaxed(grammar, relaxed, library=library)
+    fragments = [] if relaxed is None else [relaxed]
+    if library:
+        fragments.append(f"{Path(grammar).stem}-library.lark")
+    return _build_with(grammar, *fragments, library=library) if fragments else _build(grammar)


-def _build(grammar: str, *, library: bool = False) -> Lark:
-    return Lark.open_from_package(PACKAGE, grammar, **_options(library))
+def _build(grammar: str) -> Lark:
+    return Lark.open_from_package(PACKAGE, grammar, **PARSER_OPTIONS)


-def _build_relaxed(grammar: str, relaxed: str, *, library: bool = False) -> Lark:
-    """The parser of an overlay with a fragment appended: the fragment extends and overrides the
+def _build_with(grammar: str, *fragments: str, library: bool = False) -> Lark:
+    """The parser of an overlay with fragments appended: a fragment extends and overrides the
     overlay's own rules, which only the same file may do."""
@@ -104,4 +105,3 @@
     path, overlay = loader(None, grammar)
-    _, fragment = loader(None, relaxed)
-    text = f"{overlay}\n{fragment}"
+    text = "\n".join([overlay, *(loader(None, fragment)[1] for fragment in fragments)])
     return Lark(text, source_path=path, import_paths=[loader], **_options(library))
# grammar/loader.py
@@ -873,3 +873,3 @@
         for terminal in terminals
-        if str(terminal) != "LIB_BLOCK_KW"
+        if str(terminal) not in {"LIB_BLOCK_KW", "UNCLOSED_LIB_KW"}
     }
@@ -978,2 +978,17 @@
         return ParseError(line, column, source.excerpt(offset), expected, reason)
+    if isinstance(error, UnexpectedToken) and error.token.type == "ENDL_KW":
+        block = _unterminated_block(dialect, error)
+        if block is not None and block[1][1].lower() != ".endl":
+            # A subcircuit that a section does not close before its own end.
+            opener, (name, closing) = block
+            opener_offset = int(opener.start_pos or 0)
+            line, column = source.position(opener_offset)
+            return ParseError(
+                line,
+                column,
+                source.excerpt(opener_offset),
+                (f"`{closing}`",),
+                f"unterminated `{name}` block: `{closing}` is missing before the end of the "
+                "section",
+            )
     too_deep = _too_deep(source, dialect, offset, expected_terminals, error)
# model/nodes.py
@@ -923,2 +923,21 @@
     header_span: Span
+
+
+@dataclass(frozen=True, slots=True, kw_only=True)
+class LibSection:
+    """A section of a library file, ``.lib name`` … ``.endl [name]``, which contains its lines
+    (:class:`netlistmod.Library` only; a netlist holds such a block as an :class:`OpaqueBlock`).
+
+    ``name`` is the name as written, without the quotes that ngspice drops. ``header_span`` covers
+    the ``.lib`` line, the ``body`` items tile the text up to the ``.endl`` line, and ``end_span``
+    covers that line. ``end_name`` is the name on it, if any.
+    """
+
+    name: str
+    name_span: Span
+    end_name: Identifier | None
+    body: tuple[TopLevelItem, ...]
+    header_span: Span
+    end_span: Span
+    span: Span

@@ -1297,2 +1316,3 @@
     | PrintDirective
+    | LibSection
 )
# model/_rules_base.py
@@ -6,2 +6,3 @@
 from collections.abc import Callable
+from dataclasses import dataclass
 from typing import Any
@@ -24,4 +25,6 @@
     _field_token,
+    _Item,
     _span,
 )
+from netlistmod.model.nodes import LibSection, TopLevelItem
 from netlistmod.model.values import (
@@ -49,2 +52,14 @@
     return None
+
+
+_SECTION_IN_SECTION = "a section cannot stand in another section; close the first one before it"
+_SECTION_IN_SUBCKT = "a section cannot stand in a subcircuit definition (`.subckt` ... `.ends`)"
+
+
+@dataclass(frozen=True, slots=True)
+class _SectionLine:
+    """The opening or closing line of a section: its name, if any, and where the line ends."""
+
+    name: Identifier | None
+    end: int

@@ -179 +194,25 @@
         return str(name), raw, rest.comments
+
+    def _section_item(
+        self, name: Identifier, header_end: int, items: list[_Item], closed: _SectionLine
+    ) -> _Item:
+        def build(span: Span) -> LibSection:
+            body: list[TopLevelItem] = []
+            cursor = header_end
+            for item in items:
+                built = item.build(Span(cursor, item.end))
+                if isinstance(built, LibSection):
+                    raise self._error_at(built.name_span.start, _SECTION_IN_SECTION)
+                body.append(built)
+                cursor = item.end
+            return LibSection(
+                name=name.name,
+                name_span=name.span,
+                end_name=closed.name,
+                body=tuple(body),
+                header_span=Span(span.start, header_end),
+                end_span=Span(cursor, closed.end),
+                span=span,
+            )
+
+        return _Item(closed.end, build)
# model/_rules_statements.py
@@ -12,2 +12,3 @@
 from netlistmod.model._numbers import reads_as_number, scaled_value
+from netlistmod.model._rules_base import _SECTION_IN_SUBCKT
 from netlistmod.model._rules_elements import ElementsRules
@@ -50,2 +51,3 @@
     IcDirective,
+    LibSection,
     MeasureDirective,
@@ -505,2 +507,4 @@
                 built = item.build(Span(cursor, item.end))
+                if isinstance(built, LibSection):
+                    raise self._error_at(built.name_span.start, _SECTION_IN_SUBCKT)
                 assert not isinstance(built, Title | TitleDirective | End)
# model/_rules_structure.py
@@ -9,3 +9,4 @@

-from netlistmod.model._rules_base import _Rules
+from netlistmod.dialects import _XYCE, Dialect
+from netlistmod.model._rules_base import _Rules, _SectionLine
 from netlistmod.model._tree import (
@@ -39,2 +40,10 @@

+_UNCLOSED_SECTION = "this line opens a section, and no `.endl` closes it before the next section"
+# How a file is named instead; xyce has no such line.
+_UNCLOSED_HINT: dict[Dialect, str] = {
+    Dialect.NGSPICE: " or the end of the file; ngspice reads a whole file with `.include`",
+    Dialect.LTSPICE: "; LTspice reads a file here only when its name is in quotes",
+    _XYCE: "",
+}
+_STRAY_ENDL = "this `.endl` closes no section: sections are `.lib name` ... `.endl`, not nested"
 _SECOND_PREPROCESS = (
@@ -173,2 +182,31 @@
         return _Item(_end(children), lambda span: OpaqueBlock("lib", span))
+
+    # The section of a library file (decision 0044), which only the library parsers read.
+
+    def section(self, children: list[Any]) -> _Item:
+        opened: _SectionLine = children[0]
+        closed: _SectionLine = children[-1]
+        assert opened.name is not None
+        return self._section_item(opened.name, opened.end, children[1:-1], closed)
+
+    def section_open(self, children: list[Any]) -> _SectionLine:
+        name = next(child for child in children if isinstance(child, Identifier))
+        return _SectionLine(name, _end(children))
+
+    def section_close(self, children: list[Any]) -> _SectionLine:
+        name = next((child for child in children if isinstance(child, Identifier)), None)
+        return _SectionLine(name, _end([c for c in children if isinstance(c, Token)]))
+
+    def section_name(self, children: list[Token]) -> Identifier:
+        token = children[0]
+        span = _span(token)
+        if token.type == "QUOTED_SECTION":
+            return Identifier(str(token)[1:-1], Span(span.start + 1, span.end - 1))
+        return Identifier(str(token), span)
+
+    def unclosed_section(self, children: list[Any]) -> NoReturn:
+        raise self._parse_error(children[0], _UNCLOSED_SECTION + _UNCLOSED_HINT[self._dialect])
+
+    def stray_endl(self, children: list[Any]) -> NoReturn:
+        raise self._parse_error(children[0], _STRAY_ENDL)

# model/_rules_xyce.py
@@ -18,2 +18,3 @@
 from netlistmod.model._numbers import reads_as_number
+from netlistmod.model._rules_base import _SectionLine
 from netlistmod.model._rules_params import constant_refusal
@@ -25,2 +26,3 @@
     _Element,
+    _end,
     _Field,
@@ -320,9 +322,9 @@

-    def lib_open(self, children: list[Any]) -> Identifier:
+    def lib_open(self, children: list[Any]) -> _SectionLine:
         field: _Field = children[1]
         assert isinstance(field.node, Identifier)
-        return field.node
-
-    def lib_open_end(self, children: list[Any]) -> None:
-        return None
+        return _SectionLine(field.node, children[-1])
+
+    def lib_open_end(self, children: list[Any]) -> int:
+        return children[-1] if isinstance(children[-1], int) else _end(children)

@@ -336,3 +338,18 @@
     def lib_section(self, children: list[Any]) -> _Item:
-        name: Identifier = children[0]
+        _, _, end = self._matched_entry(children)
+        return _Item(end, lambda span: OpaqueBlock("lib", span))
+
+    def lib_entry(self, children: list[Any]) -> _Item:
+        # The same block in a library file, whose lines are statements.
+        opened, closing, end = self._matched_entry(children)
+        assert opened.name is not None
+        return self._section_item(
+            opened.name, opened.end, children[1:-1], _SectionLine(closing, end)
+        )
+
+    def _matched_entry(self, children: list[Any]) -> tuple[_SectionLine, Identifier, int]:
+        """The opening line, the closing name and the end of an entry whose two names match."""
+        opened: _SectionLine = children[0]
+        name = opened.name
+        assert name is not None
         keyword, closing, end = children[-1]
@@ -350,3 +367,3 @@
             )
-        return _Item(end, lambda span: OpaqueBlock("lib", span))
+        return opened, closing, end

```

- `model/__init__.py` and `netlistmod/__init__.py` export `LibSection`; `netlistmod/__init__.py` and `edit/__init__.py` export `Section`, `LibraryBatch` and `SectionBatch`.
- The cache key already covers every `.lark` file of the package, so an M25 parser is not reused.

### 4.8 The document

Each section is an `Index` of its own over the same source, so its scopes, lines, tables and references need no new code, and every span is a position in the whole text.

**A correction to M25:** `.PREPROCESS REPLACEGROUND TRUE` in a library no longer makes `gnd` the ground net, because Xyce ignores it there (3.4). The directive is still read and kept, and the signature still holds it. No M25 test pins the old behaviour.

```diff
# document/index.py
@@ -72,2 +72,3 @@
     Inductor,
+    LibSection,
     LinearDevice,
@@ -234,2 +235,6 @@

+# How messages name the top level, and what they add to the name of a subcircuit.
+_TOP_LEVEL = ("top level", "")
+
+
 class Scope:
@@ -266,2 +271,3 @@
         "_replace_ground",
+        "_where",
         "_subckts",
@@ -279,4 +285,6 @@
         replace_ground: bool = False,
+        where: tuple[str, str] = _TOP_LEVEL,
     ) -> None:
         """Build the tables of one scope; the builder adds the children."""
+        self._where = where
         self._dialect = dialect
@@ -445,6 +453,7 @@
     def describe(self) -> str:
-        """A human-readable name for messages: ``top level`` or ``subcircuit `a > b```."""
+        """A human-readable name for messages: ``top level`` or ``subcircuit `a > b```, and in a
+        section of a library ``section `ss``` or ``subcircuit `a > b` of section `ss```."""
         if not self.display:
-            return "top level"
-        return f"subcircuit `{' > '.join(self.display)}`"
+            return self._where[0]
+        return f"subcircuit `{' > '.join(self.display)}`{self._where[1]}"

@@ -493,5 +502,12 @@
         library: bool = False,
+        section: LibSection | None = None,
     ) -> None:
         """Build lines, scopes and references for a parsed netlist, or for a library file, whose
-        top level is part of the netlist that includes it."""
+        top level is part of the netlist that includes it.
+
+        Each section of a library file is an index of its own, in ``sections``: ``items`` is then
+        the body of ``section``. Its names are looked up in the section alone, and those of the
+        lines outside the sections among those lines alone.
+        """
+        self.section = section
         self.dialect = dialect
@@ -504,5 +520,31 @@
         )
-        self.replace_ground = any(directive.enabled for directive in self.preprocess)
+        # Xyce ignores the directive in a file that a netlist includes.
+        self.replace_ground = not library and any(
+            directive.enabled for directive in self.preprocess
+        )
+        self.sections = tuple(
+            Index(
+                line.item.body,
+                source,
+                dialect,
+                library=True,
+                section=line.item,
+            )
+            for line in self.lines
+            if isinstance(line.item, LibSection)
+        )
+        where = _TOP_LEVEL
+        if section is not None:
+            where = (f"section `{section.name}`", f" of section `{section.name}`")
+        elif self.sections:
+            where = ("top level (outside the sections)", "")
         self.root = _build_scope(
-            self.lines, (), (), None, None, dialect, replace_ground=self.replace_ground
+            self.lines,
+            (),
+            (),
+            None,
+            None,
+            dialect,
+            replace_ground=self.replace_ground,
+            where=where,
         )
@@ -585,4 +627,14 @@
     replace_ground: bool,
+    where: tuple[str, str],
 ) -> Scope:
-    scope = Scope(path, display, definition, lines, parent, dialect, replace_ground=replace_ground)
+    scope = Scope(
+        path,
+        display,
+        definition,
+        lines,
+        parent,
+        dialect,
+        replace_ground=replace_ground,
+        where=where,
+    )
     children = []
@@ -600,2 +652,3 @@
                     replace_ground=replace_ground,
+                    where=where,
                 )
@@ -1170,2 +1223,9 @@

+# The fields that hold the lines of another scope.
+_BODY_FIELDS: dict[type, tuple[str, ...]] = {
+    SubcktDefinition: ("body", "ends"),
+    LibSection: ("body",),
+}
+
+
 def walk_nodes(node: object, kind: type[_T], *, bodies: bool) -> Iterator[_T]:
@@ -1174,3 +1234,3 @@
     This walks typed nodes, not source text. With ``bodies=False`` a subcircuit definition's
-    body and ``.ends`` line are not entered.
+    body and ``.ends`` line, and the body of a section, are not entered.
     """
@@ -1184,3 +1244,3 @@
         for field in fields(node):
-            if not bodies and isinstance(node, SubcktDefinition) and field.name in {"body", "ends"}:
+            if not bodies and field.name in _BODY_FIELDS.get(type(node), ()):
                 continue
# document/diagnostics.py
@@ -8,3 +8,3 @@

-from collections.abc import Callable, Mapping
+from collections.abc import Callable, Iterator, Mapping
 from dataclasses import dataclass
@@ -134,2 +134,3 @@
     TITLE_IGNORED = "TITLE_IGNORED"
+    ENDL_NAME_MISMATCH = "ENDL_NAME_MISMATCH"

@@ -282,3 +283,19 @@
     ``indented_comments``), which are reported as an :class:`IndentedLine` is."""
-    found: list[tuple[DiagnosticCode, Severity, str, Span]] = []
+    found = _part_findings(index, source)
+    for part in index.sections:
+        found.extend(_part_findings(part, source))
+    found.extend(_section_findings(index, source))
+    found.extend(_indented_finding(index, span) for span in indented)
+    found.sort(key=lambda entry: (entry[3].start, entry[3].end, _ORDER[entry[0]]))
+    diagnostics = []
+    for code, severity, message, span in found:
+        line_number, column = source.position(span.start)
+        diagnostics.append(Diagnostic(code, severity, message, span, line_number, column))
+    return tuple(diagnostics)
+
+
+def _part_findings(index: Index, source: SourceText) -> list[Finding]:
+    """The findings of a netlist, of the lines of a library outside its sections, or of one
+    section."""
+    found: list[Finding] = []
     found.extend(
@@ -371,3 +388,2 @@
                 found.extend(_value_findings(value))
-    found.extend(_indented_finding(index, span) for span in indented)
     if index.dialect is Dialect.LTSPICE:
@@ -376,8 +392,51 @@
         found.extend(_directive_findings(index))
-    found.sort(key=lambda entry: (entry[3].start, entry[3].end, _ORDER[entry[0]]))
-    diagnostics = []
-    for code, severity, message, span in found:
-        line_number, column = source.position(span.start)
-        diagnostics.append(Diagnostic(code, severity, message, span, line_number, column))
-    return tuple(diagnostics)
+    return found
+
+
+# What the solver does with a section name that an earlier section has.
+_SECTION_REPEATS: dict[Dialect, str] = {
+    Dialect.NGSPICE: "ngspice reads only the first when a netlist calls it",
+    Dialect.LTSPICE: (
+        "LTspice reads every one when a netlist calls it, and stops on a name that two of them "
+        "define"
+    ),
+    _XYCE: (
+        "Xyce reads every one when a netlist calls it, and stops on a subcircuit that two of "
+        "them define"
+    ),
+}
+# Who checks the name on `.endl`; None where the grammar refuses another name.
+_ENDL_NAME_RULE: dict[Dialect, str | None] = {
+    Dialect.NGSPICE: "ngspice does not check the name",
+    Dialect.LTSPICE: "LTspice does not check the name",
+    _XYCE: None,
+}
+
+
+def _section_findings(index: Index, source: SourceText) -> Iterator[Finding]:
+    """The findings on the sections of a library themselves: a repeated name, and a closing line
+    that names another section."""
+    first: dict[str, int] = {}
+    for part in index.sections:
+        section = part.section
+        assert section is not None
+        name = part.root.fold(section.name)
+        if name in first:
+            yield (
+                DiagnosticCode.DUPLICATE_DEFINITION,
+                "warning",
+                f"section `{section.name}` is defined again (line {first[name]} has it); "
+                f"{_SECTION_REPEATS[index.dialect]}, and an edit in either is refused",
+                section.name_span,
+            )
+        first.setdefault(name, source.position(section.name_span.start)[0])
+        rule = _ENDL_NAME_RULE[index.dialect]
+        closing = section.end_name
+        if rule is not None and closing is not None and part.root.fold(closing.name) != name:
+            yield (
+                DiagnosticCode.ENDL_NAME_MISMATCH,
+                "info",
+                f"`.endl {closing.name}` closes section `{section.name}`; {rule}",
+                closing.span,
+            )

@@ -644,2 +703,12 @@
     """The end of a finding on a name that text the library does not read may define."""
+    if index.section is not None:
+        return (
+            f"; it may be {done} in the netlist that calls this section, or in another section, "
+            "file or opaque block, which is not read with it"
+        )
+    if index.sections:
+        return (
+            f"; it may be {done} in the netlist that includes this library, or in a section, "
+            "another file or an opaque block, which is not read with it"
+        )
     if index.library:
```

**`document/document.py`:** split the class. `Document` is the internal base (not exported) with the slots `_source`, `_mode`, `_index`, `_topology` and `_diagnostics`, and every read query: `dialect`, `rkm`, `strict`, `source`, `slice`, and all from `lines` to the last query before `__repr__`. `Netlist(Document)` keeps its docstring, `_library`, the slot `_result`, the constructors, `text`, `parse_result`, `to_bytes` and `__repr__`. Move the code; change nothing in it. `Document` has one new member:

```python
    @property
    def _bounds(self) -> Span | None:
        """Where the lines stand in the source; ``None`` for the whole of it."""
        section = self._index.section
        if section is None:
            return None
        return Span(section.header_span.end, section.end_span.start)
```

### 4.9 Edits

In `edit/_ops_*.py` and `edit/placement.py` every parameter `netlist: Netlist` becomes `netlist: Document`, with its import; `_ops_strict.py` keeps `Netlist`. The diffs below leave those hunks out.

```diff
# edit/_ops_common.py
@@ -33,2 +33,3 @@
     Jfet,
+    LibSection,
     LinearDevice,
@@ -270,6 +271,6 @@
 # contents are never edited (review round 1). `.include` is added with add_include.
-_DIRECTIVE_LINES = (Directive, UnknownDirective, OpaqueBlock, OpaqueStatement)
-
-
-def resolve_scope(netlist: Netlist, scope: ScopePath, in_definition: bool) -> Scope:
+_DIRECTIVE_LINES = (Directive, UnknownDirective, OpaqueBlock, OpaqueStatement, LibSection)
+
+
+def resolve_scope(netlist: Document, scope: ScopePath, in_definition: bool) -> Scope:
     """The scope an edit addresses; a non-empty ``scope`` needs ``in_definition=True``, and
@@ -336,3 +339,13 @@

-def resolve_line(netlist: Netlist, target: Line | object) -> Line:
+def section_hint(netlist: Document, target: object) -> str:
+    """What an error adds for a line that stands in a section of the library being edited."""
+    for part in netlist._index.sections:
+        for line in part.lines.walk():
+            if line is target or line.item is target:
+                assert part.section is not None
+                return f"; it is in section `{part.section.name}`, which library.section() edits"
+    return ""
+
+
+def resolve_line(netlist: Document, target: Line | object) -> Line:
     """The line of ``netlist`` that is ``target`` or holds it; ``EditError`` for a stale one."""
@@ -343,3 +356,3 @@
         "the line or node does not belong to this netlist (each edit returns a new netlist; "
-        "look the line up again in the netlist being edited)"
+        "look the line up again in the netlist being edited)" + section_hint(netlist, target)
     )
# edit/_ops_directives.py
@@ -27,2 +27,3 @@
     IndentedLine,
+    LibSection,
     ModelStatement,
@@ -115,2 +116,7 @@
         raise EditError(f"{what}: add an `.include` with add_include")
+    if isinstance(item, LibSection) and netlist._index.section is not None:
+        raise EditError(
+            f"{what}: a section cannot stand in {netlist.scope().describe()}; add it to the "
+            "library, outside the sections"
+        )
     if not isinstance(item, _DIRECTIVE_LINES):
@@ -148,2 +154,4 @@
         return f"`.{item.kind}` block"
+    if isinstance(item, LibSection):
+        return "section (`.lib` ... `.endl`)"
     return _ITEM_NAMES.get(type(item), type(item).__name__)
# edit/_ops_statements.py
@@ -79,2 +79,11 @@
         return [Edit(effective.value.span, value, reason, (_VALUE,))]
+    holders = [part.root for part in netlist._index.sections if key in part.root.params]
+    if holders and not found.path:
+        # ngspice and LTspice would not read the new line, and on Xyce it would win or lose
+        # against the section's by its place in the file.
+        names = ", ".join(root.describe() for root in holders)
+        raise EditError(
+            f"params.set: `{name}` is not defined at the {found.describe()}, but in {names}; "
+            "library.section() edits it there"
+        )
     point = insertion_point(placement or Placement.AFTER_LAST_PARAM, netlist, found.path)
# edit/_ops_strict.py
@@ -7,2 +7,4 @@
 from __future__ import annotations
+
+from itertools import chain

@@ -24,3 +26,4 @@
     refused: list[str] = []
-    for form in non_strict_forms(netlist._index, netlist.source):
+    parts = (netlist._index, *netlist._index.sections)
+    for form in chain.from_iterable(non_strict_forms(part, netlist.source) for part in parts):
         written = _strict_edits(netlist, form)
# edit/placement.py
@@ -12,3 +12,4 @@
 from netlistmod.document import Line, Lines, ScopePath
-from netlistmod.document.document import Netlist
+from netlistmod.document.document import Document
+from netlistmod.edit._ops_common import section_hint
 from netlistmod.errors import EditError
@@ -32,2 +33,5 @@
       (non-strict mode, or a library).
+    In a section of a library, the first is the start of the section, right after its ``.lib``
+    line, and the last its end, right before its ``.endl`` line.
+
     - ``before(line)`` / ``after(line)``: next to a line of the netlist being edited (a line
@@ -97,12 +101,15 @@
         return _in_body(placement, definition, definition_scope.lines, scope)
-    lines = netlist.lines
+    lines, bounds = netlist.lines, netlist._bounds
+    first = _after_title(lines) if bounds is None else bounds.start
     if placement.kind == "after_title":
-        return _after_title(lines)
+        return first
     if placement.kind == "after_last_param":
         params = lines.find_all(ParamStatement)
-        return params[-1].span.end if params else _after_title(lines)
+        return params[-1].span.end if params else first
     if placement.kind == "before_end":
+        if bounds is not None:
+            return bounds.end
         end = lines.find(End)
         # Non-strict mode reads a netlist without `.end`, which ends with its text.
-        return end.span.start if end is not None else len(netlist.text)
+        return end.span.start if end is not None else len(netlist.source.text)
     anchor = _top_level_anchor(placement, netlist)
@@ -141,6 +148,7 @@
         )
-    return _anchor(placement, netlist.lines, "the top level")
+    where = f"the {netlist._index.root.describe()}"
+    return _anchor(placement, netlist.lines, where, section_hint(netlist, anchor))


-def _anchor(placement: Placement, lines: Lines, where: str) -> Line:
+def _anchor(placement: Placement, lines: Lines, where: str, part_hint: str = "") -> Line:
     anchor = placement.anchor
@@ -150,3 +158,3 @@
             f"the anchor line (line {anchor.first_line}) is not a line of {where} of this "
-            "netlist; look the line up again in the netlist being edited"
+            "netlist; look the line up again in the netlist being edited" + part_hint
         )
```

```diff
# edit/api.py
@@ -15,3 +15,3 @@
 from pathlib import Path
-from types import TracebackType
+from types import MappingProxyType, TracebackType
 from typing import Any, Generic, Literal, Self, TypeVar
@@ -19,4 +19,6 @@
 from netlistmod.dialects import Dialect
-from netlistmod.document import Line, ScopePath, TopologySignature
+from netlistmod.document import Line, ScopePath, TopologySignature, TopologyView
+from netlistmod.document.document import Document
 from netlistmod.document.document import Netlist as ReadOnlyNetlist
+from netlistmod.document.index import Index
 from netlistmod.edit import conventions, operations
@@ -27,3 +29,3 @@
 from netlistmod.errors import EditError
-from netlistmod.model.nodes import ParseResult
+from netlistmod.model.nodes import LibSection, ParseResult
 from netlistmod.model.values import ParamAssignment
@@ -47,3 +49,3 @@

-    def _target(self) -> ReadOnlyNetlist:
+    def _target(self) -> Document:
         raise NotImplementedError
@@ -766,2 +768,6 @@
         self._path = path
+        self._bind_sections()
+
+    def _bind_sections(self) -> None:
+        """Make the views of a library's sections; a netlist has none."""

@@ -829,2 +835,3 @@
             build=self._derive,
+            sections=self._index.sections,
         )
@@ -850,2 +857,3 @@
             build=lambda source, result: self._derive(source, result, strict=True),
+            sections=self._index.sections,
         )
@@ -864,2 +872,3 @@
             build=self._derive,
+            sections=self._index.sections,
         )
@@ -931,8 +940,38 @@
     A ``Library`` is not a ``Netlist``: ``isinstance`` tells them apart. A ``.lib name`` ...
-    ``.endl`` section is read as one ``OpaqueBlock``, a provisional reading: a later minor release
-    may read its lines.
+    ``.endl`` section is one line, a :class:`LibSection`: what it holds is read and edited through
+    :meth:`section`, and every other property and method is about the lines outside the sections.
     """

-    __slots__ = ()
+    __slots__ = ("_sections",)
     _library = True
+
+    @property
+    def sections(self) -> Mapping[str, tuple[Section, ...]]:
+        """The sections by folded name, in source order; two under one name are a
+        ``DUPLICATE_DEFINITION`` warning."""
+        return self._sections
+
+    def section(self, name: str) -> Section:
+        """The section ``.lib name`` ... ``.endl`` (the first one if the name is repeated);
+        ``KeyError`` if there is none. Names are compared as the dialect does."""
+        found = self._sections.get(self._index.root.fold(name))
+        if found is None:
+            names = ", ".join(f"`{part[0].name}`" for part in self._sections.values())
+            raise KeyError(
+                f"no section {name!r} in this library; "
+                + (f"its sections are {names}" if names else "it has none")
+            )
+        return found[0]
+
+    def batch(self) -> LibraryBatch:
+        """As :meth:`Netlist.batch`; :meth:`LibraryBatch.section` adds edits in a section."""
+        return LibraryBatch(self)
+
+    def _bind_sections(self) -> None:
+        sections: dict[str, tuple[Section, ...]] = {}
+        for part in self._index.sections:
+            section = Section(self, part)
+            name = part.root.fold(section.name)
+            sections[name] = (*sections.get(name, ()), section)
+        self._sections = MappingProxyType(sections)

@@ -943,2 +982,81 @@
         return self
+
+
+class Section(Document, _Operations[Library]):
+    """One ``.lib name`` ... ``.endl`` section of a :class:`Library`; get it from
+    :meth:`Library.section`.
+
+    It has the read and edit methods of a :class:`Library`, limited to the lines of the section:
+    ``scope=()`` is the section itself. Its names are looked up in the section alone. Each edit
+    returns a new **library**, in which every other section is unchanged; get the section from
+    that library again to edit further. An edit in a section whose name another one has is an
+    ``EditError``. Loading, saving, ``batch()``, ``apply()`` and ``to_strict()`` belong to the
+    library.
+    """
+
+    __slots__ = ("_library_",)
+
+    def __init__(self, library: Library, index: Index) -> None:
+        """Wrap a section of ``library``; use :meth:`Library.section` instead."""
+        self._library_ = library
+        self._source = library.source
+        self._mode = library._mode
+        self._index = index
+        self._topology = TopologyView(index)
+        span = self.item.span
+        self._diagnostics = tuple(
+            entry
+            for entry in library.diagnostics
+            if span.start <= entry.span.start and entry.span.start < span.end
+        )
+
+    @property
+    def item(self) -> LibSection:
+        """The node of the section, which ``library.directives`` replaces or removes whole."""
+        assert self._index.section is not None
+        return self._index.section
+
+    @property
+    def name(self) -> str:
+        """The name of the section, as its ``.lib`` line writes it."""
+        return self.item.name
+
+    @property
+    def text(self) -> str:
+        """The text of the section, from its ``.lib`` line to its ``.endl`` line. Spans refer to
+        the text of the library: ``slice(span)`` gives the text of one."""
+        return self.slice(self.item.span)
+
+    @property
+    def params(self) -> ParamTable[Library]:
+        """The parameters of the section by folded name; ``params.set`` upserts one."""
+        return ParamTable(super().params, self)
+
+    @property
+    def directives(self) -> DirectiveEditor[Library]:
+        """Add, replace, remove and upsert directives of the section."""
+        return DirectiveEditor(self)
+
+    def _target(self) -> Section:
+        _one_section(self)
+        return self
+
+    def _submit(self, edits: Sequence[Edit], target: UpsertTarget | None = None) -> Library:
+        return self._library_.apply(EditPlan(edits))
+
+    def __repr__(self) -> str:
+        """Show the name, dialect and size."""
+        return f"Section({self.name!r}, {self.dialect.value}, {len(self.lines)} lines)"
+
+
+def _one_section(section: Section) -> None:
+    """``EditError`` if another section of the library has the name of ``section``."""
+    same = section._library_.sections[section._index.root.fold(section.name)]
+    if len(same) > 1:
+        lines = " and ".join(str(p.source.position(p.item.span.start)[0]) for p in same)
+        raise EditError(
+            f"section `{section.name}` is defined {len(same)} times in this library (lines "
+            f"{lines}), so the section to edit is ambiguous; library.directives.remove(item) "
+            "removes one of them whole"
+        )

@@ -1006,3 +1124,3 @@

-    def _target(self) -> ReadOnlyNetlist:
+    def _target(self) -> Document:
         return self._netlist
@@ -1021 +1139,44 @@
         self._edits.extend(edits)
+
+
+class LibraryBatch(Batch[Library]):
+    """The :class:`Batch` of a :class:`Library`: its own operations edit the lines outside the
+    sections, and those of :meth:`section` one section. All are applied together."""
+
+    __slots__ = ()
+
+    def section(self, name: str) -> SectionBatch:
+        """The edit operations of the section ``name``, which add to this batch; ``KeyError`` if
+        there is no such section."""
+        return SectionBatch(self, self._netlist.section(name))
+
+
+class SectionBatch(_Operations[None]):
+    """The edit operations of one section, collected in a :class:`LibraryBatch`; get it from
+    :meth:`LibraryBatch.section`."""
+
+    __slots__ = ("_batch", "_section")
+
+    def __init__(self, batch: LibraryBatch, section: Section) -> None:
+        """Wrap a section of the library that ``batch`` was opened on."""
+        self._batch = batch
+        self._section = section
+
+    @property
+    def params(self) -> ParamTable[None]:
+        """The parameters of the section; ``params.set`` adds an upsert to the batch."""
+        return ParamTable(self._section.params, self)
+
+    @property
+    def directives(self) -> DirectiveEditor[None]:
+        """Directive operations on the section that add to the batch."""
+        return DirectiveEditor(self)
+
+    def _target(self) -> Section:
+        return self._section._target()
+
+    def _submit(self, edits: Sequence[Edit], target: UpsertTarget | None = None) -> None:
+        if target is not None:
+            key = ("section", self._section.item.span.start, *target.key)
+            target = UpsertTarget(key, target.label)
+        self._batch._submit(edits, target)
# edit/verify.py
@@ -28,4 +28,5 @@

-from netlistmod.document import TopologySignature
+from netlistmod.document import TopologySignature, TopologyView
 from netlistmod.document.document import Netlist
+from netlistmod.document.index import Index
 from netlistmod.edit.plan import Edit, EditPlan, apply_edits, end_last_line
@@ -34,2 +35,3 @@
 from netlistmod.model.nodes import (
+    LibSection,
     OpaqueBlock,
@@ -52,5 +54,6 @@
     build: Callable[[SourceText, ParseResult], _N],
+    sections: tuple[Index, ...] = (),
 ) -> _N:
     """Apply ``plan`` to ``source`` (whose parse is ``original``), verify the result and return
-    it built by ``build``."""
+    it built by ``build``. ``sections`` are those of the library that ``original`` is."""
     plan = end_last_line(source, plan)
@@ -80,2 +83,3 @@
     check_signature(baseline, netlist.signature())
+    check_sections(sections, netlist._index.sections, plan)
     check_outside(source.text, text, plan)
@@ -104,2 +108,43 @@

+def check_sections(before: tuple[Index, ...], after: tuple[Index, ...], plan: EditPlan) -> None:
+    """``TopologyViolation`` unless each section of a library that no edit covers whole is still
+    there, with its name and topology, and every other section comes whole from an edit's text.
+
+    A section is added, replaced or removed as one item, whatever it holds."""
+    found = {part.section.span.start: part for part in after if part.section is not None}
+    for part in before:
+        section = part.section
+        assert section is not None
+        if any(
+            edit.span.start <= section.span.start and section.span.end <= edit.span.end
+            for edit in plan
+        ):
+            continue
+        start = section.span.start + sum(
+            len(edit.text) - edit.span.length
+            for edit in plan
+            if edit.span.end <= section.span.start
+        )
+        kept = found.pop(start, None)
+        if kept is None or kept.section is None or kept.section.name != section.name:
+            raise TopologyViolation(
+                f"the edit breaks up section `{section.name}`; nothing was written"
+            )
+        check_signature(TopologyView(part).signature(), TopologyView(kept).signature())
+    shift = 0
+    for edit in plan.ordered():
+        start = edit.span.start + shift
+        for at, part in list(found.items()):
+            assert part.section is not None
+            if start <= at and part.section.span.end <= start + len(edit.text):
+                del found[at]
+        shift += len(edit.text) - edit.span.length
+    for part in found.values():
+        assert part.section is not None
+        raise TopologyViolation(
+            f"the edit makes section `{part.section.name}` of lines that were not one; "
+            "nothing was written"
+        )
+
+
 def check_opaque(original_text: str, original: ParseResult, plan: EditPlan) -> None:
@@ -112,2 +157,4 @@
     for node, span in _spanned(original.items):
+        if isinstance(node, LibSection):
+            _check_section_lines(original_text, node, plan)
         if not isinstance(node, OpaqueBlock | OpaqueStatement):
@@ -122,2 +169,16 @@
                     "; nothing was written"
+                )
+
+
+def _check_section_lines(original_text: str, section: LibSection, plan: EditPlan) -> None:
+    """The ``.lib`` and ``.endl`` lines of a section are never edited alone."""
+    for edit in plan:
+        whole = edit.span.start <= section.span.start and section.span.end <= edit.span.end
+        for line in (section.header_span, section.end_span):
+            if edit.span.overlaps(line) and not whole:
+                text = original_text[line.start : line.end].strip().splitlines()[0]
+                raise TopologyViolation(
+                    f"{edit.reason or 'an edit'} changes the line {text!r} of section "
+                    f"`{section.name}`; a section is added, replaced or removed whole; nothing "
+                    "was written"
                 )
```

- An edit in a section is an ordinary plan on the library: `Section._submit` calls `Library.apply`, so every check of a write runs on the whole file.
- The library's baseline signature covers the lines outside the sections. `check_sections` compares each section with itself before the edit.
- A section that an edit covers whole, and one that comes whole from an edit's text, may hold any topology: it is one item, as an `.include` is.

## 5. Tasks

[x] **T1 — The grammar, the parsers and the tree** (4.6, 4.7).
  - New `tests/grammar/test_library_sections.py`, on every dialect, strict and not: each "Library" cell of 3.1, 3.2 and 3.3, with the item types of the body, or the line, column and reason of the refusal; `name`, `name_span`, `end_name`, `header_span` and `end_span`; the body tiles the text between the two lines; LF, CRLF and no last line end; the messages never show `UNCLOSED_LIB_KW` or `LIB_BLOCK_KW`.
  - In the same file: every corpus netlist less its title and `.end`, wrapped as section `tt` between two others, has the items of the unwrapped library, with spans shifted. Skip a file that has a section itself; on LTspice skip one with an unquoted one-field `.lib`, and assert its refusal.
  - `tests/grammar/test_lib_blocks.py` must pass unchanged: the netlist parsers keep the block.
  - `tests/grammar/test_parser_cache.py`: the fakes of `_build` and `_build_relaxed` become fakes of `_build` and `_build_with(grammar, *fragments, library=)`; a library parser gets the library fragment, after the non-strict one; a netlist parser never does.
  - `tests/architecture/test_contracts.py`: import `_build_with`. `test_every_package_grammar_builds_in_strict_mode` learns the `-library` fragments: each is built with its overlay and `library=True` only, alone and after the non-strict fragment, and one without an overlay fails the test. `test_terminals_outside_strict_collision_checking_are_known`: in a library parser `UNCLOSED_LIB_KW` is added on ngspice and LTspice, and `BLOCK_TEXT` is not reached on xyce.
  - Changed: `tests/grammar/test_library_files.py::test_a_netlist_less_its_title_is_a_library_with_the_same_items`: a `lib` block of the netlist is a `LibSection` with the same span in the library (four corpus files).

[x] **T2 — The document** (4.2, 4.4, 4.8).
  - New `tests/document/test_library_sections_document.py`, on every dialect: the table of 4.2; each query of a section against the same lines as a library of their own (items, references, signature, diagnostics, over the corpus as in T1); **a name unresolved in a section is reported once, and a reference of a section is not in `library.references`** (`walk_nodes` must not enter a section's body); two sections may define the same names without a finding; the messages of 4.4 with severity, line and column; on xyce, `.PREPROCESS REPLACEGROUND TRUE` in a library or a section does not make `gnd` ground, and in a netlist it does; `NON_STRICT_SYNTAX` in a section; `repr`.
  - Changed: `tests/document/test_document_corpus.py::test_every_diagnostic_code_occurs_in_the_corpus`: `ENDL_NAME_MISMATCH` joins the excluded codes, with its reason.

[x] **T3 — `Section`, `LibraryBatch` and edits** (4.1, 4.5, 4.9).
  - `tests/test_package.py::test_public_exports_and_version`: `LibSection`, `LibraryBatch`, `Section`, `SectionBatch`.
  - New `tests/edits/test_library_section_edits.py`, on every dialect, LF and CRLF:
    - every edit operation in the middle one of three sections: the golden text, a `Library` as the result, and the text before and after the section byte-identical. A test takes the list of operations from `Section` itself, so that a new operation cannot be forgotten;
    - every placement; an empty section; `.endl` without a line end after it;
    - a batch over three sections and the lines outside; the same upsert twice in one section is refused, and in two sections is not;
    - each error of 4.5, and that the call its hint names works;
    - a section added, copied under another name (`section.text`), replaced and removed whole, with element lines in it; `apply()` that splits a section, joins two, renames one, or adds an element to one is a `TopologyViolation`;
    - a stale view; `is`; pickling; `to_strict()` on forms in two sections; `save` and `load` with a BOM.
  - `tests/edits/test_edit_properties.py` and `test_xyce_edit_properties.py`: the generated body also runs as the middle section of three.
  - Changed: `tests/edits/test_library_edits.py::test_a_section_is_replaced_or_removed_whole`: `LibSection` for `OpaqueBlock`, and the edit that cuts into a section now edits its `.lib` line.
  - `tests/test_library_typing.py`: `Section`'s edits and `params.set` give `Library`; `library.batch()` is a `LibraryBatch`, also after `with … as`; a `SectionBatch` operation gives `None`; `Batch` still means a batch on a `Netlist`.

[x] **T4 — Fixtures and round trips.** Authored, in `tests/corpus/<dialect>/library_files/`, with hashes in the manifest, whose origin also names M26:
  - `sections.lib`: a head comment; `ss`, `tt` and `ff`, each with a comment, `.param rload` (4k, 3k, 2k), a `.model` and a `.subckt load`, and a call `.lib "sections.lib" common`; then `common` with a parameter that the subcircuits use, and no line end after its `.endl common`. xyce names each `.endl`; ngspice and LTspice leave one bare;
  - `edited_sections.lib`: the golden result, written by hand, of a batch that sets `rload` in `tt` and a model parameter in all three corners;
  - `tests/roundtrip/test_library_roundtrip.py` takes both up by its glob: check that it does. `docs/provenance.md`: the row of the family.

[x] **T5 — Solver tests.** New `tests/solver/test_library_section_runs.py`, on each solver, with the netlist of section 3:
  - each row of 3.1, 3.2 and 3.3 that a discrepancy row or a spec entry cites, the stops too, with the cause in the log;
  - an unreadable line in a section that is not called;
  - `sections.lib` and `edited_sections.lib`: every corner called; and the 13 cases of 3.5, for the edited section and an unedited one.
  - xyce rows of `discrepancies.md` need `test_xyce_*` tests: add them to `tests/solver/test_xyce_library_probes.py`.
  - `tests/solver/test_library_runs.py`: the M25 row "`.end` inside the section" keeps its solver result and now says that the library refuses it.

[x] **T6 — Spec entries.** `NG-LBS-001`, `LT-LBS-001`, `XY-LBS-001` (`status: validated`): a section of a library file; the grammar rules of 4.6; references as in `NG-LBF-001`, `LT-LBF-001` and `XY-LIB-001`. Correct the notes of the three `LBF` entries, which say that a section is text. Regenerate each "Validation status" table.
  - "Lookaround terminals" of the ngspice and LTspice READMEs: rows for `UNCLOSED_LIB_KW` and for the changed `LIB_BLOCK_KW` (and `DOT_NAME` on ngspice) of the library parsers.
  - `discrepancies.md`, rows for what a solver runs and the library refuses, or the reverse:
    - all: `.end` in a section; `.endl tt foo` (ngspice, Xyce run it);
    - ngspice: nested or unclosed sections and a stray `.endl` that it runs; a section in a `.subckt`; `.lib file` outside the sections; a comment after the opening name, which it stops on and the library reads; `;`, `$` and `#` lines in a section;
    - LTspice: the last section without `.endl`; a comment after the opening name; a `#` line; an element line in a section, which it ignores;
    - ngspice, LTspice: a comment and then a lone `+` line after the opening line;
    - xyce: nested sections, a section without `.endl`, and a `.subckt` that ends outside its section, which it runs; names of the lines outside the sections, which it finds and the library does not; `.PREPROCESS REPLACEGROUND` in an included file, which it ignores (with its solver test, a control in the netlist included).

[x] **T7 — Documentation.**
  - `docs/usage/library-files.md`: rewrite "Sections", executed by the tests: read and edit one, several in a batch, the same model in every corner; how to add, copy, replace and remove one as text; what `Library` itself covers; what is refused and why; names are looked up in the section alone; a line outside the sections is read by Xyce alone; LTspice ignores elements in a section. The table "What differs from a `Netlist`" and "Limits" follow.
  - `docs/usage/errors.md`: `### \`ENDL_NAME_MISMATCH\``, and `DUPLICATE_DEFINITION` for sections. `editing.md` and `document.md`: one line each with a link. `docs/usage/README.md` if it describes the guide.
  - `docs/design/`: `document-layer.md` (`Document`, `Section`, an index for each section, the code), `edit-layer.md` (the section checks, placements, `LibraryBatch`, `SectionBatch`), `statements.md` (`LibSection` and its fields). `tests/architecture/test_design_notes.py` says what is missing.
  - `docs/architecture.md`: §6.6 and §7.1 (the opaque `.lib` block is a netlist's), §7.2, §7.3, §7.6 (sections), §7.8 (the limit), §17 (the code), §21 (strike the candidate "Library sections" as resolved). Each links decision 0044. A note at decision 0043 item 9.
  - The docstring of `Library`, and every sentence that calls the reading of a section provisional: `grep -rn "provisional\|kept as text\|keeps a section" docs src CHANGELOG.md`.
  - `docs/grammars/xyce/names.md` N2 and its text on `.PREPROCESS`: the directive acts from the netlist, not from an included file.
  - `CHANGELOG.md`, 1.3.0. Added: sections (`Library.section`, `Library.sections`, `Section`, `LibraryBatch`, `SectionBatch`, `LibSection`), `ENDL_NAME_MISMATCH`. Changed: the line on `Library` no longer says that a section is kept as text.

[x] **T8 — Verification** (section 7), and this list's log.

## 6. Exit criteria

- An edit in one section leaves every other byte of the file as it was.
- Each solver runs a netlist that calls the edited section, and one that calls an unedited section, with the expected result.
- Items, references, signatures and diagnostics of every corpus netlist, and of every library without sections, equal the parent commit's, but for the correction of 4.8.
- A netlist load builds and saves the parsers it did before, and no other.
- Only the tests named in section 5 changed. Decision 0044 closes the §21 candidate and is ready for the maintainer to accept.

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
python -m pytest --no-cov -q tests/document tests/edits tests/architecture tests/test_docs.py tests/test_usage_docs.py tests/test_corpus_manifests.py tests/test_package.py tests/test_library_typing.py
python -m pytest --no-cov -q tests/solver
python -m pre_commit run --all-files
```

The first run after a `.lark` change builds up to 12 parsers (about 55 s). LTspice under load can return an empty log: repeat such a run alone. **The coordinator runs the full suite at the end of this milestone,** with `--require-solver` for each solver.

## 8. Findings and log

- **2026-12-26, planning.** Section 3 is the output of the solvers and of the prototype.
- **2026-12-26, a name used twice.** The first probe said that LTspice and Xyce stop on it. With controls, both read every section of that name, and stop only when two of them define the same thing (3.2).
- **2026-12-26, `.PREPROCESS`.** The probe for sections showed that Xyce ignores REPLACEGROUND in any included file, so M25's reading of it in a `Library` was wrong. It is corrected here because M25 is not released.
- **Known limit.** On xyce a name that the lines outside the sections define is reported in a section as unresolved (`info`), although Xyce finds it.
- **2026-12-27, T1: the four corpus `lib` blocks.** Two of them are refused in a library, by 4.5: `structure_basic/lib_block.cir` (ngspice) holds a section in a `.subckt`, and `statements_basic/lib_block.cir` (LTspice) an unclosed `.lib models.lib`. The M25 test names them with the reason.
- **2026-12-27, T1: `.temp` in 3.3.** The xyce grammar refuses `.temp` in a section, as in a netlist, so the test expects a `TempDirective` on ngspice and LTspice only.
- **2026-12-27, T3.** `test_document_corpus`, `test_library_edits` and `test_parser_cache` changed as section 5 says. `tests/architecture/test_spec_coverage.py`, which section 5 does not name, lists the three `-library.lark` files among the grammar files of each dialect, so that the `LBS` entries are checked against them.
- **2026-12-27, T5: how ngspice stops.** A comment after the opening name, or the name on a `+` line, gives "section definition tt not found"; an unclosed or nested section ".endl not found" or "unimplemented dot command '.lib'". The tests assert the cause that each solver writes, not an unresolved parameter.
- **2026-12-27, T6: rows beyond the list.** LTspice reads `.lib` with the name on a `+` line, which the library refuses; it has a row.
- **2026-12-27, the parent commit.** 13972 netlist loads of the corpus and of mutated texts (items, references, signature, diagnostics, errors up to the list of expected terminals) equal those of 2fbfde0. Of the library loads without sections none that loads on both differs, and none loads now that did not. 82 that loaded are refused: each mutated to hold an `.endl` or a `.lib` with one field (4.5). Error messages of libraries differ where they name what closes no section.
- **2026-12-27, review: LTspice after a section.** An unquoted one-field `.lib` after a closed section, with no `.endl` after it, was read as a file statement. LTspice reads it as the start of a section, so an edit of the lines after it changed a corner. It is now refused in a file that has a section. A quoted one opens no section on LTspice, and before or between sections an unquoted one stops it.
- **2026-12-27, review: the order on Xyce.** A definition outside the sections can win over a section's parameter, so an edit of the section had no effect. Such an edit is refused (decision 0044 item 12). A second model or subcircuit of one name stops Xyce, so it needs no rule.
- **2026-12-27, review: a glued comment sign** is part of the name on the opening line for ngspice and LTspice, and is refused. On the closing line both run it; the library reads it, except `$` on LTspice, which needs a space on both sides.
- **2026-12-27, review: T6.** The xyce rows of `discrepancies.md` had not been written, although T6 was ticked. They are there now.
