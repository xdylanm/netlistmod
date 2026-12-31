# Testing and local development

## Environment

Use Python 3.13 or newer and [uv](https://docs.astral.sh/uv/). From the
repository root:

```powershell
uv sync
Copy-Item .env.example .env
```

Edit `.env` to set `NGSPICE_EXE`, `LTSPICE_EXE` and `XYCE_EXE` to local executable paths.
Quote values that contain special characters; forward slashes work in Windows
paths and avoid dotenv backslash escaping. `.env` is ignored by Git and is not
needed when a solver is available on `PATH` or in a standard install location.
Never put credentials in this file. `OPENJELLYBEAN_LIB`, optional, is the path of
openjellybean's `jellybean.lib`: corpus files whose manifest names it under
`solver.external` include it, and their solver runs skip with the variable's name when it is
unset (decision 0014 item 10).

The project's `uv` and dev tools are in `.venv` and may not be on `PATH`. In that case start from
the venv's interpreter (`.venv/bin/python` on Linux), and read each `uv run` below this way:

```powershell
.venv\Scripts\python.exe -m uv run --env-file .env python -m pytest
```

Run checks through uv so `.env` is loaded consistently:

```powershell
uv run --env-file .env python -m pytest
uv run --env-file .env python -m ruff check
uv run --env-file .env python -m ruff format --check
uv run --env-file .env python -m mypy --strict
uv run --env-file .env python -m pre_commit run --all-files
```

Use `python -m <tool>` (the signed interpreter) instead of the bare tool
executables; on Windows with Smart App Control the unsigned shims can be blocked
(see the note at the end of this document).

`pytest` enforces the project's 98% coverage floor (`fail_under` in `pyproject.toml`).

## Continuous integration

`.github/workflows/ci.yml` runs on every pull request and on pushes to `main`
([decision 0011](decisions/0011-ci-and-release-scope.md)):

| Job | Runs on | What it does |
|---|---|---|
| Lint and types | Ubuntu, Python 3.13 | `ruff check`, `ruff format --check`, `mypy`, `mypy --strict` on the named tests below and on `docs/usage/examples`, `lint-imports`, `pre-commit run --all-files` |
| Test | Ubuntu and Windows, Python 3.13 and 3.14 | The whole suite with the 98% coverage gate, including strict grammar builds, spec coverage and link checks |

The named test command, which runs locally too:

```powershell
uv run --env-file .env python -m mypy --strict tests/support tests/solver tests/conftest.py tests/test_ngspice_raw_reader.py tests/test_ltspice_raw_reader.py tests/test_xyce_raw_reader.py tests/test_corpus_manifests.py tests/test_usage_docs.py tests/test_docs.py tests/test_library_typing.py
uv run --env-file .env python -m mypy --strict docs/usage/examples
```

Before a push, run the checks of the lint job exactly as `ci.yml` has them, the named tests included:
`mypy` alone does not check those. `lint-imports` has no `python -m` form; `tests/architecture`
checks the same contract.

pytest treats warnings as errors (`filterwarnings` in `pyproject.toml`; [decision 0024](decisions/0024-the-1-0-public-api.md) item 4).

**CI does not replace the local run.** It installs no solver, so the solver tests skip and no
solver behaviour is checked. Each milestone also runs the full suite locally with
`--require-solver ngspice --require-solver ltspice`, and the xyce suite with
`--require-solver xyce`. macOS is not tested.

CI runs Hypothesis with `--hypothesis-profile=ci`, which is derandomized, so a pull request fails
only on examples that its change affects. Local runs stay random. If CI fails where a local run
passes, look first at the platform and Python version in the job's name; the session header shows
which solvers were found, and in CI both should say `not found`.

## LTspice and the foreground window

LTspice is a GUI program and takes the foreground window on every run, even with `-b`, so a suite
of a thousand runs would keep pulling focus from what you are doing. `run_ltspice` therefore starts
it on a hidden Windows desktop (`run_on_hidden_desktop`). A dialog LTspice opens there, such as a
first-run prompt, cannot be seen, and the run ends in `subprocess.TimeoutExpired`. If that happens,
start LTspice once by hand. ngspice has no window and runs as usual.

## Test tiers

Tests follow architecture §10:

| Tier | Purpose |
|---|---|
| T1 | Unit tests for values, spans, and transformation behavior. |
| T2 | Grammar conformance against construct specifications. |
| T3 | Byte-exact round-trip tests, including line endings and encoding. |
| T4 | Golden-diff tests for edits. |
| T5 | Hypothesis property tests for invariants. |
| T6 | Negative tests for malformed input and forbidden operations. |
| T7 | Architecture contracts: source boundaries, layering, strict grammars, and licensing. |
| T8 | Optional local simulator validation. |
| T9 | Differential testing against spicelib: optional, dev-only, not done in v1 (§12). |

Outside the tiers, the suite also runs the usage guides' examples and checks spec coverage and relative Markdown links.

Corpus fixtures live under `tests/corpus/<dialect>/<family>/`. Each family has a
manifest with provenance and SHA-256 hashes; tests detect missing manifests or
any byte changes. Golden outputs are also byte-sensitive. Do not normalize
their whitespace or line endings.

Source-layer tests are in `tests/test_source.py`, `tests/test_errors.py`,
`tests/test_dialects.py`, and `tests/roundtrip/`. The byte-exact cases are
defined inline in Python so editors and Git cannot normalize their BOMs, NULs,
or line endings. They cover UTF-8/UTF-16 BOMs, CRLF and mixed endings, lone CR,
Windows-1252 `µ`, undefined Windows-1252 bytes, and filesystem write/read
round-trips. The corpus round-trip test covers every file under `tests/corpus/`.

The ngspice structural parser is tested in
`tests/grammar/ngspice/test_structure.py`; exact-byte, item-span, and negative
position checks are in `tests/roundtrip/test_ngspice_structure.py`. Positive
and negative source fixtures are in
`tests/corpus/ngspice/structure_basic/` and
`tests/corpus/ngspice/structure_rejects/`, each with provenance and SHA-256
hashes in `manifest.json`. The negative manifest also records expected error
lines and columns.

Element lines (M3) are tested in `tests/grammar/ngspice/test_elements.py`,
`test_numbers.py` and the generator oracle `test_element_oracle.py`. The
`elements_basic` (accept) and `elements_rejects` (one malformed or unsupported
line per file; the manifest records line, column and error class) corpora are
checked in `tests/roundtrip/test_ngspice_elements.py`. The parser option `rkm`
defaults to `False`: tests of RKM values pass `rkm=True`, including the
`kicad_basic` fixtures, which use `1k0`. `tests/solver/test_ngspice_solver_elements.py`
records the ngspice 47 value probes. It saves device values (`.save @r1[resistance]`) and
reads them from the raw file, runs LT-mode probes with `run(..., lt=True)` (a temporary
`.spiceinit` with `set ngbehavior=lt`), and runs each accept fixture with the model and
subcircuit definitions of `solver_stubs/elements_harness.inc` included. `tests/test_usage_docs.py` runs the doctest
examples in `docs/usage/elements.md`.

Statements and directives (M4) are tested in
`tests/grammar/ngspice/test_statements.py` and by the second generator in
`test_element_oracle.py` (statements, typed directives and nested subcircuit
blocks with element bodies). The `statements_basic` (accept) and
`statements_rejects` (one malformed statement per file; the manifest records
line, column and error class) corpora are checked in
`tests/roundtrip/test_ngspice_statements.py`, which also checks byte-exact
round-trip, item and subcircuit-body tiling and every sub-span over all accept
corpora. `tests/solver/test_ngspice_solver_statements.py` records the ngspice 47
probes (each paired with what the library does) and runs every
`statements_basic` file; `tests/test_usage_docs.py` also runs the examples in
`docs/usage/statements.md`. Each construct has a YAML spec entry under
`docs/grammars/ngspice/specs/`. Add an entry with a unique `id`, a
`manual_ref` (one citation or a list, each of the form
`[ngspice-manual] §2.4.4 "End-of-line comments"`, whose key is listed in
[references.md](references.md)), validation status, `grammar` names, `tests`
selectors, and solver version/date when applicable. Add a `// spec: <ID>` marker before
the corresponding grammar rule or terminal group in a `.lark` file. The
architecture test checks that every grammar definition is marked and listed,
spec references resolve to marked definitions, non-disputed entries have
tests, and the human-readable device matrix matches its packaged JSON source.
PyYAML is a MIT-licensed development dependency used only by this checker.

## Solver tests

Solver tests are local-only. Mark a test with
`@pytest.mark.solver("ngspice")`, `@pytest.mark.solver("ltspice")` or `@pytest.mark.solver("xyce")`
and request the `solver` fixture. Discovery checks the corresponding environment variable,
then `PATH`, then standard install locations. The fixture skips with a reason
when its solver is absent. To make absence fail instead:

```powershell
uv run --env-file .env python -m pytest --require-solver ngspice -m solver
```

`--require-solver` may be repeated, once per solver.

The test helpers run in temporary directories, use batch mode, and set a
timeout. No simulator is launched from `src/`. Run only solver tests with
`uv run --env-file .env python -m pytest -m solver --no-cov` (the coverage gate is for the
full suite). The session header names each solver the tests found, with its version and
path:

```text
solver ngspice: 47 at C:\...\Spice64\bin\ngspice_con.exe
solver ltspice: 26.1.1.0 at C:\...\LTspice\LTspice.exe
solver xyce: 7.10.0 at C:\Program Files\XyceNF_7.10\bin\xyce.exe
```

### The ngspice harness (M7)

Every ngspice test goes through `tests/support/ngspice.py`
([decision 0008](decisions/0008-validation-status-and-solver-harnesses.md)):

- `run(solver, folder, source, *, harness=None, stubs=None, lt=False, cwd=None)` writes
  `source` (a `Netlist`, text, bytes or a path) to `folder/probe.cir`, runs
  `ngspice_con -b -r probe.raw -o ngspice.log probe.cir` and returns a `Run`:
  `returncode`, `log`, `raw_bytes`, `plots`, `ok` (exit code 0 and no log line with
  "error"), `plot(name)`, `voltage(node)` and `device(designator, parameter)`.
- `op`, `ac` and `tran_rows` run a netlist that must succeed and return its results
  (`{"v(out)": 1.5, …}`, complex values per frequency, one mapping per time point).
- A `Netlist` source is prepared with the edit API before it is saved: `with_stubs` points
  includes at stub files, `harness` (text) is written to `run_harness.inc` and included
  before `.end`, and `ensure_runs` adds an `.op` line when there is no analysis line.
- The raw-file reader (`read_raw`) is clean-room and reads ASCII raw files only. ngspice 47's
  `spinit` sets `filetype=ascii`; the helper also sets `SPICE_ASCIIRAWFILE=1`. A `.spiceinit`
  with `set filetype=binary` makes the reader fail loudly. Its unit tests
  (`tests/test_ngspice_raw_reader.py`) need no solver and use the samples in
  `tests/corpus/ngspice/solver_stubs/raw/`.

Read results from the raw file (15 significant digits), not from `.print` tables in the log
(7 digits): with `-r`, ngspice does not print device tables to the log.

### Running the corpus in ngspice

`tests/solver/test_ngspice_corpus.py` runs every accept fixture (a) and checks that an
unedited `load(...).save(...)` gives the same raw file except its `Date:` line (c). A
fixture's manifest entry may carry a `solver` field:

```json
"shiftscaleinvert.cir": {
  "sha256": "…",
  "solver": {"stubs": {"~/spice-models/opa/TL07X.cir": "tl072.lib"}}
}
```

- absent: the fixture runs as is (with an `.op` added when it has no analysis);
- `{"skip": "<reason>"}`: it cannot run in ngspice, for the reason given;
- `{"stubs": {"<include path as written>": "<stub file>"}}`: each `.include`/`.lib` line of
  that path is pointed at a copy of the stub;
- `{"harness": "<stub file>"}`: the stub is included before `.end`.

`tests/test_corpus_manifests.py::test_every_accept_fixture_runs_in_ngspice_or_has_a_reason`
checks that every accept fixture has a valid field. To add a stub:

1. Write a small stand-in in `tests/corpus/ngspice/solver_stubs/` with a header comment saying
   what it replaces. Use `.lib`, `.inc` or `.sub` (not `.cir`: accept families are globbed
   for `*.cir`). A stub is only included by ngspice, never parsed by the library, so it may
   use forms the library does not read. Give it a name different from the include it replaces.
2. Add its SHA-256 to `solver_stubs/manifest.json`.
3. Name it in the fixture's `solver` field and run the corpus test with
   `--require-solver ngspice`.

### Validation status and re-validation

Spec entries and the rule tables of `names.md` and `scoping.md` carry a status
(`validated`, `observed`, `disputed`, `documented`; decision 0008). The architecture test
`test_ngspice_statuses_are_backed_by_solver_evidence` requires a `validated_on` record and a
`tests/solver/` test for `validated` and `observed`, a `discrepancies.md` row for
`disputed`, and a `validation_note` for `documented`; the status table in
`docs/grammars/ngspice/README.md` must match the entries. New probes go in
`tests/solver/test_ngspice_validation.py` and assert what ngspice does and what the library
does.

To re-validate on a new ngspice version:

1. Install it, point `NGSPICE_EXE` at it and check the session header.
2. Run `uv run --env-file .env python -m pytest -m solver --no-cov --require-solver ngspice`.
3. For each failure, decide whether ngspice changed or the probe was wrong; a change in what
   ngspice accepts goes into `discrepancies.md` and may change a status (never weaken a test
   to make it pass, AGENTS.md).
4. When the suite passes, append a `validated_on` item (`solver`, `version`, `date`) to every
   entry the run covered (never replace one), update the `Validated on:` line of `names.md`
   and `scoping.md`, and update the status table in the ngspice README (the checker
   reports a stale row). Regenerate the table with
   `uv run --env-file .env python -m tests.support.spec_coverage ngspice` (or `ltspice`) and paste it
   over the README's; `tests/architecture/test_spec_coverage.py` checks that the README holds it
   (decision 0021 item 8).

At M7 the ngspice solver suite ran in about 75 seconds on the maintainer's machine (ngspice 47),
the corpus sweep about a third of it.

Each element family also has its own probe files, `tests/solver/test_ngspice_*_probes.py` and
`tests/solver/test_ltspice_*_probes.py` (transistors, controlled sources, behavioural and
nonlinear forms, lines, special devices, values, and on LTspice the M18 forms), with
`test_decision_0012_probes.py` for decision 0012. Each probe pairs what the solver does with what
the library reads, and is named in the spec entries it backs.

The OSDI probes (ngspice N) load the compiled models an ngspice install ships. The harness sets
`NGSPICE_OSDI_DIR` to the install's `lib/ngspice` folder (beside `bin`), so a netlist's
`pre_osdi r2_cmc.osdi` finds them, and `require_osdi` (`tests/support/solvers.py`) skips a test,
with the reason, when the install ships no such model (decision 0020 item 6). A Linux package may
build ngspice without them.

### The LTspice harness (M8)

Every LTspice solver test goes through `tests/support/ltspice.py`
([decision 0009](decisions/0009-ltspice-dialect.md)). LTspice-backed tests run locally on Windows
with LTspice installed; nothing is needed offline, because the exports are committed.

- `run(solver, folder, source, *, harness=None, stubs=None, name="probe.cir")` writes `source` (a
  `Netlist`, text, bytes or a path) to `folder/probe.cir`, runs `LTspice.exe -b -ascii` and returns a
  `Run`: `returncode`, `log`, `raw_bytes`, `op_raw_bytes`, `plots`, `ok` (exit code 0 and no
  `file(line): message` line), `errors`, `comparable`, `plot(name)` and `voltage(node)`.
- `op`, `op_steps`, `ac` and `tran_rows` run a netlist that must succeed. `op_steps` gives one mapping
  per `.step` value; `tests.support.raw.sweeps` splits a stepped `.tran`, `.ac` or `.dc` plot.
- A `Netlist` source is prepared as for ngspice. `ensure_runs` adds an `.op` line unless there is an
  analysis, including the untyped `.noise` and `.tf`.
- The reader (`tests/support/raw.py`) is shared with ngspice. An AC analysis writes its bias point to
  `<name>.op.raw`, which the `Run` holds too. The first row of a `uic` transient holds zeros, so an
  initial value is in the second row.

**Never commit an LTspice raw file, log, or timing number** (decision 0009 item 2). The reader's unit
tests (`tests/test_ltspice_raw_reader.py`) use synthetic strings written in the test.

`tests/solver/test_ltspice_solver_corpus.py` runs every accept fixture and compares an unedited save, leaving
out `Title:` (the absolute path) and `Date:`. A manifest's `solver` field takes the ngspice forms and
`{"warning": "<text>"}`, the one message the run may write as a `file(line):` line.
`test_ltspice_validation.py` probes each `LT-*` entry, `test_ltspice_discrepancies.py` each row of
`discrepancies.md` and every `*_rejects` fixture, `test_ltspice_solver_document.py` the rule tables,
and `test_ltspice_edit_results.py` and `test_ltspice_edit_properties.py` the edits.

To re-validate on a new LTspice version, turn off Default Devices and Default Libraries and close the
GUI ([export guide](usage/ltspice-export.md)), then follow the ngspice steps above with
`--require-solver ltspice`, and re-export with `tests/test_ltspice_export.py`, which shows version
drift. Append `validated_on` items with `solver: ltspice`.

The LTspice solver suite runs for much longer than a normal test run, so it is worth
starting on its own (`-m solver -k ltspice`). If a local LTspice timeout appears, close the GUI and rerun that test alone, since a busy
machine can cause one. It is a failure only if it times out again.

### The Xyce harness

Every Xyce solver test goes through `tests/support/xyce.py`. Xyce is GPLv3: only the binary is run,
and its source, including the headers installed under `include/`, is never read (P10). Discovery
checks `XYCE_EXE`, then `Xyce`/`Xyce.exe` on `PATH`, then `XyceNF_*/bin/Xyce.exe` and
`Xyce_*/bin/Xyce.exe` under Program Files and `LOCALAPPDATA`, the newest version first. The
version is the number in the line `Xyce -v` prints (`XyceNF Release 7.10.0`), the value spec
entries record in `validated_on`.

- `run(solver, folder, source, *, mode="run", name="probe.cir")` writes `source` (text, bytes or a
  path) to `folder/probe.cir` and runs Xyce there. The
  modes: `run` (`-r probe.cir.raw -a`, an ASCII raw file), `print` (no switch, so `.print` lines
  write `probe.cir.prn`; `-r` writes none), `syntax` (`-syntax`), `norun` (`-norun`) and
  `namesfile` (`-namesfile probe.cir.names`, which lists the solution variables without
  simulating). It returns a `Run`: `returncode`, `log` (stdout), `stderr`, `raw_bytes`,
  `prn_bytes`, `names_bytes`, `plots`, `plot(name)`, `names`, `diagnostics`, `errors`,
  `warnings`, `errors_at(line)`, `warnings_at(line)` and `ok` (exit code 0 and no `Netlist
  error`).
- `syntax`, `norun`, `names` and `nodes` are shorthands; `names` gives every solution variable in
  lower case (nodes, without ground, and branch currents such as `v1_branch`), `nodes` leaves out
  the `*_branch` names. `op` and `dc` run a netlist that must succeed and return its results
  (`{"v(2)": 1.0, "v1#branch": -0.001}`; one mapping per sweep point).
- Xyce exits with 0, or 1 on any error; a warning does not change the code. Diagnostics go to
  stdout as `Netlist error in file <f> at or near line N` (or `Netlist warning …`) and a message
  line that starts with a space, or `Netlist warning: <message>` with no place; a long path wraps
  the first line. stderr holds the abort summary.
- Xyce's raw file is read by the shared reader (`tests/support/raw.py`) with `xyce=True`, which
  accepts its three differences and nothing more (without it the reader stays as strict as for
  ngspice and LTspice): a blank line after each point, complex values `re, im`, and
  `Title:` and `Date:` only before the first of several plots (`.step`). `.op` is a one-point
  `DC transfer characteristic` plot whose first variable is `sweep`; values have 9 significant
  digits.

**Never commit an Xyce raw file, log or timing number** (X-M0 section 2 item 2): tests run Xyce
locally and write everything to temporary folders. The reader's and parsers' unit tests
(`tests/test_xyce_raw_reader.py`) use synthetic strings written in the test.
`tests/solver/test_xyce_harness.py` checks what the harness relies on, and
`tests/solver/test_xyce_structure_probes.py` holds the X-M0 probes (comments, continuation, title,
`.END`, brackets, ground). For the xyce corpus (`tests/corpus/xyce/`),
`tests/solver/test_xyce_solver_corpus.py` copies a fixture's family (the files it includes) into a
temporary folder, adds an `.op` before its `.END` (which gives way to the fixture's own analysis),
and checks that it runs, that the library's top-level nets are Xyce's nodes, and that an unedited
save gives the same results; a fixture whose manifest `solver` field is `{"mode": "print"}` runs
without `-r`, on which Xyce aborts for some analyses. A rejection fixture's manifest `xyce` field (`stops` or `runs`) is what Xyce does with
it, checked the same way. Run them with:

```powershell
uv run --env-file .env python -m pytest tests/solver -k xyce --no-cov --require-solver xyce
```

The document layer (M5) is tested in `tests/document/`: lines and insertion
points, resolution, topology (with Hypothesis properties of the signature and an
independent net oracle), diagnostics, and the `document_basic` corpus, whose
manifest lists the expected nets, connections, references and diagnostics. The
formula grammar is tested in `tests/grammar/ngspice/test_formula.py`. The ngspice
probes for names, net identity and scoping are in
`tests/solver/test_ngspice_solver_document.py`; one compares the library's nets
with the node list ngspice prints with `display` after `op` (manual §13.5.25).

The ngspice structural probes are in
`tests/solver/test_ngspice_solver_structure.py`. They record strict-policy
discrepancies, title handling, `//` lines, quoted/braced include-path behavior,
valid `.if (1)` syntax, and continuation behavior. The ngspice 47 probes were
run locally; details and paired parser-rejection tests are documented in
`docs/grammars/ngspice/discrepancies.md`. POSIX-only `SourceText.write()`
mode/symlink tests skip on Windows and run in the Ubuntu jobs of CI. Ownership, hard-link relationships, and extended attributes are not
preserved when an atomic write replaces a file.

## Device letters: oracle, properties and the signature snapshot

The element letters added after phase 1 are tested per family in `tests/grammar/ngspice/`,
`tests/grammar/ltspice/` and `tests/edits/`, and across families by three files:

- `tests/grammar/test_device_oracle.py` is an independent generator oracle (T5) on ngspice and LTspice (not on xyce, decision 0035 item 9).
  It writes each element line field by field and computes the expected spans, structure and
  signature entries from what it wrote, never from the parser. It also checks the round trip, and
  that changing one topology token changes the signature while changing a value does not.
- `tests/edits/test_device_edit_properties.py` reuses that generator. It applies sequences of
  allowed edits and checks at each step that the signature is unchanged, that the edit is
  idempotent, and that the change stays inside the element's span or its `.model`'s.
- `tests/document/test_signature_snapshot.py` keeps the digest of every corpus netlist that parsed
  at the start of M11 (`signature_snapshot.json`), so saved digests stay valid. A new corpus file
  needs no entry; changing one needs a decision record, and
  `python -m tests.document.test_signature_snapshot` regenerates the file.

## Writing golden tests

Golden edit cases (T4 tier) live in `tests/corpus/ngspice/edits_golden/` and
`tests/corpus/ltspice/edits_golden/` (`.gitattributes` keeps them byte-exact; pre-commit excludes
`tests/corpus/`). Each case in a family's `manifest.json` names an input fixture, a list of
steps and an expected fixture; `tests/edits/golden.py` documents the step format
and `tests/edits/test_edit_golden.py` (ngspice) and `tests/edits/test_ltspice_edits.py` (LTspice)
compare the result byte for byte, with a unified diff in the failure message. To add a case:

1. Add (or reuse) an input `.cir`; never edit an existing input in place.
2. Add the case to `cases` in the manifest, with `"expected": "<case>.expected.cir"`.
3. Produce the expected file by running the case (`tests.edits.golden.run_case`)
   and **review the diff against the input by hand**: only the intended slots
   or lines may change, with the line endings of their neighbours.
4. Record the SHA-256 of every new file under `fixtures`.

Preserve byte-level cases such as CRLF, mixed endings, missing final newlines,
BOMs, tabs, and trailing whitespace.

## M0 verification findings (2026-10-20)

### Toolchain

- Python 3.14.3 and uv 0.13.4 are installed locally. `uv sync` successfully
  manages the existing `.venv` and creates `uv.lock`.
- Lark is MIT-licensed. The selected floor is `lark>=1.2.2`; `strict=True` was
  verified against Lark 1.2.2 and the lock currently resolves Lark 1.3.1.
- `interegular` is a runtime dependency: Lark's `strict=True` uses it to detect
  terminal collisions (MIT-licensed, verified by the maintainer).

### ngspice 47

- Use the console executable `ngspice_con.exe` for batch tests. The configured
  `ngspice.exe` has a sibling console executable; discovery prefers that
  console build and also supports either executable through `PATH`.
- Batch invocation: `ngspice_con.exe -b -o <log> <netlist>`. A temporary copy
  of each KiCad fixture passed with `.op`, or with `.ac` plus `.print`; exit
  code was 0 and the output was written to the requested log.
- A fixture with no analysis directive returns exit code 1 and logs that no
  simulations ran because there is no `.plot`, `.print`, or `.fourier`
  statement. The committed fixtures are unchanged.

### LTspice 26.1.1

- The local executable reports file/product version 26.1.1.0. Batch
  simulation is headless with `LTspice.exe -b <netlist>`. It returned 0 for an
  `.op` circuit and wrote `.log` and `.raw` beside the input netlist, even when
  the process working directory was elsewhere.
- Schematic export is headless with `LTspice.exe -netlist <file.asc>`. It
  returned 0 and wrote `<file>.net` beside the schematic.
- The exported smoke netlist had no BOM and contained only ASCII. The path
  comment in the candidate export was normalized to a relative filename; see
  [the candidate manifest](../tests/corpus/ltspice/m0_export_candidate/manifest.json).

### M1 encoding samples

- The repository-authored `encoding_cp1252.asc` uses actual CP1252 bytes for
  `µ` and `°`. The companion `encoding_utf8.asc` is UTF-8 so it can include
  `Ω` (not representable in CP1252). Both exports were produced with LTspice
  26.1.1.0 and are UTF-8 without a BOM.
- LTspice preserves `µ` and `°` from the CP1252 schematic in the UTF-8 `.net`.
  It reads UTF-8 non-ASCII input as Windows-1252 instead: the companion export
  contains mojibake (`Âµ`, `Î©`, `Â°`). The path comments were normalized to
  relative filenames; the original generated netlist bytes otherwise remain
  unchanged. See the [encoding-sample manifest](../tests/corpus/ltspice/encoding_samples/manifest.json).

### Host-specific test note

Windows Smart App Control can block unsigned native extensions (for example
`hypothesis\_native*.pyd`) with `ImportError: DLL load failed ... An Application
Control policy has blocked this file` (OS error 4551; see the CodeIntegrity
event log). Run tools through the signed Python interpreter, e.g.
`.venv\Scripts\python.exe -m pytest` or `uv run python -m pytest`, rather than
through the unsigned console-script shims (`pytest.exe`, `mypy.exe`). With that
invocation the full suite passes on this host with all plugins enabled; the
earlier `-p no:hypothesispytest` workaround is no longer needed.

A block can also show up as a mypy or pytest internal error or crash that the code does not cause.
Rerun the tool once. If it passes, treat the crash as host noise, and do not change code,
configuration or dependencies in response. If it fails repeatedly, report it instead of working
around it.
