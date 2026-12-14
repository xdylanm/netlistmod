# 0037 — ngspice: blanks, not commas, up to the model

- **Status:** accepted (2026-12-14, maintainer; [#50](https://github.com/xdylanm/netlistmod/issues/50)): items 1, 3 and 5. Items 2 and 4 apply the same rule to lines found while it was implemented, and await the maintainer's confirmation.
- **Date:** 2026-12-14
- **Amends:** [decision 0004](0004-element-and-value-grammar.md) item 4 (a comma separates fields anywhere on an ngspice element line); [decision 0036](0036-ngspice-model-before-value.md) item 7 (`C1 a, 0, cmod 1n` loaded) and item 2 (`manual-error` on ngspice covered the model order only); architecture §11.3 rule 2 and §19 decision 21.
- **Context:** The manual says that fields are separated by blanks, a comma, and other characters (§2.1.3.1), and the library read a comma as a blank on every element line. ngspice 47 finds the model or subcircuit name by splitting the line at blanks only. It stops on `Q1 d a 0 qn, area=2`, and it reads two lines as something else without a word: `N1 a, b om1` connects a new node named `a,`, and `X1 a b sub1 ,rr=3k` drops `rr`. Whether a line runs depends on the letter, the field and the blanks around the comma: `Q1 c,b,e qn` runs, `J1 d,g,s jn` does not. Neither an example in the manual nor one of the 485 example circuits that ngspice ships writes a comma between fields.
- **Decision:**
  1. **On an ngspice element line that names a model or subcircuit, only blanks separate the fields, from the designator to the field after that name.** A comma there is a `ParseError` at the comma, which says to write a blank. One rule holds for every such letter: D, Q, M, J, Z, S, W, O, U, Y, P, X, A and N, and R, C and L with a model. It refuses some lines that run, `Q1 c,b,e qn` and `C1 a, 0, cmod 1n` among them.
  2. **A comma on either side of `off` on a Q line is a `ParseError`.** ngspice stops on `area=2,off` and `off,area=2`. The other letters run it.
  3. **Other commas that ngspice misreads.** A comma before any parameter of an X line, and one right before E's `vol=` or G's `cur=`, are `ParseError`s.
  4. **Statements.** On `.model` and `.subckt`, a comma before the name or right after it is a `ParseError`, and so is one before the first parameter of a `.subckt`.
  5. **Edits.** An edit that would leave such a comma is an `EditError`: `remove_param("D1", "area")` on `D1 a 0 dm area=2, m=2`, and `set_model` on `C1 a, 0 1n`.
  6. **Still allowed:** commas on a line without a model (`R1 a,0 1k`), between the parameters and flags after the model on letters other than X (Q's `off` aside), inside a list (`ic=0.6, 5.0`), and between a `.subckt`'s ports, its later parameters, and a `.model`'s parameters.
  7. **The manual is wrong here**, so this is `manual-error`, as [decision 0029](0029-xyce-discrepancy-categories.md) item 1 defines it, the second use on ngspice after decision 0036 item 2.
  8. **A comma before a B source's trailing parameter** (`i={2m*v(a)}, tc1=0.01`) ends the expression. It was read as part of it, so `expression` was wrong and `set_expression` dropped the comma.
  9. **Compatibility** ([decision 0024](0024-the-1-0-public-api.md) item 2). It ships in a minor release, with the refused lines listed, those that ran included.
- **Consequences:**
  - The rule was compared with ngspice 47 over 1,688 element lines: 68 forms that cover every letter, with each separator at each gap. The library loads none that ngspice stops on or reads differently (it loaded 295 before), and refuses 433 that run.
  - A new ngspice letter with a model must call `_refuse_commas_to_the_name`; a test lists the letters.
  - LTspice and xyce are unchanged: both already refuse a comma between the nodes and the model. LTspice runs one before an X parameter, and it loads there (LT-SUB-001).
