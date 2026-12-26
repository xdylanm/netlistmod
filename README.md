# netlistmod

`netlistmod` is a source-preserving SPICE netlist editing library. Its goal is
to make permitted value and directive edits while preserving the original text
and circuit topology.

## Supported dialects

The caller always selects the dialect; there is no default and no detection.

| Dialect | `Dialect` | Input | Elements | Reference | Validated on |
|---|---|---|---|---|---|
| ngspice | `NGSPICE` | `.cir`, `.sp`, `.net`, KiCad exports | R, C, L, K, V, I, D, X, Q, M, J, Z, E, F, G, H, S, W, B, T, O, U (URC), Y, P, A (code models) and N (OSDI), with the expression, TABLE, POLY, FREQ and gate forms | [ngspice manual](https://github.com/xdylanm/netlistmod/blob/main/docs/references.md) | ngspice 47 |
| LTspice | `LTSPICE` | `.net`, `.cir` (an `.asc` schematic is [exported first](https://github.com/xdylanm/netlistmod/blob/main/docs/usage/ltspice-export.md)) | R, C, L, K, V, I, D, X, Q, M, J, Z, E, F, G, H, S, W, B, T, O, U, A (special functions), `@` and `&`, with the expression, `table=`, POLY and `Laplace=` forms | [ltspice-reference](https://github.com/xdylanm/netlistmod/blob/main/docs/references.md) | LTspice 26.1.1, Windows |
| Xyce | `XYCE` | `.cir` netlists for Xyce | R, C, L, K, V, I, D, X, P (port), Q, M, J, Z, E, F, G, H, B, S, W, T, O, U (digital) and the Y devices YTRANSLINE, YDELAY, YLIN, YACC and YMEMRISTOR, with the expression, TABLE, POLY, PAT and PWL forms | [Xyce Reference Guide and Users' Guide 7.10](https://github.com/xdylanm/netlistmod/blob/main/docs/references.md) | XyceNF 7.10.0, Windows |

Where a solver and the library differ, the file is `docs/grammars/<dialect>/discrepancies.md`. Every
device letter is supported. These raise `UnsupportedConstruct`: the ngspice digital U (a U line that
is not a URC line), whose libraries need PSpice compatibility mode, and LTspice's `.machine`
([decision 0020](https://github.com/xdylanm/netlistmod/blob/main/docs/decisions/0020-special-and-mixed-signal-devices.md)),
and the 58 Y types that Xyce has and the library does not read, such as `YPDE` and the deprecated
digital types ([decision 0034](https://github.com/xdylanm/netlistmod/blob/main/docs/decisions/0034-xyce-digital-devices-and-exclusions.md)).
What the xyce dialect reads, and where it is stricter than Xyce, is in the
[xyce grammar notes](https://github.com/xdylanm/netlistmod/blob/main/docs/grammars/xyce/README.md).

## Quick start

```bash
pip install netlistmod
```

The first use of each dialect builds its parser, which takes a few seconds (about 7 s for ngspice);
netlistmod saves it and later processes load it in a fraction of a second. To build all the parsers
right after installing instead:

```bash
python -c "from netlistmod import Dialect, Netlist; [Netlist.from_text('warm-up\nR1 a 0 {r}\n.end\n', dialect=d).references for d in Dialect]"
```

See [the parser cache](https://github.com/xdylanm/netlistmod/blob/main/docs/usage/README.md#the-parser-cache) for where the parsers are saved and how to turn the cache off.

To work on the library itself, clone it and run `uv sync`.

```python
>>> from pathlib import Path
>>> from tempfile import TemporaryDirectory
>>> from netlistmod import Dialect, Netlist
>>> folder = TemporaryDirectory()
>>> path = Path(folder.name) / "divider.cir"
>>> _ = path.write_bytes(b"divider\nV1 in 0 DC 3\nR1 in out 1k ; top\nR2 out 0 1k\n.op\n.end\n")

>>> netlist = Netlist.load(path, dialect=Dialect.NGSPICE)
>>> edited = netlist.set_value("R2", "3k").directives.set(".tran 1u 5u")
>>> edited.save()
>>> print(path.read_text(), end="")
divider
V1 in 0 DC 3
R1 in out 1k ; top
R2 out 0 3k
.op
.tran 1u 5u
.end
>>> folder.cleanup()

```

Every edit returns a new netlist that has been re-parsed and checked against the topology of the original. `save()` changes only the edited text: comments, spacing, line endings and encoding stay as they were. For the whole cycle with a solver, see [edit_and_simulate.py](https://github.com/xdylanm/netlistmod/blob/main/docs/usage/examples/edit_and_simulate.py).

Import everything from `netlistmod` (`netlistmod.__all__` is the public API); its submodules are internal.

## What it does and does not do

- **Reads** titles, comments, every device letter of the three dialects, `.param`, `.model`, `.subckt`, `.global`, the analysis, option and output directives, LTspice's `.step`, and Xyce's `.STEP`, `.FUNC`, `.PRINT` and `.DATA`, into typed nodes with exact source spans. It answers queries about lines, references, nets and connections.
- **Edits** values, formulas and behavioural expressions (`set_value`, `set_formula`, `set_expression`, `remove_value`); instance and model parameters (`set_param`, `set_instance_param`, `set_model_param`, `remove_param`, `remove_model_param`); an element's model (`set_model`, `remove_model`); a source's DC and AC values and its function (`set_dc`, `set_ac`, `set_stimulus`, `set_stimulus_arg`, `remove_stimulus`); a coupling (`set_coupling`), a table (`set_table`), POLY coefficients (`set_poly_coefficients`) and a switch's state (`set_switch_state`); `.param` lines (`params`, `remove_param_statement`), `.model` lines (`add_model_statement`, `remove_model_statement`) and directives (`directives`); and adds an `.include` (`add_include`).
- **Preserves** other ngspice dot-commands verbatim. On ngspice, `.control`, `.if`, `.include` and `.lib` are opaque: their contents are not read. On LTspice and Xyce, `.include` and `.lib` are opaque, and the dot-commands are a closed list: any other, `.control` and `.if` among them, is a `ParseError`.
- **Reads strictly** unless asked otherwise: `strict=False` also reads a netlist without `.end` and source functions without parentheses ([non-strict mode](docs/usage/non-strict.md)).
- **Loads library files** (models and subcircuits without a title or `.end`) with `Library` ([library files](docs/usage/library-files.md)).
- **Never** changes topology (elements, nodes, subcircuit ports), evaluates a value, or launches a solver.
- **Refuses loudly.** A line outside the grammar is an error, not a guess. A construct the library does not read (the ngspice digital U, LTspice `.machine`, the excluded Xyce Y types) raises `UnsupportedConstruct`.

## Status

The library is feature complete for v1: every device letter of ngspice and LTspice is supported, and both dialects are validated on their solvers. The xyce dialect, added since, supports every Xyce letter but the excluded Y types and is validated on XyceNF 7.10.0. The current release is `1.2.0`; from `1.0.0` the project follows SemVer. The public API is the names in `netlistmod.__all__`; what SemVer covers and how a name is deprecated are in [compatibility and versioning](https://github.com/xdylanm/netlistmod/blob/main/docs/architecture.md#18-compatibility-and-versioning).

Supported platforms are Linux and Windows, with Python 3.13 or newer. LTspice and Xyce validation runs on Windows. macOS is not tested.

- **Guides:** [usage](https://github.com/xdylanm/netlistmod/blob/main/docs/usage/README.md), including the [error reference](https://github.com/xdylanm/netlistmod/blob/main/docs/usage/errors.md).
- **Design:** [architecture](https://github.com/xdylanm/netlistmod/blob/main/docs/architecture.md) and the [decision records](https://github.com/xdylanm/netlistmod/blob/main/docs/decisions/README.md).
- **Development:** [testing](https://github.com/xdylanm/netlistmod/blob/main/docs/testing.md), [changelog](https://github.com/xdylanm/netlistmod/blob/main/CHANGELOG.md).
