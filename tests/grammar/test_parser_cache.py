"""The per-user cache of built parsers (decision 0039)."""

from __future__ import annotations

from pathlib import Path

import lark
import pytest
from lark import Lark

from netlistmod import Dialect
from netlistmod.grammar import _parser_cache
from netlistmod.grammar._parser_cache import CACHE_ENV, cache_dir, cache_key, load_parser
from netlistmod.grammar.loader import GRAMMARS, RELAXED_GRAMMARS, build_parser

# The formula grammar builds in well under a second, so the mechanics are tested on it.
GRAMMAR = "formula.lark"


def _saved(folder: Path) -> list[Path]:
    return sorted(folder.glob("*.lark-parser"))


def _no_build(grammar: str) -> Lark:
    raise AssertionError(f"{grammar} was built instead of loaded")


@pytest.fixture
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv(CACHE_ENV, str(tmp_path))
    return tmp_path


def test_a_built_parser_is_saved_and_then_loaded(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    built = load_parser(GRAMMAR)
    (saved,) = _saved(folder)
    assert saved.name.startswith("formula-py")
    assert cache_key(GRAMMAR) in saved.name
    assert not list(folder.glob("*.tmp"))

    monkeypatch.setattr(_parser_cache, "_build", _no_build)
    loaded = load_parser(GRAMMAR)
    assert loaded is not built
    assert loaded.options.strict is True
    assert loaded.options.propagate_positions is True
    assert loaded.parse("a + b*2") == built.parse("a + b*2")


def test_a_loaded_dialect_parser_reads_as_a_built_one(monkeypatch: pytest.MonkeyPatch) -> None:
    # build_parser saved its parser into the run's fresh cache (tests/conftest.py).
    built = build_parser(Dialect.NGSPICE)
    monkeypatch.setattr(_parser_cache, "_build", _no_build)
    loaded = load_parser("ngspice.lark")
    text = "title\nR1 a 0 {rx} m=2\n+ tc1=1\nC1 a 0 1n ; c\n.end\n"

    def positioned(parser: Lark) -> list[tuple[str, int | None, int | None]]:
        return [
            (str(tree.data), tree.meta.start_pos, tree.meta.end_pos)
            for tree in parser.parse(text).iter_subtrees()
            if not tree.meta.empty
        ]

    assert loaded.parse(text) == built.parse(text)
    assert positioned(loaded) == positioned(built)


def test_the_key_covers_lark_python_options_and_every_grammar_file(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    key = cache_key(GRAMMAR)
    assert cache_key(GRAMMAR) == key
    assert cache_key("formula_xyce.lark") != key

    with monkeypatch.context() as patch:
        patch.setattr(lark, "__version__", "0.0.0")
        assert cache_key(GRAMMAR) != key
    with monkeypatch.context() as patch:
        patch.setattr(_parser_cache, "_python", lambda: "99")
        assert cache_key(GRAMMAR) != key
    with monkeypatch.context() as patch:
        patch.setitem(_parser_cache.PARSER_OPTIONS, "strict", False)
        assert cache_key(GRAMMAR) != key
    assert cache_key(GRAMMAR) == key


def test_the_non_strict_parser_has_its_own_key_and_file(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    strict = cache_key("ngspice.lark")
    relaxed = cache_key("ngspice.lark", "ngspice-relaxed.lark")
    assert strict != relaxed

    small = load_parser(GRAMMAR)
    for saved in _saved(folder):
        saved.unlink()
    monkeypatch.setattr(_parser_cache, "_build", lambda grammar: small)
    monkeypatch.setattr(
        _parser_cache, "_build_with", lambda grammar, *fragments, library=False: small
    )
    load_parser("ngspice.lark")
    load_parser("ngspice.lark", "ngspice-relaxed.lark")
    load_parser("ngspice.lark")
    python = _parser_cache._python()
    assert [path.name for path in _saved(folder)] == [
        f"ngspice-py{python}-{strict}.lark-parser",
        f"ngspice-relaxed-py{python}-{relaxed}.lark-parser",
    ]


@pytest.mark.parametrize("dialect", list(Dialect), ids=lambda dialect: dialect.value)
def test_a_strict_parser_builds_and_saves_nothing_non_strict(
    folder: Path, monkeypatch: pytest.MonkeyPatch, dialect: Dialect
) -> None:
    small = load_parser(GRAMMAR)
    monkeypatch.setattr(_parser_cache, "_build", lambda grammar: small)

    def refuse(grammar: str, *fragments: str, library: bool = False) -> Lark:
        raise AssertionError(f"{fragments} were built for a strict parse")

    monkeypatch.setattr(_parser_cache, "_build_with", refuse)
    # Past the in-process cache, as the first strict parse of a process is.
    assert build_parser.__wrapped__(dialect) is not None
    assert not [path for path in _saved(folder) if "-relaxed-" in path.name]


@pytest.mark.parametrize("relaxed", [None, "ngspice-relaxed.lark"], ids=["strict", "relaxed"])
def test_a_library_parser_has_its_own_key_and_file(
    folder: Path, monkeypatch: pytest.MonkeyPatch, relaxed: str | None
) -> None:
    netlist = cache_key("ngspice.lark", relaxed)
    library = cache_key("ngspice.lark", relaxed, library=True)
    assert netlist != library

    small = load_parser(GRAMMAR)
    for saved in _saved(folder):
        saved.unlink()
    monkeypatch.setattr(_parser_cache, "_build", lambda grammar: small)
    monkeypatch.setattr(
        _parser_cache, "_build_with", lambda grammar, *fragments, library=False: small
    )
    load_parser("ngspice.lark", relaxed)
    load_parser("ngspice.lark", relaxed, library=True)
    python = _parser_cache._python()
    stem = Path(relaxed or "ngspice.lark").stem
    # Saving the one does not remove the other.
    assert sorted(path.name for path in _saved(folder)) == sorted(
        [
            f"{stem}-py{python}-{netlist}.lark-parser",
            f"{stem}-library-py{python}-{library}.lark-parser",
        ]
    )


@pytest.mark.parametrize("dialect", list(Dialect), ids=lambda dialect: dialect.value)
def test_a_netlist_parse_builds_no_library_parser(
    folder: Path, monkeypatch: pytest.MonkeyPatch, dialect: Dialect
) -> None:
    small = load_parser(GRAMMAR)
    built: list[tuple[tuple[str, ...], bool]] = []

    def record(grammar: str, *fragments: str, library: bool = False) -> Lark:
        built.append((fragments, library))
        return small

    monkeypatch.setattr(_parser_cache, "_build", record)
    monkeypatch.setattr(_parser_cache, "_build_with", record)
    for strict in (True, False):
        build_parser.__wrapped__(dialect, strict)
    assert [library for _, library in built] == [False, False]
    assert not [name for fragments, _ in built for name in fragments if "-library" in name]
    assert not [path for path in _saved(folder) if "-library-" in path.name]


@pytest.mark.parametrize("dialect", list(Dialect), ids=lambda dialect: dialect.value)
def test_a_library_parser_gets_the_library_fragment_after_the_non_strict_one(
    folder: Path, monkeypatch: pytest.MonkeyPatch, dialect: Dialect
) -> None:
    small = load_parser(GRAMMAR)
    built: list[tuple[str, ...]] = []

    def record(grammar: str, *fragments: str, library: bool = False) -> Lark:
        assert library
        built.append(fragments)
        return small

    monkeypatch.setattr(_parser_cache, "_build_with", record)
    for strict in (True, False):
        build_parser.__wrapped__(dialect, strict, True)
    stem = GRAMMARS[dialect][-1].removesuffix(".lark")
    relaxed = RELAXED_GRAMMARS.get(dialect)
    assert built == [
        (f"{stem}-library.lark",),
        (*(() if relaxed is None else (relaxed,)), f"{stem}-library.lark"),
    ]


def test_an_edited_grammar_file_changes_every_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    package = tmp_path / "package"
    package.mkdir()
    for name in ("formula.lark", "core.lark"):
        (package / name).write_bytes(b'start: "a"\n')
    monkeypatch.setattr(_parser_cache, "files", lambda _package: package)
    before = cache_key(GRAMMAR)
    # core.lark is not imported by formula.lark; any .lark file of the package counts.
    (package / "core.lark").write_bytes(b'start: "b"\n')
    assert cache_key(GRAMMAR) != before


def test_a_file_that_does_not_load_is_rebuilt_and_replaced(folder: Path) -> None:
    load_parser(GRAMMAR)
    (saved,) = _saved(folder)
    saved.write_bytes(b"not a parser")

    parser = load_parser(GRAMMAR)
    assert parser.parse("x") is not None
    assert _saved(folder) == [saved]
    assert saved.read_bytes() != b"not a parser"


def test_saving_removes_older_files_of_the_same_grammar_only(folder: Path) -> None:
    prefix = f"formula-py{_parser_cache._python()}-"
    stale = folder / f"{prefix}{'0' * 64}.lark-parser"
    stale.write_bytes(b"old")
    other_python = folder / f"formula-py00-{'0' * 64}.lark-parser"
    other_python.write_bytes(b"old")
    other_grammar = folder / f"formula_xyce-py{_parser_cache._python()}-{'0' * 64}.lark-parser"
    other_grammar.write_bytes(b"old")

    load_parser(GRAMMAR)
    assert not stale.exists()
    assert other_python.exists()
    assert other_grammar.exists()


def test_an_empty_variable_turns_the_cache_off(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(CACHE_ENV, "")
    monkeypatch.chdir(tmp_path)
    assert cache_dir() is None
    assert load_parser(GRAMMAR).parse("x") is not None
    assert not list(tmp_path.iterdir())


def test_a_folder_that_cannot_be_written_still_gives_a_parser(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    blocker = tmp_path / "a-file"
    blocker.write_bytes(b"")
    monkeypatch.setenv(CACHE_ENV, str(blocker / "cache"))
    assert load_parser(GRAMMAR).parse("x") is not None
    assert list(tmp_path.iterdir()) == [blocker]


@pytest.mark.parametrize(
    ("platform", "environment", "expected"),
    [
        ("win32", {"LOCALAPPDATA": "L"}, Path("L") / "netlistmod" / "Cache"),
        ("win32", {}, Path("H") / "AppData" / "Local" / "netlistmod" / "Cache"),
        ("darwin", {}, Path("H") / "Library" / "Caches" / "netlistmod"),
        ("linux", {"XDG_CACHE_HOME": "X"}, Path("X") / "netlistmod"),
        ("linux", {}, Path("H") / ".cache" / "netlistmod"),
    ],
)
def test_the_default_folder_belongs_to_the_user(
    monkeypatch: pytest.MonkeyPatch,
    platform: str,
    environment: dict[str, str],
    expected: Path,
) -> None:
    for name in (CACHE_ENV, "LOCALAPPDATA", "XDG_CACHE_HOME"):
        monkeypatch.delenv(name, raising=False)
    for name, value in environment.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(_parser_cache.sys, "platform", platform)
    monkeypatch.setattr(_parser_cache.Path, "home", lambda: Path("H"))
    assert cache_dir() == expected


def test_the_variable_names_the_folder(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(CACHE_ENV, "somewhere")
    assert cache_dir() == Path("somewhere")
