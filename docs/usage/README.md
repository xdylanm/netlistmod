# Usage guides

The examples in these guides are executed by the test suite. Each guide says which dialect it covers; most describe ngspice and end with what differs on LTspice and on Xyce.

Import every name from `netlistmod` (`from netlistmod import Dialect, Netlist`): `netlistmod.__all__` is
the public API, and its submodules (`netlistmod.document`, `netlistmod.edit`, `netlistmod.model`, …) are
internal.

| Guide | Covers |
|---|---|
| [Parsing structural source](./structural-parse.md) | Titles, comments, continuations and opaque items |
| [Parsing element lines](./elements.md) | Every device letter of the three dialects: R, C, L, K, V, I, D and X; the transistors Q, M, J and Z; the dependent sources and switches E, F, G, H, S and W; B; the transmission lines T, O, U, Y and P; A, N, `@` and `&`; and Xyce's port P, digital U and Y devices |
| [Parsing statements and directives](./statements.md) | `.param`, `.model`, `.subckt` and the directives |
| [Reading a netlist](./document.md) | Lines, references, nets and diagnostics |
| [Editing a netlist](./editing.md) | Every edit, verification and `save()` |
| [Library files](./library-files.md) | `Library`: a file that a netlist includes, its sections, diagnostics and limits |
| [Non-strict mode](./non-strict.md) | `strict=False`: what it reads besides the grammar, and `to_strict()` |
| [Errors and diagnostics](./errors.md) | Each exception and diagnostic code, and what to do |
| [Exporting from LTspice](./ltspice-export.md) | From an `.asc` schematic to a netlist, and batch runs |

Examples you can run:

- [read_only_demo.py](./examples/read_only_demo.py): load a netlist and print its elements, nets, connections, references, diagnostics and topology signature. Without a path it loads a netlist from a clone of the repository: a KiCad export, or on xyce an xyce corpus file. It takes `--dialect` and `--rkm`, and `--help` describes them.
- [edit_and_simulate.py](./examples/edit_and_simulate.py): load, edit, save and run `.op` in ngspice, LTspice or Xyce, on a built-in divider or your own netlist, and print a net's voltage. It takes `--dialect`, `--edit-value`, `--probe` and `--rkm`.

See [the architecture](../architecture.md) for the design and its constraints.

## The parser cache

netlistmod builds a dialect's parser the first time it is used, and saves it. The first use of each
dialect after an install or upgrade is therefore slow: about 7 s for ngspice and 3 s each for LTspice
and Xyce. Later processes load the saved parser in 0.1–0.3 s, until the grammar, Lark or the Python
version changes. The first `strict=False` parse of a dialect builds a second parser, saved the same
way.

To pay that cost at install time instead of on first use, parse a small netlist in every dialect
right after `pip install` (or in a Dockerfile, a CI setup step or an environment's post-install
hook):

```bash
python -c "from netlistmod import Dialect, Netlist; [Netlist.from_text('warm-up\nR1 a 0 {r}\n.end\n', dialect=d).references for d in Dialect]"
```

This takes about 15 s and builds the parsers of the three dialects and of their formulas. Run it as
the user, and with the same `NETLISTMOD_CACHE_DIR`, that will use netlistmod: the parsers are saved
per user. Run it again after upgrading netlistmod, Lark or Python.

The parsers are saved in `%LOCALAPPDATA%\netlistmod\Cache` on Windows,
`~/Library/Caches/netlistmod` on macOS and `~/.cache/netlistmod` (or `$XDG_CACHE_HOME/netlistmod`)
elsewhere, about 1–2 MB for each dialect. Set `NETLISTMOD_CACHE_DIR` to use another folder, or to
an empty value to turn the cache off. A folder that cannot be written only means that each process
builds its parsers ([decision 0039](../decisions/0039-per-user-parser-cache.md)).

## Related tools

netlistmod edits a netlist in its own dialect and does not translate between dialects. These third-party tools may help with tasks outside its scope. They are listed for reference only: netlistmod does not use or test them, so check each tool's documentation and licence yourself.

| Tool | What it does |
|---|---|
| [XDM](https://github.com/Xyce/XDM) (Sandia) | Converts PSpice and HSPICE netlists into Xyce's format |
