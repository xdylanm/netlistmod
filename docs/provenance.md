# Provenance and licensing

The library is licensed under the MIT License. Runtime dependencies must not
introduce GPL-licensed code.

All implementation and tests are clean-room work. Do not copy or derive code,
tests, or other material from GPL-licensed projects, including spicelib.

Corpus fixtures must be independently authored or exported from projects owned
by the maintainer. Each fixture family has a manifest recording its origin,
license, author, date, and relevant notes. Preserve corpus files byte-for-byte;
do not normalize line endings or whitespace.

## Corpus families

| Family | Origin | Author | License |
|---|---|---|---|
| `ngspice/kicad_basic` | Export of a KiCad project owned by the maintainer | xdylanm | MIT |
| `ngspice/kicad_extended` | Export of a KiCad project owned by the maintainer | xdylanm | MIT |
| `ngspice/structure_basic`, `ngspice/structure_rejects` | Authored in this repository (M2) | xdylanm | MIT |
| `ngspice/elements_basic`, `ngspice/elements_rejects` | Authored in this repository (M3); manual examples paraphrased | xdylanm | MIT |
| `ngspice/statements_basic`, `ngspice/statements_rejects` | Authored in this repository (M4); manual examples paraphrased | xdylanm | MIT |
| `ngspice/document_basic` | Authored in this repository (M5); expected query results in the manifest | xdylanm | MIT |
| `ngspice/edits_golden` | Authored in this repository (M6); golden edit inputs and expected outputs, reviewed by hand | xdylanm | MIT |
| `ngspice/solver_stubs` (with `raw/`) | Authored in this repository (M7); stand-ins for include files, and raw-file samples written by ngspice 47 for netlists authored here | xdylanm | MIT |
| `ngspice/kicad_transistors` | Exports of KiCad schematics owned by the maintainer, and variants made for M13, each changing one form; `mesfet_common_source.cir` is authored. Three files carry copied openjellybean model blocks (MIT) with their notice | xdylanm | MIT |
| `ngspice/controlled_sources` | Exports of KiCad schematics owned by the maintainer, and variants made for M14, M15 and M15b, each changing one form | xdylanm | MIT |
| `ngspice/library_files`, `ltspice/library_files`, `xyce/library_files` | Authored in this repository (M25, M26); library files without a title, with and without sections | xdylanm | MIT |
| `ngspice/transmission_lines` | Exports of KiCad schematics owned by the maintainer, and variants made for M16, each changing one form | xdylanm | MIT |
| `ngspice/code_models` | Authored in this repository (M17) and run in ngspice 47, with variants; the ngspice distribution's examples are not copied | xdylanm | MIT |
| `ngspice/osdi_devices` | Authored in this repository (M17), with a variant | xdylanm | MIT |
| `ltspice/encoding_samples`, `ltspice/m0_export_candidate` | LTspice exports of circuits authored here | xdylanm | MIT |
| `ltspice/contributed_examples` | LTspice schematics (`.asc`, `.asy`) drawn by the maintainer in LTspice 26.1.1 for M8 (2026-11-01), with their `-netlist` exports (path comment normalised). LTspice run output is never committed (`.gitignore`; decision 0009 item 2). `half_rectifier_noiseless.asc` and its export are of 2026-12-25 (M24). | xdylanm | MIT |
| `ltspice/elements_basic`, `ltspice/statements_basic`, `ltspice/names_basic`, `ltspice/elements_rejects`, `ltspice/statements_rejects`, `ltspice/names_rejects` | Authored in this repository (M8) | xdylanm | MIT |
| `ltspice/solver_stubs` | Authored in this repository (M9); stand-ins for included files | xdylanm | MIT |
| `ltspice/edits_golden` | Authored in this repository (M8, M9); expected outputs of golden edits on `contributed_examples` and an authored input, reviewed by hand | xdylanm | MIT |
| `ltspice/ltspice_transistors` | LTspice versions of the `kicad_transistors` circuits: schematics drawn by the maintainer or written from the KiCad netlists and reviewed by the maintainer, their LTspice 26.1.1 `-netlist` exports (path comment normalised), and variants, each changing one form (M13) | xdylanm | MIT |
| `ltspice/controlled_sources` | LTspice schematics by the maintainer, their LTspice 26.1.1 `-netlist` exports (path comment normalised), and variants made for M14, M15 and M15b, each changing one form | xdylanm | MIT |
| `ltspice/transmission_lines` | LTspice schematics by the maintainer, their LTspice 26.1.1 `-netlist` exports (path comment normalised), and variants made for M16 | xdylanm | MIT |
| `ltspice/special_functions` | LTspice schematics drawn by the maintainer for M17, their `-netlist` exports (path comment normalised), and variants, each changing one form | xdylanm | MIT |
| `xyce/structure_basic`, `xyce/structure_rejects` | Authored in this repository (X-M1) | xdylanm | MIT |
| `xyce/elements_basic`, `xyce/elements_rejects` | Authored in this repository (X-M1) | xdylanm | MIT |
| `xyce/statements_basic`, `xyce/statements_rejects` | Authored in this repository (X-M1; the `.inc` and `.lib` files are included by a fixture, never read alone) | xdylanm | MIT |
| `xyce/directives_basic`, `xyce/directives_rejects` | Authored in this repository (X-M2) | xdylanm | MIT |
| `xyce/sources_basic`, `xyce/sources_rejects` | Authored in this repository (X-M3; `wave.csv` holds points a fixture reads with PWL FILE) | xdylanm | MIT |
| `xyce/transistors_basic`, `xyce/transistors_rejects` | Authored in this repository (X-M4) | xdylanm | MIT |
| `xyce/controlled_basic`, `xyce/controlled_rejects` | Authored in this repository (X-M5) | xdylanm | MIT |
| `xyce/lines_basic`, `xyce/lines_rejects` | Authored in this repository (X-M6) | xdylanm | MIT |
| `xyce/digital_basic`, `xyce/digital_rejects` | Authored in this repository (X-M7) | xdylanm | MIT |

Some files include a file that is not in the repository, named in their manifest's `solver.external`
field: openjellybean 0.5.0's `jellybean.lib` (MIT), which the solver sweep copies
from the path in `OPENJELLYBEAN_LIB` and skips with the variable's name when it is unset
(decision 0014 item 10).

## LTspice evidence policy

Decision 0009 item 2. The LTspice licence restricts publishing benchmark or comparison results and
treats its documentation as confidential. The repository therefore records only syntax facts: what
LTspice accepts or rejects, and how it reads a value. LTspice raw files, logs, and timing or
performance numbers are never committed; probes run locally, and the LTspice reader tests use
synthetic files written here. `analogdevicesinc/ltspice-reference` (Apache-2.0) is the cited manual,
paraphrased; the built-in LTspice Help is not cited or copied. This policy is the maintainer's call
and is not legal advice.

## Xyce evidence policy

Decision 0026 items 2 and 3. Xyce is GPLv3: its source code, including the headers installed with
it, is never read. Its manuals, `[xyce-ref]` and `[xyce-ug]`, carry no licence for their text; they
are cited by section and printed page and paraphrased, not copied. Running the binary to observe
behaviour is allowed: probes and solver tests run Xyce locally in temporary folders, and nothing
Xyce produces (raw, `.prn` and names files, logs, timing numbers) is committed. The xyce fixtures
are authored here, and the reader tests use synthetic strings written in the test. This policy is
the maintainer's call and is not legal advice.
