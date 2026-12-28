# 0041 — A non-strict read mode, and `to_strict()`

- **Status:** accepted (2026-12-25, maintainer; [#59](https://github.com/xdylanm/netlistmod/issues/59))
- **Date:** 2026-12-25
- **Amends:** P5; architecture §6.3 rules 2 and 3, §7.2, §11.3 rule 2, §17, §18 and §19 decision 21; [decision 0007](0007-edit-lifecycle-and-edit-semantics.md) item 3 and [decision 0040](0040-statement-and-instance-parameter-edits.md) item 7 (`allow_external`'s default); [decision 0009](0009-ltspice-dialect.md) item 4 and [decision 0012](0012-carried-limits.md) item 3 (`.end` stays required, now in strict mode only); [decision 0013](0013-stimulus-specs.md) (functions need parentheses, now in strict mode only); [decision 0039](0039-per-user-parser-cache.md) item 2 (the cache key).
- **Context:** The library refuses some netlists that every solver of the dialect runs, because the reference does not allow the form or the library wants the explicit one. A caller who must read such a file has no way to say so. The maintainer settled the shape of the mode in [v1.3-plan.md](../design/archive/v1.3/v1.3-plan.md) sections 3 and 5. The probes are in [m23-tasks.md](../design/archive/v1.3/m23-tasks.md) section 3, on ngspice 47, LTspice 26.1.1 and Xyce 7.10.
- **Decision:**
  1. **Strict stays the default and does not change.** `load`, `from_text`, `from_source` and `parse` take the keyword `strict: bool = True`. In strict mode the grammars, the results and the start-up time are what they were. `Netlist.strict` says how a netlist was read, and every edit of it is parsed the same way.
  2. **Non-strict mode is a closed list of documented forms, not a tolerant parser.** It reads everything strict mode reads, with the same result, and the forms of the list. Anything else is still a `ParseError`. Each form has a grammar rule, a spec entry, tests, a diagnostic, and a row in the usage guide [`docs/usage/non-strict.md`](../usage/non-strict.md) that states its strict and its non-strict write. A solver must run the form with the same result as its strict form before the form is added.
  3. **The first forms.** ([decision 0042](0042-comments-between-continuation-lines.md) item 6 adds `noiseless` on an LTspice `.model`, which has no strict form.)

     | Form | Dialects | Spec entries |
     |---|---|---|
     | No `.end`. The last line may also lack its line end. | ngspice, LTspice, xyce | `NG-NST-001`, `LT-NST-001`, `XY-NST-001` |
     | A source function without parentheses, as the last thing on a V or I line except the parameters below | ngspice, LTspice | `NG-NST-002`, `LT-NST-002` |

     - The functions are those the dialect reads with parentheses. The arguments are numbers and delimited expressions, separated by blanks or single commas.
     - On LTspice a PWL takes two arguments at least: LTspice runs `PWL 0` and stops on `PWL(0)`, so one value has no strict form there.
     - What may follow: on ngspice, `r=` and `td=` after PWL. On LTspice, the parameters of the line (`Rser=`, `Cpar=`, `Trigger=`, `tripdv=`, `tripdt=` on V; the trigger ones and `load` on I).
     - DC and AC go before the function. `SIN 0 1 1k AC 1` stays refused.
     - Functions without parentheses are strict syntax on xyce, and nothing changes there.
  4. **The grammar.** Each dialect has a fragment, `<dialect>-relaxed.lark`, which is appended to the unchanged overlay and built under `strict=True`. The strict parser never sees it. The non-strict parser is built when it is first asked for, and saved under its own name; the fragment is part of its cache key.
  5. **Diagnostics.** Each occurrence is a `NON_STRICT_SYNTAX` warning in `Netlist.diagnostics`. Its message names the form, the spec entry and what `to_strict()` does. Nothing is sent through `warnings`.
  6. **`Netlist.to_strict()`** returns a strict `Netlist`, itself if it already is one. It is an ordinary verified edit plan: the arguments are put in parentheses (`SIN 0 1 1k` becomes `SIN(0 1 1k)`; the `(` replaces plain blanks), `.end` is added as the last line, and nothing else changes. The result is parsed with the strict grammar and must have the signature of the original load. If a form has no strict form, it raises one `EditError` that lists every such line, and changes nothing. Both first forms have one. ([decision 0042](0042-comments-between-continuation-lines.md) item 6: it refuses a netlist that holds `noiseless`.)
  7. **Edits keep the form that was read.** No edit writes a non-strict form of its own accord. `set_stimulus_arg` keeps a function's missing parentheses, and `set_stimulus` writes the text it is given. In strict mode the same text is refused, because the result is parsed strictly.
  8. **Without `.end`,** `Placement.BEFORE_END` is the end of the file. A line added after a last line that has no line end gets one before it, in the file's own style, and every added line ends with one.
  9. **`set_model` to an undefined model** is allowed by default in non-strict mode, with the `UNRESOLVED_MODEL` diagnostic. `allow_external` becomes `bool | None = None`: `None` means what the mode says, and `True` and `False` hold in both modes. It is the only edit rule that depends on the mode. An undefined model is not a syntax form, so `to_strict()` neither refuses nor changes it.
  10. **Compatibility** ([decision 0024](0024-the-1-0-public-api.md)). Adding a form to the list is a minor change. **Removing a form from the list, or narrowing one, is a major change.** The new default of `allow_external` changes no strict call. The code, its severity, the messages, `SourceSpec.non_strict` and the inserted text are best-effort.
- **Consequences:**
  - P5 reads: strict by default. A form a solver tolerates is refused, unless the caller asks for non-strict mode and the form is on its list.
  - `discrepancies.md` keeps its rows, since the library still differs from the solver in strict mode. Each row of a listed form names its spec entry.
  - Two strict error messages now mention `strict=False`: the missing `.end`, and a function whose arguments start without a parenthesis (for LTspice's `PWL` it only asks for the parentheses, since one value stays refused). The strict parser finds both by itself.
  - The first non-strict parse of a dialect builds a second parser (3 to 7 s, once for each user). Later loads take as long as strict ones.
  - `to_strict()` cures one LTspice trap: LTspice stops on a `.tran` that is the unterminated last line of the file. The library reads it, and any line added after it, `.end` included, ends it.
  - Forms that solvers run and that are not on the list stay refused: DC or AC after the function, a comma after its name, a trailing comma, names as arguments, LTspice's PWL scale factors and `REPEAT` without parentheses. A later minor release may add them.
  - The mode travels as one value (`ReadMode`), which library files (M25) can extend. LTspice's `noiseless` (M24) will be the first form without a strict form.
