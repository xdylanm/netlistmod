# Xyce device-letter matrix

The letters of `[xyce-ref] §2.3 p177 "Devices"` (Table 2-35, p177–178). X-M1 B5 reads R, C,
L, K, D, V and I (their DC and AC parts) and X
([decision 0027](../../decisions/0027-xyce-structure-names-and-values.md) items 5 and 6): they are
`supported`, with the spec entries `XY-ELM-001`, `XY-RCL-001`, `XY-MUT-001`, `XY-DIO-001`,
`XY-SRC-001` and `XY-SUB-001`, and R, C, L and D take the closed instance-parameter lists of
`XY-IPN-001` (X-M1 B7). X-M3 adds P, the port (`XY-POR-001`;
[decision 0030](../../decisions/0030-xyce-stimulus-and-port.md) item 6), X-M4 the transistors Q, M, J and Z
(`XY-XTR-001`, `XY-BJT-001`, `XY-MOS-001`, `XY-JFT-001`, `XY-MES-001`;
[decision 0031](../../decisions/0031-xyce-transistors.md); validated on XyceNF 7.10.0 by
`tests/solver/test_xyce_transistor_probes.py` and `tests/solver/test_xyce_transistor_model_probes.py`, X-M4 B5), and X-M5 the dependent sources E, F, G and H
(`XY-CTL-001`, `XY-VCV-001`, `XY-VCC-001`, `XY-CCC-001`, `XY-CCV-001`, `XY-NLS-001`, `XY-TBL-001`,
`XY-PLY-001`), the behavioural source B (`XY-BEH-001`) and the switches S and W (`XY-SWV-001`,
`XY-SWC-001`, `XY-SWG-001`; [decision 0032](../../decisions/0032-xyce-controlled-sources-and-switches.md); validated on XyceNF 7.10.0 by
`tests/solver/test_xyce_controlled_probes.py` and `tests/solver/test_xyce_switch_probes.py`, X-M5 B6). Every other letter is `planned`, and a line that starts with one
raises `UnsupportedConstruct` ("not yet supported on Xyce", with the milestone). The Milestone column is the milestone of the [xyce plan](../../design/xyce-plan.md)
section 8 that adds the letter; Phase is 1 for the X-M1 letters and 2 for the rest, P included. The table is
checked against [`xyce-devices.json`](../../../src/netlistmod/grammar/xyce-devices.json).

| Letter | Status | Phase | Milestone |
|---|---|---:|---|
| B | supported | 2 | X-M5 |
| C | supported | 1 | X-M1 |
| D | supported | 1 | X-M1 |
| E | supported | 2 | X-M5 |
| F | supported | 2 | X-M5 |
| G | supported | 2 | X-M5 |
| H | supported | 2 | X-M5 |
| I | supported | 1 | X-M1 |
| J | supported | 2 | X-M4 |
| K | supported | 1 | X-M1 |
| L | supported | 1 | X-M1 |
| M | supported | 2 | X-M4 |
| O | supported | 2 | X-M6 |
| P | supported | 2 | X-M3 |
| Q | supported | 2 | X-M4 |
| R | supported | 1 | X-M1 |
| S | supported | 2 | X-M5 |
| T | supported | 2 | X-M6 |
| U | planned | 2 | X-M7 |
| V | supported | 1 | X-M1 |
| W | supported | 2 | X-M5 |
| X | supported | 1 | X-M1 |
| Y | planned | 2 | X-M6 |
| Z | supported | 2 | X-M4 |

A and N are not Xyce letters (Table 2-35), so a line starting with one is a `ParseError`, as a
letter outside a dialect's matrix is on ngspice and LTspice. Several letters collide with the other
dialects and mean something else on Xyce: P is a port device for `.LIN` (ngspice: a coupled line),
U a digital gate (ngspice: a URC line) and Y a family of devices named by a type and a name,
`Y<type> <name>` (ngspice: a TXL line; decision X-D4 in X-M6). The plan's section 3 lists the form
of each letter and its source in the manual.
