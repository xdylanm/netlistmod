# Project rules

The authority for design and behavior is [docs/architecture.md](docs/architecture.md).
This file summarizes working rules; it does not replace or duplicate that document.

## Constitution

- **P1 (architecture §2):** source text is the single source of truth.
- **P2 (§2):** represent parsed content as typed views; edits are span replacements.
- **P3 (§2):** preserve exact round-trip text and make minimal diffs.
- **P4 (§2):** topology is read-only.
- **P5 (§2):** use strict grammar and fail loudly. Non-strict mode reads only a closed, documented
  list of forms ([decision 0041](docs/decisions/0041-non-strict-mode.md)).
- **P6 (§2):** every grammar construct needs a spec entry and tests.
- **P7 (§2):** dialects are separate grammars; callers select a dialect.
- **P8 (§2):** documented behavior is validated, not assumed. Where the manual and a solver
  disagree, the grammar follows the manual and the dialect's `discrepancies.md` records it.
- **P9 (§2):** never launch a simulator from `src/`.
- **P10 (§2, §12):** keep clean-room provenance; do not use GPL-derived code or tests,
  including material from spicelib. Xyce is GPL: never read its source or installed headers.
  Cite its manuals and paraphrase them; never copy their text.
- **P11 (§2):** edits state their scope.
- **P12 (§2):** build for agents as well as humans.
- **P13 (§2):** syntax lives in the grammar.

## Working rules

- Be concise.
- Follow the working agreement in architecture §15. Do not silently resolve open
  questions in §21 or weaken an invariant to make a test pass.
- Make architecture changes through a decision record in `docs/decisions/`.
- Detailed requirements belong in `docs/design/`.
- Follow the layer boundaries and package layout in architecture §§3–4.
- Add tests before or with each grammar construct (testing tiers T1–T9 in §10).
- Use golden-diff tests for edits. Corpus files need manifests and byte-exact
  preservation; `.gitattributes` disables text conversion for corpus and golden files.
- Never commit anything Xyce produces, a raw file, log or timing from LTspice, or anything from the
  private library that `OPENJELLYBEAN_LIB` names.
- `prototype/` is exploratory and must not be imported by the package.
- `HUMANS.md` holds the maintainer's own notes. Agents must not edit it.

## Workflow

- Each milestone is one pull request.
- Once the maintainer has reviewed and approved it, a final commit in the same pull request marks
  the task list `COMPLETE` and archives the finished documents
  ([docs/design/README.md](docs/design/README.md)).
- Only the maintainer accepts decisions, merges, and decides releases.
- Never delete a `release-*` branch.

## Commands

[docs/testing.md](docs/testing.md) lists the checks to run before a push and the solver runs that
each milestone needs. CI has no solvers.

Copy `.env.example` to `.env` and set local solver paths. The tools, `uv` included, are in the
project's `.venv` and may not be on `PATH`. Do not install them or look for another copy. Start every
command from the venv's interpreter (`.venv/bin/python` on Linux), and read `uv run ...` elsewhere in
the docs this way:

```powershell
.venv\Scripts\python.exe -m uv run --env-file .env python -m pytest
```

A Git worktree has no `.venv` or `.env`. Use those of the main checkout, with `PYTHONPATH` set so that
the worktree's code is the code tested. Write the path with forward slashes:

```powershell
$env:PYTHONPATH = "src"; $main = "C:/path/to/main/checkout"
& $main/.venv/Scripts/python.exe -m uv run --no-project --env-file $main/.env $main/.venv/Scripts/python.exe -m pytest
```

On Windows, Smart App Control can block unsigned files, which looks like a tool crash or
`DLL load failed`. Always run tools as `python -m <tool>`, and read
[docs/testing.md](docs/testing.md#host-specific-test-note) before debugging such a failure.
