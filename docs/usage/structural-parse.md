# Parsing structural source

This guide describes ngspice; [LTspice](#ltspice) differs as noted at the end. The structural
parser uses a strict Lark grammar. Select the dialect explicitly and pass a `SourceText` so spans
refer to the decoded input:

```python
>>> from netlistmod import Dialect, ParseError, SourceText, parse
>>> source = SourceText("Amplifier\n.title Small signal\n.op\n.end\n")
>>> result = parse(source, Dialect.NGSPICE)
>>> for item in result.items:
...     print(type(item).__name__, repr(source.text[item.span.start : item.span.end]))
Title 'Amplifier\n'
TitleDirective '.title Small signal\n'
OpDirective '.op\n'
End '.end\n'

```

The result is an immutable sequence of typed nodes: `Title`, `TitleDirective`,
`BlankLine`, `CommentLine`, `UnknownDirective`, `OpaqueStatement`
(`.include`/`.lib`), `OpaqueBlock` (`.control`, nested `.if` or a `.lib` block), and
`End`, plus the element nodes ([the element guide](./elements.md)) and the statement and
directive nodes (`ParamStatement`, `ModelStatement`, `SubcktDefinition`, `GlobalDirective`,
`TranDirective`, `AcDirective`, `DcDirective`, `OpDirective`, `OptionsDirective`,
`TempDirective`, `IcDirective`, `NodesetDirective`, `SaveDirective`, `MeasureDirective`, and
LTspice's `StepDirective`; see [the statement guide](./statements.md)).
Every node has a character-offset `Span`; together, the spans tile the source.
The first physical line of a netlist is always a title; a [library file](./library-files.md), loaded
with `Library`, has none. Later `.title` lines are represented
as `TitleDirective`.

The netlist must be non-empty and end with `.end`. A final newline after
`.end` is optional; only blank lines may follow it. `parse("")` and a missing
`.end` raise `ParseError`. A comment or directive after `.end` is rejected.

```python
>>> try:
...     parse(SourceText("Amplifier\n.op\n"), Dialect.NGSPICE)
... except ParseError as error:
...     print(error.line, error.column)
2 5

```

A `+` line continues the statement before it, also across blank lines and comment
lines (`*` on ngspice; `*` and `;` on LTspice; [decision 0042](../decisions/0042-comments-between-continuation-lines.md)).
The comments are part of the statement and are listed in its `trailing_comments`. A split inside a
field (around `=`, inside parentheses) across such lines is refused. A `+` line after a title, `.end`,
`.include` or `.lib` (the last two cannot be continued) is an error, also with comment lines between. A line that
ends in `\\` (with nothing after the backslashes) also continues a statement;
the next line must start with statement text.

Dot-commands that are not typed are preserved without interpretation. `.control`,
conditional blocks, `.include`, and `.lib` are opaque; the parser does not
read referenced files. A one-field `.lib name` followed by `.endl` is an opaque
definition block. Element lines are described in [the element guide](./elements.md).
The ngspice digital U, LTspice's `.machine` and the excluded Xyce Y types raise
`UnsupportedConstruct`; malformed structural input raises `ParseError` with a source position
and excerpt. The LTspice and xyce dialects are described below and in their grammar documents
([LTspice](../grammars/ltspice/README.md), [xyce](../grammars/xyce/README.md)).

The parser intentionally follows the manual's strict structure rather than
ngspice's lenient behavior. For example, it rejects missing `.end`, content
after `.end`, and standalone `//` lines, also between a statement and its `+` line. Solver observations are documented in
[`discrepancies.md`](../grammars/ngspice/discrepancies.md).

End-of-line comments start at `;`, `$` or `//` after a command, with or without
a space before the marker, and run to the end of the line. Every line of a
continued statement may end in one. Statement nodes list the comment spans in
`trailing_comments`; `raw` ends at the last non-comment text. Quote a path
that contains `//`: `.include a//b` includes `a`, while `.include "a//b"` keeps
the whole path.

On ngspice and LTspice, comment and blank lines may stand between a statement and its `+` line. A
gap is read where a blank or a `+` line could separate two fields, and after a comma between
parameters, source values, options or saved vectors. It is refused, with a `ParseError`, inside a
field (around `=`, inside `v(…)` or `%vd(…)`), between a few keywords and their values (`PWL
REPEAT FOR` and its count), and after a comma between nodes, POLY controls or coefficients, the
values of `tc=`, or ngspice's `.subckt` parameters.

## LTspice

The rules differ in these ways; see [decision 0009](../decisions/0009-ltspice-dialect.md) and the [LTspice grammar documents](../grammars/ltspice/README.md).

- `.end` is required here too, although LTspice lets it be omitted. This is deliberate.
- `*` and `;` start a comment line, and `;` an end-of-line comment. `$` does so only with a space on both sides, and `//` is not a comment.
- There is no `\\` continuation, and `.control` and `.if` are a `ParseError`.
- A comma right after the subcircuit's name on an X line, right after `.param`, or right after a `.model`'s type is a `ParseError`, since LTspice stops on it or, after `ako:`, ignores the parameters.
- Dot-commands are a closed list, so a misspelling fails at load.

```python
>>> result = parse(SourceText("Amplifier\n.op ; bias\n.end\n"), Dialect.LTSPICE)
>>> [type(item).__name__ for item in result.items]
['Title', 'OpDirective', 'End']
>>> try:
...     parse(SourceText("Amplifier\n.tarn 1m\n.end\n"), Dialect.LTSPICE)
... except ParseError as error:
...     print(error.line, error.column)
2 1

```

## Xyce

The rules differ in these ways; see [decision 0027](../decisions/0027-xyce-structure-names-and-values.md), [decision 0028](../decisions/0028-xyce-directives.md) and the [xyce grammar documents](../grammars/xyce/README.md).

- The first line is the title, whatever it holds, even when it is blank. `.END` is required.
- `*` and `;` start a comment line, and `;` an end-of-line comment. `$` and `//` are not comments; the error says to use `;`.
- A line that begins with blanks is a comment to Xyce, even an element line or a dot-command, so it is an `IndentedLine` with an `INDENTED_LINE_IGNORED` warning. Inside a continued statement, such a line is one of the statement's trailing comments, and its span is in `ParseResult.indented_comments`.
- A `+` line continues the statement across blank, comment and indented lines; a `+` line right after the title is a `ParseError`. There is no `\\` continuation.
- Dot-commands are a closed list: the reference's untyped commands are an `UnknownDirective`, and any other, `.control` and `.if` among them, is a `ParseError`. In a subcircuit body, of the directives only `.IC`, `.DCVOLT`, `.NODESET` and `.PREPROCESS` may stand.
- `.INC`/`.INCLUDE` and `.LIB` calls are opaque, and a one-field `.LIB name` opens a definition block that `.ENDL name` closes.
- There is no RKM notation: `rkm=True` is a `ValueError`.

```python
>>> result = parse(SourceText("Amplifier\n.op ; bias\n  R1 a 0 1k\n.END\n"), Dialect.XYCE)
>>> [type(item).__name__ for item in result.items]
['Title', 'OpDirective', 'IndentedLine', 'End']
>>> result = parse(SourceText("t\nR1 a 0\n  indented\n+ 1k\n.end\n"), Dialect.XYCE)
>>> [type(item).__name__ for item in result.items], len(result.indented_comments)
(['Title', 'Resistor', 'End'], 1)

```
