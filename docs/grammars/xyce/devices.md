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
`tests/solver/test_xyce_line_probes.py` and `tests/solver/test_xyce_ydevice_probes.py`, X-M6 B6). X-M7 adds the digital device U (`XY-DIG-001`, a `DigitalDevice` with a DIG model) and the exclusions below ([decision 0034](../../decisions/0034-xyce-digital-devices-and-exclusions.md); validated on XyceNF 7.10.0 by
`tests/solver/test_xyce_digital_probes.py` and `tests/solver/test_xyce_exclusion_probes.py`, X-M7 B5). No letter is `planned`; `excluded` is a Y type that Xyce 7.10 has and the library does not read, and a line of one
raises `UnsupportedConstruct` ("out of scope on Xyce"). The Milestone column is the milestone of the [xyce plan](../../design/archive/xyce/xyce-plan.md)
section 8 that adds the letter or type, or that decided its exclusion; Phase is 1 for the X-M1 letters and 2 for the rest, P included. The table is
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
| YADC | excluded | 2 | X-M7 |
| YADD | excluded | 2 | X-M7 |
| YAND | excluded | 2 | X-M7 |
| YANTIWINDUPLIMITER | excluded | 2 | X-M7 |
| YAWL | excluded | 2 | X-M7 |
| YB | excluded | 2 | X-M7 |
| YBATTERY | excluded | 2 | X-M7 |
| YBUF | excluded | 2 | X-M7 |
| YC | excluded | 2 | X-M7 |
| YD | excluded | 2 | X-M7 |
| YDAC | excluded | 2 | X-M7 |
| YDELAY | supported | 2 | X-M6 |
| YDFF | excluded | 2 | X-M7 |
| YDLTCH | excluded | 2 | X-M7 |
| YE | excluded | 2 | X-M7 |
| YEXT | excluded | 2 | X-M7 |
| YF | excluded | 2 | X-M7 |
| YG | excluded | 2 | X-M7 |
| YGENEXT | excluded | 2 | X-M7 |
| YH | excluded | 2 | X-M7 |
| YI | excluded | 2 | X-M7 |
| YIBIS | excluded | 2 | X-M7 |
| YINV | excluded | 2 | X-M7 |
| YJ | excluded | 2 | X-M7 |
| YJKFF | excluded | 2 | X-M7 |
| YL | excluded | 2 | X-M7 |
| YLIN | supported | 2 | X-M6 |
| YM | excluded | 2 | X-M7 |
| YMEMRISTOR | supported | 2 | X-M6 |
| YNAND | excluded | 2 | X-M7 |
| YNEURON | excluded | 2 | X-M7 |
| YNEURONPOP | excluded | 2 | X-M7 |
| YNOR | excluded | 2 | X-M7 |
| YNOT | excluded | 2 | X-M7 |
| YNXOR | excluded | 2 | X-M7 |
| YO | excluded | 2 | X-M7 |
| YOPAMP | excluded | 2 | X-M7 |
| YOR | excluded | 2 | X-M7 |
| YP | excluded | 2 | X-M7 |
| YPDE | excluded | 2 | X-M7 |
| YPGBR | excluded | 2 | X-M7 |
| YPGBS | excluded | 2 | X-M7 |
| YPGGB | excluded | 2 | X-M7 |
| YPGTR | excluded | 2 | X-M7 |
| YPOWERGRID | excluded | 2 | X-M7 |
| YPOWERGRIDBRANCH | excluded | 2 | X-M7 |
| YPOWERGRIDBUSSHUNT | excluded | 2 | X-M7 |
| YPOWERGRIDGENBUS | excluded | 2 | X-M7 |
| YPOWERGRIDTRANSFORMER | excluded | 2 | X-M7 |
| YQ | excluded | 2 | X-M7 |
| YR | excluded | 2 | X-M7 |
| YRES | excluded | 2 | X-M7 |
| YROM | excluded | 2 | X-M7 |
| YRXN | excluded | 2 | X-M7 |
| YS | excluded | 2 | X-M7 |
| YSYNAPSE | excluded | 2 | X-M7 |
| YT | excluded | 2 | X-M7 |
| YTFF | excluded | 2 | X-M7 |
| YTRANSLINE | supported | 2 | X-M6 |
| YV | excluded | 2 | X-M7 |
| YXOR | excluded | 2 | X-M7 |
| YZ | excluded | 2 | X-M7 |
| Z | supported | 2 | X-M4 |

A Y line is named by its type, the first field (decision X-D4,
[decision 0033](../../decisions/0033-xyce-lines-and-y-types.md) items 2 and 3), so the rows below the
letter Y are its types, and the letter's own row is not used: a Y line whose type is one of
YTRANSLINE, YDELAY, YLIN, YACC and YMEMRISTOR is read by its grammar rule (`XY-YDS-001`; the
devices `XY-YTL-001`, a `LumpedLine` with a TRANSLINE model; `XY-YDL-001`, an `IdealDelay`; `XY-YLN-001`, a `LinearDevice` with a LIN model and its Touchstone file; `XY-YAC-001`, an `AcceleratedMass`; and `XY-YMR-001`, a `Memristor` with a MEMRISTOR model), and its designator is `Y<type>!<name>`; any other first field is a `ParseError`, not an Xyce Y device
type, unless it is an excluded type.

A U line is read by its letter, and its designator is Xyce's name for it, `U<type>!<name>[!<N>]`:
the type, the name and a written `(N)` as written (`U1 INV` is `UINV!1`, `U1 AND(2)` `UAND!1!2`;
[names.md](./names.md) N9, `XY-DIG-001`). `U1` is a `KeyError` or `EditError` that names the form.

The 58 excluded types (decision X-D6, [decision 0034](../../decisions/0034-xyce-digital-devices-and-exclusions.md)
items 9 to 12; `XY-UNS-001`) raise `UnsupportedConstruct`, "<TYPE> device, out of scope on Xyce", by
their own rows:

- the 14 deprecated digital types (`[xyce-ref] §2.3.29 p780–785`): the message adds "write a U line";
- the 8 power-grid types, the short and the verbose names (§2.3.31 p786–796);
- YPDE (§2.4 p805–829) and YNEURONPOP, which is in neither manual;
- 34 others, found by probe and by `xyce -param` (a gap in the manuals: only YEXT,
  `[xyce-ug] §12.3 p195–197`, and YGENEXT, `[xyce-ref] §2.1.31.11 p147`, are in a manual): 14 named
  types, 19 letters as types and YRES. The list is this 7.10 build's and is not provably closed. A
  letter's message adds the line to write (YR: "write an R line"); YF and YH, which Xyce makes its
  B device and stops on in F's and H's own forms, say a B line, YP, its V device, a V line or a P
  line for a `port=`, and YRES an R line.

YMIL and YMIN are only Xyce's internal names for a mutual inductor (no line of either ran in Xyce): a
`ParseError` that says to write a K line (decision 0034 item 10).

A and N are not Xyce letters (Table 2-35), so a line starting with one is a `ParseError`, as a
letter outside a dialect's matrix is on ngspice and LTspice. Several letters collide with the other
dialects and mean something else on Xyce: P is a port device for `.LIN` (ngspice: a coupled line),
U a digital gate (ngspice: a URC line) and Y a family of devices named by a type and a name,
`Y<type> <name>` (ngspice: a TXL line; decision X-D4 in X-M6). The plan's section 3 lists the form
of each letter and its source in the manual.
