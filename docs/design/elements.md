# Element nodes, grammar and spans

> **Status:** ACTIVE — living reference, kept current with the code; began as the M3 design note (D2 of
> [m3-tasks.md](./archive/phase-1/m3-tasks.md)). [Decision 0004](../decisions/0004-element-and-value-grammar.md)
> and [decision 0009](../decisions/0009-ltspice-dialect.md) record why. The element operations of
> [edit-layer.md](./edit-layer.md) edit the sub-spans of section 4, and its §2 adds where new fields go.
> Sections 2 and 3 describe the ngspice grammar; section 5 gives what LTspice changes.

## 1. Node and value shapes

All are frozen, slotted dataclasses (`netlistmod.model`, exported from `netlistmod`).

| Type | Fields |
|---|---|
| `NumericValue` | `text`, `span`, `notation: "standard" \| "rkm"`, `solver_mismatch: bool` (`"rkm"` is also an LTspice embedded decimal) |
| `Formula` | `text` (without delimiters), `delimiter: "{" \| "'" \| '"'` or empty for a bare expression (a B line's on both dialects; on LTspice also a `.param`, `value=` or `Laplace=` expression), `span` (with delimiters) |
| `Value` | alias `NumericValue \| Formula` |
| `ModelReference` | `model_name`, `span` |
| `SubcktReference` | `name`, `span` |
| `ElementReference` | `designator`, `span` (the inductors of a `K` line) |
| `ValueList` | `text`, `values: tuple[Value \| Identifier, ...]`, `span` (first to last); a list of values: an LTspice `tc=a,b`, an `ic=`, and a CPL model's matrix (`R=1 0 1`, decision 0019). A value is an `Identifier` only for `TRUE` or `FALSE` in an xyce U's `IC=` (decision 0034 item 4) |
| `Identifier` | `name`, `span`; a bare word, such as an option value or an LTspice `mfg=` |
| `ParamAssignment` | `name`, `value: Value \| ValueList \| Identifier`, `span` (name to end of value), `name_span` |
| `Flag` | `name`, `span`, `value: Value \| None` (the diode's `off`; an LTspice flag may take a value, which `span` then includes) |
| `AcSpec` | `magnitude: Value`, `phase: Value \| None`, `span` (keyword to last value) |
| `Node` | `name`, `span` |

A **designator** is the string that names an element in its dialect (decision 0024 item 11).
In ngspice and LTspice it is the line's first token; another dialect may name a device with
more than one token, and decides how that name is written.

`Component` (keyword-only fields) is the base of every element: `designator`,
`designator_span`, `nodes`, `params`, `span`, `trailing_comments`. Subclasses:

| Node | Extra fields |
|---|---|
| `Resistor`, `Capacitor`, `Inductor` | `value: Value \| None`, `value_keyword: str \| None`, `model: ModelReference \| None`, `flags` (an LTspice `noiseless`), `value_keyword_span: Span \| None = None` (the span of `value_keyword` on xyce and ngspice, which the edits remove with the value; `None` for a positional value and on LTspice); `Capacitor.charge` and `Inductor.flux`: `Formula \| None`, the behavioural forms (ngspice `q=`, LTspice `Q=` and `Flux=`), with `value` `None`, and `Capacitor.charge_keyword_span: Span \| None = None`, the span of the charge's keyword, which `remove_model` keeps (decision 0038); LTspice's hysteretic L has no value and its core parameters in `params` (decision 0016 item 4) |
| `MutualCoupling` | `inductors: tuple[ElementReference, ...]`, `value: Value`, `model: ModelReference \| None = None` (an xyce CORE model, decision 0027 item 6; `None` on ngspice and LTspice); `nodes == ()` |
| `VoltageSource`, `CurrentSource` | `dc: Value \| None`, `dc_keyword: bool`, `ac: AcSpec \| None`, `flags` (an LTspice `load`); `params == ()` in ngspice |
| `Diode` | `model: ModelReference`, `flags: tuple[Flag, ...]`, `area: Value \| None` (LTspice's positional area) |
| `BipolarTransistor`, `Mosfet`, `Jfet`, `Mesfet` (subclasses of `Transistor`, for `isinstance`) | `model: ModelReference`, `flags: tuple[Flag, ...]` (`off`, and an ngspice VDMOS's `thermal`), `area: Value \| None` (a positional area: J and Z, and an LTspice Q); `nodes` are the nodes as written (decision 0014) |
| `Vcvs` (E), `Vccs` (G), `Cccs` (F), `Ccvs` (H), subclasses of `ControlledSource` | `value: Value \| None` (the gain of the linear form, `None` for every other form; decision 0016 item 3); `nodes` of E and G are the output pair then the control pair, with a `control_nodes` property; F and H have two `nodes` and `control: tuple[ElementReference, ...]`, the controlling sources (one for the linear form, N for POLY in line order, none for `value=`; decision 0017 item 2); `params` holds ngspice's `m=` on F and G (decision 0015). The expression forms (ngspice `vol=`, `cur=`, `value`; LTspice `value=`) have `value` `None`, `expression: Formula` and `form` (the keyword, lower case: `"vol"`, `"cur"` or `"value"`); F and H then have `control` `()` (decision 0016 item 3, as amended by 0017). The forms of decision 0017 have `value` `None` and `form` `"table"`, `"poly"`, `"laplace"`, `"freq"`, `"and"`, `"or"`, `"nand"` or `"nor"`, and use three more fields (`form` is typed as the `Literal` of these eleven keywords, `None` on a linear line): `table: Table \| None` (TABLE, `table=`, FREQ and the gates' two points), `dimension: int \| None` (POLY's or a gate's `N` as written) and `coefficients: tuple[Value, ...]` (POLY's). `expression` is then the formula the line writes: the input of ngspice `TABLE {expr}` and `FREQ {expr}`, or LTspice's `Laplace=` transfer function; it is `None` for the four-node TABLE, `table=`, POLY and the gates, which read their control nodes. `window=`, `nfft=`, `mtol=` and `m=` are in `params` |
| `Table`, `TablePoint` | `Table.points: tuple[TablePoint, ...]`, `layout` (`"pairs"`: each point in its own parentheses; `"flat"`: one parenthesised list), `format: tuple[str, ...]` (FREQ's words as written, empty for the other forms) and `span`; `TablePoint.values: tuple[Value, ...]` (two, or three for FREQ) and `span` (decision 0017 item 1) |
| `BehavioralSource` (B) | `quantity: Literal["v", "i", "r", "p"]` (`"v"` or `"i"`, and on LTspice also `"r"` or `"p"`), `expression: Formula`; `params` holds the trailing parameters (ngspice `tc1=`, `tc2=`, `temp=`, `dtemp=`; LTspice `ic=`, `tripdv=`, `tripdt=`, `Rpar=`, `vprx=`) (decision 0016) |
| `VoltageSwitch` (S), `CurrentSwitch` (W), subclasses of `Switch` | `model: ModelReference`, `flags: tuple[Flag, ...]` (`on` or `off`); S has four `nodes` and `control_nodes`, W two `nodes` and `control`, a tuple of the one controlling source |
| `ExpressionSwitch` (xyce generic S), a subclass of `Switch` | `model`, `flags` (the state, `on` or `off`) and two `nodes`, as above, and `expression: Formula`, the `CONTROL=` formula (delimiter `""` when bare); its reads join `expression_reads`. Only an xyce parse produces it ([decision 0032](../decisions/0032-xyce-controlled-sources-and-switches.md) item 11) |
| `LosslessLine` (T), `LossyLine` (O), `RcLine` (U), `TxlLine` (Y), `CoupledLine` (P), subclasses of `TransmissionLine` (decision 0019) | T has no extra field: `Z0=` (or `Zo=`), `TD=`, `F=`, `NL=` and ngspice's `IC=` (a `ValueList` of four values) are `params`. O, U, Y and P have `model: ModelReference`; U's `l=` and `n=` and Y's and P's `len=` are `params`. T, O, Y and P have `port1` and `port2` properties (each port's nodes, then its reference node; on P a port is its X nodes and its reference), and P has `conductors` (X). U has three `nodes` and no ports. Y's and P's reference nodes are ground. |
| `LumpedLine` (xyce YTRANSLINE), a subclass of `TransmissionLine`; `IdealDelay` (YDELAY), `LinearDevice` (YLIN), `AcceleratedMass` (YACC), `Memristor` (YMEMRISTOR), subclasses of `Component` ([decision 0033](../decisions/0033-xyce-lines-and-y-types.md) items 7, 8 and 10) | The designator is `Y<type>!<name>` (decision X-D4). `LumpedLine` has two `nodes` (the input and the output port) and `model: ModelReference` (TRANSLINE); `LEN=` and `LUMPS=` are `params`. `IdealDelay` has four `nodes` with `output_nodes` and `control_nodes` properties and no model; `TD=`, `EXTRAPOLATION=`, `BPENABLED=` and `LINEARINTERP=` are `params`, a logical value written `TRUE` or `FALSE` an `Identifier`. `LinearDevice` has an even number of `nodes`, a `port_pairs` property (each port's `(+, -)` pair) and `model` (LIN), and no `params`. `AcceleratedMass` has three `nodes` with `acceleration`, `velocity` and `position` properties and no model; `V0=` and `X0=` are `params`. `Memristor` has two `nodes` and `model` (MEMRISTOR); `IVRELATION=` and `XO=` are `params`. Only an xyce parse produces them |
| `DigitalDevice` (xyce U), a subclass of `Component` ([decision 0034](../decisions/0034-xyce-digital-devices-and-exclusions.md) items 2 to 6) | The designator is Xyce's name, `U<type>!<name>`, with `!<N>` when the line writes `(N)` (`UINV!1`, `UAND!1!2`); its span covers the name, the type and a written `(N)`. `gate: Identifier` (the type as written), `input_count: NumericValue \| None` (N as written, `None` when absent) and `model: ModelReference` (DIG). The `nodes` are power, ground, inputs and outputs, with `power`, `ground`, `inputs` and `outputs` properties; `IC1=`, `IC2=` and `IC=` are `params`, `TRUE` or `FALSE` an `Identifier`, and two values of `IC=` a `ValueList`. Only an xyce parse produces it |
| `CodeModelDevice` (ngspice A; decision 0020 items 2 and 4) | `model: ModelReference` (the last name on the line), `ports: tuple[CodeModelPort, ...]`; `nodes` is every node of every port in order, without `null` and `%vnam` sources; `params == ()` (a code model's values are on its `.model`); a `control` property holds the `%vnam` sources, controlling references like F's |
| `CodeModelPort`, `CodeModelConnection` | `CodeModelPort.vector: bool`, `connections`, `span` (with the brackets of a vector), `port_type: str \| None` (a type before a vector, such as `%v[a b]` or `%vd [a b c d]`); `CodeModelConnection.port_type: str \| None` (as written: `%v`, `%vd`, `%vnam` …), `nodes` (one, or two for a differential type), `inverted` (a `~`), `null`, `source: ElementReference \| None` (a `%vnam`'s source) and `span` |
| `OsdiDevice` (ngspice N; decision 0020 item 6) | `model: ModelReference` (the last name before the first `name=value`); the instance parameters are `params` |
| `SpecialFunction` (LTspice A; decision 0020 items 3 and 7) | `function: Identifier` (one of the 13 names, as written); eight `nodes`, with `inputs` (1 to 5), `outputs` (6 and 7) and `common` (8) properties; the named parameters are `params` |
| `FrequencyAnalyzer` (LTspice `@`; decision 0020 item 7) | `impedance: Flag \| None` (`zm`), `reference_net` and `intermediate_net: Node \| None` (what `refnode=` and `intnode=` name: node references, not terminals); two `nodes`; `params` holds every named parameter, `flist=`, `pp=`, `nmax=` and `ac=` as a `ValueList` when they hold more than one value |
| `FraProbe` (LTspice `&`; decision 0020 item 8) | `analyzer: ElementReference` (`@` and the probe's suffix; its span is the probe's designator); four `nodes`, with `output_pair` and `input_pair` properties |
| `SubcktInstance` | `subckt: SubcktReference`; `params_keyword_span: Span \| None` (the `params:` of an LTspice or xyce line; decision 0040) |

Deviation from task 3.1: `AcSpec.magnitude` is required, because the manual requires ACMAG
after `AC` (§4.1).

## 2. Spec IDs (T7)

`NG-FLD-001` separators · `NG-NOD-001` names · `NG-NUM-001` numbers · `NG-NUM-002` trailing
letters · `NG-NUM-003` RKM · `NG-NUM-004` `µ` · `NG-VAL-001` formulas · `NG-PAR-001`
parameters, models, flags · `NG-RES-001` · `NG-CAP-001` · `NG-IND-001` · `NG-MUT-001` ·
`NG-SRC-001` · `NG-DIO-001` · `NG-SUB-001` · `NG-UNS-001` refused forms · `NG-XTR-001` the
transistor line shape · `NG-BJT-001` · `NG-MOS-001` · `NG-JFT-001` · `NG-MES-001` · `NG-CTL-001`
the shape of the dependent sources and switches · `NG-VCV-001` · `NG-VCC-001` · `NG-CCC-001` ·
`NG-CCV-001` · `NG-SWV-001` · `NG-SWC-001` · `NG-BEH-001` B · `NG-NLS-001` the expression forms of E
and G · `NG-TBL-001` TABLE · `NG-PLY-001` POLY · `NG-XSP-001` FREQ and the gates · `NG-TLL-001` T ·
`NG-LTR-001` O · `NG-URC-001` U · `NG-TXL-001` Y · `NG-CPL-001` P · `NG-COD-001` A · `NG-OSD-001` N. Every grammar
definition, including `_` sub-terminals, carries a `// spec:` marker.

## 3. Element grammar (field by field)

Every field rule begins with its separator (`SEP`, `CSEP` or `BS_CONT`, after optional gap
material) and returns one slot. `[x]` is optional and `x*` repeats.

| Manual form | Rule | Node fields |
|---|---|---|
| `RXXX n+ n- value [mname] params` (§3.3.1, §3.3.2) | `resistor: R_NAME node node r_value model? param* …` | `nodes`, `value`, `model`, `params` |
| `RXXX n+ n- mname params` (§3.3.2) | `R_NAME node node model param*` | `model`, `value=None` |
| `RXXX n+ n- r=value params` (§3.3.1, §3.3.4) | `R_NAME node node r_keyword_value param*` | `value`, `value_keyword` |
| C, L (§3.3.6–§3.3.13) | as R with `c_value`/`value` and `c_`/`l_keyword_value` | same |
| `CXXX n+ n- q='expr'` (§3.3.9) | `C_NAME node node c_charge (BRACE_FORMULA \| QUOTE_FORMULA) param*` | `charge`, `value=None` |
| `KXXX Lyyy Lzzz [Lwww…] value` (§3.3.12) | `mutual_coupling: K_NAME inductor_ref inductor_ref+ value` | `inductors`, `value` |
| `VXXX n+ n- [[DC] value] [AC mag [phase]]` (§4.1) | `V_NAME node node dc_spec? (ac_spec value?)? …` | `dc`, `dc_keyword`, `ac` |
| source function (§4.1.1–§4.1.9) | `stimulus`, `pwl_stimulus`, `external_kw`, each with `fn_list` and `fn_param` | `stimulus: SourceSpec` (`SourceSpec`: `name`, `name_span`, `args`, `params`, `span`, `forever`) |
| `DISTOF1`, `DISTOF2` (§4.1) | `distof1_kw`, `distof2_kw` | `distortion: tuple[SourceSpec, ...]` |
| `portnum`, `z0` (§4.1.11) | `port_param` | `params` |
| `DXXX n+ n- mname params [off]` (§7.2) | `diode: D_NAME node node model (param \| flag)*` | `model`, `params`, `flags` |
| `QXXX nc nb ne [ns [tj]] mname params [off]` (§7.3.1) | `bjt: Q_NAME node node node` then 1 to 3 `t_name`/`t_number`, the last a `t_name`, then `_ng_ttail` | `nodes`, `model`, `params`, `flags` |
| `MXXX nd ng ns [nb [tc]] mname params [off] [thermal]` (§7.6.1, §7.7) | `mosfet: M_NAME node node node` then as `bjt`, then `_ng_mtail` | `nodes`, `model`, `params`, `flags` |
| `JXXX nd ng ns mname [area] params [off]` (§7.4.1), `ZXXX` (§7.5.1) | `jfet`, `mesfet: …_NAME node node node t_name t_area? _ng_ttail` | `nodes`, `model`, `area`, `params`, `flags` |
| `EXXX n+ n- nc+ nc- value`, `GXXX … value <m=val>` (§4.2.2, §4.2.1) | `vcvs`, `vccs: …_NAME node node node node value`, then `ctl_m` on G | `nodes`, `value`, `params` |
| `EXXX n+ n- vol='expr'`, `GXXX n+ n- cur='expr'`, `value={expr}` (§5.2.1, §5.2.2, §5.3.1, §5.3.2) | `…_NAME node node e_form` (`g_form` on G) with a quoted or braced formula | `expression`, `form`, `value=None` |
| `TABLE {expr} = (x, y) …` (§5.2.3), E's four-node `TABLE` | `table_form` and `table4_form`, then `fn_list+` | `table`, `expression`, `form` |
| `POLY(N) …` on E, F, G, H (§5.5) | `poly_form poly_field*` | `nodes` (E, G) or `control` (F, H), `dimension`, `coefficients`, `form` |
| `FREQ {expr} …` (§5.2.6), `AND(N)` … `NOR(N)` (§5.2.7) | `freq_form freq_fmt* fn_list+`; `gate_form node+ fn_list+` (E only) | `table`, `expression` (FREQ), `dimension` (gates), `form` |
| `FXXX n+ n- vnam value <m=val>`, `HXXX n+ n- vnam value` (§4.2.3, §4.2.4) | `cccs`, `ccvs: …_NAME node node ctl_ref value`, then `ctl_m` on F; POLY as above | `nodes`, `control`, `value`, `params` |
| `SXXX n+ n- nc+ nc- model <ON|OFF>`, `WXXX n+ n- vnam model <ON|OFF>` (§3.3.15) | `vswitch`, `cswitch`, with `sw_state` | `nodes`, `control` (W), `model`, `flags` |
| `TXXX n1 n2 n3 n4 Z0=… TD=…` or `F=… [NL=…]`, `IC=v1,i1,v2,i2` (§6.1) | `lossless_line: T_NAME node node node node` then `t_param` and `ic_param` | `nodes`, `params` |
| `OXXX n1 n2 n3 n4 mname` (§6.2) | `lossy_line: O_NAME node node node node model` | `nodes`, `model` |
| `UXXX n1 n2 n3 mname l=len [n=lumps]` (§6.3) | `rc_line: U_NAME u_word+` then `u_param`: four names are a URC line, any other shape the digital U (`UnsupportedConstruct`) | `nodes`, `model`, `params` |
| `YXXX n1 0 n2 0 mname [len=…]` (§6.4.1) | `txl_line: Y_NAME node node node node model line_len*` | `nodes`, `model`, `params` |
| `PXXX ni1 … gnd1 no1 … gnd2 mname [len=…]` (§6.4.2) | `coupled_line: P_NAME t_name+ line_len*`; the last name is the model | `nodes`, `model`, `params` |
| `BXXX n+ n- v=expr \| i=expr [tc1=…] …` (§5.1) | `behavioral: B_NAME node node b_quantity` then a quoted or braced formula, or bare `B_PIECE`s, then `b_param*` | `quantity`, `expression`, `params` |
| `AXXX conn … mname` (§8.1) | `code_model: A_NAME a_port+` (`a_conn`, `a_vnam`, `a_vector`) | `ports`, `nodes`, `model` |
| `NXXX n1 n2 … mname params` (§9.3.1.6) | `osdi_device: N_NAME t_name t_name+ param*`; the last name is the model | `nodes`, `model`, `params` |
| `XXXX n1 [n2…] subnam params` (§2.6.3, §2.11.3) | `subckt_instance: X_NAME node (x_node \| x_last)` | `nodes`, `subckt`, `params` |
| `params:` (HSPICE) | `params_keyword` | raises `ParseError` |

An element line ends with `NL`, or with `eol` (blanks, comments or continuations, then `NL`).

**A model name is never a number** (decision 0024, extending decision 0021 item 1 and amending
decision 0004 item 5), on every letter of both dialects. Where only a name can stand (D's, S's and
W's model, ngspice's model after an R, C or L value, the last name of Q, M, J, Z, P and N, and the
model of O, U, Y and A), the lexer reads `2` or `4093` as a `WORD`, so the transformer refuses a
model that reads as `FIELD_NUMBER` (digits, then letters only: `2`, `4093`, `1k`, `4093B`, `1e3`,
`.5`, and with any Unicode letter, as `1μ`) with a `ParseError` at the model: "`2` is in the model's place
(…), and a model name cannot be a number". After an ngspice R, C or L value, a number with at most a
scale factor (`2`, `1k`, `1e3`) is the value given twice instead, and says so (#48). A digit-leading part number with digits after its
letters (`1n4148`, `2N2222`, `1N4148_OJ`, `4N25`) stays a model, and a subcircuit name is not
checked (`X1 a 4093` loads). ngspice reads a number after an R or C value as the value, and LTspice
runs a number as a D, S or W model; `discrepancies.md` of each dialect records both.

## 4. Spans

- The item `span` tiles the source like every top-level item: from the end of the previous
  item to the end of the element's last `NL`, so it includes leading blanks, every
  continuation line and every comment, those of a gap before a `+` line included (decision 0042).
- Sub-spans cover exactly their text, never a separator. These are what the edits replace:
  - `designator_span`: the designator;
  - each `Node.span`: the node name;
  - `value.span`: the number, or the formula with its delimiters (for `r=1k`, only `1k`);
  - `model.span`, `subckt.span`, each `ElementReference.span`: the name;
  - `ParamAssignment.name_span` and `value.span`: the name and the value, with `span` running
    from one to the other (it includes `=` and any blanks around it);
  - `AcSpec.span`: from `AC` to the last AC value.
- `trailing_comments` lists the span of every end-of-line comment of the element in source
  order, including comments on earlier lines of a continued element.

**Without parentheses** ([decision 0041](../decisions/0041-non-strict-mode.md)). In non-strict mode on ngspice and LTspice a function may be written as `SIN 0 1 1k`. `SourceSpec` then has `non_strict=True`; `name`, `args`, `params` and `span` are as for the parenthesised form, and `span` ends with the last argument or parameter. It is never true on xyce, for `EXTERNAL` or for LTspice's `PWL file=`.

## 5. LTspice

The rules are in [decision 0009](../decisions/0009-ltspice-dialect.md) items 3, 6, 7 and 9, and the syntax facts in [docs/grammars/ltspice/](../grammars/ltspice/README.md). The shapes above serve both dialects. What differs:

- **Spec IDs:** `LT-FLD-001`, `LT-NOD-001`, `LT-NUM-001` to `LT-NUM-004`, `LT-VAL-001`, `LT-RES-001`, `LT-CAP-001`, `LT-IND-001`, `LT-MUT-001`, `LT-SRC-001`, `LT-DIO-001`, `LT-SUB-001`, `LT-UNS-001`, `LT-XTR-001`, `LT-BJT-001`, `LT-MOS-001`, `LT-JFT-001`, `LT-MES-001`, `LT-CTL-001`, `LT-VCV-001`, `LT-VCC-001`, `LT-CCC-001`, `LT-CCV-001`, `LT-SWV-001`, `LT-SWC-001`, `LT-BEH-001` (B), `LT-NLS-001` (`value=`), `LT-TBL-001` (`table=`), `LT-PLY-001` (POLY), `LT-LAP-001` (`Laplace=`), `LT-TLL-001`, `LT-LTR-001`, `LT-URC-001`, `LT-SPF-001` (A), `LT-FRA-001` (`@`) and `LT-FRP-001` (`&`).
- **R, C, L:** no model form and no keyword form, so `model` and `value_keyword` are `None`. The parameter names of each letter are a closed list.
- **V, I:** `params` holds `Rser` and `Cpar` on V, and `R=` on I. `flags` holds I's `load`.
- **D:** `area` is the positional area; `area=` written out is a parameter.
- **Q, M, J, Z:** Q and M take 3 or 4 nodes, J and Z exactly 3. Q, J and Z take a positional `area`. Each letter's parameter names are a closed list (decision 0014 item 6), and M has no `thermal` flag. An embedded decimal such as `1n5` is an area only where no further name may follow.
- **E, F, G, H, S, W:** no parameter, except `window=`, `nfft=` and `mtol=` after E's and G's `Laplace=`. A switch's state may take a value (`off=1`). The other forms are `value=` and POLY after the output nodes, and `table=` and `Laplace=` after E's and G's control nodes (decisions 0016 and 0017); ngspice's `TABLE {expr}`, FREQ and the gates are not LTspice forms.
- **B:** the quantity may also be `R=` or `P=`, and an expression may be bare. `laplace=` may follow the expression (spec `LT-LAP-001`).
- **T, O, U (decision 0019):** T takes `Zo=` (or `Z0=`) and `Td=`, the reference's names; `F=`, `NL=`, `IC=`, `rel=` and `abs=` are refused. O is as on ngspice. U is only a URC line: three nodes, a model, `L=` and `N=`. A bare name in a T or U value (`Zo=z`, `L=len`) is refused with a message suggesting braces, as on every LTspice element (review R2). Y and P are not LTspice letters. The spec IDs are `LT-TLL-001`, `LT-LTR-001` and `LT-URC-001`.
- **A, `@`, `&` (decision 0020):** A is a special function, not a code model: eight nodes, then one of 13 names (`SpecialFunction`), then named parameters; another name is refused. `@` is a frequency response analyzer with two nodes and named parameters (`FrequencyAnalyzer`), and `&` its probe with four nodes (`FraProbe`). N is not an LTspice letter.
- **X:** open parameter names, with or without `params:`.
- **K:** three or more inductors, as in ngspice.
- **Numbers:** the embedded decimal is native (`notation == "rkm"`), and there is no `rkm` option.
- **Separators:** no comma separator and no `\\` continuation; see the comment rules in decision 0009 item 9.

## 6. Xyce

The rules are in [decision 0027](../decisions/0027-xyce-structure-names-and-values.md) items 5
and 6 (point 10 as amended by the maintainer: an R without a value is refused unless it is the
geometry form), and the syntax facts in [docs/grammars/xyce/](../grammars/xyce/README.md). X-M1
reads R, C, L, K, D, V, I and X with the shapes above, X-M3 P and X-M4 the transistors Q, M, J and Z
([decision 0031](../decisions/0031-xyce-transistors.md)), X-M5 E, F, G, H, B, S and W
([decision 0032](../decisions/0032-xyce-controlled-sources-and-switches.md)). What differs:

- **Spec IDs:** `XY-ELM-001` (node fields and instance parameters), `XY-RCL-001`, `XY-MUT-001`,
  `XY-DIO-001`, `XY-SRC-001` and `XY-SUB-001`; X-M3 `XY-SRC-002` to `XY-SRC-004` and `XY-POR-001`;
  X-M4 `XY-XTR-001`, `XY-BJT-001`, `XY-MOS-001`, `XY-JFT-001` and `XY-MES-001`; X-M5 `XY-CTL-001`,
  `XY-VCV-001`, `XY-VCC-001`, `XY-CCC-001`, `XY-CCV-001`, `XY-NLS-001`, `XY-TBL-001`, `XY-PLY-001`,
  `XY-BEH-001`, `XY-FML-002`, `XY-SWV-001`, `XY-SWC-001` and `XY-SWG-001`.
- **Fields:** a node field may hold a `:` path into an instance (`X1:m`, decision X-D2); a
  designator, a model and a subcircuit name may not. An instance value may be a bare expression
  without blanks, a `Formula` with no delimiter (decision X-D5). No comma separates fields.
- **R, C, L:** the model right after the nodes, then the value; the value may be the parameter
  `R=`, `C=` or `L=` instead, recorded in `value`, `value_keyword` and `value_keyword_span` and
  left out of `params`; each has its own keyword terminal, and so has C's charge `Q=`. A second
  value keyword, a second charge and any instance parameter written twice are refused (Xyce
  silently uses one of the values; R1 review), on D and X too.
  `R` needs a value unless it has a model and `L=`, `W=` optional (its `value` is then `None`); C
  needs a value, `C=`, `Q=` (the expression in `charge`) or `L=`; L needs a value. `TC=a,b` is a
  `ValueList`. The ngspice order, a value written twice and the long keywords are refused.
- **K:** one or more inductors, the coupling, then an optional CORE `model`; one inductor needs
  it.
- **D:** as LTspice's: `area` is the positional area, and `OFF` may take a value (`OFF=1`).
- **V, I:** `[DC] value`, then `AC magnitude [phase]`, then at most one transient function
  (X-M3, decision 0030): PULSE, SIN, EXP, SFFM, PAT (DATA an `Identifier` in `args`, `R=` in
  `params`) and PWL (pairs, or `FILE` in `params`; `TD=`, `R=`); no parameter or distortion. A
  bare `AC` is refused.
- **P** (X-M3, decision 0030 item 6): `PortSource`, a sibling of V and I: V's parts, with
  `port=` (required) and `Z0=` in `params` between the DC and AC parts.
- **Q, M, J, Z** (X-M4, decision 0031): `BipolarTransistor`, `Mosfet`, `Jfet` and `Mesfet` as
  above, counted by letter: Q 3 to 5 nodes (a bracketed `[s]` is a node of that name), M 3 to 7, J
  and Z 3. `area` is Q's, J's and Z's positional area (`area=` is a parameter, not both); M has
  none. `flags` holds `OFF` (also `OFF=v`) on Q and M; J and Z have no flag. `IC=` is a
  `ValueList` of at most two values on Q and five on M; `TNODEOUT=` an ordinary parameter. Each
  letter's parameters are a closed list, the union of its levels' tables; the node count against
  the model's LEVEL is the document layer's `NODE_COUNT_MISMATCH`.
- **E, F, G, H, B, S, W** (X-M5, decision 0032): the nodes of decisions 0015 to 0017, with
  xyce's forms: a gain that is a number or a delimited formula; `VALUE=`, `VOL=` (E) and `CUR=`
  (G), TABLE and B's `V=`/`I=` with a braced, quoted or bare expression (`Formula`, delimiter
  `""` when bare); POLY without control pairs, its coefficients numbers, at least one; closed
  parameter lists by form. S is a `VoltageSwitch` with four nodes or an `ExpressionSwitch` with
  two and `CONTROL=`; W a `CurrentSwitch`; no switch takes instance parameters.
- **X:** `PARAMS:` optional, `M=` an ordinary parameter.

## Behavioural expressions (decision 0016)

An expression is a `Formula`. In quotes or braces it has that `delimiter` and its `text` is
inside them; bare, `delimiter` is `""` and the span covers the text as written, blanks and `+`
continuations included. A bare expression ends at the line end or before the first blank that
is followed by a name and `=` (not `==`), so a trailing parameter ends it and an unknown one is
refused. In the grammar a bare expression is one `B_PIECE` per physical line (P13).

Refused with their own message: two quantities on one B line, a B line with no expression,
ngspice's `r=` and `p=` on B, a bare expression after ngspice's `vol=` or `cur=`, and on LTspice
`Rpar=` on a `V=` or `P=` B, ngspice's `vol=` and its `TABLE {...} =`. The forms of decision 0017
(TABLE, POLY, Laplace, FREQ and AND/OR/NAND/NOR) are read as in section 1.
