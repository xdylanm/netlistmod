"""Build strict dialect parsers and parse source-preserving netlists."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from functools import lru_cache
from importlib.resources import files
from typing import Final

from lark import Lark, Token, Tree
from lark.exceptions import UnexpectedCharacters, UnexpectedToken
from lark.parsers.lalr_interactive_parser import InteractiveParser

from netlistmod.dialects import _XYCE, Dialect
from netlistmod.errors import ParseError, UnsupportedConstruct
from netlistmod.grammar._parser_cache import load_parser
from netlistmod.grammar.mode import ReadMode
from netlistmod.source import SourceText

GRAMMARS: Final[dict[Dialect, tuple[str, ...]]] = {
    Dialect.NGSPICE: ("core.lark", "ngspice.lark"),
    Dialect.LTSPICE: ("core.lark", "ltspice.lark"),
    _XYCE: ("core.lark", "xyce.lark"),
}
# The fragment non-strict mode appends to each dialect's overlay (the last file above).
RELAXED_GRAMMARS: Final[dict[Dialect, str]] = {
    Dialect.NGSPICE: "ngspice-relaxed.lark",
    Dialect.LTSPICE: "ltspice-relaxed.lark",
    _XYCE: "xyce-relaxed.lark",
}
_PENDING_DIALECTS: Final[frozenset[Dialect]] = frozenset()
_DEVICE_MATRICES: Final[dict[Dialect, str]] = {
    Dialect.NGSPICE: "ngspice-devices.json",
    Dialect.LTSPICE: "ltspice-devices.json",
    _XYCE: "xyce-devices.json",
}

# Opener terminal, or the rule whose first token is the opener -> (block name, closing keyword).
# Used only to explain an unterminated block.
_BLOCKS: Final[dict[Dialect, dict[str, tuple[str, str]]]] = {
    Dialect.NGSPICE: {
        "CONTROL_KW": (".control", ".endc"),
        "IF_KW": (".if", ".endif"),
        "SUBCKT_KW": (".subckt", ".ends"),
        "subckt_header": (".subckt", ".ends"),
    },
    Dialect.LTSPICE: {
        "MACHINE_KW": (".machine", ".endmachine"),
        "SUBCKT_KW": (".subckt", ".ends"),
        "subckt_header": (".subckt", ".ends"),
    },
    _XYCE: {
        "SUBCKT_KW": (".SUBCKT", ".ENDS"),
        "subckt_header": (".SUBCKT", ".ENDS"),
        "lib_open": (".LIB", ".ENDL"),
        "DATA_BLOCK_KW": (".DATA", ".ENDDATA"),
    },
}
# Opening parenthesis terminals; an unclosed one is reported at the opener when the line ends.
_OPEN_PARENS: Final[frozenset[str]] = frozenset(
    {"LPAR", "V_OPEN", "VOLTAGE_OPEN", "CURRENT_OPEN", "CURRENT_VARIANT_OPEN"}
)
_LINE_ENDS: Final[frozenset[str]] = frozenset({"$END", "NL", "LINE_END"})
_END_OF_INPUT = "$END"
_TERMINAL_NAMES: Final[dict[str, str]] = {
    "$END": "end of input",
    "LINE_END": "end of line",
    "NL": "end of line",
    "BS_CONT": "`\\\\` continuation onto a line of statement text",
    "END_KW": "`.end`",
    "ENDC_KW": "`.endc`",
    "ENDIF_KW": "`.endif`",
    "CONTROL_KW": "`.control`",
    "IF_KW": "`.if`",
    "INCLUDE_KW": "`.include`",
    "LIB_KW": "`.lib`",
    "ENDL_KW": "`.endl`",
    "TITLE_KW": "`.title`",
    "TITLE_TEXT": "title text",
    "TITLE_ARG": "title text",
    "TITLE_COMMAND": "title text",
    "COMMENT_LINE": "comment line (`*`)",
    "DOT_NAME": "dot-command",
    "BLOCK_DOT_NAME": "dot-command",
    "BLOCK_TEXT": "text",
    "TEXT": "text",
    "QUOTED": "quoted text",
    "TRAILING_COMMENT": "trailing comment (`;`, `$` or `//`)",
    "SEP": "field separator",
    "_JOIN": "field separator",
    "MODEL_NOISELESS_KW": "`noiseless`",
    "CSEP": "`,` field separator",
    "EQ": "`=`",
    "WORD": "name",
    "NUMBER": "number",
    "RKM_R": "RKM value",
    "RKM_R_MEGA": "RKM value",
    "RKM_R_MILLI": "RKM value",
    "RKM_C": "RKM value",
    "RKM_C_FARAD": "RKM value",
    "BRACE_FORMULA": "`{expression}`",
    "QUOTE_FORMULA": "`'expression'`",
    "STRING_VALUE": '`"string"`',
    "OFF_KW": "`off`",
    "R_NAME": "resistor (`R`)",
    "C_NAME": "capacitor (`C`)",
    "L_NAME": "inductor (`L`)",
    "K_NAME": "coupling (`K`)",
    "V_NAME": "voltage source (`V`)",
    "I_NAME": "current source (`I`)",
    "D_NAME": "diode (`D`)",
    "Q_NAME": "bipolar transistor (`Q`)",
    "M_NAME": "MOSFET (`M`)",
    "J_NAME": "JFET (`J`)",
    "Z_NAME": "MESFET (`Z`)",
    "FIELD_NUMBER": "number",
    "FIELD_EMBEDDED": "number",
    "IC_PARAM_KW": "`ic=`",
    "THERMAL_KW": "`thermal`",
    "TNODEOUT_KW": "`tnodeout`",
    "Q_IC_KW": "`ic=`",
    "E_NAME": "voltage-controlled voltage source (`E`)",
    "G_NAME": "voltage-controlled current source (`G`)",
    "F_NAME": "current-controlled current source (`F`)",
    "H_NAME": "current-controlled voltage source (`H`)",
    "S_NAME": "voltage-controlled switch (`S`)",
    "W_NAME": "current-controlled switch (`W`)",
    "ON_KW": "`on`",
    "CTL_M_KW": "`m=`",
    "GAIN_KW": "`gain=`",
    "E_FORM_KW": "`vol=` or `value`",
    "G_FORM_KW": "`cur=` or `value`",
    "VALUE_FORM_KW": "`value=`",
    "VALUE_WORD_KW": "`value`",
    "OPEN_FORMULA": "unclosed expression",
    "B_NAME": "behavioral source (`B`)",
    "B_QUANTITY_KW": "behavioral source quantity",
    "B_LT_QUANTITY_KW": "behavioral source quantity",
    "B_PARAM_KW": "behavioral source parameter",
    "TABLE_KW": "`TABLE`",
    "LAPLACE_KW": "`Laplace=`",
    "LAP_PARAM_KW": "`window=`, `nfft=` or `mtol=`",
    "TABLE4_KW": "`TABLE`",
    "TABLE_BARE_KW": "`TABLE`",
    "POLY_KW": "`POLY`",
    "POLY_DIM": "the dimension of `POLY`",
    "FREQ_KW": "`FREQ`",
    "FREQ_FMT_KW": "a FREQ format word (`DB`, `MAG`, `DEG`, `RAD`, `R_I`)",
    "GATE_KW": "`AND`, `OR`, `NAND` or `NOR`",
    "B_PIECE": "expression",
    "Q_PARAM_KW": "bipolar transistor parameter",
    "M_PARAM_KW": "MOSFET parameter",
    "J_PARAM_KW": "JFET parameter",
    "Z_PARAM_KW": "MESFET parameter",
    "PCHAN_KW": "`pchan`",
    "NCHAN_KW": "`nchan`",
    "DOTTED_VALUE": "dotted value",
    "T_NAME": "lossless transmission line (`T`)",
    "O_NAME": "lossy transmission line (`O`)",
    "U_NAME": "uniform RC line (`U`)",
    "Y_NAME": "TXL transmission line (`Y`)",
    "P_NAME": "coupled transmission line (`P`)",
    "T_PARAM_KW": "transmission line parameter",
    "T_UNLISTED_KW": "transmission line parameter",
    "U_WORD": "name",
    "U_PARAM_KW": "`l=` or `n=`",
    "U_BARE": "parameter name",
    "LEN_KW": "`len=`",
    "NOSTEPLIMIT_KW": "`nosteplimit`",
    "STEPLIMIT_KW": "`steplimit`",
    "NOCONTROL_KW": "`nocontrol`",
    "LININTERP_KW": "`lininterp`",
    "MIXEDINTERP_KW": "`mixedinterp`",
    "TRUNCNR_KW": "`truncnr`",
    "TRUNCDONTCUT_KW": "`truncdontcut`",
    "A_NAME": "code model (`A`)",
    "A_TYPE": "port type (`%v`, `%i`, `%g`, `%h` or `%d`)",
    "A_DTYPE": "differential port type (`%vd`, `%id`, `%gd` or `%hd`)",
    "A_VNAM": "`%vnam`",
    "A_NOT": "`~`",
    "A_NOT_BLANK": "`~`",
    "A_PCOMMA": "`,`",
    "A_PARAM_KW": "parameter name",
    "VEC_OPEN": "`[`",
    "VEC_CLOSE": "`]`",
    "BOOL_KW": "`TRUE` or `FALSE`",
    "N_NAME": "OSDI device (`N`)",
    "SF_FUNCTION_KW": "special function name (`BUF`, `AND`, `OR`, `XOR`, `SCHMITT`, `DFLOP`, "
    "`SRFLOP`, `VARISTOR`, `MODULATOR`, `OTA`, `PHASEDET`, `COUNTER` or `SAMPLEHOLD`)",
    "FRA_NAME": "frequency response analyzer (`@`)",
    "FRA_PARAM_KW": "frequency response analyzer parameter",
    "FRA_NET_KW": "`refnode=` or `intnode=`",
    "FRA_UNLISTED_KW": "parameter name",
    "ZM_KW": "`zm`",
    "PROBE_NAME": "frequency response probe (`&`)",
    "X_NAME": "subcircuit call (`X`)",
    "L_REF": "inductor name (`L...`)",
    "R_KW": "`r=`",
    "RESISTANCE_KW": "`resistance=`",
    "C_KW": "`c=`",
    "CAPACITANCE_KW": "`capacitance=`",
    "L_KW": "`l=`",
    "INDUCTANCE_KW": "`inductance=`",
    "Q_KW": "`q=`",
    "DC_KW": "`DC`",
    "AC_KW": "`AC`",
    "PULSE_KW": "`PULSE`",
    "SIN_KW": "`SIN`",
    "SINE_KW": "`SINE`",
    "EXP_KW": "`EXP`",
    "PWL_KW": "`PWL`",
    "SFFM_KW": "`SFFM`",
    "AM_KW": "`AM`",
    "TRNOISE_KW": "`TRNOISE`",
    "TRRANDOM_KW": "`TRRANDOM`",
    "EXTERNAL_KW": "`EXTERNAL`",
    "DISTOF1_KW": "`DISTOF1`",
    "DISTOF2_KW": "`DISTOF2`",
    "PORT_KW": "`portnum` or `z0`",
    "FN_PARAM_KW": "a function's named parameter",
    "TRIGGER_KW": "`Trigger=`",
    "TRIP_KW": "`tripdv=` or `tripdt=`",
    "TRIGGER_EXPR": "trigger expression",
    "PWL_FACTOR_KW": "scale factor",
    "PWL_FILE_KW": "`file=`",
    "FILE_PATH": "file path",
    "REPEAT_KW": "`REPEAT`",
    "FOR_KW": "`FOR`",
    "FOREVER_KW": "`FOREVER`",
    "ENDREPEAT_KW": "`ENDREPEAT`",
    "WAVEFILE_KW": "`wavefile=`",
    "TBL_KW": "`tbl=`",
    "I_STEP_KW": "`step`",
    "PARAMS_KW": "`params:`",
    "PARAM_KW": "`.param`",
    "PARAM_NAME": "parameter name",
    "TIME_KW": "`time`",
    "TEMPER_KW": "`temper`",
    "HERTZ_KW": "`hertz`",
    "BARE_EXPR": "bare expression",
    "MODEL_KW": "`.model`",
    "LPAR": "`(`",
    "RPAR": "`)`",
    "SUBCKT_KW": "`.subckt`",
    "ENDS_KW": "`.ends`",
    "ZERO_PORT": "`0`",
    "TRAN_KW": "`.tran`",
    "UIC_KW": "`uic`",
    "DOT_AC_KW": "`.ac`",
    "DEC_KW": "`dec`",
    "OCT_KW": "`oct`",
    "LIN_KW": "`lin`",
    "DOT_DC_KW": "`.dc`",
    "OP_KW": "`.op`",
    "OPTIONS_KW": "`.options`",
    "OPTION_KW": "`.option`",
    "TEMP_KW": "`.temp`",
    "IC_KW": "`.ic`",
    "NODESET_KW": "`.nodeset`",
    "V_OPEN": "`v(`",
    "ALL_KW": "`all`",
    "SAVE_KW": "`.save`",
    "OUTPUT_VECTOR": "output vector",
    "VOLTAGE_OPEN": "`v(` (or `vr(`, `vi(`, `vm(`, `vp(`, `vdb(`)",
    "CURRENT_OPEN": "`i(`",
    "CURRENT_VARIANT_OPEN": "`ir(`, `ii(`, `im(`, `ip(` or `idb(`",
    "MEAS_KW": "`.meas`",
    "MEASURE_KW": "`.measure`",
    "TRAN_ANALYSIS_KW": "`tran`",
    "SP_KW": "`sp`",
    "GLOBAL_KW": "`.global`",
    "EMBEDDED": "embedded-decimal value",
    "BARE_FORMULA": "expression",
    "TC_KW": "`tc=`",
    "R_PARAM_KW": "resistor parameter",
    "C_PARAM_KW": "capacitor parameter",
    "L_PARAM_KW": "inductor parameter",
    "V_PARAM_KW": "`Rser=` or `Cpar=`",
    "D_PARAM_KW": "diode parameter",
    "FLUX_KW": "`Flux=`",
    "HYSTERETIC_KW": "hysteretic core parameter",
    "LOAD_KW": "`load`",
    "I_R_KW": "`R=`",
    "AKO_REF": "`ako:` base model",
    "MODEL_TEXT_KW": "`mfg=` or `type=`",
    "MODEL_BARE": "bare word",
    "R_TEXT_KW": "`mfg=` or `pn=`",
    "C_TEXT_KW": "`mfg=`, `pn=` or `type=`",
    "L_TEXT_KW": "`mfg=` or `pn=`",
    "NOISELESS_KW": "`noiseless`",
    "TOP_DOT_NAME": "dot-command",
    "INC_KW": "`.inc`",
    "MACHINE_KW": "`.machine`",
    "ENDMACHINE_KW": "`.endmachine`",
    "TRAN_MODIFIER_KW": "`.tran` modifier",
    "LIST_KW": "`list`",
    "FILE_KW": "`file=`",
    "FILE_NAME": "file name",
    "OPT_KW": "`.opt`",
    "DEVICE_CURRENT_OPEN": "device current (`Id(` and so on)",
    "SAVE_PATTERN": "name with a wildcard",
    "NOISE_KW": "`noise`",
    "OP_ANALYSIS_KW": "`op`",
    "STEP_KW": "`.step`",
    "STEP_PARAM_KW": "`param`",
    "STEP_TEMP_KW": "`temp`",
    "STEP_MODEL_REF": "model(parameter)",
}
# Where a dialect's terminal means something else than in the table above.
_DIALECT_TERMINAL_NAMES: Final[dict[Dialect, dict[str, str]]] = {
    Dialect.NGSPICE: {},
    Dialect.LTSPICE: {
        "TRAILING_COMMENT": "trailing comment (`;`, or `$` with a space on both sides)",
        "COMMENT_LINE": "comment line (`*` or `;`)",
        "VOLTAGE_OPEN": "`v(`",
    },
    _XYCE: {
        "END_KW": "`.END`",
        "COMMENT_LINE": "comment line (`*` or `;`)",
        "TRAILING_COMMENT": "comment (`;`)",
        "INDENTED_LINE": "indented line",
        "INDENTED_TRAILING": "indented line",
        "PLUS_LINE": "continuation line (`+`)",
        "REST_TEXT": "text",
        "GLOBAL_KW": "`.GLOBAL`",
        "PREPROCESS_KW": "`.PREPROCESS`",
        "REPLACEGROUND_KW": "`REPLACEGROUND`",
        "ADDRESISTORS_KW": "`ADDRESISTORS`",
        "ONETERMINAL_KW": "`ONETERMINAL`",
        "NODCPATH_KW": "`NODCPATH`",
        "REMOVEUNUSED_KW": "`REMOVEUNUSED`",
        "XY_SAVE_KW": "`.SAVE`",
        "XY_PRINT_KW": "`.PRINT`",
        "TRUE_KW": "`TRUE`",
        "FALSE_KW": "`FALSE`",
        "DIG_TYPE": "digital device type",
        "DIG_COUNT": "number of inputs",
        "DIG_WORD": "`TRUE` or `FALSE`",
        "NODE_WORD": "node name",
        "EXPR_NUMBER": "number",
        "BLANK_TAIL": "blank inside a value",
        "RESERVED_NAME": "reserved word",
        "CONSTANT_NAME": "logical constant",
        "FUNC_OPEN": "function name and `(`",
        "BUILTIN_OPEN": "function name and `(`",
        "FUNC_KW": "`.FUNC`",
        "GLOBAL_PARAM_KW": "`.GLOBAL_PARAM`",
        "PARAM_KW": "`.PARAM`",
        "SUBCKT_KW": "`.SUBCKT`",
        "ENDS_KW": "`.ENDS`",
        "MODEL_KW": "`.MODEL`",
        "PARAMS_KW": "`PARAMS:`",
        "INC_KW": "`.INC`",
        "INCL_KW": "`.INCL`",
        "INCLUDE_KW": "`.INCLUDE`",
        "LIB_KW": "`.LIB`",
        "ENDL_KW": "`.ENDL`",
        "PATH_FIELD": "file path or name",
        "INST_KEY": "parameter name and `=`",
        "DEFAULT_NAME": "parameter name and `=`",
        "RESERVED_DEFAULT": "reserved word",
        "CONSTANT_DEFAULT": "logical constant",
        "R_VALUE_KW": "`R=`",
        "C_VALUE_KW": "`C=`",
        "L_VALUE_KW": "`L=`",
        "Q_KW": "`Q=`",
        "OFF_VALUE_KW": "`OFF=`",
        "XFN_KW": "`PULSE`/`SIN`/`EXP`/`SFFM`",
        "PAT_KW": "`PAT`",
        "PWL_NAME_KW": "`PWL`",
        "PAT_BITS": "bit string (`b0101`)",
        "PWL_FILE_KW": "`FILE`",
        "PWL_PATH": "file path",
        "TD_KW": "`TD=`",
        "PORT_KW": "`port=`",
        "Z0_KW": "`Z0=`",
        "DC_KW": "`DC`",
        "AC_KW": "`AC`",
        "TRAN_KW": "`.TRAN`",
        "UIC_KW": "`UIC`",
        "NOOP_KW": "`NOOP`",
        "SCHEDULE_FORMULA": "`{schedule(...)}`",
        "DOT_AC_KW": "`.AC`",
        "DEC_KW": "`DEC`",
        "OCT_KW": "`OCT`",
        "LIN_KW": "`LIN`",
        "DATA_KW": "`DATA=`",
        "DOT_DC_KW": "`.DC`",
        "LIST_KW": "`LIST`",
        "OP_KW": "`.OP`",
        "STEP_KW": "`.STEP`",
        "STEP_PARAM_KW": "`param`",
        "OPTIONS_KW": "`.OPTIONS`",
        "OPTION_KW": "`.OPTION`",
        "OPT_PACKAGE_KW": "`.OPTIONS` package",
        "OPT_KEY": "option name and `=`",
        "IC_KW": "`.IC`",
        "DCVOLT_KW": "`.DCVOLT`",
        "NODESET_KW": "`.NODESET`",
        "V_OPEN": "`V(`",
        "IC_CURRENT_OPEN": "`I(`",
        "ALL_KW": "`all=`",
        "MEAS_KW": "`.MEAS`",
        "MEASURE_KW": "`.MEASURE`",
        "MEAS_MODE_KW": "`.MEASURE` mode",
        "PRINT_TYPE_KW": "`.PRINT` type",
        "FIELD_TEXT": "text",
        "DATA_BLOCK_KW": "`.DATA`",
        "ENDDATA_KW": "`.ENDDATA`",
        # The designators and keywords that mean something else on ngspice (X-M8 B2; decision
        # 0035 item 7), and the xyce terminals that no other table names.
        "P_NAME": "port (`P`)",
        "U_NAME": "digital device (`U`)",
        "S_NAME": "switch (`S`)",
        "CONTROL_KW": "`CONTROL=`",
        "E_FORM_KW": "`VALUE=` or `VOL=`",
        "G_FORM_KW": "`VALUE=` or `CUR=`",
        "Y_TRANSLINE": "lumped transmission line (`YTRANSLINE`)",
        "Y_DELAY": "ideal delay (`YDELAY`)",
        "Y_LIN": "linear device (`YLIN`)",
        "Y_ACC": "accelerated mass (`YACC`)",
        "Y_MEMRISTOR": "memristor (`YMEMRISTOR`)",
        "YTL_PARAM_KW": "`YTRANSLINE` parameter",
        "YDL_PARAM_KW": "`YDELAY` parameter",
        "YDL_WORD": "name",
        "YAC_PARAM_KW": "`YACC` parameter",
        "YMR_PARAM_KW": "`YMEMRISTOR` parameter",
        "DIG_IC_KW": "`IC=`",
        "DIG_PARAM_KW": "`IC1=` or `IC2=`",
        "GAIN_KEY": "parameter name and `=`",
        "JZ_PARAM_KW": "JFET or MESFET parameter",
        "EV_PARAM_KW": "`RCCONST=` or `SMOOTHBSRC=`",
        "G_PARAM_KW": "`M=`",
        "E_FORM_WORD": "`VALUE` or `VOL` without `=`",
        "G_FORM_WORD": "`VALUE` or `CUR` without `=`",
        "POLY_WORD": "`POLY`",
        "T_NOEQ_KW": "`Z0`, `ZO`, `TD`, `F` or `NL` without `=`",
        "RU_LETTER": "device letter (`C`, `D`, `I`, `L`, `M`, `Q`, `R` or `V`)",
        "MODEL_WORD": "word",
        "B_BARE_FORMULA": "expression",
        "B_BRACE_FORMULA": "`{expression}`",
    },
}
# Whether a dot-command that no terminal matches at the start of a line is outside the dialect's
# closed list (decision 0009; xyce, decision 0028 item 1).
_CLOSED_DOT_COMMANDS: Final[dict[Dialect, bool]] = {
    Dialect.NGSPICE: False,
    Dialect.LTSPICE: True,
    _XYCE: True,
}
# Whether that refusal lists what the parser expected: on LTspice (decision 0009, unchanged); not
# on xyce, so that a dot-command outside the list reads the same whether the parser stops at its
# first character (`.temp`) or inside it after a keyword that is its start (`.steps`, `.optionsx`;
# R1 review N1).
_DOT_COMMAND_EXPECTED: Final[dict[Dialect, bool]] = {
    Dialect.NGSPICE: True,
    Dialect.LTSPICE: True,
    _XYCE: False,
}
# Whether the parser stopping inside the first word of a line that begins with `.` means that word
# is outside the closed list: xyce has no generic dot-command terminal, so a keyword that is a
# string matches the start of a longer word (`.op` in `.opt` or `.optoins`, `.end` in `.endc`) and
# the parser stops after it. Every keyword ends at a blank, `;` or the line end.
_DOT_WORD_PREFIXES: Final[dict[Dialect, bool]] = {
    Dialect.NGSPICE: False,
    Dialect.LTSPICE: False,
    _XYCE: True,
}
# What to write instead of a dot-command outside the closed list, by its case-folded name.
_DOT_COMMAND_HINTS: Final[dict[Dialect, dict[str, str]]] = {
    Dialect.NGSPICE: {},
    Dialect.LTSPICE: {},
    _XYCE: {
        ".temp": (
            "set the temperature with `.STEP TEMP ...` (Xyce reference manual §2.1.36 p155) or "
            "`.OPTIONS DEVICE TEMP=` (Xyce reference manual §2.1.25.1 p98)"
        ),
        ".probe": "write `.PRINT ... FORMAT=PROBE` (Xyce reference manual §6.1.4 p843)",
        ".title": "the first line of the netlist is its title (Xyce users' manual §4.1.3.1 p42)",
        ".opt": "write `.OPTIONS` and a package (Xyce reference manual §2.1.25 p96)",
    },
}
_DOT_WORD = re.compile(r"\.[^ \t\r\n;]*")
# The letters whose element lines are named by a type written as the first field (xyce's Y,
# decision 0033 items 2 and 3), and the types the dialect's grammar reads. A line of such a letter
# whose first field the parser does not read is refused by the type's own entry in the device
# matrix (`excluded`, out of scope on the dialect), or as not a type of the dialect; the letter's
# own entry is not used.
_TYPED_LETTERS: Final[dict[Dialect, dict[str, tuple[str, ...]]]] = {
    Dialect.NGSPICE: {},
    Dialect.LTSPICE: {},
    _XYCE: {"Y": ("YTRANSLINE", "YDELAY", "YLIN", "YACC", "YMEMRISTOR")},
}
# What to write instead of an excluded type (decision 0034 item 11). A letter as a type is the
# letter's own device, but Xyce 7.10 makes YF and YH its B device (F's and H's own forms stop) and
# YP its V device; a `port=` makes YP and YV a port, which the library reads on P; YRES is R's
# first level (X-M7 B3 probes).
_EXCLUDED_TYPE_HINTS: Final[dict[Dialect, dict[str, str]]] = {
    Dialect.NGSPICE: {},
    Dialect.LTSPICE: {},
    _XYCE: {
        **dict.fromkeys(
            ("YADD", "YAND", "YBUF", "YDFF", "YDLTCH", "YINV", "YJKFF")
            + ("YNAND", "YNOR", "YNOT", "YNXOR", "YOR", "YTFF", "YXOR"),
            "write a U line",
        ),
        **{f"Y{letter}": f"write a {letter} line" for letter in "BCDGJQTZ"},
        **{f"Y{letter}": f"write an {letter} line" for letter in "EILMORS"},
        "YF": "write a B line",
        "YH": "write a B line",
        **dict.fromkeys(("YP", "YV"), "write a V line, or a P line for a `port=`"),
        "YRES": "write an R line",
    },
}
# First fields that are the dialect's internal names, not types a line may write, with what to
# write instead (decision 0034 item 10). `YMIN!K1` is how Xyce names a K line's inductor.
_INTERNAL_TYPE_HINTS: Final[dict[Dialect, dict[str, str]]] = {
    Dialect.NGSPICE: {},
    Dialect.LTSPICE: {},
    _XYCE: dict.fromkeys(
        ("YMIL", "YMIN"), "an Xyce internal name for a mutual inductor: write a K line"
    ),
}
# What a line of a typed letter whose first field is a name (`Y1`) is in another dialect.
_TYPED_LETTER_NAMES: Final[dict[Dialect, dict[str, str]]] = {
    Dialect.NGSPICE: {},
    Dialect.LTSPICE: {},
    _XYCE: {"Y": "reads like ngspice's TXL line: on Xyce write T or YTRANSLINE"},
}
_FIRST_FIELD = re.compile(r"[^ \t\r\n;]*")
# Why a comma where the parser stopped is refused, on a dialect whose statements read no comma
# outside the places its grammar names (`.PARAM` on xyce).
_COMMA_REASONS: Final[dict[Dialect, str | None]] = {
    Dialect.NGSPICE: None,
    Dialect.LTSPICE: None,
    _XYCE: (
        "a comma between fields: this line takes its fields separated by blanks (Xyce 7.10 stops "
        "on a comma in `PARAMS:` and in a `.MODEL` line)"
    ),
}
_MISSING_END = (
    "the netlist must end with `.end`, which is missing; strict=False reads it without, and "
    "Library loads a library file"
)
_INCOMPLETE_LINE = "this line ends too early"
_AFTER_END = "the {noun} ends at `.end`: only blank lines may follow it"
# What a section of a library file holds that ends no netlist and closes nothing.
_END_IN_SECTION = (
    "`.end` cannot stand in a section: close the section with `.endl`, and keep `.end` for the "
    "end of the file"
)
_STRAY_ENDL = "this `.endl` closes no section: sections are `.lib name` ... `.endl`, not nested"
_END_LINE = re.compile(r"^\.end(?![a-z0-9_-])", re.I | re.M)
_END_LINE_INDENTED = re.compile(r"^[ \t]*\.end(?![a-z0-9_-])", re.I | re.M)
_SECTION_BOUND = re.compile(
    r"^[ \t]*\.(?:(lib)[ \t]+[^ \t\r\n;$]+[ \t]*(?:(?:[;$]|//)[^\r\n]*)?\r?$|endl(?![a-z0-9_-]))",
    re.I | re.M,
)
# What is added to the refusal of line 1 of a library file.
_NO_TITLE = "a library file has no title line: load a netlist with Netlist"
# A comment marker that the dialect does not read at a line's start is not a title someone wrote.
_COMMENT_STARTS: Final = (";", "$", "//")
_STAR_COMMENT = "a whole-line comment starts with `*`"
# May stand after any field, so they do not tell a reader what a line that ended early is missing.
_FIELD_PUNCTUATION: Final[frozenset[str]] = frozenset(
    {"SEP", "CSEP", "_JOIN", "BS_CONT", "TRAILING_COMMENT", "INDENTED_TRAILING"}
)
# The ngspice element lines with refused forms that no grammar rule recognises, which the loader
# names after the parser stops (carried from M15b to M17 into M18): their designator terminals.
_NAMED_REFUSAL_LINES: Final[frozenset[str]] = frozenset(
    {"E_NAME", "G_NAME", "T_NAME", "Y_NAME", "P_NAME", "A_NAME"}
)
_GATE_WORD = re.compile(r"(?:and|or|nand|nor)", re.IGNORECASE)
_FOUR_NODE_TABLE = re.compile(r"table[ \t]*[=(]", re.IGNORECASE)
_M_PARAM = re.compile(r"m[ \t]*=", re.IGNORECASE)
_VALUE_START: Final[frozenset[str]] = frozenset("0123456789+-.{'")
_COMMA_AFTER_PARAMS = (
    'a comma right after `params:`: LTspice stops on it ("Expected end of line here" on '
    '`.subckt`, "syntax error" on X); write the first parameter after a blank, '
    "`params: r=1k`"
)
_COMMA_AFTER_PARAM = (
    "a comma right after `.param`: LTspice stops on it; write the first parameter after a "
    "blank, `.param r=1k`"
)
_COMMA_AFTER_SUBCKT = (
    "a comma after a node or the subcircuit's name on an X line: LTspice stops on it; write a "
    "blank instead"
)
_COMMA_AFTER_MODEL_TYPE = (
    "a comma right after the type of a `.model`: LTspice stops on it, or after `ako:` logs an "
    "error and ignores the parameters; write the first parameter after a blank, "
    "`.model dm D is=1`"
)
_NOISELESS = (
    "`noiseless` without a value is not in the LTspice reference's `.model` syntax; "
    "strict=False reads it on the model types LTspice takes it on"
)
# What a refusal adds where it stops at a comment marker of another dialect that this one does not
# read, at a line's start or after a blank (X-M8 B2; decision 0035 item 7): Xyce reads only `;` as
# an in-line comment (discrepancies.md, `manual-error`).
_COMMENT_MARKER_HINTS: Final[dict[Dialect, dict[str, str]]] = {
    Dialect.NGSPICE: {},
    Dialect.LTSPICE: {},
    _XYCE: {
        "$": "`$` does not begin a comment on Xyce; use `;`",
        "//": "`//` does not begin a comment on Xyce; use `;`",
    },
}
# What a refusal adds where the field it stops in has a scale factor the dialect does not read
# right after a number: Xyce 7.10 refuses the micro sign, which its manual lists (discrepancies.md,
# `manual-error`), in either code point.
_SCALE_FACTOR_HINTS: Final[dict[Dialect, dict[str, str]]] = {
    Dialect.NGSPICE: {},
    Dialect.LTSPICE: {},
    _XYCE: dict.fromkeys(("µ", "μ"), "Xyce does not read `µ` as a scale factor; write `u`"),
}
# Where such a letter follows a number: a field, or a part of it after `=`, `(`, `,` or an
# arithmetic operator, that starts like a number, so `n1µ` or `sub1µ`, a name, gets no hint
# (X-M8 R1.4).
_NUMBER_BEFORE = r"(?:^|[=(,*/+-])(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?"
# How many parentheses deep a bare expression may nest, where the dialect's bare-expression
# terminal is a regular expression that counts the levels (xyce, decision X-D5), or None; a deeper
# one is refused at its first `(` with a hint to write it in braces (decision 0035 item 6).
_BARE_EXPRESSION_DEPTHS: Final[dict[Dialect, int | None]] = {
    Dialect.NGSPICE: None,
    Dialect.LTSPICE: None,
    _XYCE: 3,
}
# The terminals that read such a bare expression. The depth hint stands only where the parser
# reads one: at a `(` that one of them may begin (it is among the expected terminals) or that
# follows one of them with nothing between (it is the token before). A directive field, a source
# function's arguments or a braced value keeps its own refusal (X-M8 R1.3).
_BARE_EXPRESSION_TERMINALS: Final[dict[Dialect, frozenset[str]]] = {
    Dialect.NGSPICE: frozenset(),
    Dialect.LTSPICE: frozenset(),
    _XYCE: frozenset({"BARE_FORMULA", "B_BARE_FORMULA"}),
}
_TOO_DEEP = (
    "the library reads a bare expression at most {depth} parentheses deep: write it in braces, "
    "`{{...}}`"
)


# The terminals that read a function's arguments inside parentheses: a number or a delimited
# expression, what non-strict mode takes as an argument.
_ARGUMENT_TERMINALS: Final[dict[Dialect, tuple[str, ...]]] = {
    Dialect.NGSPICE: ("NUMBER", "BRACE_FORMULA", "QUOTE_FORMULA"),
    Dialect.LTSPICE: ("NUMBER", "EMBEDDED", "BRACE_FORMULA", "QUOTE_FORMULA"),
    _XYCE: (),
}
_FUNCTION_KEYWORDS: Final = ("PULSE_KW", "EXP_KW", "SFFM_KW", "SIN_KW", "SINE_KW", "PWL_KW")
# The source functions each dialect reads without parentheses in non-strict mode, by the terminal
# of the name. Xyce reads them so in strict mode.
_BARE_FUNCTIONS: Final[dict[Dialect, frozenset[str]]] = {
    Dialect.NGSPICE: frozenset({*_FUNCTION_KEYWORDS, "AM_KW", "TRNOISE_KW", "TRRANDOM_KW"}),
    Dialect.LTSPICE: frozenset(_FUNCTION_KEYWORDS),
    _XYCE: frozenset(),
}
# Those of them that non-strict mode does not read with every number of arguments (LTspice's PWL
# takes two at least), so the strict refusal does not promise that it reads the line.
_NOT_PROMISED: Final[dict[Dialect, frozenset[str]]] = {
    Dialect.NGSPICE: frozenset(),
    Dialect.LTSPICE: frozenset({"PWL_KW"}),
    _XYCE: frozenset(),
}


@lru_cache(maxsize=None)
def build_parser(dialect: Dialect, strict: bool = True, library: bool = False) -> Lark:
    """Build or retrieve the LALR parser for ``dialect`` (saved per user: decision 0039): the
    strict grammar's, or with ``strict=False`` that grammar with the dialect's non-strict forms.
    ``library=True`` gives the parser of a library file, of the same grammar with another start
    rule. All are built under Lark's ``strict=True``."""
    if not isinstance(dialect, Dialect):
        raise ValueError(f"Unknown dialect {dialect!r}")
    try:
        grammar_files = GRAMMARS[dialect]
    except KeyError as error:
        raise ValueError(f"No grammar registered for dialect {dialect.value}") from error
    if strict:
        return load_parser(grammar_files[-1], library=library)
    return load_parser(grammar_files[-1], RELAXED_GRAMMARS[dialect], library=library)


def parse_tree(
    source: SourceText, dialect: Dialect, *, strict: bool = True, library: bool = False
) -> Tree[Token]:
    """Parse source into a positioned Lark tree using an explicit dialect.

    ``library=True`` reads a library file: no title, and ``.end`` may be missing. With
    ``strict=False`` the dialect's non-strict forms are read too. There, and in a library file,
    the last line may lack its line end.

    Raises ``ParseError`` (or ``UnsupportedConstruct`` for a known but unsupported element
    letter: a ``planned`` letter of the matrix, of which no dialect has one, or on xyce an
    ``excluded`` type). Positions come only from ``SourceText``.
    """
    # `build_parser` checks this too, but its cache takes a `str` for the dialect it equals.
    if not isinstance(dialect, Dialect):
        raise ValueError(f"Unknown dialect {dialect!r}")
    mode = ReadMode(dialect, strict=strict, library=library)
    parser = build_parser(dialect, strict, library)
    try:
        return parser.parse(source.text)
    except UnexpectedToken as error:
        at_end = error.token.type == _END_OF_INPUT
        if at_end and (library or not strict):
            tree = _end_last_line(source, error)
            if tree is not None:
                return tree
        offset = len(source.text) if at_end else int(error.token.start_pos or 0)
        refused = _map_error(source, dialect, offset, error.expected, error, mode)
        raise with_hints(source, mode, refused) from error
    except UnexpectedCharacters as error:
        offset = int(error.pos_in_stream or 0)
        refused = _map_error(source, dialect, offset, error.allowed or (), error, mode)
        raise with_hints(source, mode, refused) from error


def _end_last_line(source: SourceText, error: UnexpectedToken) -> Tree[Token] | None:
    """The tree of a text whose last line has no line end, or ``None`` if more than that is
    missing. The parser says which line end it waits for; the token given is empty, at the end."""
    text = source.text
    if not text or text.endswith("\n"):
        return None
    parser: InteractiveParser | None = error.interactive_parser
    if parser is None:
        return None
    waiting: set[str] = parser.accepts()  # type: ignore[no-untyped-call]
    for name in ("LINE_END", "NL"):
        if name in waiting:
            end = len(text)
            line, column = source.position(end)
            token = Token(name, "", end, line, column, line, column, end)
            # A deep copy of the values loses `Token.end_pos`.
            attempt = parser.copy(deepcopy_values=False)  # type: ignore[no-untyped-call]
            attempt.feed_token(token)
            if _END_OF_INPUT not in attempt.accepts():
                return None
            tree: Tree[Token] = attempt.feed_eof(token)
            return tree
    return None


def with_hints(
    source: SourceText, mode: ReadMode, error: ParseError | UnsupportedConstruct
) -> ParseError | UnsupportedConstruct:
    """``error`` with the dialect's hint and, on line 1 of a library file, the note that it has
    no title. A line that starts with a `.` or `+` is no title that someone wrote, and one that
    starts with a comment marker of another dialect is told how a comment is written."""
    hinted = with_dialect_hint(source, mode.dialect, error)
    if (
        not mode.library
        or not isinstance(hinted, ParseError)
        or hinted.line != 1
        or source.text.lstrip(" \t").startswith((".", "+"))
    ):
        return hinted
    if source.text.lstrip(" \t").startswith(_COMMENT_STARTS):
        if hinted.reason:  # xyce's own hint already says what to write
            return hinted
        return ParseError(
            hinted.line, hinted.column, hinted.excerpt, hinted.expected, _STAR_COMMENT
        )
    reason = (
        f"{hinted.reason}. {_NO_TITLE[0].upper()}{_NO_TITLE[1:]}" if hinted.reason else _NO_TITLE
    )
    return ParseError(hinted.line, hinted.column, hinted.excerpt, hinted.expected, reason)


def with_dialect_hint(
    source: SourceText, dialect: Dialect, error: ParseError | UnsupportedConstruct
) -> ParseError | UnsupportedConstruct:
    """``error`` with the hint of the dialect for an ngspice habit it does not read, where the
    error stops at one: a comment marker (`$`, `//` on xyce) at a line's start or after a blank,
    with only blanks between the error and it, or a scale factor (`µ` on xyce) right after a number
    in the field the error stops in (a part that starts like a number, not a name). The grammar
    and the transformer both refuse such text, each with its own reason. A comment marker's hint
    replaces that reason, which reads the marker as a field of the line (X-M8 R1.5); a scale
    factor's hint goes before it. Any other error is returned as it is."""
    if not isinstance(error, ParseError):
        return error
    found = _dialect_hint(source, dialect, error.line, error.column)
    if found is None:
        return error
    hint, replaces = found
    if error.reason == hint or (not replaces and hint in error.reason):
        return error
    reason = f"{hint}. {error.reason}" if error.reason and not replaces else hint
    return ParseError(error.line, error.column, error.excerpt, error.expected, reason)


def _dialect_hint(
    source: SourceText, dialect: Dialect, line: int, column: int
) -> tuple[str, bool] | None:
    """The dialect's hint where the error stops, and whether it replaces the error's reason."""
    markers = _COMMENT_MARKER_HINTS[dialect]
    letters = _SCALE_FACTOR_HINTS[dialect]
    if not markers and not letters:
        return None
    text = source.text
    span = source.line_span(line)
    offset = min(span.start + column - 1, span.end)
    at = offset
    while at < span.end and text[at] in " \t":
        at += 1
    for marker, hint in markers.items():
        if text.startswith(marker, at) and (at == span.start or text[at - 1] in " \t"):
            return hint, True
    start = offset
    while start > span.start and text[start - 1] not in " \t":
        start -= 1
    end = offset
    while end < span.end and text[end] not in " \t\r\n;":
        end += 1
    field = text[start:end]
    for letter, hint in letters.items():
        if re.search(_NUMBER_BEFORE + re.escape(letter), field):
            return hint, False
    return None


def _too_deep(
    source: SourceText,
    dialect: Dialect,
    offset: int,
    expected_terminals: Iterable[object],
    error: UnexpectedToken | UnexpectedCharacters,
) -> ParseError | None:
    """A refusal at the first `(` of a bare expression nested deeper than the dialect's
    bare-expression terminal counts, its parentheses closed on the line, with a hint to write it
    in braces; otherwise ``None``. Only where the parser reads a bare expression
    (``_BARE_EXPRESSION_TERMINALS``)."""
    depth = _BARE_EXPRESSION_DEPTHS[dialect]
    text = source.text
    if depth is None or not text.startswith("(", offset) or offset == 0:
        return None
    if text[offset - 1] in " \t\r\n":
        return None
    if not _reads_bare_expression(dialect, offset, expected_terminals, error):
        return None
    level = deepest = 0
    for character in text[offset:]:
        if character in "\r\n;":
            break
        if character == "(":
            level += 1
            deepest = max(deepest, level)
        elif character == ")":
            level -= 1
            if level == 0:
                break
    if level != 0 or deepest <= depth:
        return None
    line, column = source.position(offset)
    return ParseError(line, column, source.excerpt(offset), (), _TOO_DEEP.format(depth=depth))


def _reads_bare_expression(
    dialect: Dialect,
    offset: int,
    expected_terminals: Iterable[object],
    error: UnexpectedToken | UnexpectedCharacters,
) -> bool:
    """Whether the parser stopped at ``offset`` inside a bare expression: one of the dialect's
    bare-expression terminals may begin there, or is the token that ends right there."""
    terminals = _BARE_EXPRESSION_TERMINALS[dialect]
    if terminals & {str(terminal) for terminal in expected_terminals}:
        return True
    history = error.token_history or ()
    if not history:
        return False
    before = history[-1]
    return before.type in terminals and before.end_pos == offset


def _expected_names(terminals: Iterable[object], dialect: Dialect) -> tuple[str, ...]:
    table = {**_TERMINAL_NAMES, **_DIALECT_TERMINAL_NAMES[dialect]}
    # LIB_BLOCK_KW is a `.lib` whose lookahead found a block, not a thing to ask for by name.
    names = {
        table.get(str(terminal), str(terminal))
        for terminal in terminals
        if str(terminal) not in {"LIB_BLOCK_KW", "UNCLOSED_LIB_KW"}
    }
    return tuple(sorted(names))


def _value_stack(error: UnexpectedToken) -> list[object]:
    """The parser's value stack at the failure: tokens and trees of the still-open rules."""
    if error.interactive_parser is not None:
        return list(error.interactive_parser.parser_state.value_stack)
    return list(getattr(error.state, "value_stack", ()))


def _unterminated_block(
    dialect: Dialect, error: UnexpectedToken
) -> tuple[Token, tuple[str, str]] | None:
    blocks = _BLOCKS[dialect]
    for value in reversed(_value_stack(error)):
        if isinstance(value, Token) and value.type in blocks:
            return value, blocks[value.type]
        if isinstance(value, Tree) and value.data in blocks:
            opener = value.children[0]
            assert isinstance(opener, Token)
            return opener, blocks[str(value.data)]
    return None


def _unclosed_parenthesis(error: UnexpectedToken) -> Token | None:
    if error.token.type not in _LINE_ENDS:
        return None
    # A ")" still on the stack closes the parenthesis before it (v(1) waiting for "=value").
    for value in reversed(_value_stack(error)):
        if isinstance(value, Token) and value.type == "RPAR":
            return None
        if isinstance(value, Token) and value.type in _OPEN_PARENS:
            return value
    return None


def _missing_after_line_end(
    error: UnexpectedToken, expected_terminals: Iterable[object]
) -> frozenset[str] | None:
    """What a line that ended too early still needs, without punctuation; often nothing, since
    only the grammar knows the missing field. ``None`` if this error is not such a line."""
    if error.token.type not in _LINE_ENDS:
        return None
    terminals = {str(terminal) for terminal in expected_terminals}
    if error.token.type == _END_OF_INPUT:
        # At end of input the parser has not reduced yet, so its list holds lookaheads of other
        # rules, such as a line end it would refuse. Ask it what it really accepts.
        if error.interactive_parser is None:
            return None
        terminals = set(error.interactive_parser.accepts())  # type: ignore[no-untyped-call]
    if terminals & _LINE_ENDS or "END_KW" in terminals:
        return None
    return frozenset(terminals - _FIELD_PUNCTUATION)


def _after_end(error: UnexpectedToken | UnexpectedCharacters, expected: Iterable[object]) -> bool:
    """Whether the parser has read the top-level ``.end`` line, where only blank lines remain."""
    if not isinstance(error, UnexpectedToken) or {str(t) for t in expected} != {"LINE_END"}:
        return False
    return any(isinstance(v, Token) and v.type == "END_KW" for v in _value_stack(error))


def _incomplete_line(
    source: SourceText, dialect: Dialect, offset: int, missing: Iterable[object]
) -> ParseError:
    line, column = source.position(offset)
    return ParseError(
        line, column, source.excerpt(offset), _expected_names(missing, dialect), _INCOMPLETE_LINE
    )


def _map_error(
    source: SourceText,
    dialect: Dialect,
    offset: int,
    expected_terminals: Iterable[object],
    error: UnexpectedToken | UnexpectedCharacters,
    mode: ReadMode,
) -> ParseError | UnsupportedConstruct:
    """The refusal to raise. Only a strict one may say what ``strict=False`` would read."""
    strict = mode.strict
    expected = _expected_names(expected_terminals, dialect)
    if isinstance(error, UnexpectedToken) and error.token.type == _END_OF_INPUT:
        block = _unterminated_block(dialect, error)
        if block is not None:
            opener, (name, closing) = block
            opener_offset = int(opener.start_pos or 0)
            line, column = source.position(opener_offset)
            return ParseError(
                line,
                column,
                source.excerpt(opener_offset),
                (f"`{closing}`",),
                f"unterminated `{name}` block: `{closing}` is missing before end of input",
            )
        missing = _missing_after_line_end(error, expected_terminals)
        if missing is not None:
            return _incomplete_line(source, dialect, offset, missing)
        # An empty text is refused in both modes.
        missing_end = "END_KW" in {str(t) for t in expected_terminals}
        reason = _MISSING_END if missing_end and strict and source.text else ""
        line, column = source.position(offset)
        return ParseError(line, column, source.excerpt(offset), expected, reason)
    if isinstance(error, UnexpectedToken) and error.token.type == "ENDL_KW":
        block = _unterminated_block(dialect, error)
        if block is not None and block[1][1].lower() != ".endl":
            # A subcircuit that a section does not close before its own end.
            opener, (name, closing) = block
            opener_offset = int(opener.start_pos or 0)
            line, column = source.position(opener_offset)
            return ParseError(
                line,
                column,
                source.excerpt(opener_offset),
                (f"`{closing}`",),
                f"unterminated `{name}` block: `{closing}` is missing before the end of the "
                "section",
            )
    if mode.library:
        end_at = _end_in_section(source, dialect, offset)
        if end_at is not None:
            line, column = source.position(end_at)
            return ParseError(line, column, source.excerpt(end_at), (), _END_IN_SECTION)
    too_deep = _too_deep(source, dialect, offset, expected_terminals, error)
    if too_deep is not None:
        return too_deep
    if isinstance(error, UnexpectedToken):
        parenthesis = _unclosed_parenthesis(error)
        if parenthesis is not None:
            opener_offset = int(parenthesis.start_pos or 0)
            line, column = source.position(opener_offset)
            return ParseError(
                line,
                column,
                source.excerpt(opener_offset),
                ("`)`",),
                "unbalanced `(`: `)` is missing before the end of the line",
            )
        noiseless = _noiseless_flag(dialect, error) if strict else None
        if noiseless is not None:
            offset, reason = noiseless
            line, column = source.position(offset)
            return ParseError(line, column, source.excerpt(offset), (), reason)
        missing = _missing_after_line_end(error, expected_terminals)
        if missing is not None:
            return _incomplete_line(source, dialect, offset, missing)
        if dialect is Dialect.LTSPICE and _comma_after_params(source, offset, error):
            line, column = source.position(offset)
            return ParseError(line, column, source.excerpt(offset), (), _COMMA_AFTER_PARAMS)
        first_comma = _first_comma(source, dialect, offset, error)
        if first_comma is not None:
            comma_at, reason = first_comma
            line, column = source.position(comma_at)
            return ParseError(line, column, source.excerpt(comma_at), (), reason)
        bare = _bare_function(source, dialect, offset, error) if strict else None
        if bare is not None:
            line, column = source.position(offset)
            return ParseError(line, column, source.excerpt(offset), ("`(`",), bare)
        refusal = _named_refusal(source, dialect, offset, error)
        if refusal is not None:
            refused_at, reason = refusal
            line, column = source.position(refused_at)
            return ParseError(line, column, source.excerpt(refused_at), (), reason)

    comma = _COMMA_REASONS[dialect]
    if comma is not None and source.text.startswith(",", offset):
        line, column = source.position(offset)
        return ParseError(line, column, source.excerpt(offset), expected, comma)
    line, column = source.position(offset)
    line_start = source.line_span(line).start
    letter = source.text[offset : offset + 1].upper()
    if not source.text[line_start:offset].strip(" \t"):
        # No element may stand after .end, whatever its letter, so that comes first. Otherwise a
        # supported letter fails inside its line, a syntax error; only a planned letter is an
        # unsupported construct.
        if _after_end(error, expected_terminals):
            return ParseError(
                line, column, source.excerpt(offset), expected, _AFTER_END.format(noun=mode.noun)
            )
        if letter in _TYPED_LETTERS[dialect]:
            return _typed_device_error(source, dialect, offset)
        entry = device_matrix(dialect).get(letter, {})
        if entry.get("status") == "planned":
            construct = (
                f"{letter} device, not yet supported on {dialect.display_name} "
                f"(planned for {entry.get('milestone')})"
            )
            return UnsupportedConstruct(construct, line, column, source.excerpt(offset))
        if letter == "." and _CLOSED_DOT_COMMANDS[dialect]:
            # The closed list of decision 0009: no terminal of this place matches the command.
            name = source.text[offset:].split(maxsplit=1)[0]
            if mode.library and name.lower() == ".endl":
                return ParseError(line, column, source.excerpt(offset), (), _STRAY_ENDL)
            listed = expected if _DOT_COMMAND_EXPECTED[dialect] else ()
            return ParseError(
                line, column, source.excerpt(offset), listed, _not_a_dot_command(dialect, name)
            )
    word = _DOT_WORD.match(source.text, line_start)
    if _DOT_WORD_PREFIXES[dialect] and word is not None and offset < word.end():
        # The parser read a keyword that is only the start of this line's first word.
        line, column = source.position(line_start)
        stray = mode.library and word.group().lower() == ".endl"
        reason = _STRAY_ENDL if stray else _not_a_dot_command(dialect, word.group())
        return ParseError(line, column, source.excerpt(line_start), (), reason)
    return ParseError(line, column, source.excerpt(offset), expected)


def _end_in_section(source: SourceText, dialect: Dialect, offset: int) -> int | None:
    """Where the ``.end`` stands that stopped the parser in a section of a library file: the
    refused line itself, or the line before it, blank and comment lines apart."""
    text = source.text
    pattern = _END_LINE if dialect is _XYCE else _END_LINE_INDENTED
    here = source.line_span(source.position(offset)[0])
    found = [match for match in pattern.finditer(text, 0, here.end)]
    if not found:
        return None
    end = found[-1]
    between = text[end.end() : here.start].split("\n")[1:]
    if any(line.strip() and not line.lstrip().startswith(("*", ";")) for line in between):
        return None
    bounds = list(_SECTION_BOUND.finditer(text, 0, end.start()))
    if not bounds or bounds[-1].group(1) is None:
        return None
    if dialect is not _XYCE:
        # Without an `.endl` after it, the `.lib` line may name a file, and the `.end` is last.
        after = _SECTION_BOUND.search(text, end.end())
        if after is None or after.group(1) is not None:
            return None
    return end.start() + end.group().index(".")


def _not_a_dot_command(dialect: Dialect, name: str) -> str:
    reason = f"`{name}` is not an {dialect.display_name} dot-command, or is not allowed here"
    hint = _DOT_COMMAND_HINTS[dialect].get(name.lower())
    return f"{reason}: {hint}" if hint else reason


def _typed_device_error(
    source: SourceText, dialect: Dialect, offset: int
) -> ParseError | UnsupportedConstruct:
    """Refuse a line of a typed letter whose first field the grammar does not read as a type
    (decision 0033 item 3): an excluded type is ``UnsupportedConstruct``, by its own entry in the
    device matrix (decision 0034 items 9 to 12); any other field is not a type of the dialect."""
    found = _FIRST_FIELD.match(source.text, offset)
    field = found.group() if found is not None else ""
    line, column = source.position(offset)
    excerpt = source.excerpt(offset)
    letter = field[:1].upper()
    kind = field.upper()
    if device_matrix(dialect).get(kind, {}).get("status") == "excluded":
        construct = f"{kind} device, out of scope on {dialect.display_name}"
        hint = _EXCLUDED_TYPE_HINTS[dialect].get(kind)
        if hint is not None:
            construct += f": {hint}"
        return UnsupportedConstruct(construct, line, column, excerpt)
    internal = _INTERNAL_TYPE_HINTS[dialect].get(kind.partition("!")[0])
    if internal is not None:
        reason = f"`{field}` is not an {dialect.display_name} {letter} device type, but {internal}"
        return ParseError(line, column, excerpt, (), reason)
    read = _TYPED_LETTERS[dialect][letter]
    known = sorted(read, key=len, reverse=True)
    # A type the dialect reads, written with its name in one field, `YDELAY!d1` (Xyce's name for
    # the device everywhere but its line) or `YDELAY_d1`; any other field gets the general form.
    prefix = next(
        (
            kind
            for kind in known
            if len(field) > len(kind) + 1
            and field.upper().startswith(kind)
            and field[len(kind)] in "!_"
        ),
        None,
    )
    two_fields = (
        f"`{field[: len(prefix)]} {field[len(prefix) + 1 :]}`"
        if prefix is not None
        else f"`{read[1]} d1`"
    )
    reason = (
        f"`{field}` is not an {dialect.display_name} {letter} device type: a {letter} line "
        f"writes the type and the name as two fields ({two_fields}); the types read are "
        f"{', '.join(read[:-1])} and {read[-1]}"
    )
    if prefix is not None and field[len(prefix)] == "!":
        reason += f"; `{field}` names the device everywhere but on its own line"
    elif len(field) > 1 and not field[1].isalpha():
        reason += f"; `{field} ...` {_TYPED_LETTER_NAMES[dialect][letter]}"
    return ParseError(line, column, excerpt, (), reason)


def _comma_after_params(source: SourceText, offset: int, error: UnexpectedToken) -> bool:
    """Whether the parser stopped at a comma right after an LTspice ``params:``, with only gap
    tokens between them."""
    if not source.text.startswith(",", offset):
        return False
    for value in reversed(_value_stack(error)):
        if isinstance(value, Token) and value.type in ("SEP", "TRAILING_COMMENT"):
            continue
        # Before the comma is lexed, the parser has not yet reduced `params:` to its rule.
        return _is_tree(value, "params_marker") or _is_token(value, "PARAMS_KW")
    return False


def _first_comma(
    source: SourceText, dialect: Dialect, offset: int, error: UnexpectedToken
) -> tuple[int, str] | None:
    """Where the comma stands and the reason, for a comma that LTspice stops on before the first
    field of a ``.param`` or a ``.model``, or in the names of an X line, else ``None``."""
    # The refused token may be a comma with the blanks before it.
    offset += len(source.text[offset:]) - len(source.text[offset:].lstrip(" \t"))
    if dialect is not Dialect.LTSPICE or not source.text.startswith(",", offset):
        return None
    fields = [
        value
        for value in _value_stack(error)
        if not (isinstance(value, Token) and value.type in ("SEP", "TRAILING_COMMENT"))
    ]
    if not fields:
        return None
    if _is_token(fields[-1], "PARAM_KW"):
        return offset, _COMMA_AFTER_PARAM
    # The type is still a word, not yet a name, when the comma stands on its line.
    after_type = len(fields) >= 3 and (
        _is_token(fields[-1], "WORD") or _is_tree(fields[-1], "x_name")
    )
    # ``.model <name> <type>``, or ``.model <name> ako:<model> <type>``.
    if after_type and (
        (_is_token(fields[-3], "MODEL_KW") and _is_tree(fields[-2], "x_name"))
        or _is_tree(fields[-2], "model_ako")
    ):
        return offset, _COMMA_AFTER_MODEL_TYPE
    in_names = not (_is_tree(fields[-1], "x_param") or _is_tree(fields[-1], "params_first"))
    if in_names and any(_is_token(value, "X_NAME") for value in fields):
        return offset, _COMMA_AFTER_SUBCKT
    return None


def _noiseless_flag(dialect: Dialect, error: UnexpectedToken) -> tuple[int, str] | None:
    """Where a `.model` line holds the bare word ``noiseless`` before the refused token, and
    the reason, else ``None``."""
    if dialect is not Dialect.LTSPICE:
        return None
    values = _value_stack(error)
    if not any(_is_token(value, "MODEL_KW") for value in values):
        return None
    for value in reversed(values):
        if isinstance(value, Token):
            if value.type in ("SEP", "TRAILING_COMMENT"):
                continue
            if value.type == "WORD" and value.lower() == "noiseless":
                return int(value.start_pos or 0), _NOISELESS
        return None
    return None


def _bare_function(
    source: SourceText, dialect: Dialect, offset: int, error: UnexpectedToken
) -> str | None:
    """Why a function's arguments without parentheses are refused: after one of the names and a
    separator, where the parser wanted ``(``, stands what its own terminals read as an argument.
    The reason says that ``strict=False`` reads the line, except for a function that it does not
    read with every number of arguments. Only a strict parse calls this."""
    if "LPAR" not in {str(t) for t in error.expected}:
        return None
    separated = False
    for value in reversed(_value_stack(error)):
        if isinstance(value, Token) and value.type in ("SEP", "TRAILING_COMMENT", "BS_CONT"):
            separated = True
            continue
        if not (
            separated
            and isinstance(value, Token)
            and value.type in _BARE_FUNCTIONS[dialect]
            and _starts_argument(source.text, dialect, offset)
        ):
            return None
        reason = f"the arguments of `{value}` go in parentheses"
        if value.type in _NOT_PROMISED[dialect]:
            return reason
        return f"{reason}; strict=False also reads them without, at the end of the line"
    return None


def _starts_argument(text: str, dialect: Dialect, offset: int) -> bool:
    parser = build_parser(dialect)
    return any(
        re.compile(parser.get_terminal(name).pattern.to_regexp()).match(text, offset)
        for name in _ARGUMENT_TERMINALS[dialect]
    )


def _element_values(error: UnexpectedToken) -> tuple[Token, list[object]] | None:
    """The designator of the element line being read, and the parser's values after it."""
    stack = _value_stack(error)
    for index in range(len(stack) - 1, -1, -1):
        value = stack[index]
        if isinstance(value, Token) and value.type in _NAMED_REFUSAL_LINES:
            return value, stack[index + 1 :]
    return None


def _is_token(value: object, kind: str) -> bool:
    return isinstance(value, Token) and value.type == kind


def _is_tree(value: object, rule: str) -> bool:
    return isinstance(value, Tree) and value.data == rule


def _token_text(tree: Tree[Token], kind: str, *, last: bool = False) -> str:
    found = [str(v) for v in tree.scan_values(lambda v: _is_token(v, kind))]
    return found[-1] if last else found[0]


def _flattened(values: list[object]) -> list[object]:
    """The values with Lark's own trees for a repetition (``__..._star_N``) opened."""
    flat: list[object] = []
    for value in values:
        if isinstance(value, Tree) and str(value.data).startswith("__"):
            flat.extend(_flattened(list(value.children)))
        else:
            flat.append(value)
    return flat


def _node_words(values: list[object]) -> list[str] | None:
    """The names of the nodes read so far, or ``None`` if another field was read among them."""
    words: list[str] = []
    for value in values:
        if isinstance(value, Tree) and value.data == "node":
            words.append(_token_text(value, "WORD", last=True))
        elif not _is_token(value, "SEP"):
            return None
    return words


def _poly_controls_open(values: list[object]) -> bool:
    """Whether an E or G POLY has read fewer names than its 2N control nodes."""
    forms = [v for v in values if isinstance(v, Tree) and v.data == "poly_form"]
    if len(forms) != 1:
        return False
    dimension = _token_text(forms[0], "POLY_DIM")
    fields = sum(1 for v in values if _is_tree(v, "poly_field"))
    return dimension.isdigit() and fields < 2 * int(dimension)


def _ic_count(ic_param: object) -> int:
    """How many values an ``IC=`` list read before the parser stopped."""
    assert isinstance(ic_param, Tree)
    kinds = {"NUMBER", "BRACE_FORMULA", "QUOTE_FORMULA"}
    return sum(1 for _ in ic_param.scan_values(lambda v: isinstance(v, Token) and v.type in kinds))


def _odd_differential_vector(values: list[object]) -> str | None:
    """The port type of the differential vector whose last net has no partner, if any."""
    if not values or not _is_tree(values[-1], "a_net"):
        return None
    opens = [index for index, value in enumerate(values) if _is_token(value, "VEC_OPEN")]
    if not opens:
        return None
    before = [value for value in values[: opens[-1]] if not _is_token(value, "SEP")]
    if before and _is_token(before[-1], "A_DTYPE"):
        return str(before[-1])
    return None


def _named_refusal(
    source: SourceText, dialect: Dialect, offset: int, error: UnexpectedToken
) -> tuple[int, str] | None:
    """Where and why, for an ngspice form that the grammar refuses with no rule of its own: each
    gets its own message instead of the list of expected tokens. It runs only after the parser
    has stopped, so it changes nothing that loads."""
    if dialect is not Dialect.NGSPICE:
        return None
    found = _element_values(error)
    if found is None:
        return None
    designator, values = found[0], _flattened(found[1])
    letter = designator.type[0]
    text = source.text[offset:]
    nodes = _node_words(values)
    if letter in "EG" and text.startswith("(") and _poly_controls_open(values):
        return offset, (
            "a POLY control pair in parentheses: ngspice runs it, but its manual does not show "
            "it; write the control nodes as names, `POLY(1) a 0 ...`"
        )
    if letter == "G" and nodes is not None and len(nodes) == 4 and _FOUR_NODE_TABLE.match(text):
        return offset, (
            "the four-node TABLE is E's only, and ngspice stops on it on G; on G write "
            "`TABLE {v(a, b)} = ...` after the two output nodes"
        )
    if nodes is not None and len(nodes) == 3 and _GATE_WORD.fullmatch(nodes[2]):
        gate = nodes[2]
        if letter == "G" and text.lstrip(" \t").startswith("("):
            return offset, (
                f"`{gate}(...)` on G: the gates (`AND`, `OR`, `NAND`, `NOR`) are E's only, and "
                "ngspice stops on one on G"
            )
        if letter == "E" and text.startswith("(") and source.text[offset - 1] in " \t":
            return offset, (
                f"`{gate} (`: ngspice stops on a blank between a gate and its `(`; write "
                f"`{gate}(N)`"
            )
    if letter in "YP":
        # On P the parser reads `m` as a node and stops at its `=`; the position stays there.
        last = values[-1] if values else None
        after_m = error.token.type == "EQ" and isinstance(last, Token) and str(last).lower() == "m"
        if after_m or _M_PARAM.match(text):
            line_kind = (
                "ngspice runs it and ignores it; a TXL line"
                if letter == "Y"
                else "ngspice stops on it; a CPL line"
            )
            return offset, f"`m=` on {letter}: {line_kind} takes only `len=` after its model"
    if (
        letter == "T"
        and len(values) >= 2
        and _is_tree(values[-2], "ic_param")
        and _is_token(values[-1], "SEP")
        and text[:1] in _VALUE_START
        and _ic_count(values[-2]) < 4
    ):
        return offset, (
            "`IC=` values separated by blanks: the manual writes the four values of `IC=` with "
            "commas, `IC=v1, i1, v2, i2`, the only form the library reads"
        )
    if letter == "A" and error.token.type == "VEC_CLOSE":
        port_type = _odd_differential_vector(values)
        if port_type is not None:
            return source.text.index("]", offset), (
                f"a `{port_type}` vector holds an odd number of nets: each of its connections is "
                "a pair, a `+` and a `-` net"
            )
    return None


@lru_cache(maxsize=None)
def device_matrix(dialect: Dialect) -> dict[str, dict[str, int | str]]:
    """Load a dialect's device status matrix, used for strict element errors."""
    resource = files("netlistmod.grammar") / _DEVICE_MATRICES[dialect]
    parsed = json.loads(resource.read_text(encoding="utf-8"))
    if not isinstance(parsed, dict):
        raise ValueError(f"{dialect.value} device matrix must contain a JSON object")
    return parsed


def element_types(dialect: Dialect) -> frozenset[str]:
    """The types, in upper case, that ``dialect`` reads as the first field of an element line
    named by its type (xyce's Y devices, decision 0033 items 2 and 3); empty on the others."""
    return frozenset(kind for kinds in _TYPED_LETTERS[dialect].values() for kind in kinds)


def registered_dialects() -> frozenset[Dialect]:
    """Return dialects with implemented grammars."""
    return frozenset(GRAMMARS)


def pending_dialects() -> frozenset[Dialect]:
    """Return dialects intentionally awaiting their grammar milestone."""
    return _PENDING_DIALECTS
