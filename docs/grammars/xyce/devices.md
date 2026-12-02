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
`tests/solver/test_xyce_controlled_probes.py` and `tests/solver/test_xyce_switch_probes.py`, X-M5 B6). X-M6 adds the transmission lines T (`XY-TLL-001`, a `LosslessLine`) and O (`XY-LTR-001`, a `LossyLine` with an LTRA model), and the Y devices by their types below ([decision 0033](../../decisions/0033-xyce-lines-and-y-types.md); validated on XyceNF 7.10.0 by
`tests/solver/test_xyce_line_probes.py` and `tests/solver/test_xyce_ydevice_probes.py`, X-M6 B6). Every other letter is `planned`, and a line that starts with one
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
| U | supported | 2 | X-M7 |
| V | supported | 1 | X-M1 |
| W | supported | 2 | X-M5 |
| X | supported | 1 | X-M1 |
| Y | supported | 2 | X-M6 |
| YACC | supported | 2 | X-M6 |
| YADD | planned | 2 | X-M7 |
| YAND | planned | 2 | X-M7 |
| YBUF | planned | 2 | X-M7 |
| YDELAY | supported | 2 | X-M6 |
| YDFF | planned | 2 | X-M7 |
| YDLTCH | planned | 2 | X-M7 |
| YINV | planned | 2 | X-M7 |
| YJKFF | planned | 2 | X-M7 |
| YLIN | supported | 2 | X-M6 |
| YMIL | planned | 2 | X-M7 |
| YMIN | planned | 2 | X-M7 |
| YMEMRISTOR | supported | 2 | X-M6 |
| YNAND | planned | 2 | X-M7 |
| YNEURONPOP | planned | 2 | X-M7 |
| YNOR | planned | 2 | X-M7 |
| YNOT | planned | 2 | X-M7 |
| YNXOR | planned | 2 | X-M7 |
| YOR | planned | 2 | X-M7 |
| YPDE | planned | 2 | X-M7 |
| YPGBR | planned | 2 | X-M7 |
| YPGBS | planned | 2 | X-M7 |
| YPGGB | planned | 2 | X-M7 |
| YPGTR | planned | 2 | X-M7 |
| YPOWERGRIDBRANCH | planned | 2 | X-M7 |
| YPOWERGRIDBUSSHUNT | planned | 2 | X-M7 |
| YPOWERGRIDGENBUS | planned | 2 | X-M7 |
| YPOWERGRIDTRANSFORMER | planned | 2 | X-M7 |
| YTFF | planned | 2 | X-M7 |
| YTRANSLINE | supported | 2 | X-M6 |
| YXOR | planned | 2 | X-M7 |
| Z | supported | 2 | X-M4 |

A Y line is named by its type, the first field (decision X-D4,
[decision 0033](../../decisions/0033-xyce-lines-and-y-types.md) items 2 and 3), so the rows below the
letter Y are its types, and the letter's own row is not used: a Y line whose type is one of
YTRANSLINE, YDELAY, YLIN, YACC and YMEMRISTOR is read by its grammar rule (`XY-YDS-001`; the
devices `XY-YTL-001`, a `LumpedLine` with a TRANSLINE model; `XY-YDL-001`, an `IdealDelay`; `XY-YLN-001`, a `LinearDevice` with a LIN model and its Touchstone file; `XY-YAC-001`, an `AcceleratedMass`; and `XY-YMR-001`, a `Memristor` with a MEMRISTOR model), and its designator is `Y<type>!<name>`; the power-grid types with
their verbose synonyms, the deprecated digital types, YPDE, and YNEURONPOP, YMIL and YMIN, which Xyce 7.10 reads (probed in X-M6
B3; the last three by the maintainer's decision), raise `UnsupportedConstruct`, planned for X-M7, by their own rows; any other first field is a
`ParseError`, not an Xyce Y device type.

A and N are not Xyce letters (Table 2-35), so a line starting with one is a `ParseError`, as a
letter outside a dialect's matrix is on ngspice and LTspice. Several letters collide with the other
dialects and mean something else on Xyce: P is a port device for `.LIN` (ngspice: a coupled line),
U a digital gate (ngspice: a URC line) and Y a family of devices named by a type and a name,
`Y<type> <name>` (ngspice: a TXL line; decision X-D4 in X-M6). The plan's section 3 lists the form
of each letter and its source in the manual.
