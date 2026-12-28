# 0044 — Library sections

- **Status:** accepted (2026-12-27, maintainer; [#54](https://github.com/xdylanm/netlistmod/issues/54))
- **Date:** 2026-12-26
- **Amends:** architecture §6.6, §7.1, §7.2, §7.3, §7.6, §7.8, §17 and §21 (closes the candidate "Library sections"); [decision 0043](0043-library-files.md) item 9 (the provisional reading ends).
- **Context:** A library file may hold sections, `.lib name` … `.endl`, often one for each process corner, and a netlist reads one with `.lib "file" name`. [Decision 0043](0043-library-files.md) loads such a file and keeps each section as text, so a model in a corner cannot be read or edited. The probes are in [m26-tasks.md](../design/archive/v1.3/m26-tasks.md) section 3, on ngspice 47, LTspice 26.1.1 and Xyce 7.10.
- **Decision:**
  1. **In a `Library` a section is read.** It is a `LibSection` node whose body holds typed items, as a `.subckt` does. Only the library parsers read it, from one more grammar fragment for each dialect; a netlist keeps the opaque block of [decision 0003](0003-grammar-composition-and-opaque-regions.md).
  2. **A statement that the grammar does not read refuses the file,** in a section as outside it. Nothing falls back to text.
     - P5 asks for this, and 0043 item 8 says that nothing is retried. If one line silently closed a section, `library.section("ss").models` would be empty for a reason that nobody sees, and the same edit would work in one corner and not in the next.
     - LTspice checks every section, called or not, so it stops on such a file. ngspice and Xyce do not look at a section that is not called, so a file with one unreadable section runs there and is refused here. That is the cost, and the error names the line.
     - An argument that keeps chosen sections as text can be added later without a break. Adding strictness later could not.
  3. **`library.section(name)` returns a `Section`,** a view with the read and edit methods of a netlist, limited to that section. `scope=()` is the section itself. Each edit returns a new `Library`. `library.sections` lists them by folded name. The view has no `save`, `apply`, `batch` or `to_strict`: those belong to the file.
  4. **A batch edits several sections in one plan.** `library.batch()` gives a `LibraryBatch`, whose `section(name)` gives the edit operations of one section. The same model in every corner is a loop over names.
  5. **Every other member of `Library` is about the lines outside the sections,** except those that are about the file: `text`, `lines`, `diagnostics`, `save`, `apply`, `to_strict`. An operation there that names something found only in sections (an element, a model, a subcircuit, a parameter or a line) is refused, and the message names `library.section()`. For `params.set` this matters most: it would otherwise add a line that ngspice and LTspice do not read when a netlist calls a section.
  6. **Each section is a top-level scope of its own.** Names are looked up in the section alone, on every dialect. A section may use names of the netlist and of other sections that are called, and only the netlist says which, so a name not found is `info`.
  7. **A name used twice** is a `DUPLICATE_DEFINITION` warning. `section(name)` gives the first. An edit in either is an `EditError`: ngspice reads the first and the others read both.
  8. **`.endl` with another name** is read on ngspice and LTspice, which do not check it, with the new code `ENDL_NAME_MISMATCH` (info). Xyce stops on it, and the xyce grammar refuses it, as before.
  9. **What is refused by name:** a section in a section or in a subcircuit, a subcircuit that a section does not close, an `.endl` that closes nothing, a section without `.endl`, `.end` in a section, and a `;` or `$` right after the name on the opening line, which ngspice and LTspice read as part of the name. On most of these the solvers disagree with each other. On the `.endl` line both run a glued sign, and it is read, except `$` on LTspice, which the grammar reads as a comment only with a space on both sides (`.endl tt$c` is refused). On LTspice an unquoted one-field `.lib` with no `.endl` after it stays the file statement that it is there only in a file without a section. In a file with one, LTspice reads it as the opening line of a section wherever it stands, so it is refused; a quoted one is a file, as LTspice reads it.
  10. **A section is added, replaced or removed whole,** as text, with `library.directives`, and may then hold any topology, as an opaque item may (§7.2). The write check compares the signature of every other section with itself before the edit, and refuses an edit that cuts into a `.lib` or `.endl` line. There is no operation to add, rename or copy a section.
  11. **On xyce, `.PREPROCESS REPLACEGROUND` in a library has no effect** on net names, because Xyce ignores it in an included file. This corrects the reading of M25.
  12. **On xyce, an edit of a section that Xyce would not read is refused.** Xyce reads a `.param` outside the sections and before the section in place of the section's, and for a `.global_param` of the section also a `.param` after it or a `.global_param` before it. An edit that writes such a parameter (adds it, or changes its value) is an `EditError` that names `library.params.set`. It is judged on the edited file, so a batch that also removes the outside definition goes through, and a removal is never refused. A definition in the netlist that calls, or in a section that this one calls, is not seen. A second `.model` or `.subckt` of one name needs no rule: Xyce stops on it.
- **Consequences:**
  - Every netlist, and every library without sections, loads with the same result, except for item 11.
  - A library with sections that M25 loaded can now be refused. No release has the M25 reading.
  - `TopLevelItem` gains a member, which [decision 0024](0024-the-1-0-public-api.md) counts as minor growth.
  - `.lib file name` in a section stays a statement that is not opened, and counts as an `.include` does.
  - On xyce, a name that the lines outside the sections define is reported as unresolved (info) in a section, though Xyce finds it.
- **Alternatives not taken:**

  | Shape | For | Against |
  |---|---|---|
  | **A view** (chosen) | one name to learn; every read and edit method works as it does; typed; the section is stated once | the view is of one library, so after an edit the section is asked for again |
  | `section="ss"` on every method | no new class | about 40 signatures change, on `Netlist` too or the two classes part; a forgotten argument edits the wrong place; `library.params` and `library.models` are mappings and take no argument |
  | A name in the scope path, `scope=("ss", "load")` | no new API | a section is no subcircuit: `in_definition=True` would be asked for a corner's parameter; `("ss",)` could name either; topology and messages would show a scope that no solver has |

  Also not taken: a `Section` edit that returns a `Section` (the caller would lose the file to save); a section that cannot be read kept as an opaque block, with a diagnostic (item 2); on xyce alone, a lookup that goes on to the lines outside the sections (one more rule for one dialect, and the order of the lines decides who wins).
