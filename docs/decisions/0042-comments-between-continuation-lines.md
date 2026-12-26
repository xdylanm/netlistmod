# 0042 — Comments and blank lines between `+` lines, and LTspice's model flag and commas

- **Status:** proposed ([#52](https://github.com/xdylanm/netlistmod/issues/52), [#53](https://github.com/xdylanm/netlistmod/issues/53), [#69](https://github.com/xdylanm/netlistmod/issues/69), [#70](https://github.com/xdylanm/netlistmod/issues/70))
- **Date:** 2026-12-25
- **Amends:** architecture §6.3 rule 3, §19 decisions 21 and 22, and §20; [decision 0003](0003-grammar-composition-and-opaque-regions.md) (a comment or blank line no longer ends a statement); [decision 0041](0041-non-strict-mode.md) items 3 and 6 (the list gains a form, the first without a strict form); [decision 0019](0019-transmission-lines.md) item 11 (`remove_model_param` on a flag and beside a comma); [decision 0040](0040-statement-and-instance-parameter-edits.md) item 2 (its check of the first comma goes, as the grammar now refuses what it looked for).
- **Context:** The ngspice manual (§2.4.5) wants a `+` line right after the line it continues, and the library followed it on ngspice and LTspice. Both solvers join a `+` line across comment and blank lines, and libraries from third parties often have them, for example a parameter that was commented out. The maintainer decided to read them in strict mode ([v1.3-plan.md](../design/v1.3-plan.md) section 3, Q4). The other three issues touch the same lines. The probes are in [m24-tasks.md](../design/m24-tasks.md) section 3, on ngspice 47 and LTspice 26.1.1.
- **Decision:**
  1. **Comment and blank lines may stand between a statement and its `+` line**, in strict mode, on ngspice and LTspice, with no diagnostic. xyce already reads them. They belong to the statement: each comment is one of its `trailing_comments`, with the blanks before it on its line. A comment or blank line that no `+` line follows is an item of its own, as before.
  2. **Which lines.** On ngspice, `*` lines. On LTspice, `*` and `;` lines. Blank lines on both, and any of them indented. ngspice loses the `+` line after a `;` line, so that stays a `ParseError` there. Lines that start with `$`, `//` or `#` stay refused, as they are everywhere: some of them run, but the library does not read them as comment lines.
  3. **What still cannot be continued:** a title, `.end`, `.include`, `.lib`, and the lines the solver-specific rules exclude. A `+` line after a comment that follows one of those is refused as before. A quoted or braced expression still ends on its line.
  4. **It is an accepted leniency, on the record:** an exception to P5 of §19 decision 21, with a row in each `discrepancies.md`. The reason is that the text is unambiguous, both solvers agree, and the files are common.
  5. **Edits keep the comments.** A removal never deletes one. An edit that would have to replace an expression with a comment inside it is an `EditError`.
  6. **`noiseless` on an LTspice `.model` is a non-strict form** (`LT-NST-003`), which decision 0041's list gains:

     | Form | Dialects | Spec entry | `to_strict()` |
     |---|---|---|---|
     | The flag `noiseless`, without a value, among a model's parameters | LTspice | `LT-NST-003` | refuses it, with the line and the call that removes it |

     - It is read on the types on which LTspice runs it: D, NPN, PNP, LPNP, VDMOS, NIGBT, PIGBT and SW, at level 1 only. On any other type or level LTspice stops, and so does the library.
     - It is in `ModelStatement.flags`, and edits write it back as it is.
     - It has no strict form because it changes the result: the device's noise is left out. `remove_model_param(model, "noiseless")` removes it, and then `to_strict()` works. No other flag can be removed.
  7. **On LTspice a comma right after the subcircuit's name of an X line, right after `.param`, or right after the type of a `.model` is a `ParseError`.** LTspice stops on all three. It is a correction ([decision 0024](0024-the-1-0-public-api.md) item 3), listed as refused. After `ako:` LTspice runs the comma, so `.model d2 ako:dm D, is=1` still loads.
  8. **`remove_model_param` takes the comma with the parameter,** as `remove_param` does on an X line, with and without parentheses and across `+` lines. The same now holds for a parameter of an element line.
  9. **Compatibility.** Every strict netlist that loaded still loads with the same result, except the lines of item 7.
- **Consequences:**
  - `Netlist.lines` counts such a statement as one line. An insertion before or after it is placed outside its comments, and `remove_model_statement` and the like remove the comments inside it.
  - A comment that disables the last `+` lines of a statement is not inside it, since no `+` line follows. It stays when the statement is removed.
  - `noiseless=1` on a `.model` loads in strict mode as a parameter, and LTspice stops on it. It is a row in `discrepancies.md`.
  - A batch of removals that would leave a comma first on an X line, a `.param` or a `.model` is now refused by the re-parse, so the separate check of [decision 0040](0040-statement-and-instance-parameter-edits.md) is gone.
  - More than about 200 comment and blank lines in one gap can end in a `RecursionError`, as they already do on xyce. No file seen comes near it.
