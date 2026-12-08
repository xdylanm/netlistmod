# Xyce numbers and values

How the Xyce grammar reads numbers ([decision 0027](../../decisions/0027-xyce-structure-names-and-values.md)
item 8; xm1-tasks 5.1 point 19). Page numbers refer to the manual editions in
[references.md](../../references.md). The library stores a number's text and never evaluates it
(non-goal 6).

## Two readers

Xyce reads a number in a device field differently from a number in an expression, and the grammar
has a terminal for each. Both read, in any case:

1. an integer or a decimal number, with an optional sign (`+1`, `-1.5`, `.5`, `2.`) and an optional
   exponent (`1e3`, `1E-3`);
2. an optional **scale factor**: `T` (1e12), `G` (1e9), `Meg` (1e6), `X` (1e6), `K` (1e3), `mil`
   (25.4e-6), `m` (1e-3), `u` (1e-6), `n` (1e-9), `p` (1e-12) or `f` (1e-15) (`[xyce-ug] §4.1.3
   p41–42`, Table 4-1). `M` is milli, never mega. A letter that begins a scale factor is read as
   one, as Xyce reads it: `1farad` is femto followed by `arad`, which is refused, and `1fa` is a
   femto with the unit `a`;
3. an optional **unit**, from a closed list that depends on where the number stands:

| Reader | Terminal | Where | Units | Then |
|---|---|---|---|---|
| device field | `NUMBER` (`XY-NUM-001`) | every number outside an expression: the value fields and instance-parameter values of element lines, source-function arguments, `PARAMS:` defaults, `.MODEL` and `.OPTIONS` values, and the numbers of the directives (`.TRAN`, `.AC`, `.DC`, `.STEP`, `.IC`, `.DCVOLT`, `.NODESET`, `.DATA`, `.PREPROCESS ADDRESISTORS`) | `a`, `amp`, `c`, `f`, `farad`, `h`, `henry`, `hertz`, `hy`, `hz`, `m`, `ohm`, `s`, `v`, `vdc`, `volt` | the end of the field |
| expression | `EXPR_NUMBER` (`XY-NUM-002`) | `.PARAM` and `.GLOBAL_PARAM` values, and the numbers of the formula grammar | `a`, `f`, `h`, `hz`, `m`, `s`, `v` | an optional `j`, the imaginary part (`[xyce-ref] §2.2.1 p172`), then the end of the field |

So `R1 a 0 1kohm` and `.tran 1nohm 10nohm` read, and `.param r=1kohm` is refused, as Xyce
refuses it. `1kj` and `2j` are numbers only in an expression: `SIN(0 1 1kj)` and `.tran 1n 2j`
are refused, and Xyce stops on both. A unit is not a scale factor: `1a` is one ampere, not atto
(Xyce has no atto). The unit lists are not in the manual, which gives only the scale factors; they
rest on the binary, so both entries are `observed`.

## Refused

Both readers end a number where its word ends: any letter, digit or `.` that the closed lists do
not take is refused, at the start of the number.

- **Other letters:** `1kk`, `1z`, `1kq`, `1fz`, in a device field, a `.MODEL` or `.OPTIONS` value,
  a source-function argument or a directive (`.tran 1nfoo 1u`). Xyce stops on them too, but for two
  directive fields it does not read as numbers: a `.DATA` value after the first row, where it ends
  the table, and the `.PREPROCESS ADDRESISTORS` value, which it copies unread; the library refuses
  both (discrepancies.md).
- **RKM notation** (`2k7`, `4n7`, `1R5`): the manuals define none, and Xyce refuses it. `rkm=True` is
  a `ValueError` on Xyce, as on LTspice.
- **The micro sign** `µ`: Table 4-1 lists it beside `u`, but Xyce 7.10 refuses it, so the library
  does too (discrepancies.md).
- **The binary's lexer artefacts:** Xyce runs `1keg`, `1kmeg`, `1kmhz` and `1e`, which no table
  lists and which read as an accident of its lexer; the library refuses them (discrepancies.md).

## Expressions

A value in braces (`{...}`) or single quotes (`'...'`), or a bare expression without blanks
(decision X-D5), is a `Formula` (`XY-VAL-001`); the formula grammar (`formula_xyce.lark`,
`XY-FML-001`) reads it only to find the names it refers to, with the expression reader's numbers.
A bare expression stands in a `.PARAM` or `.GLOBAL_PARAM` value, an instance parameter's value
(`D1 a 0 dm area=p*2`, `X1 n s params: w=p*2`, the parameters of T and the Y devices, and U's `IC1=` and `IC2=`), the
expression of E and G (`VALUE=`, `VOL=`, `CUR=` and TABLE), B's `V=` and `I=`, and S's `CONTROL=`;
not in a positional value, a source-function argument, a `PARAMS:` default, a `.MODEL` value or a
directive field. A word that begins like a number is a number, never a bare expression, so
`.param r=1kohm` stays refused. See [scoping.md](./scoping.md).

- **Depth:** a bare expression holds parentheses at most three deep, since its terminal is a
  regular expression that counts the levels; a deeper one, which Xyce runs, is a `ParseError`
  with the hint to write it in braces (`r=a*(1+(2*(3+(4))))`; a `library-limit` row).
- **Nested braces** are refused but in B's expression: `{1k+{b}}` is a `ParseError`, in TABLE
  too, as the manual says, although Xyce runs it (a `manual` row).
- **Inside braces and quotes** the library reads no number: the scan looks only for names
  (architecture §8). So `{1kohm}`, `{1µ}` and `{1kfoo}` load without a finding, and Xyce stops on
  each (a `library-limit` row), while the same numbers bare are refused.
