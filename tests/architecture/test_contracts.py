from __future__ import annotations

import ast
import io
import os
import re
import tomllib
from collections.abc import Callable, Iterable, Iterator
from contextlib import redirect_stderr, redirect_stdout
from importlib.metadata import distribution, entry_points
from pathlib import Path

import interegular
import pytest
from lark import Lark
from lark.exceptions import LexError
from lark.parsers.lalr_analysis import Shift

from netlistmod.dialects import _XYCE, Dialect
from netlistmod.grammar._parser_cache import _build_with
from netlistmod.grammar.loader import (
    GRAMMARS,
    RELAXED_GRAMMARS,
    build_parser,
    device_matrix,
    pending_dialects,
    registered_dialects,
)

ROOT = Path(__file__).parents[2]
SOURCE = ROOT / "src" / "netlistmod"
GRAMMAR_DECLARATION = re.compile(
    r"^\s*(?:(%extend|%override)\s+)?(\??[a-z_][a-z_0-9]*|_?[A-Z][A-Z_0-9]*)"
    r"(?:\.\d+)?\s*:"
)
RULE_ALIAS = re.compile(r"->\s*([a-z_][a-z_0-9]*)")


def _forbidden_source_operations(root: Path) -> list[str]:
    violations: list[str] = []
    for path in root.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        os_names = {"os"}
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name == "subprocess":
                        violations.append(f"{path}: imports subprocess")
                    if alias.name == "os":
                        os_names.add(alias.asname or "os")
            elif isinstance(node, ast.ImportFrom):
                if node.module == "subprocess":
                    violations.append(f"{path}: imports subprocess")
                if node.module == "os":
                    violations.extend(
                        f"{path}: imports os.{alias.name}"
                        for alias in node.names
                        if alias.name in {"system", "popen"}
                    )
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                if (
                    isinstance(node.func.value, ast.Name)
                    and node.func.value.id in os_names
                    and node.func.attr in {"system", "popen"}
                ):
                    violations.append(f"{path}: calls os.{node.func.attr}")
    return violations


def _regex_imports(root: Path) -> list[str]:
    violations: list[str] = []
    for path in root.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import) and any(alias.name == "re" for alias in node.names):
                violations.append(str(path))
            if isinstance(node, ast.ImportFrom) and node.module == "re":
                violations.append(str(path))
    return violations


def _dropped_read_modes(root: Path) -> list[str]:
    """Where a module of ``document/`` or ``edit/`` under ``root`` could parse without the mode of
    its netlist (M23): every parse there is a ``parse_as`` of a netlist's ``ReadMode``. ``edit/``
    builds no netlist from a constructor that takes the mode apart, and no ``ReadMode`` but in
    ``to_strict``."""
    violations: list[str] = []
    for path in sorted((*root.glob("document/**/*.py"), *root.glob("edit/**/*.py"))):
        where = path.relative_to(root).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        from_source = _nodes_in(tree, "from_source")
        to_strict = _nodes_in(tree, "to_strict")
        load = _nodes_in(tree, "load")
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                violations.extend(
                    f"{where}: imports {alias.name}"
                    for alias in node.names
                    if alias.name in {"parse", "parse_tree"}
                )
            if not isinstance(node, ast.Call):
                continue
            called = _last_name(node.func)
            if called in {"parse", "parse_tree"}:
                violations.append(f"{where}: calls {called}")
            elif called == "ReadMode" and where.startswith("edit/") and id(node) not in to_strict:
                violations.append(f"{where}: builds a ReadMode")
            elif (
                called in {"from_text", "from_source", "load"}
                and where.startswith("edit/")
                and not (id(node) in load and _passes_the_mode_on(node))
            ):
                violations.append(f"{where}: calls {called}")
            elif called == "parse_as":
                mode = node.args[1] if len(node.args) == 2 else None
                carried = mode is not None and _last_name(mode) in {"mode", "_mode"}
                # `from_source` is where a netlist gets its mode.
                made = (
                    where == "document/document.py"
                    and id(node) in from_source
                    and isinstance(mode, ast.Call)
                    and _last_name(mode.func) == "ReadMode"
                    and len(mode.args) + len(mode.keywords) == 4
                )
                if not (carried or made):
                    violations.append(f"{where}:{node.lineno}: parse_as without the mode")
    return violations


def _nodes_in(tree: ast.AST, name: str) -> set[int]:
    return {
        id(node)
        for function in ast.walk(tree)
        if isinstance(function, ast.FunctionDef) and function.name == name
        for node in ast.walk(function)
    }


def _passes_the_mode_on(node: ast.Call) -> bool:
    """Whether ``node`` is ``super().load(...)`` with ``rkm=rkm`` and ``strict=strict``, as the
    editable class's own ``load`` calls it."""
    passed = {
        keyword.arg
        for keyword in node.keywords
        if isinstance(keyword.value, ast.Name) and keyword.value.id == keyword.arg
    }
    func = node.func
    return (
        isinstance(func, ast.Attribute)
        and isinstance(func.value, ast.Call)
        and _last_name(func.value.func) == "super"
        and {"rkm", "strict"} <= passed
    )


def _last_name(node: ast.expr) -> str:
    if isinstance(node, ast.Name):
        return node.id
    return node.attr if isinstance(node, ast.Attribute) else ""


def _missing_transformer_methods(grammar_files: list[Path], transformer: type) -> set[str]:
    expected: set[str] = set()
    for path in grammar_files:
        current_name: str | None = None
        current_inline = False
        current_extended = False
        aliases: list[str] = []

        def finish() -> None:
            # Terminals (also "_" sub-terminals), extensions and inlined rules ("_name") have
            # no transformer method: Lark splices an inlined rule's children into its parent.
            if (
                current_name is None
                or current_name[0].isupper()
                or current_name.startswith("_")
                or current_extended
            ):
                return
            if aliases:
                prefix = "core__" if path.name == "core.lark" else ""
                expected.update(f"{prefix}{alias}" for alias in aliases)
            elif not current_inline:
                expected.add(current_name)

        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                finish()
                current_name = None
                aliases = []
                continue
            match = GRAMMAR_DECLARATION.match(line)
            if match:
                finish()
                directive, declared_name = match.groups()
                current_name = declared_name.lstrip("?")
                current_inline = declared_name.startswith("?")
                current_extended = directive == "%extend"
                aliases = RULE_ALIAS.findall(line)
                continue
            if current_name is not None:
                aliases.extend(RULE_ALIAS.findall(line))
        finish()
    return {method for method in expected if not callable(getattr(transformer, method, None))}


def _run_import_linter(root: Path) -> tuple[int, str]:
    command_entry = next(
        entry for entry in entry_points(group="console_scripts") if entry.name == "lint-imports"
    )
    command = command_entry.load()
    previous_directory = Path.cwd()
    output = io.StringIO()
    error_output = io.StringIO()
    try:
        os.chdir(root)
        with redirect_stdout(output), redirect_stderr(error_output):
            try:
                if hasattr(command, "main"):
                    command.main(args=[], prog_name="lint-imports", standalone_mode=False)
                else:
                    command()
            except SystemExit as error:
                code = error.code if isinstance(error.code, int) else 1
            else:
                code = 0
    finally:
        os.chdir(previous_directory)
    return code, f"{output.getvalue()}{error_output.getvalue()}"


def _gpl_dependencies(project: Path, license_fields: Callable[[str], Iterable[str]]) -> list[str]:
    metadata = tomllib.loads(project.read_text(encoding="utf-8"))
    dependencies: list[str] = metadata["project"]["dependencies"]
    result: list[str] = []
    for dependency in dependencies:
        name = re.split(r"[<=>!~;\[]", dependency, maxsplit=1)[0].strip()
        if any("GPL" in field.upper() for field in license_fields(name)):
            result.append(name)
    return result


def _installed_license_fields(name: str) -> list[str]:
    package = distribution(name)
    license_fields = [package.metadata.get("License", "")]
    license_fields.extend(package.metadata.get_all("Classifier") or [])
    return license_fields


def test_source_does_not_launch_processes_or_shell_commands() -> None:
    violations = _forbidden_source_operations(SOURCE)

    assert violations == []


def test_source_boundary_guard_detects_deliberate_violations(tmp_path: Path) -> None:
    (tmp_path / "bad.py").write_text(
        "import subprocess\nimport os as operating\noperating.system('echo forbidden')\n",
        encoding="utf-8",
    )

    violations = _forbidden_source_operations(tmp_path)

    assert any("imports subprocess" in violation for violation in violations)
    assert any("calls os.system" in violation for violation in violations)


def test_model_does_not_import_regular_expressions() -> None:
    assert _regex_imports(SOURCE / "model") == []


def test_document_does_not_import_regular_expressions() -> None:
    # P13 (M5): formula names come from the formula grammar, never from string scanning.
    assert _regex_imports(SOURCE / "document") == []


def test_edit_does_not_import_regular_expressions() -> None:
    # P13 (M6): edits take spans from the nodes and compose text; they never scan for syntax.
    assert _regex_imports(SOURCE / "edit") == []


def test_regex_import_guard_detects_deliberate_violation(tmp_path: Path) -> None:
    (tmp_path / "bad.py").write_text("from re import compile\n", encoding="utf-8")
    assert _regex_imports(tmp_path) == [str(tmp_path / "bad.py")]


def test_every_lark_rule_has_a_transformer_method() -> None:
    from netlistmod.model.transform import _NodeBuilder

    # The formula grammars are separate; their trees are walked by grammar/formula.py (M5).
    grammar_files = sorted(
        path for path in (SOURCE / "grammar").glob("*.lark") if not path.name.startswith("formula")
    )
    assert _missing_transformer_methods(grammar_files, _NodeBuilder) == set()


def test_import_linter_layer_contract_passes() -> None:
    code, output = _run_import_linter(ROOT)

    assert code == 0, output


def test_every_reparse_carries_the_read_mode() -> None:
    assert _dropped_read_modes(SOURCE) == []


def test_the_read_mode_guard_detects_deliberate_violations(tmp_path: Path) -> None:
    edit = tmp_path / "edit"
    edit.mkdir()
    (edit / "bad.py").write_text(
        "from netlistmod.model.transform import parse\n"
        "parse(text, netlist.dialect, rkm=netlist.rkm)\n"
        "parse_as(text, ReadMode(netlist.dialect, False, True))\n"
        "parse_as(text, other)\n"
        "parse_as(text, netlist._mode)\n"
        "Netlist.from_text(text, dialect=netlist.dialect)\n"
        "netlist.from_source(source, dialect=netlist.dialect, rkm=netlist.rkm)\n"
        "Netlist.load(path, dialect=netlist.dialect)\n",
        encoding="utf-8",
    )
    (edit / "api.py").write_text(
        "class Netlist:\n"
        "    def apply(self, plan):\n"
        "        return apply_plan(plan, mode=ReadMode(self.dialect, self.rkm))\n"
        "    def to_strict(self):\n"
        "        return apply_plan(mode=ReadMode(self.dialect, self.rkm))\n"
        "    def load(cls, path, dialect, rkm, strict):\n"
        "        return super().load(path, dialect=dialect, rkm=rkm)\n",
        encoding="utf-8",
    )

    assert sorted(_dropped_read_modes(tmp_path)) == [
        "edit/api.py: builds a ReadMode",
        "edit/api.py: calls load",
        "edit/bad.py: builds a ReadMode",
        "edit/bad.py: calls from_source",
        "edit/bad.py: calls from_text",
        "edit/bad.py: calls load",
        "edit/bad.py: calls parse",
        "edit/bad.py: imports parse",
        "edit/bad.py:3: parse_as without the mode",
        "edit/bad.py:4: parse_as without the mode",
    ]


def test_errors_module_is_below_all_other_package_layers() -> None:
    source = ast.parse((SOURCE / "errors.py").read_text(encoding="utf-8"))
    imports = [
        alias.name
        for node in ast.walk(source)
        if isinstance(node, ast.Import)
        for alias in node.names
    ]
    imports.extend(
        node.module
        for node in ast.walk(source)
        if isinstance(node, ast.ImportFrom) and node.module is not None
    )

    assert not any(name.startswith("netlistmod.") for name in imports)


def test_import_linter_rejects_deliberate_layer_violation(tmp_path: Path) -> None:
    package = tmp_path / "badpkg"
    package.mkdir()
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "top.py").write_text("", encoding="utf-8")
    (package / "bottom.py").write_text("import badpkg.top\n", encoding="utf-8")
    (tmp_path / "pyproject.toml").write_text(
        '[tool.importlinter]\nroot_package = "badpkg"\n\n'
        '[[tool.importlinter.contracts]]\nname = "layers"\ntype = "layers"\n'
        'layers = ["badpkg.top", "badpkg.bottom"]\n',
        encoding="utf-8",
    )

    code, output = _run_import_linter(tmp_path)

    assert code != 0, output
    assert "badpkg.bottom" in output


def test_every_package_grammar_builds_in_strict_mode() -> None:
    fragments = {name: GRAMMARS[dialect][-1] for dialect, name in RELAXED_GRAMMARS.items()}
    libraries_by_overlay = {GRAMMARS[dialect][-1]: dialect for dialect in registered_dialects()}
    libraries = set(libraries_by_overlay)
    for grammar in SOURCE.rglob("*.lark"):
        if grammar.name.endswith("-relaxed.lark"):
            # A fragment is appended to its overlay; one the loader does not list is never read.
            overlay = fragments.pop(grammar.name)
            _build_with(overlay, grammar.name)
            _build_with(overlay, grammar.name, library=True)
        elif grammar.name.endswith("-library.lark"):
            # Read by the library parsers alone, so it must have an overlay of the same stem.
            overlay = f"{grammar.name.removesuffix('-library.lark')}.lark"
            assert overlay in libraries, grammar.name
            libraries.remove(overlay)
            relaxed = RELAXED_GRAMMARS[libraries_by_overlay[overlay]]
            _build_with(overlay, grammar.name, library=True)
            _build_with(overlay, relaxed, grammar.name, library=True)
        else:
            Lark.open(grammar, parser="lalr", strict=True)
    assert not fragments
    assert not libraries
    # Each dialect's overlay is also built with the start rule of a library file.
    for dialect in registered_dialects():
        overlay = SOURCE / "grammar" / GRAMMARS[dialect][-1]
        Lark.open(overlay, parser="lalr", strict=True, start="library")


def test_parser_registry_accounts_for_each_dialect() -> None:
    assert registered_dialects().isdisjoint(pending_dialects())
    assert registered_dialects() | pending_dialects() == frozenset(Dialect)


def test_strict_mode_rejects_a_deliberate_terminal_collision() -> None:
    conflicting_grammar = "start: FIRST | SECOND\nFIRST: /[a-z]+/\nSECOND: /[a-z]+/"

    with pytest.raises(LexError, match="collision|Collision"):
        Lark(conflicting_grammar, parser="lalr", strict=True)


# Terminals whose lookarounds interegular cannot model. Lark's strict mode skips them in the
# collision check without an error, so each one must be reviewed by hand (decision 0003). The
# reviews are the "Lookaround terminals" tables of docs/grammars/ngspice/README.md,
# docs/grammars/ltspice/README.md (M18) and docs/grammars/xyce/README.md (X-M0). Adding a terminal
# here is a deliberate act: review it and add its row there; this list must not grow silently.
UNCHECKED_TERMINALS = {
    Dialect.NGSPICE: frozenset(
        {
            "BLOCK_TEXT",
            "BS_CONT",
            "B_PIECE",
            "COMMENT_LINE",
            "DOT_NAME",
            "LIB_BLOCK_KW",
            "OPEN_FORMULA",
            "SEP",
            "TEXT",
            "TITLE_ARG",
            "TITLE_TEXT",
            "TRAILING_COMMENT",
            "_JOIN",
        }
    ),
    Dialect.LTSPICE: frozenset(
        {
            "BARE_FORMULA",
            "BLOCK_TEXT",
            "B_PIECE",
            "MODEL_BARE",
            "BRACE_FORMULA",
            "COMMENT_LINE",
            "LIB_BLOCK_KW",
            "SEP",
            "TEXT",
            "TITLE_ARG",
            "TITLE_TEXT",
            "TRAILING_COMMENT",
            "_JOIN",
        }
    ),
    _XYCE: frozenset(
        {
            "BARE_FORMULA",
            "B_BARE_FORMULA",
            "BLANK_TAIL",
            "BLOCK_TEXT",
            "COMMENT_LINE",
            "INDENTED_LINE",
            "INDENTED_TRAILING",
            "PLUS_LINE",
            "REST_TEXT",
            "SEP",
            "TITLE_TEXT",
            "TRAILING_COMMENT",
        }
    ),
}


def _collision_unchecked(regexp: str) -> bool:
    try:
        interegular.parse_pattern(regexp).to_fsm()
    except interegular.patterns.Unsupported:
        return True
    return False


# Every parser of the package: each dialect's strict one and its non-strict one, for a netlist and
# for a library file.
_PARSERS = [
    pytest.param(
        dialect,
        strict,
        library,
        id=f"{dialect.value}-{'strict' if strict else 'non-strict'}{'-library' if library else ''}",
    )
    for dialect in sorted(registered_dialects(), key=lambda item: item.value)
    for strict in (True, False)
    for library in (False, True)
]


@pytest.mark.parametrize(("dialect", "strict", "library"), _PARSERS)
def test_terminals_outside_strict_collision_checking_are_known(
    dialect: Dialect, strict: bool, library: bool
) -> None:
    terminals = build_parser(dialect, strict, library).terminals
    unchecked = {item.name for item in terminals if _collision_unchecked(item.pattern.to_regexp())}
    expected = set(UNCHECKED_TERMINALS[dialect])
    if library:
        # The terminals of a section (decision 0044): `.lib` with no `.endl`. xyce reads the lines
        # of one as statements, so the text of an opaque block is not reached there.
        if dialect is _XYCE:
            expected.discard("BLOCK_TEXT")
        else:
            expected.add("UNCLOSED_LIB_KW")
        # A library has no title: TITLE_TEXT is not reached, and on xyce `.title`, which only a
        # library reads there, brings in TITLE_ARG.
        expected.discard("TITLE_TEXT")
        if dialect is _XYCE:
            expected.add("TITLE_ARG")
    assert unchecked == expected


# A comment or blank line between a statement and its "+" line is lexed after SEP has taken the line
# end before it. Where the parser does not expect a comment there, no other terminal may match the
# line, or it is read as a value (a "*" line was a bare `.param` expression).
_GAP_LINES = ("* c", "; c", "  * c")


@pytest.mark.parametrize(("dialect", "strict", "library"), _PARSERS)
def test_no_field_terminal_reads_a_comment_line(
    dialect: Dialect, strict: bool, library: bool
) -> None:
    if dialect is _XYCE:
        return  # its SEP takes no line end, so no terminal there ever starts at a comment line
    parser = build_parser(dialect, strict, library)
    patterns = {item.name: re.compile(item.pattern.to_regexp()) for item in parser.terminals}
    matching = {
        name
        for name, pattern in patterns.items()
        for line in _GAP_LINES
        if (found := pattern.match(f"x\n{line}\n+ 1", 2)) and found.end() > 2
    } - set(parser.lexer_conf.ignore)
    table = parser.parser.parser.parser.parse_table.states
    misread = {
        (state, name)
        for actions in table.values()
        if "SEP" in actions and actions["SEP"][0] is Shift
        for state in [actions["SEP"][1]]
        if "TRAILING_COMMENT" not in table[state]
        for name in matching & set(table[state]) - {"SEP"}
    }
    assert not misread


# The terminals only an opaque block's lines are lexed with, and the block keywords that its
# lines may also start with (a nested .if).
_BLOCK_TERMINALS = frozenset({"BLOCK_TEXT", "BLOCK_DOT_NAME"})
_BLOCK_LINE_STARTS = frozenset({"LINE_END", "IF_KW"})


def _statement_starts(parser: Lark, library: bool = False) -> frozenset[str]:
    """The terminals a body line may start with: those the parser accepts after the title, or in a
    library after a comment line."""
    interactive = parser.parse_interactive("* c\n" if library else "title\n")
    interactive.exhaust_lexer()
    return frozenset(str(name) for name in interactive.accepts() if str(name).isupper())


def _states_mixing_block_and_statement_starts(
    parser: Lark, library: bool = False
) -> list[tuple[int, list[str]]]:
    starts = _statement_starts(parser, library) - _BLOCK_LINE_STARTS
    table = parser.parser.parser._parse_table.states
    return [
        (state, sorted(starts & set(actions)))
        for state, actions in table.items()
        if _BLOCK_TERMINALS & set(actions) and starts & set(actions)
    ]


# M18 A2-19: a contextual-lexer state that offers a block line's terminals and a statement's first
# terminal lets the statement's terminal win inside a block (DOT_NAME over BLOCK_DOT_NAME, as
# BLOCK_TEXT is below WORD and COMMENT_LINE), so a valid block line is refused.
@pytest.mark.parametrize(("dialect", "strict", "library"), _PARSERS)
def test_no_lexer_state_offers_a_block_line_and_a_statement_start(
    dialect: Dialect, strict: bool, library: bool
) -> None:
    parser = build_parser(dialect, strict, library)
    assert "DOT_NAME" in _statement_starts(parser, library)
    assert _states_mixing_block_and_statement_starts(parser, library) == []


def test_the_block_state_check_finds_a_merged_nested_block(tmp_path: Path) -> None:
    # The defect of A2-19, put back: a nested .if that is the top-level if_block rule.
    grammar = ROOT / "src" / "netlistmod" / "grammar"
    for name in ("core.lark", "formula.lark"):
        (tmp_path / name).write_bytes((grammar / name).read_bytes())
    text = (grammar / "ngspice.lark").read_text(encoding="utf-8")
    nested = "       | nested_if_block\n"
    assert text.count(nested) == 1
    (tmp_path / "ngspice.lark").write_text(
        text.replace(nested, "       | if_block\n"), encoding="utf-8"
    )
    merged = Lark.open(str(tmp_path / "ngspice.lark"), parser="lalr", lexer="contextual")
    mixed = _states_mixing_block_and_statement_starts(merged)
    assert mixed
    assert all("DOT_NAME" in starts for _, starts in mixed)


def test_strict_mode_does_not_check_a_lookahead_terminal_for_collisions() -> None:
    # Documents the gap the list above tracks: these two terminals overlap on "a", yet strict mode
    # builds the grammar because the lookahead puts FIRST outside the collision check.
    overlapping = "start: (FIRST | SECOND)+\nFIRST: /(?:[a-z]|x(?!y))+/\nSECOND: /[a-c]+/"
    assert _collision_unchecked("(?:[a-z]|x(?!y))+")
    Lark(overlapping, parser="lalr", lexer="contextual", strict=True)


def test_runtime_dependencies_have_no_gpl_license() -> None:
    dependencies = _gpl_dependencies(ROOT / "pyproject.toml", _installed_license_fields)

    assert dependencies == []


def test_gpl_dependency_guard_detects_deliberate_violation(tmp_path: Path) -> None:
    project = tmp_path / "pyproject.toml"
    project.write_text(
        '[project]\ndependencies = ["example-gpl>=1"]\n',
        encoding="utf-8",
    )

    dependencies = _gpl_dependencies(
        project,
        lambda _name: ["GPL-3.0-only"],
    )

    assert dependencies == ["example-gpl"]


# M11 T7: a wheel has no decision records, and a bare section sign does not say whose section.
_INTERNAL_CITATION = re.compile(r"decision \d|architecture §|(?<!manual )§\d")


def _message_strings(path: Path) -> Iterator[tuple[int, str]]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    bare = {
        id(node.value)
        for node in ast.walk(tree)
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)
    }
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in bare:
            yield node.lineno, node.value


def test_no_message_cites_an_internal_document() -> None:
    root = SOURCE
    found = [
        f"{path.relative_to(root)}:{line}: {text}"
        for path in sorted(root.rglob("*.py"))
        for line, text in _message_strings(path)
        if _INTERNAL_CITATION.search(text)
    ]
    assert not found


@pytest.mark.parametrize("dialect", sorted(Dialect, key=lambda item: item.value))
def test_no_device_letter_is_planned(dialect: Dialect) -> None:
    # M17's exit and M18's audit item (decision 0020 item 10): every letter is supported, or an
    # error for a letter the dialect does not have.
    matrix = device_matrix(dialect)
    assert [letter for letter, entry in matrix.items() if entry["status"] == "planned"] == []
