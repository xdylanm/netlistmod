# Library files

A library file is a file that a netlist reads with `.include` or `.lib`: models, subcircuits and
parameters, with no title line and often no `.end`. Load it with `Library`, not `Netlist`
([decision 0043](../decisions/0043-library-files.md)). The examples use ngspice; what differs on
LTspice and Xyce is said where it does. They are executed by the test suite.

## Load, edit and save

```python
>>> from pathlib import Path
>>> from tempfile import TemporaryDirectory
>>> from netlistmod import Dialect, EditError, Library, Netlist, ParseError, Placement
>>> folder = TemporaryDirectory()
>>> path = Path(folder.name) / "parts.lib"
>>> _ = path.write_text(
...     "* parts\n"
...     ".param rload=3k\n"
...     ".subckt load a b\n"
...     "R1 a b {rload}\n"
...     ".ends load\n",
...     newline="\n",
... )
>>> library = Library.load(path, dialect=Dialect.NGSPICE)
>>> edited = library.params.set("rload", "1k").add_model_statement("dm", "D", {"is": "1e-14"})
>>> print(edited.text, end="")
* parts
.param rload=1k
.subckt load a b
R1 a b {rload}
.ends load
.model dm D(is=1e-14)
>>> edited.save()
>>> Library.load(path, dialect=Dialect.NGSPICE).text == edited.text
True
>>> folder.cleanup()

```

`Library` has every property and method of `Netlist`, with the same arguments: `lines`,
`elements`, `references`, `diagnostics`, the [edits](./editing.md), `batch()`, `apply()`,
`to_strict()` and `save()`. Each edit returns a new `Library`. It is not a subclass of `Netlist`,
nor `Netlist` of it, so a type checker tells the two apart. `parse()` reads netlists only.

## Why the caller says which it is

The first line of a netlist is its title, whatever it holds: `.param rload=3k` there defines
nothing. The first line of a file that is included is an ordinary line. The text alone cannot say
which a file is, so nothing is detected: `Netlist` reads a title, `Library` does not.

A library is otherwise what a netlist holds, with these rules:

- No title. Line 1 is a statement, a comment or blank, where a comment is one the dialect reads in a
  netlist: `*` on all three, also `;` on LTspice and Xyce. ngspice runs an included file with `;`,
  `$` or `//` comment lines, which the library refuses.
- `.end` may be missing; where it is there, only blank lines may follow it. The last line may lack
  its line end, and an empty file is a library.
- `.title` is read as a directive. Xyce does not know it: see below.

## What differs from a `Netlist`

| Member | On a `Library` |
|---|---|
| `Placement.AFTER_TITLE`, also the default of `add_include` | the start of the file, before any comment |
| `Placement.AFTER_LAST_PARAM` without a `.param` | the start of the file |
| `Placement.BEFORE_END` without `.end` | the end of the file; a last line without a line end gets one |
| `to_strict()` | rewrites the forms of the lines; adds no `.end` |
| `directives` | kept: an analysis in an included file runs on all three solvers |
| `section()`, `sections`, `batch().section()` | only a `Library` has [sections](#sections) |
| `set_model` to a model that is not defined | `EditError` as on a netlist; `allow_external=True` sets it |

```python
>>> library = Library.from_text("* parts\n.op\n", dialect=Dialect.NGSPICE)
>>> print(library.add_include("models.lib").text, end="")
.include "models.lib"
* parts
.op

```

## Diagnostics

The netlist that includes a library may define what it does not. So a name looked up through the
top level of a library and not found is `info` (on a netlist, a warning):

```python
>>> library = Library.from_text(".subckt s a b\nR1 a b {p}\n.ends\n", dialect=Dialect.NGSPICE)
>>> [(d.code.value, d.severity) for d in library.diagnostics]
[('UNRESOLVED_PARAM', 'info')]

```

An element or a node that a subcircuit's body names and only the body can hold is a warning, as in
a netlist. A check that needs an analysis is not made in a library without one.

Two codes are about libraries:

- [`TITLE_LOOKS_LIKE_STATEMENT`](./errors.md#title_looks_like_statement), on a netlist whose line 1
  starts with a dot-command.
- [`TITLE_IGNORED`](./errors.md#title_ignored), on `.title` in a library on Xyce.

## The wrong choice

A library loaded as a netlist is refused when it has no `.end`, and the message names `Library`:

```python
>>> try:
...     Netlist.from_text("* parts\n.param rload=3k\n", dialect=Dialect.NGSPICE)
... except ParseError as error:
...     print(error.reason)
the netlist must end with `.end`, which is missing; strict=False reads it without, and Library loads a library file

```

With an `.end`, or with `strict=False`, it loads, and line 1 is the title. A line 1 that is a
dot-command is reported:

```python
>>> netlist = Netlist.from_text(".param rload=3k\n.end\n", dialect=Dialect.NGSPICE)
>>> [d.code.value for d in netlist.diagnostics]
['TITLE_LOOKS_LIKE_STATEMENT']

```

A netlist loaded as a library is usually refused at its title, with a hint that names `Netlist`:

```python
>>> try:
...     Library.from_text("My divider\nR1 a 0 1k\n.end\n", dialect=Dialect.NGSPICE)
... except ParseError as error:
...     print(error.line, error.reason)
1 this line ends too early. A library file has no title line: load a netlist with Netlist

```

But a title that happens to read as a statement loads: `Demo of a thing` is a diode, `Demo`,
between the nodes `of` and `a`, with the model `thing`. A netlist whose title is a comment or blank
loads too, if it has nothing else a library refuses.

## Non-strict mode

A library without `.end` is the strict form, so it needs no `strict=False`, gets no
`NON_STRICT_SYNTAX`, and `to_strict()` adds no `.end`. `strict=False` still reads the other forms
of [non-strict mode](./non-strict.md), such as a source function without parentheses.

## Sections

A file may hold sections, `.lib name` … `.endl [name]`, often one for each process corner. A
netlist reads one with `.lib "file" name`. A `Library` reads the lines of each section as it reads
the lines outside them ([decision 0044](../decisions/0044-library-sections.md)). A `Netlist` still
keeps such a block as text.

`library.section(name)` returns a `Section`: a view with the reading and editing members of a
netlist, limited to that section. Names fold case. `library.sections` maps each folded name to its
sections.

```python
>>> corners = Library.from_text(
...     "* corners\n"
...     ".lib ss\n"
...     ".param rload=4k\n"
...     ".model dm D(is=1e-14)\n"
...     ".endl ss\n"
...     ".lib tt\n"
...     ".param rload=3k\n"
...     ".model dm D(is=1e-14)\n"
...     ".endl tt\n",
...     dialect=Dialect.NGSPICE,
... )
>>> list(corners.sections)
['ss', 'tt']
>>> corners.section("SS").params["rload"][0].value.text
'4k'
>>> edited = corners.section("ss").params.set("rload", "5k")
>>> type(edited).__name__
'Library'
>>> print(edited.section("ss").text, end="")
.lib ss
.param rload=5k
.model dm D(is=1e-14)
.endl ss
>>> edited.section("tt").text == corners.section("tt").text
True

```

An edit of a section returns a new `Library`, and changes no byte of the other sections. Ask the
new library for the section again to edit it again. `scope=` is relative to the section: `()` is
the section itself, `("load",)` a subcircuit in it.

A batch edits several sections in one step. This gives every corner the same model parameter:

```python
>>> with corners.batch() as batch:
...     for name in ("ss", "tt"):
...         batch.section(name).set_model_param("dm", "n", "1.1")
>>> models = [batch.result.section(name).models["dm"][0] for name in ("ss", "tt")]
>>> [p.value.text for model in models for p in model.params if p.name == "n"]
['1.1', '1.1']

```

A section is added, replaced or removed whole, as text, with `library.directives`. There is no
operation to rename or copy one.

```python
>>> lines = corners.section("tt").text.replace(".lib tt", ".lib ff").replace(".endl tt", ".endl ff")
>>> added = corners.directives.add(lines.splitlines())
>>> list(added.sections)
['ss', 'tt', 'ff']
>>> replaced = added.directives.replace(added.section("ff").item, [".lib ff", ".endl ff"])
>>> list(replaced.directives.remove(replaced.section("ff").item).sections)
['ss', 'tt']

```

Every other member of `Library` is about the lines outside the sections, except those of the file:
`text`, `lines`, `diagnostics`, `save`, `apply` and `to_strict`. So `library.params` does not list
a section's parameters, and `library.params.set` of a name that only sections define is refused:

```python
>>> try:
...     corners.params.set("rload", "1k")
... except EditError as error:
...     print(str(error).split("; ")[0])
params.set: `rload` is not defined at the top level (outside the sections), but in section `ss`, section `tt`

```

Do not add statements at the top level of a file that has sections. When a netlist calls a
section, ngspice and LTspice do not read the lines outside the sections; Xyce reads them.

On Xyce a `.param` outside the sections and before a section wins over that section's `.param` of
the same name, and over its `.global_param` also one after it, as does a `.global_param` before
it. So an edit that adds or changes such a parameter in the section would have no effect, and is
an `EditError`; `library.params.set` sets the one that Xyce reads.

What to know about sections:

- Names are looked up in the section alone. A name that it does not define is `info`, since the
  netlist, or another section that is called, may define it. On Xyce this holds too for a name of
  the lines outside the sections, which Xyce finds.
- A name used twice is a `DUPLICATE_DEFINITION` warning. `section(name)` gives the first, and an
  edit in either is refused.
- LTspice ignores an element line in a section. The library reads it.
- Refused: a section in a section or in a subcircuit, a `.subckt` that a section does not close,
  an `.endl` that closes nothing, a section without `.endl`, `.end` in a section, and `;` or `$`
  right after the name on the `.lib` line, which ngspice and LTspice read as part of the name. A
  statement that the grammar does not read refuses the whole file, in a section as outside it.
- On LTspice a `.lib` with one unquoted field and no `.endl` after it names a file, as in a
  netlist, in a file that has no section. In a file that has one, LTspice reads it as the start of
  a section, so it is refused: write the file name in quotes.
- `.lib "file" name` in a section is not opened.

## Limits

- Text other than blank lines after `.end` is refused. ngspice reads statements there; LTspice and
  Xyce do not.
- A byte order mark is kept. Xyce stops on an included file that starts with one.
- LTspice stops on an included file whose last line is `.tran` with no line end. The library reads
  it, and keeps the file as it is.
- The netlist that includes a library is not read. Its `.global` nodes and, on Xyce, its
  `.PREPROCESS` lines are not seen.
- A file that starts with a `+` line is refused. ngspice joins it to the last statement of the
  including netlist.
