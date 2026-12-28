# M24 task list — comments between `+` lines, `noiseless`, and commas

> **Status:** COMPLETE (2026-12-27; [PR 73](https://github.com/xdylanm/netlistmod/pull/73))
> **Follows:** [v1.3-plan.md](../../v1.3-plan.md) section 6. **Decision:** [0042](../../../decisions/0042-comments-between-continuation-lines.md) (accepted 2026-12-27), which also amends [0041](../../../decisions/0041-non-strict-mode.md).
> **Governed by:** [architecture.md](../../../architecture.md) §2, §6, §7, §10, §11, §19; decisions [0003](../../../decisions/0003-grammar-composition-and-opaque-regions.md), [0007](../../../decisions/0007-edit-lifecycle-and-edit-semantics.md), [0019](../../../decisions/0019-transmission-lines.md) item 11, [0024](../../../decisions/0024-the-1-0-public-api.md) item 3, [0040](../../../decisions/0040-statement-and-instance-parameter-edits.md) item 2.

## 1. Scope

- **#52:** comment and blank lines between a statement and its `+` lines, in the strict grammars of ngspice and LTspice.
- **#53:** `noiseless` on an LTspice `.model`, in non-strict mode only.
- **#69:** LTspice refuses a comma right after the subcircuit's name on an X line, right after `.param`, and right after a `.model`'s type (added by the maintainer during implementation, 2026-12-25).
- **#70:** `remove_model_param` takes the comma with the parameter.
- **#72** (added by the maintainer after the review, 2026-12-25): LTspice, a `$` comment after `.param k=` is a comment, and no `$` with a space on both sides is read as a value or name.
- **Not in M24:** `core.lark`'s rules and `xyce.lark`; a brace or quote that runs over lines; the lines inside `.control` and `.if` blocks; `noiseless=1` on a `.model`; library files (M25).

## 2. Rules for the implementer

- Work in the order of section 5. Write each task's tests first and see them fail.
- Every strict netlist that loads today still loads with the same result, except what #69 refuses and what #72 found read wrongly. Only the existing tests that section 5 names may change. If another one fails, stop and report it.
- Messages in section 4 are exact. Messages in `src/` never cite a decision or an architecture section (a test checks it). Spec ids are allowed.
- Syntax lives in the `.lark` files. No `re` in `document/`, `edit/` or `model/`. Never launch a solver from `src/`.
- Per-dialect behaviour goes in a table keyed by `Dialect` with an entry for every dialect, never a default.
- Never read Xyce or spicelib source, and commit nothing a solver produces.
- The diffs in section 4 are from a working prototype that passes `ruff` and `mypy`. Apply them as they stand, then add docstrings and comments where the text around them needs it.

## 3. Probe results (2026-12-25; ngspice 47, LTspice 26.1.1)

### 3.1 Lines between a statement and its `+` line

About 50 kinds of statement with 26 kinds of gap. "Joins" means the result is that of the clean line.

| Between the statement and `+` | ngspice | LTspice | Library |
|---|---|---|---|
| `*` line, one or several, also indented by blanks or a tab, with any text (`,`, `"`, `'`, `+`, `(`, `}`) | joins | joins | **read** |
| blank line, line of blanks or a tab | joins | joins | **read** |
| the same with CRLF, with an indented `+`, and with no blank after `+` | joins | joins | **read** |
| a trailing comment, then `*` lines | joins | joins | **read** |
| an empty `+` line, then `*` lines, then `+` | joins | joins | **read** |
| `;` line, also indented | **loses the `+` line, or stops** | joins | read on LTspice only |
| `#` line | joins | runs | refused: not a comment line of the library |
| `$` line, `//` line | joins | **stops** | refused, as they are anywhere |
| `.include`, `.lib`, `.title` or `.end`, then a comment, then `+` | not continued | not continued | refused, as today |

- After the last field, LTspice stops when the last `+` line that is not blank holds only a comment (`+ ; t`), also with a `*` line before or after it. A `*` line and then an empty `+` runs. This is the known row of `discrepancies.md`, and removals must not write it.
- Stays refused: a comment after `.endif` and then `+`, and a comment line after a `\\` (ngspice).

### 3.2 `noiseless` on a `.model` (LTspice)

| `.model` | Result |
|---|---|
| D, NPN, PNP, LPNP, VDMOS (also with `pchan`), NIGBT, PIGBT, SW, and `ako:` with one of these types | **runs**; `.noise` leaves out the noise of the device (D, NPN, PNP, VDMOS and SW checked) |
| NMOS, PMOS, NJF, PJF, NMF, PMF, CSW, LTRA, URC | stops |
| NPN with `level=2`, `4`, `9` or `504`; D with `level=2` | stops; without the flag they run |
| first, in the middle, last; with and without parentheses; after or before a comma; on a `+` line; upper case; written twice | runs |
| `noiseless=1`, `=0`, `={0}` | stops (strict mode loads it, as a parameter) |
| another bare word (`foo`) | stops |
| `D, noiseless`; `D(,noiseless)`; `D(noiseless,)` | stops |

### 3.3 Commas

| Line | ngspice | LTspice | Library today |
|---|---|---|---|
| `X1 b 0 s, q=1`, `s ,q=1`, `s,` / `+ q=1`, `s` / `+ , q=1` | refused (decision 0037) | **stops** | LTspice: loads |
| `X1 b, 0 s`, `X1 b 0, s`, `X1 b 0 s,` | refused | stops | refused |
| `.param, r=1` in the same four layouts | runs | **stops** | ngspice refuses it; LTspice loads |
| `.subckt s p n, q=1k` | — | runs | loads |
| `.model dm D, is=1`, `D` / `+ , is=1` | runs | **stops** | loads (now refused) |
| `.model dm ako:dm0 D, is=1` | — | exits 0, **logs a syntax error and ignores the parameters** | loads (now refused) |
| `.model dm D(,is=1)`, `D(is=1,)`, `D is=1,` | runs | stops | refused |
| `.model dm D(is=1` / `+)`, and with `+ )` | runs | runs | loads |

xyce refuses every comma on a `.model`, an X line and an element line's parameters, so #70 has nothing to do there.

### 3.4 The prototype

It covers all of section 4. Results:

- The strict and non-strict parsers of the three dialects build in Lark's strict mode. ngspice goes from 2981 to 3094 states and LTspice from 2229 to 2359; the build and lexing times do not change measurably. 20,000 comment lines after one element: 1.3 s before, 1.6 s after.
- The probe matrix of 3.1 (5,940 loads in both modes): no netlist that loaded is refused, and none changed its result; 3,384 more load. Every comment line inside a typed statement is in its `trailing_comments`.
- About 15,000 removals (each parameter of R, X, `.param` and `.model` lines, with and without commas, over every gap): every result parses and keeps every comment. 750 of them run on the solvers with the result of the clean line.
- The existing suites, solver tests included: 20 tests fail, 16 without a solver and 4 with one, all of them named in section 5. `test_accept_fixture_runs_in_ltspice[ltspice_transistors/cmos_xor.net]` failed once with three LTspice runs in parallel, and passes alone.
- **Known limit.** One gap with about 300 comment or blank lines raises a `RecursionError` (200 load). xyce has the same limit today, and so has a run of `+ ; c` lines on every dialect. Do not work on it; decision 0042 records it.

## 4. Settled design

### 4.1 #52: the grammar

A gap is one or more comment or blank lines with a `+` line after them. A lookahead in `SEP` sees the whole gap. `SEP` takes the line end before the first of these lines, each comment line is a `TRAILING_COMMENT`, and the next `SEP` goes on from there. The ignored `CONT` does not change: a wider one would also change the text of `.control` and `.if` blocks.

`ngspice.lark` (the blank-line pattern allows `*` lines only):

```diff
@@

 // spec: NG-TXT-001
-%override rest: (TEXT | QUOTED | TRAILING_COMMENT | BS_CONT)*
+%override rest: (TEXT | QUOTED | TRAILING_COMMENT | _JOIN | BS_CONT)*

 // End-of-line comments start at ";", "$" or "//", with or without whitespace before them, and
@@
 // "\\" that ends the line (BS_CONT); other backslashes, and "\\" followed by spaces, are text.
 // spec: NG-TXT-001
-%override TRAILING_COMMENT.3: /(?:[;$]|\/\/)(?:[^\r\n]|\r(?!\n))*/
+%override TRAILING_COMMENT.12: /(?:[;$]|\/\/)(?:[^\r\n]|\r(?!\n))*|(?<=\n)[ \t]*\*(?:[^\r\n]|\r(?!\n))*/
 %override TEXT.2: /(?:[^ \t\r\n;$'"\/\\]|\/(?!\/)|\\(?!\\\r?\n))(?:[^\r\n;$'"\/\\]|\/(?!\/)|\\(?!\\\r?\n)|\r(?!\n))*/
+
+// spec: NG-CNT-001
+%override SEP.10: /[ \t]*\r?\n[ \t]*\+[ \t]*|[ \t]*\r?\n(?=(?:[ \t]*(?:\*(?:[^\r\n]|\r(?!\n))*)?\r?\n)+[ \t]*\+)|[ \t]+/
+_JOIN.6: /\r?\n(?=(?:[ \t]*(?:\*(?:[^\r\n]|\r(?!\n))*)?\r?\n)+[ \t]*\+)/

 // spec: NG-FLD-001
@@
 // The terminal runs over the + lines that follow, since their text may hold the closing quote.
 unclosed_expression: OPEN_FORMULA NL

 // The nonlinear forms of §5 (decision 0017). A tail that ends the line holds its own NL.
@@
           | (SEP | TRAILING_COMMENT | BS_CONT) b_quantity
 _b_more: _b_tail
-       | SEP B_PIECE _b_more
+       | _b_next
+_b_next: SEP B_PIECE _b_more
+       | (SEP | TRAILING_COMMENT) _b_next
 _b_tail: b_param* ((NL | eol) | b_second_quantity)
 // Forms that stop ngspice, recognised only so that each gets its own message: a second quantity,
@@
 B_QUANTITY_KW.3: /[vi](?=[ \t]*=)/i
 B_PARAM_KW.3: /(?:tc1|tc2|temp|dtemp)(?=[ \t]*=)/i
 %override B_NAME.4: /[Bb]/ _NG_UNIT*

@@
                  | BS_CONT meas_body
 SP_KW.2: "sp"i
+
+// spec: NG-CNT-001
+%extend param: CSEP _param_gap
+_param_gap: (_JOIN | TRAILING_COMMENT) WORD EQ (NUMBER | BRACE_FORMULA | QUOTE_FORMULA)
+    | (_JOIN | TRAILING_COMMENT) _param_gap
+%extend model_flag: CSEP _model_flag_gap
+_model_flag_gap: (_JOIN | TRAILING_COMMENT) (PCHAN_KW | NCHAN_KW | _ltra_flag)
+    | (_JOIN | TRAILING_COMMENT) _model_flag_gap
+%extend model_text: CSEP _model_text_gap
+_model_text_gap: (_JOIN | TRAILING_COMMENT) WORD EQ DOTTED_VALUE
+    | (_JOIN | TRAILING_COMMENT) _model_text_gap
+%extend model_more: CSEP _model_more_gap
+_model_more_gap: (_JOIN | TRAILING_COMMENT) (NUMBER | BRACE_FORMULA | QUOTE_FORMULA)
+    | (_JOIN | TRAILING_COMMENT) _model_more_gap
+%extend model_code: CSEP _model_code_gap
+_model_code_gap: (_JOIN | TRAILING_COMMENT) WORD EQ _code_value
+    | (_JOIN | TRAILING_COMMENT) _model_code_gap
+%extend fn_arg: CSEP _fn_arg_gap
+_fn_arg_gap: (_JOIN | TRAILING_COMMENT) (NUMBER | BRACE_FORMULA | QUOTE_FORMULA)
+    | (_JOIN | TRAILING_COMMENT) _fn_arg_gap
+%extend option_item: CSEP _option_item_gap
+_option_item_gap: (_JOIN | TRAILING_COMMENT) WORD (EQ (NUMBER | BRACE_FORMULA | QUOTE_FORMULA | WORD))?
+    | (_JOIN | TRAILING_COMMENT) _option_item_gap
+%extend node_condition: CSEP _node_condition_gap
+_node_condition_gap: (_JOIN | TRAILING_COMMENT) V_OPEN WORD RPAR EQ (NUMBER | BRACE_FORMULA | QUOTE_FORMULA)
+    | (_JOIN | TRAILING_COMMENT) _node_condition_gap
+%extend output_vector: CSEP _output_vector_gap
+_output_vector_gap: (_JOIN | TRAILING_COMMENT) (OUTPUT_VECTOR | voltage_vector | current_vector)
+    | (_JOIN | TRAILING_COMMENT) _output_vector_gap
```

`ltspice.lark` (`*` and `;` lines):

```diff
@@
 // "$" (probe, M8 T3). A "$" elsewhere is a name character ("$G_x", "a$b"). "//" is not a comment.
 // spec: LT-COM-002
-%override TRAILING_COMMENT.3: /(?:;|(?<= )\$ )(?:[^\r\n]|\r(?!\n))*/
+%override TRAILING_COMMENT.12: /(?:;|(?<= )\$ )(?:[^\r\n]|\r(?!\n))*|(?<=\n)(?:\*|[ \t]+[*;])(?:[^\r\n]|\r(?!\n))*/
+
+// spec: LT-CNT-001
+%override SEP.10: /[ \t]*\r?\n[ \t]*\+[ \t]*|[ \t]*\r?\n(?=(?:[ \t]*(?:[*;](?:[^\r\n]|\r(?!\n))*)?\r?\n)+[ \t]*\+)|[ \t]+/
+_JOIN.6: /\r?\n(?=(?:[ \t]*(?:[*;](?:[^\r\n]|\r(?!\n))*)?\r?\n)+[ \t]*\+)/
+%override rest: (TEXT | QUOTED | TRAILING_COMMENT | _JOIN)*

 // Statement text runs up to a comment or a quote. "/" and "\" are ordinary text here.
@@
 _c_tail: (c_param | noiseless_flag)* (NL | eol)
 _c_more: _c_tail
-       | SEP B_PIECE _c_more
+       | _c_next
+_c_next: SEP B_PIECE _c_more
+       | (SEP | TRAILING_COMMENT) _c_next

 // Flux= takes an expression, as Q= does (x in it is the inductor's current); the hysteretic core
@@
              | B_PIECE _x_more
 _x_more: (NL | eol)
-       | SEP B_PIECE _x_more
+       | _x_next
+_x_next: SEP B_PIECE _x_more
+       | (SEP | TRAILING_COMMENT) _x_next
 VALUE_FORM_KW.3: /value(?=[ \t]*=)/i
 // `value` and a blank after the output nodes is the keyword to LTspice: it stops on E and G
@@
          | B_PIECE _lap_more
 _lap_more: _lap_tail
-         | SEP B_PIECE _lap_more
+         | _lap_next
+_lap_next: SEP B_PIECE _lap_more
+         | (SEP | TRAILING_COMMENT) _lap_next
 _lap_tail: lap_param* (NL | eol)
 lap_param: SEP LAP_PARAM_KW EQ (NUMBER | EMBEDDED | BRACE_FORMULA | QUOTE_FORMULA)
@@
           | (SEP | TRAILING_COMMENT) b_quantity
 _b_more: _b_tail
-       | SEP B_PIECE _b_more
+       | _b_next
+_b_next: SEP B_PIECE _b_more
+       | (SEP | TRAILING_COMMENT) _b_next
 _b_tail: b_param* ((NL | eol) | laplace_clause | b_second_quantity)
 // A second quantity stops LTspice; recognised only so that it gets its own message.
@@
 // "+" lines and comments before it, and the loader names the comma.
 // spec: LT-SUB-001
-%extend x_last: x_name params_marker (params_first x_param*)? (NL | eol)
+%override x_last: x_name (params_first x_param*)? (NL | eol)
+                | x_name params_marker (params_first x_param*)? (NL | eol)
 %extend x_param: SEP WORD EQ EMBEDDED
                | CSEP WORD EQ (NUMBER | EMBEDDED | BRACE_FORMULA | QUOTE_FORMULA | STRING_VALUE)
@@
 // spec: LT-PRM-001
 %override PARAM_NAME.2: /[^\W\d][\w#.]*/
+%override param_stmt: PARAM_KW param_def (param_def | param_comma)* (NL | eol)
 %extend param_def: SEP PARAM_NAME SEP param_value
-                 | CSEP PARAM_NAME EQ param_value
+param_comma: CSEP PARAM_NAME EQ param_value
+           | CSEP _param_comma_gap
+           | (SEP | TRAILING_COMMENT) param_comma
 %extend param_value: EMBEDDED
                    | BARE_FORMULA
@@
 STEP_TEMP_KW.2: "temp"i
 STEP_MODEL_REF.5: /[^ \t\r\n=(),{}'"|;]+\([^ \t\r\n=(),{}'"|;]+\)/
+
+// spec: LT-CNT-001
+%extend param: CSEP _param_gap
+_param_gap: (_JOIN | TRAILING_COMMENT) WORD EQ (NUMBER | EMBEDDED | BRACE_FORMULA | QUOTE_FORMULA | MODEL_BARE)
+    | (_JOIN | TRAILING_COMMENT) MODEL_TEXT_KW EQ (STRING_VALUE | WORD)
+    | (_JOIN | TRAILING_COMMENT) _param_gap
+%extend model_flag: CSEP _model_flag_gap
+_model_flag_gap: (_JOIN | TRAILING_COMMENT) (PCHAN_KW | NCHAN_KW | _ltra_flag)
+    | (_JOIN | TRAILING_COMMENT) _model_flag_gap
+%extend model_text: CSEP _model_text_gap
+_model_text_gap: (_JOIN | TRAILING_COMMENT) WORD EQ DOTTED_VALUE
+    | (_JOIN | TRAILING_COMMENT) _model_text_gap
+%extend fn_arg: CSEP _fn_arg_gap
+_fn_arg_gap: (_JOIN | TRAILING_COMMENT) (NUMBER | EMBEDDED | BRACE_FORMULA | QUOTE_FORMULA)
+    | (_JOIN | TRAILING_COMMENT) _fn_arg_gap
+%extend x_param: CSEP _x_param_gap
+_x_param_gap: (_JOIN | TRAILING_COMMENT) WORD EQ (NUMBER | EMBEDDED | BRACE_FORMULA | QUOTE_FORMULA | STRING_VALUE)
+    | (_JOIN | TRAILING_COMMENT) _x_param_gap
+_param_comma_gap: (_JOIN | TRAILING_COMMENT) PARAM_NAME EQ param_value
+    | (_JOIN | TRAILING_COMMENT) _param_comma_gap
+%extend option_item: CSEP _option_item_gap
+_option_item_gap: (_JOIN | TRAILING_COMMENT) WORD (EQ (NUMBER | EMBEDDED | BRACE_FORMULA | QUOTE_FORMULA | WORD))?
+    | (_JOIN | TRAILING_COMMENT) _option_item_gap
+%extend output_vector: CSEP _output_vector_gap
+_output_vector_gap: (_JOIN | TRAILING_COMMENT) (voltage_vector | current_vector)
+    | (_JOIN | TRAILING_COMMENT) _output_vector_gap
```

- **The bare expression terminals of ngspice.** They are not in the diff. In `B_PIECE` and `OPEN_FORMULA` replace every occurrence of `\r?\n[ \t]*\+` (six and one) by `\r?\n(?:[ \t]*(?:\*(?:[^\r\n]|\r(?!\n))*)?\r?\n)*[ \t]*\+`. Do the same in `ngspice-relaxed.lark`, where both terminals are overridden. The existing test that compares the two files must still pass.
- **`formula.lark`**, so that references after a comment inside an expression are found:

  ```
  CONT: /(?:(?:[;$]|\/\/)[^\r\n]*)?\r?\n(?:[ \t]*(?:[*;][^\r\n]*)?\r?\n)*[ \t]*\+/
  ```

- **After a comma.** `SEP` cannot stand after `CSEP`, so each list rule that takes a comma gets a helper `_<rule>_gap` for the comment lines after it. Each rule needs its own helper, and it must be right recursive as written: one shared helper makes Lark reduce too early and the terminals collide. `_JOIN` keeps its underscore, or it appears in the tree.
- A comment after a comma on the same line (`is=1, ; c` / `+ n=2`) now loads too. Both solvers run it. A comma before a gap in other places (between nodes, for example) stays refused.
- **`loader.py`:** `"_JOIN": "field separator"` in `_TERMINAL_NAMES`, and `_JOIN` in `_FIELD_PUNCTUATION`.
- **`model/_tree.py`, `_Element.__init__`:** a comment between two pieces of a bare expression is a direct child of the line, so add a last branch to the loop:

  ```python
  elif isinstance(child, Token) and child.type in _COMMENT_TERMINALS:
      comments.append(_span(child))  # between two pieces of a bare expression
  ```

What a caller sees:

| Text | Result |
|---|---|
| `R1 a b` / `* c` / `+ 1k` | one `Resistor`, `trailing_comments` holds `* c` |
| `R1 a b` / (blank) / `+ 1k` | one `Resistor`, no comment |
| `R1 a b 1k` / `* c` / `R2 …` | as today: a `Resistor`, a `CommentLine`, … |
| `R1 a b` / `  * c` / `+ 1k` | the comment's span includes the two blanks, as on xyce |
| `B1 a 0 V=v(b)*` / `* c` / `+ {r}` | `expression.text` holds the lines as written, the comment too; `r` is a reference, a `{q}` in the comment is not |
| `R1 a b` / `; c` / `+ 1k` | LTspice: loads. ngspice: `ParseError`, as today |
| `* c` / `+ ; c` | `ParseError` at the `+`, as today |

### 4.2 #69: LTspice's commas

The two rules `x_last` and `param_stmt` in the diff of 4.1 do it, and for `.model` an override of `model_stmt` in `ltspice.lark` whose first field after the type (also after `ako:`) takes no comma. The message is ``a comma right after the type of a `.model`: LTspice stops on it; write the first parameter after a blank, `.model dm D is=1` ``. `param_comma` is the same field as `param_def`, so in `model/_rules_statements.py` add `param_comma = param_def` right after that method.

Messages, in `loader.py`:

```diff
@@
     "TRAILING_COMMENT": "trailing comment (`;`, `$` or `//`)",
     "SEP": "field separator",
+    "_JOIN": "field separator",
+    "MODEL_NOISELESS_KW": "`noiseless`",
     "CSEP": "`,` field separator",
     "EQ": "`=`",
@@
 # May stand after any field, so they do not tell a reader what a line that ended early is missing.
 _FIELD_PUNCTUATION: Final[frozenset[str]] = frozenset(
-    {"SEP", "CSEP", "BS_CONT", "TRAILING_COMMENT", "INDENTED_TRAILING"}
+    {"SEP", "CSEP", "_JOIN", "BS_CONT", "TRAILING_COMMENT", "INDENTED_TRAILING"}
 )
 # The ngspice element lines with refused forms that no grammar rule recognises, which the loader
@@
     '`.subckt`, "syntax error" on X); write the first parameter after a blank, '
     "`params: r=1k`"
+)
+_COMMA_AFTER_PARAM = (
+    "a comma right after `.param`: LTspice stops on it; write the first parameter after a "
+    "blank, `.param r=1k`"
+)
+_COMMA_AFTER_SUBCKT = (
+    "a comma after a node or the subcircuit's name on an X line: LTspice stops on it; write a "
+    "blank instead"
+)
+_NOISELESS = (
+    "`noiseless` without a value is not in the LTspice reference's `.model` syntax; "
+    "strict=False reads it on the model types LTspice takes it on"
 )
 # What a refusal adds where it stops at a comment marker of another dialect that this one does not
@@
                 "unbalanced `(`: `)` is missing before the end of the line",
             )
+        noiseless = _noiseless_flag(dialect, error) if strict else None
+        if noiseless is not None:
+            offset, reason = noiseless
+            line, column = source.position(offset)
+            return ParseError(line, column, source.excerpt(offset), (), reason)
         missing = _missing_after_line_end(error, expected_terminals)
         if missing is not None:
@@
             line, column = source.position(offset)
             return ParseError(line, column, source.excerpt(offset), (), _COMMA_AFTER_PARAMS)
+        first_comma = _first_comma(source, dialect, offset, error)
+        if first_comma is not None:
+            line, column = source.position(offset)
+            return ParseError(line, column, source.excerpt(offset), (), first_comma)
         bare = _bare_function(source, dialect, offset, error) if strict else None
         if bare is not None:
@@
         return _is_tree(value, "params_marker") or _is_token(value, "PARAMS_KW")
     return False
+
+
+def _first_comma(
+    source: SourceText, dialect: Dialect, offset: int, error: UnexpectedToken
+) -> str | None:
+    """The reason for a comma that LTspice stops on before the first field of a ``.param`` or
+    in the names of an X line, else ``None``."""
+    if dialect is not Dialect.LTSPICE or not source.text.startswith(",", offset):
+        return None
+    fields = [
+        value
+        for value in _value_stack(error)
+        if not (isinstance(value, Token) and value.type in ("SEP", "TRAILING_COMMENT"))
+    ]
+    if not fields:
+        return None
+    if _is_token(fields[-1], "PARAM_KW"):
+        return _COMMA_AFTER_PARAM
+    in_names = not (_is_tree(fields[-1], "x_param") or _is_tree(fields[-1], "params_first"))
+    if in_names and any(_is_token(value, "X_NAME") for value in fields):
+        return _COMMA_AFTER_SUBCKT
+    return None
+
+
+def _noiseless_flag(dialect: Dialect, error: UnexpectedToken) -> tuple[int, str] | None:
+    """Where a `.model` line holds the bare word ``noiseless`` before the refused token, and
+    the reason, else ``None``."""
+    if dialect is not Dialect.LTSPICE:
+        return None
+    values = _value_stack(error)
+    if not any(_is_token(value, "MODEL_KW") for value in values):
+        return None
+    for value in reversed(values):
+        if isinstance(value, Token):
+            if value.type in ("SEP", "TRAILING_COMMENT"):
+                continue
+            if value.type == "WORD" and value.lower() == "noiseless":
+                return int(value.start_pos or 0), _NOISELESS
+        return None
+    return None


```

### 4.3 #53: `noiseless`

Append to `ltspice-relaxed.lark` (the lookahead keeps `noiseless=1` the parameter that strict mode reads):

```
// spec: LT-NST-003
%extend model_flag: (SEP | CSEP) MODEL_NOISELESS_KW
%extend model_flag_first: MODEL_NOISELESS_KW
MODEL_NOISELESS_KW.3: /noiseless(?![^ \t\r\n,();])(?![ \t]*=)/i
%extend _model_flag_gap: (_JOIN | TRAILING_COMMENT) MODEL_NOISELESS_KW
```

The strict grammar does not change, so strict mode refuses the flag by itself. The diff of 4.2 holds its message, whose position is the word itself.

`model/_rules_statements.py` refuses it where LTspice stops:

```diff
@@


+_NOISELESS_TYPES = frozenset({"d", "npn", "pnp", "lpnp", "vdmos", "nigbt", "pigbt", "sw"})
+
+
 class StatementsRules(ElementsRules):
     """Rules for typed statements and dot-commands (decision 0005)."""
@@

         return self._field(children, build)
+
+    param_comma = param_def

     def bare_value(self, children: list[Token]) -> _Bare:
@@
                     )
                 flags.append(node)
+        self._check_noiseless(model_type, params, flags)
         return tuple(params), tuple(flags)
+
+    def _check_noiseless(
+        self, model_type: str, params: list[ParamAssignment], flags: list[Flag]
+    ) -> None:
+        flag = next((flag for flag in flags if flag.name.lower() == "noiseless"), None)
+        if flag is None:
+            return
+        if model_type.lower() not in _NOISELESS_TYPES:
+            raise self._error_at(
+                flag.span.start,
+                f"`{flag.name}` is not a flag of a `{model_type}` model: LTspice stops on it",
+            )
+        for param in params:
+            if param.name.lower() != "level" or not isinstance(param.value, NumericValue):
+                continue
+            level = param.value.text
+            if level.isdigit() and int(level) > 1:
+                raise self._error_at(
+                    flag.span.start,
+                    f"`{flag.name}` on a `{model_type}` model with `level={level}`: LTspice "
+                    "reads it at level 1 only and stops",
+                )

     def _check_model_values(
```

`document/non_strict.py` and `edit/_ops_strict.py`:

```diff
@@
 from netlistmod.dialects import _XYCE, Dialect
 from netlistmod.document.index import Index
-from netlistmod.model.nodes import CurrentSource, End, SourceSpec, VoltageSource
+from netlistmod.model.nodes import CurrentSource, End, ModelStatement, SourceSpec, VoltageSource
 from netlistmod.source import SourceText, Span

@@
     function, its node."""

-    kind: Literal["missing_end", "bare_function"]
+    kind: Literal["missing_end", "bare_function", "model_flag"]
     span: Span
     message: str
     spec: SourceSpec | None = None
+    model: str | None = None


@@
                     spec,
                 )
+        elif isinstance(item, ModelStatement):
+            for flag in item.flags:
+                if flag.name.lower() == "noiseless":
+                    yield NonStrictForm(
+                        "model_flag",
+                        flag.span,
+                        f"`{flag.name}` on model `{item.name}` is not in the reference's `.model` "
+                        "syntax (LT-NST-003); to_strict() refuses it",
+                        model=item.name,
+                    )
     if index.lines.find(End) is None:
         end = len(source.text)
```

```diff
@@
         slot = SlotCheck((End,), "the `.end` line")
         return [Edit(Span(end, end), text, _REASON, (slot,), own_line=True)]
+    if form.kind == "model_flag":
+        return (
+            f"the flag `noiseless` of model `{form.model}` is not strict syntax; "
+            f'remove_model_param("{form.model}", "noiseless") removes it'
+        )
     spec = form.spec
     assert spec is not None
```

| Call | Result |
|---|---|
| `load(…)` | `ParseError`, line and column of the word |
| `load(…, strict=False)` | loads; `model.flags` holds `noiseless`; one `NON_STRICT_SYNTAX` |
| `to_strict()` | `EditError`: ``the netlist has no strict form: line 2: the flag `noiseless` of model `dm` is not strict syntax; remove_model_param("dm", "noiseless") removes it`` |
| `remove_model_param("dm", "noiseless")`, then `to_strict()` | works |
| `D(Is=1 noiseless)`, `set_model_param("dm", "N", "2")` | `D(Is=1 N=2 noiseless)` |
| `D(noiseless N=1)`, `set_model_param("dm", "level", "2")` | `EditError`: the edited netlist does not parse, with the level message |
| `VDMOS(pchan noiseless)`, `remove_model_param("vm", "pchan")` | `EditError`: flags are not removable, as today |
| `noiseless` twice, or beside `noiseless=1` | loads; its removal is the "repeated" `EditError` |

### 4.4 Removals: #70, and comments in the gap

`edit/_ops_remove.py`:

```diff
@@
     VoltageSource,
 )
-from netlistmod.model.values import ParamAssignment
+from netlistmod.model.values import Flag, ParamAssignment
 from netlistmod.source import Span

@@
     reason = f"remove_model_param {model} {name}"
     folded = found.fold(name)
-    if any(found.fold(flag.name) == folded for flag in statement.flags):
+    flags = [flag for flag in statement.flags if found.fold(flag.name) == folded]
+    if flags and folded != found.fold("noiseless"):
         raise EditError(f"`{name}` is a flag of model `{model}`; flags are not removable")
-    matches = [param for param in statement.params if found.fold(param.name) == folded]
+    matches: list[ParamAssignment | Flag] = [
+        *flags,
+        *(param for param in statement.params if found.fold(param.name) == folded),
+    ]
     if not matches:
         raise EditError(f"model `{model}` has no parameter `{name}`")
@@
     netlist: Netlist,
     owner: Component | ModelStatement | ParamStatement,
-    param: ParamAssignment,
+    param: ParamAssignment | Flag,
     reason: str,
 ) -> list[Edit]:
@@
             while text[end : end + 1] in {" ", "\t"}:
                 end += 1
-        return [
-            _removal_edit(netlist, owner, removed, reason),
-            Edit(Span(comma, end), "", reason),
-        ]
+        edit = _removal_edit(netlist, owner, removed, reason, Span(comma, end))
+        if edit.span.start <= comma < edit.span.end:
+            return [edit]
+        return [edit, Edit(Span(comma, end), "", reason)]
     return [_removal_edit(netlist, owner, removed, reason)]

@@
     netlist: Netlist,
     owner: Component | ModelStatement | ParamStatement,
-    param: ParamAssignment,
+    param: ParamAssignment | Flag,
     removed: Span,
 ) -> int | None:
@@
     ``.param``: the one after the first parameter, which may not start the list, or the one
     before a parameter that is the last or has another comma after it."""
-    if not isinstance(owner, SubcktInstance | ParamStatement):
-        return None
-    spans = _field_spans(owner)
+    close = owner.close_paren_span if isinstance(owner, ModelStatement) else None
+    spans = [span for span in _field_spans(owner) if span != close]
     before = max(span.end for span in spans if span.end <= param.span.start)
     after = min((span.start for span in spans if span.start >= param.span.end), default=None)
-    following = None if after is None else _comma(netlist, owner, param.span.end, after)
-    if before == _list_start(owner):
+    following = None if after is None else _comma(netlist.source.text, owner, param.span.end, after)
+    if before == _list_start(owner) or (
+        following is not None and _own_line_after_gap(netlist, before, param, removed)
+    ):
         comma = following
     elif after is None or (following is not None and following >= removed.end):
-        comma = _comma(netlist, owner, before, param.span.start)
+        comma = _comma(netlist.source.text, owner, before, param.span.start)
     else:
         return None
@@


-def _comma(netlist: Netlist, owner: object, start: int, end: int) -> int | None:
+def _own_line_after_gap(
+    netlist: Netlist, before: int, param: ParamAssignment | Flag, removed: Span
+) -> bool:
+    """Whether ``param`` is alone on its ``+`` line and a comment line or a blank one stands
+    between that line and the field before it: a comma that stays would land there."""
+    text = netlist.source.text
+    return text[removed.start : removed.start + 1] in {"\r", "\n"} and (
+        text.count("\n", before, param.span.start) > 1
+    )
+
+
+def _comma(text: str, owner: object, start: int, end: int) -> int | None:
     """The first comma between two fields of a line that is not part of a comment."""
-    text = netlist.source.text
     comments: tuple[Span, ...] = getattr(owner, "trailing_comments", ())
     found = text.find(",", start, end)
@@
     netlist: Netlist,
     owner: Component | ModelStatement | ParamStatement,
-    param: ParamAssignment,
+    param: ParamAssignment | Flag,
 ) -> Span:
     """The text a removed field takes with it, chosen from where the field sits on its physical
@@
     if "\n" not in text[before : param.span.start]:
         opened = before == _list_start(owner) and (
-            isinstance(owner, ModelStatement)
-            or (after is not None and _comma(netlist, owner, param.span.end, after) is not None)
+            (isinstance(owner, ModelStatement) and owner.open_paren_span is not None)
+            or (
+                after is not None
+                and _comma(netlist.source.text, owner, param.span.end, after) is not None
+            )
         )
         if opened and followed and after is not None:
@@
     if start > before and text[start - 1] == "\r":
         start -= 1
-    if text[start - 1 : start] == "\\":
+    comments: tuple[Span, ...] = getattr(owner, "trailing_comments", ())
+    end = text.find("\n", param.span.end)
+    if any(param.span.end <= c.start < (end if end >= 0 else len(text)) for c in comments):
+        # The comment after the field joins the last line before it that is not blank.
+        while not text[text.rfind("\n", before, start) + 1 : start].strip() and (
+            text.rfind("\n", before, start) >= 0
+        ):
+            start = text.rfind("\n", before, start)
+            if start > before and text[start - 1] == "\r":
+                start -= 1
+    if text[start - 1 : start] == "\\" and not any(c.start < start <= c.end for c in comments):
         # A `\\` continuation: its backslashes and the blanks before them go with it. A comment
         # never ends in a backslash continuation, so this never cuts into one.
@@
     first parameter goes with the separator after it, so that no comma is left there."""
     if isinstance(owner, ModelStatement):
-        return owner.open_paren_span.end if owner.open_paren_span is not None else None
+        return (owner.open_paren_span or owner.model_type_span).end
     if isinstance(owner, ParamStatement):
         return owner.span.start + len(owner.keyword)
```

`edit/_ops_common.py` (LTspice joins comments of `+` lines to the last line that is not blank; comment and blank lines stay where they are):

```diff
@@

 def _removal_edit(
-    netlist: Netlist, owner: Component | ModelStatement | ParamStatement, removed: Span, reason: str
+    netlist: Netlist,
+    owner: Component | ModelStatement | ParamStatement,
+    removed: Span,
+    reason: str,
+    comma: Span | None = None,
 ) -> Edit:
     """The edit that removes ``removed`` from ``owner``'s statement. On LTspice, when no field
@@
     end = max((span.end for span in comments), default=removed.end)
     text = netlist.source.text
-    rest = text[kept : removed.start] + text[removed.end : end]
+    if comma is not None and kept <= comma.start and comma.end <= removed.start:
+        rest = text[kept : comma.start] + text[comma.end : removed.start]
+    else:
+        rest = text[kept : removed.start]
+    rest += text[removed.end : end]
     if not comments or "\n" not in rest:
         return plain
     first, *later = rest.split("\n")
-    joined = [first.rstrip(" \t\r")]
-    for line in later:
+    if not any(line.lstrip(" \t").startswith("+") for line in later):
+        return plain
+    lines = [first.rstrip("\r")]
+    breaks: list[str] = []
+    before = first
+    for raw in later:
+        ending = "\r\n" if before.endswith("\r") else "\n"
+        before, line = raw, raw.rstrip("\r")
         content = line.lstrip(" \t")
         if not content.startswith("+"):
-            return plain  # a line that is not a `+` line: left to verification
-        content = content[1:].strip(" \t\r")
+            breaks.append(ending)
+            lines.append(line)  # a comment line or a blank one stays where it is
+            continue
+        content = content[1:].strip(" \t")
         if content:
-            joined.append(content)
-    return Edit(Span(kept, max(end, removed.end)), " ".join(joined), reason)
+            last = max((i for i, kept_line in enumerate(lines) if kept_line.strip()), default=0)
+            lines[last] = f"{lines[last].rstrip()} {content}"
+    joined = lines[0].rstrip(" \t") + "".join(
+        ending + line for ending, line in zip(breaks, lines[1:], strict=True)
+    )
+    return Edit(Span(kept, max(end, removed.end)), joined, reason)


```

Also change the docstrings of `_left_comma` and `_removal_edits` ("an X line or a `.param`" is now any line with parameters).

Results, the same on both dialects unless marked. `/` is a line break and `·` a blank line:

| Before | Remove | After | Today |
|---|---|---|---|
| `D is=1, n=2, rs=3` | `is` | `D n=2, rs=3` | `D, n=2, rs=3` |
| `D is=1, n=2, rs=3` | `n` / `rs` | `D is=1, rs=3` / `D is=1, n=2` | the same |
| `D(is=1, n=2, rs=3)` | any | comma goes with it | the same |
| `D(is=1,` / `+ n=2)` | `is` | `D(` / `+ n=2)` | `EditError` |
| `D(is=1,` / `+ n=2)` | `n` | `D(is=1)` | `EditError` |
| `D(is=1` / `+ , n=2)` | `is` | `D(` / `+ n=2)` | `EditError` |
| `D(is=1` / `+ , n=2)` | `n` | `D(is=1` / `+)` | `EditError` |
| `D is=1,` / `+ n=2` | `n` | `D is=1` | `EditError` |
| `D is=1 ; c, d` / `+ n=2` | `is` | `D ; c, d` / `+ n=2` | the same |
| `D(is=1` / `* c` / `+ n=2)` | `n` | `D(is=1` / `* c` / `+ )` | — |
| `D(is=1` / `* c` / `+ n=2 rs=3)` | `n` | `D(is=1` / `* c` / `+ rs=3)` | — |
| `D is=1` / `* c` / `+ n=2 ; e` / `+ rs=3` | `n` | `D is=1` / `* c ; e` / `+ rs=3` | — |
| `D is=1` / · / `* c` / · / `+ n=2 ; e` | `n` | `D is=1` / · / `* c ; e` | — |
| `D is=1,` / `* c` / `+ n=2,` / `+ rs=3` | `n` | `D is=1,` / `* c` / `+ rs=3` | — |
| `D is=1` / `* c` / `+ n=2` / `+ ; e` | `n` | LTspice: `D is=1` / `* c ; e`. ngspice: `D is=1` / `* c` / `+ ; e` | — |
| ngspice `D, is=1 n=2` (LTspice refuses it, #69) | `is` | `D n=2` | the same |
| ngspice `R1 a 0 1k m=2 tc1=0,` / `+ tc2=0` | `tc2` | `R1 a 0 1k m=2 tc1=0` | `EditError` |

### 4.5 `verify`: the first comma of a batch

Each removal of a batch is computed on the unedited text, so two of them can leave a comma first. The LTspice grammar refuses that on an X line, a `.param` and a `.model`, so the re-parse catches it and `check_first_comma` is removed (changed 2026-12-25, with the `.model` part of #69; the plan first kept it for `ModelStatement`). The "does not parse" hint about batches now also covers `remove_model_param`.

| Batch | Result |
|---|---|
| `X1 a b s p=2k q=2k, r=3k` without `p`, `q`; the same on `.param` | `EditError`: does not parse, with the hint "use a separate call for each removal" |
| LTspice `D is=1 n=2, k=3` without `is`, `n` | the same |
| LTspice `ako:dm0 D is=1 n=2, k=3` without `is`, `n` | `EditError`: LTspice would ignore `k=3` |
| ngspice `D is=1 n=2, k=3` without `is`, `n` | `D, k=3`, which ngspice runs |
| `D(is=1, n=2, k=3)` without `is`, `k` | `D(n=2)` |

### 4.6 Expressions with a comment inside

`set_expression` would delete a comment that stands between the pieces of a bare expression. In `edit/_ops_behavioral.py`, right after `formula = _expression_of(…)`:

```python
comment = _comment_inside(element, formula.span)
if comment is not None:
    raise _refuse_over_comment(netlist, comment, f"the expression of `{designator}`")
```

Message: ``the expression of `B1` holds the comment `* c` (line 3); the edit would lose it. Edit the line by hand, or remove the comment first``. The other edits need no change: they replace one field, or already refuse (`set_table`, `set_poly_coefficients`), or replace the function or directive the caller names, with its comments, as today for `;` comments (`set_stimulus`, `directives.set`).

## 5. Tasks

[x] **T1 — Comments and blank lines between `+` lines: the grammar** (4.1). The four `.lark` files, `formula.lark`, `loader.py`, `_tree.py`. The LTspice diff also holds the rules of #69 (`x_last`, `param_stmt`, `param_comma`): apply it whole, with `param_comma = param_def` (4.2). T4 adds their messages and tests, so the edit test that T4 names fails until then.
  - New `tests/grammar/test_continuation_comments.py`, on both dialects: every "read" row of 3.1 for an element with nodes, a value, a parameter, a stimulus and its arguments, `.model` with and without parentheses, `.param`, `.subckt` header, X line, `.options`, `.ic`, `.save`, `.tran`, an untyped dot-command, a B expression, and on LTspice E `value=` and `Laplace=` and C `Q=`. Each has the items of the clean line apart from offsets and comments, `trailing_comments` in source order with exact spans, and a byte-exact round trip. LF and CRLF.
  - The same file, refused: every "refused" row, with line and column; the last three rows of the table in 4.1; a comment after a comma between nodes.
  - The same file: references in an expression with a comment line; a comment line that no `+` follows is a `CommentLine`; 200 comment lines in one gap load.
  - Turn round (they assert a refusal): `tests/grammar/ltspice/test_ltspice_structure.py::test_continuation_must_follow_immediately`; `tests/grammar/ngspice/test_elements.py::test_continuations_that_do_not_continue_are_rejected` (the cases `R1 a b\n\n+ 1k` and `R1 a b\n* c\n+ 1k` only); `tests/grammar/ngspice/test_structure.py::test_continuations_after_non_statements_or_intervening_lines_fail` (the two cases with `.foo x` only).
  - Move `structure_rejects/blank_between_continuation.cir` and `comment_between_continuation.cir` to `tests/corpus/ngspice/structure_basic/`, with a `sha256` entry in that manifest, and remove their entries from the other (`tests/roundtrip/test_ngspice_structure.py::test_rejection_corpus_reports_manifest_positions` reads it). Give them a `solver` field if ngspice cannot run them as they are. Regenerate `tree_snapshot.json` with `python -m tests.grammar.ngspice.test_tree_snapshot`: only these two entries may change. Say so in that module's docstring.
  - `tests/architecture/test_contracts.py::test_terminals_outside_strict_collision_checking_are_known`: add `SEP` and `_JOIN` for both dialects and `OPEN_FORMULA` for ngspice, in both modes.

[x] **T2 — Solver tests for #52.** `tests/solver/test_ltspice_discrepancies.py::test_a_continuation_across_other_lines_runs_but_the_library_rejects_it` and `tests/solver/test_ngspice_solver_structure.py::test_continuation_across_comment_and_blank_is_solver_leniency` now assert that the library loads the text and the solver gives the result of the clean line; rename both.
  - New `tests/solver/test_continuation_comment_results.py`: the "joins" rows of 3.1 on six kinds of statement for each solver, and the rows that stop or lose the line.

[x] **T3 — Corpus and round trips for #52.** One new accept file for each dialect, `continuation_comments.cir`, in `document_basic` (ngspice) and `statements_basic` (LTspice), with a commented-out parameter in a `.model`, a `.subckt` header and an X line. Manifest entries, and the snapshot entry on ngspice.
  - The property tests in `tests/edits/test_edit_properties.py` generate comment and blank lines before `+` lines.

[x] **T4 — #69** (4.2). `loader.py`; the grammar is in since T1.
  - `tests/grammar/ltspice/`: each layout of the two rows of 3.3, also with a comment line before the comma, refused with the exact message, line and column. `X1 a b s q=1, r=2`, `X1 a b s params: q=1, r=2`, `.param r=1, q=2`, `.param r 1, q=2` and `.subckt s p n, q=1k` still load. `.param r=1, q 2` and `.param r=1,,q=2` stay refused.
  - `tests/edits/test_edit_statements.py::test_a_comma_that_was_there_does_not_refuse_an_edit_that_removes_nothing`: dropped. Its subject, the comma check, is gone, and the text it was to be rewritten on no longer loads.
  - `tests/solver/test_ltspice_discrepancies.py`: LTspice stops on them.

[x] **T5 — Removals** (4.4, 4.5). `_ops_remove.py`, `_ops_common.py`, `verify.py` (the check of 4.5 removed).
  - `tests/edits/test_line_edits.py`: the table of 4.4, on the dialects it applies to, LF and CRLF, each with the signature unchanged and every comment kept.
  - `tests/edits/test_edit_statements.py`: the batch table of 4.5; the same gaps for `remove_param` on X lines and `remove_param_statement`.
  - A matrix test: each of three parameters, with the separators ` `, `, `, `,` / `+ ` and ` ` / `+ , `, and the gaps none, `* c, x`, blank, and `; t` then `* c`, on `.model` with and without parentheses. The result parses and keeps the comments.
  - `tests/solver/`: twenty results of the matrix for each solver run with the result of the clean line. Add golden files to `edits_golden` for one removal in a gap for each dialect.

[x] **T6 — `set_expression`** (4.6). `tests/edits/`: the refusal on B (both dialects), on LTspice E `value=` and C `Q=`, with a `*` line and with a trailing comment; an expression without a comment inside is set as before, also when a comment follows it.

[x] **T7 — `noiseless`** (4.3). `ltspice-relaxed.lark`, `loader.py`, `_rules_statements.py`, `non_strict.py`, `_ops_strict.py`, `_ops_remove.py`, and the docstring of `remove_model_param` in `api.py`.
  - New `tests/grammar/ltspice/test_noiseless_model.py`: every row of 3.2 in both modes, with the messages, and the flag after a comma and a comment line. `noiseless=1` gives the same parameter in both modes.
  - `tests/document/test_non_strict.py`: the diagnostic. `tests/edits/test_to_strict.py`: the table of 4.3; two models with the flag, one in a subcircuit, give one `EditError` with both lines in source order; with a missing `.end` as well, the error lists the flags only. `tests/edits/test_non_strict_edits.py`: the edits of the table, on `Netlist` and `Batch`.
  - `tests/solver/test_ltspice_non_strict.py`: the types that run and those that stop; with `.noise`, a D with the flag has less output noise than without it, and `remove_model_param` gives the result of the clean model.

[x] **T8 — The fixture.** Copy `half_rectifier_noiseless.asc` from the main checkout's `tests/corpus/ltspice/contributed_examples/` (never move or edit it there). SHA-256 `1217ed9dd5ac6df7da60952ff9bba0ddf1c98eca6a210eaa58f3bbef63b5b5a9`.
  - `half_rectifier_noiseless.net` is LTspice's `-netlist` export of it, normalised as `tests/test_ltspice_export.py` does: UTF-8 without a BOM, LF, and the path in the first comment replaced by the file name (`* half_rectifier_noiseless.asc`). SHA-256 `7333e267fe769a43f4edd769377d662bb7c72f5050332eca3a815b88fcebb1aa`. Its line 11 is `.model DX D(Is=1e-14 noiseless)`.
  - The manifest: the `.asc` as a plain hash; the `.net` as `{"sha256": "…", "strict": false}`; the notes say that the two files are of 2026-12-25 and that strict mode refuses the export. Describe the field in the docstring of `tests/support/corpus.py`.
  - `accept_files` leaves out entries with `"strict": false`, as it does pending ones, and a new function `non_strict_files(root)` returns them. `test_ltspice_corpus.py::_accept_files` takes only plain entries, so it needs no change. `test_ltspice_solver_corpus.py` loads such a file with `strict=False` in both of its tests.
  - New in `test_noiseless_model.py`: strict mode refuses the export at line 11, column 22; `strict=False` loads it, byte-exact; `remove_model_param("DX", "noiseless").to_strict()` loads in strict mode with the same signature. `test_non_strict_mode_reads_the_corpus_as_strict_mode_does` needs no change: `accept_files` leaves the file out.

[x] **T9 — Spec entries and documentation.**
  - `docs/grammars/`: `NG-CNT-001` and `LT-CNT-001` (the rules now under their marker, the tests, the notes, `validated_on`); new `LT-NST-003`, `status: validated`, `manual_ref` as `LT-MOD-001`; `LT-SUB-001` and `LT-PRM-001` for the commas; the entries of the B, C, E and G expressions for the new `_…_next` rules. `tests/architecture/test_spec_coverage.py` fails until then and says which rules an entry lacks. Regenerate the README tables with `python -m tests.support.spec_coverage <dialect>`.
  - `docs/grammars/ltspice/discrepancies.md`, the row "Joins a `+` line across comment and blank lines", and `docs/grammars/ngspice/discrepancies.md`, the row of the same form: the library reads it too, although the reference does not allow it (decision 0042). New rows: whole `$`, `//` and `#` lines between `+` lines (ngspice), whole `#` lines (LTspice); `noiseless=1` on a `.model` loads and LTspice stops; bare `noiseless`, read with `strict=False` (`LT-NST-003`).
  - `docs/usage/non-strict.md`: the new row (`to_strict()` column: "refuses it; `remove_model_param` removes the flag"), a short executed example (it says that a model in a subcircuit also needs `scope=` and `in_definition=True`), and the last paragraph no longer names comments between `+` lines. `tests/test_docs.py::test_the_non_strict_guide_lists_each_form` fails until then.
  - `docs/usage/structural-parse.md` (the paragraph "Continuations must immediately follow", the list of what is rejected, the LTspice section), `elements.md` (Fields), `editing.md` (removals beside a comma and a comment; the flag), `ltspice-export.md` ("eight" becomes "nine", and which one needs `strict=False`), `errors.md` if an example shows a changed message.
  - `docs/design/edit-layer.md` (`remove_param`, `remove_model_param`, `set_expression`, the verification step), `statements.md`, `elements.md`, `document-layer.md` (a statement's gap belongs to it).
  - `docs/architecture.md`: §6.3 rule 3, §19 decisions 21 and 22, §20's first risk. Each links decision 0042. The header comments of `core.lark` that say "immediately following": say which dialects relax it. No rule of `core.lark` changes.
  - A note at the amended item of decisions 0003, 0019, 0040 and 0041 that links 0042. Nothing else in them changes. `docs/provenance.md`: the new fixture.
  - `CHANGELOG.md`, 1.3.0. Added: comment and blank lines between `+` lines (#52); `noiseless` with `strict=False`, and its removal (#53). Changed: `set_expression` refuses an expression with a comment inside. A new "Refused:" list: a comma right after the subcircuit's name, `.param` or a `.model`'s type on LTspice, which LTspice stops on (#69). Fixed: `remove_model_param` beside a comma (#70), and `remove_param` on an ngspice element line whose comma ends the line before. Correct the sentence "Strict mode reads and refuses what it did."

[x] **T10 — Verification** (section 7), and this list's log.

## 6. Exit criteria

- Every accepted form of 3.1 round-trips byte-exactly in strict mode, and the solver gives the same result with and without the lines between.
- Every corpus file that loaded keeps its items and signature. Only the tests named in section 5 changed.
- No removal loses a comment, and the solvers run every edited result of the golden and matrix tests.
- `noiseless`: strict mode refuses it at the word; `strict=False` reads it on exactly the types and levels LTspice runs; `to_strict()` names the line and the call that removes it.
- `git diff main -- src/netlistmod/grammar/xyce.lark` prints nothing, and `core.lark` differs in comments only.
- Decision 0042 is ready for the maintainer to accept.

## 7. Verification

From the worktree root, with `.env` loaded, the main checkout's interpreter (`../../../.venv/Scripts/python.exe`) and `PYTHONPATH="src;."` exported:

```
python -m ruff check
python -m ruff format --check
python -m mypy
python -m mypy --strict docs/usage/examples
python -m mypy --strict tests/support tests/solver tests/conftest.py tests/test_ngspice_raw_reader.py tests/test_ltspice_raw_reader.py tests/test_xyce_raw_reader.py tests/test_corpus_manifests.py tests/test_usage_docs.py tests/test_docs.py
python -m pytest --no-cov -q tests/grammar tests/roundtrip
python -m pytest --no-cov -q tests/document tests/edits tests/architecture tests/test_docs.py tests/test_usage_docs.py tests/test_corpus_manifests.py
python -m pytest --no-cov -q tests/solver tests/test_ltspice_export.py
```

The solver files changed can run alone while you work. The first run after a `.lark` change builds the parsers again (about 25 s). The coordinator runs the full suite at the end of this milestone, with `--require-solver ngspice --require-solver ltspice` and then `--require-solver xyce`.

## 8. Findings and log

- **2026-12-25, planning.** Section 3 and the tables of section 4 are the output of the solvers and of the prototype.
- **`.model dm D, is=1` on LTspice (2026-12-25, implementation).** The maintainer added it to #69: it is refused in both modes, and `check_first_comma` is gone. The refused comma may carry the blanks before it, so the loader reports the comma's own column.
- **`noiseless=1` on a `.model`** loads in strict mode and LTspice stops. The library does not check a model's parameter names, so it stays, with a row in `discrepancies.md`.
- **`.model d2 ako:dm noiseless`**, without a type, reads `noiseless` as the type in both modes, as today.
- **Two prototype bugs, fixed.** `.save V(a),` / `* c` / `+ V(b)` lost the comment (`output_vector`). On LTspice `.param b` / `* c` / `+ 2k` read `b` as `*` without an error; `param_def` now takes comment lines before a value written without `=` (`_param_value_gap`). A new architecture test, `test_no_field_terminal_reads_a_comment_line`, guards the second kind.
- **Known limit.** A gap is read only where a field separator stands; decision 0042 item 1 states which splits are refused.
- **A whole `#` line** between `+` lines is joined by both solvers (ngspice also `$` and `//`); they stay refused (decision 0042 item 2), with rows in `discrepancies.md`.
- **Test changed that section 5 does not name:** `tests/test_docs.py::test_the_non_strict_guide_lists_each_form` expects the third form, and `tests/roundtrip/test_roundtrip.py::test_non_strict_mode_reads_four_of_the_refused_corpus_files` (was `three`) also reads the new export.
- **Verification (2026-12-25).** `ruff check`, `ruff format --check` and the three `mypy` runs are clean. `tests/grammar tests/roundtrip`: 8047 passed (one failure fixed and rerun). `tests/document tests/edits tests/architecture` with the docs and manifest tests: 7810 passed, 2 skipped (two cases of 4.4 fixed and rerun). Solver and export tests: ngspice and shared files 1649 passed; LTspice 1808 passed and 1 timeout (`ltspice_transistors/edges.net`), which passes alone; xyce 2504 passed.
- **2026-12-25, review fixes.**
  - `formula.lark` knows no comment: what `$` and `//` mean is the netlist dialect's. The document layer blanks the statement's `trailing_comments` in the formula text before the reference scan.
  - **The exit code is not enough on LTspice.** After `ako:` a comma right after the type exits 0 and logs a syntax error; it is now refused. Every other "runs" of M24 was probed again with node voltages and the log: the `noiseless` types (first, before and after a comma, after `ako:`; a parameter beside the flag takes effect) and the commas of `.model` (after `ako:` too, between parameters), `.param`, `.subckt` and X lines hold.
  - **`noiseless` and `level`.** LTspice stops on the flag at 2 and up (`2.0`, `{2}`, `2k`) on D and the BJTs; `0`, `-2`, `1.5` and `+2` differ by type. NIGBT and PIGBT have no level and run at any; the library no longer refuses them there.
  - **A comment inside `POLY(2` or a gate's `(2` before `)`** was not in `trailing_comments`.
  - **A long gap** raised `RecursionError`; it is now a `ParseError`. The time of a parse is quadratic in the lines of a gap (decision 0042).
  - **Seen, older than M24, not changed:** ngspice stops on `v (b)` in a B expression, which the library loads; on LTspice `.param k= $ c` / `+ 2` reads `$` as the value of `k`; a comma can move into an earlier line's comment on removal (`.param p=1 ; c` / `+ q=2,` / `+ r=3`, remove `q`).
- **Verification after the review (2026-12-25).** `ruff check`, `ruff format --check` and the three `mypy` runs are clean. `tests/grammar tests/roundtrip`: 8157 passed. `tests/document tests/edits tests/architecture` with the docs and other non-solver tests: 7846 passed, 4 skipped, 6 failed on an old message text and a renamed test; fixed, and those files with the architecture and docs tests rerun: 2833 passed, 2 skipped. Solver tests: ngspice and shared files 1711 passed; LTspice and export 1845 passed; xyce 2545 passed.
- **2026-12-25, second review.** Scope gains [#72](https://github.com/xdylanm/netlistmod/issues/72) (decision 0042 item 8).
  - A `.param` value takes a comment after its `=`; `_refuse_dollar_field` in `model/transform.py` refuses a `$` field with a space on both sides. A lookaround in the terminals would have taken `WORD` out of Lark's collision check, and a lone `$` at a line end is a node name that loads.
  - Relatives found, all silently misread before and now refused: `.options` items (`reltol= $ x`), a `.param` expression ending in an operator before the comment, and a `.param` value with a comment line before the `+` line.
  - `noiseless` is read on a level 2 SW: LTspice runs it with a negative `vh`. The other refused type and level pairs were probed with and without the flag.
  - The `RecursionError` message is neutral; the reference scan of a long expression no longer recurses.
  - **Seen, not changed:** LTspice stops on `.param k=$ c` (no blank before `$`) and on a tab beside the `$`, and the library reads `$` there as before.
- **2026-12-26, third review.** A `$` with no space after it at a line end is a name again, as before M24 (`.param k= $` runs where an included file defines `.param $=2`); `.param k= $ ` with a space after it stays refused, as LTspice stops on it. The solver test file is renamed to `test_continuation_comment_results.py`: it shared its name with the grammar one, which stops a plain `pytest` at collection.
- **Verification after the second review (2026-12-25).** `ruff check`, `ruff format --check` and the three `mypy` runs are clean. `tests/grammar tests/roundtrip`: 8270 passed. `tests/document tests/edits tests/architecture` with the docs and other non-solver tests: 7852 passed, 4 skipped. Solver tests: ngspice and shared files 1711 passed; LTspice and export 1857 passed; xyce 2545 passed.
- **Verification after the third review (2026-12-26).** `ruff check`, `ruff format --check` and the three `mypy` runs are clean, and `pytest --co tests` collects. `tests/grammar tests/roundtrip`: 8280 passed. `tests/architecture` with the docs and corpus manifest tests: 2653 passed. `tests/edits`: 3169 passed, 2 skipped. LTspice solver files, export, spike and the renamed file: 1930 passed.
