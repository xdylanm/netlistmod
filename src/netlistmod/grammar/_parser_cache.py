"""Save each strict parser once it is built, and reuse it (decision 0039)."""

from __future__ import annotations

import hashlib
import os
import sys
import tempfile
from importlib.resources import files
from pathlib import Path
from typing import Any, Final

import lark
from lark import Lark
from lark.load_grammar import FromPackageLoader

PACKAGE: Final = "netlistmod.grammar"
CACHE_ENV: Final = "NETLISTMOD_CACHE_DIR"
_SUFFIX: Final = ".lark-parser"
# The configuration of every shipped parser (architecture §6.2).
PARSER_OPTIONS: Final[dict[str, Any]] = {
    "parser": "lalr",
    "lexer": "contextual",
    "propagate_positions": True,
    "strict": True,
}


def cache_dir() -> Path | None:
    """The folder of saved parsers, or ``None`` when the cache is off (decision 0039 item 3)."""
    configured = os.environ.get(CACHE_ENV)
    if configured is not None:
        return Path(configured) if configured else None
    if sys.platform == "win32":
        local = os.environ.get("LOCALAPPDATA")
        base = Path(local) if local else Path.home() / "AppData" / "Local"
        return base / "netlistmod" / "Cache"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Caches" / "netlistmod"
    xdg = os.environ.get("XDG_CACHE_HOME")
    return (Path(xdg) if xdg else Path.home() / ".cache") / "netlistmod"


def cache_key(grammar: str, relaxed: str | None = None) -> str:
    """The digest a saved parser of ``grammar`` must match (decision 0039 item 2)."""
    digest = hashlib.sha256()
    options = repr(sorted(PARSER_OPTIONS.items()))
    for part in (grammar, relaxed or "", options, lark.__version__, _python()):
        digest.update(part.encode("utf-8"))
        digest.update(b"\0")
    resources = sorted(
        (item for item in files(PACKAGE).iterdir() if item.name.endswith(".lark")),
        key=lambda item: item.name,
    )
    for resource in resources:
        digest.update(resource.name.encode("utf-8"))
        digest.update(b"\0")
        digest.update(resource.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def load_parser(grammar: str, relaxed: str | None = None) -> Lark:
    """Load the saved parser of a packaged grammar, or build it strictly and save it.

    ``relaxed`` names the fragment appended to ``grammar`` for non-strict mode; that parser is
    saved under the fragment's name."""
    folder = cache_dir()
    if folder is None:
        return _build(grammar) if relaxed is None else _build_relaxed(grammar, relaxed)
    prefix = f"{Path(relaxed or grammar).stem}-py{_python()}-"
    path = folder / f"{prefix}{cache_key(grammar, relaxed)}{_SUFFIX}"
    try:
        with path.open("rb") as stream:
            return Lark.load(stream)
    except Exception:  # noqa: BLE001 - a missing or unreadable file only means a build (item 5)
        pass
    parser = _build(grammar) if relaxed is None else _build_relaxed(grammar, relaxed)
    _save(parser, folder, path, prefix)
    return parser


def _build(grammar: str) -> Lark:
    return Lark.open_from_package(PACKAGE, grammar, **PARSER_OPTIONS)


def _build_relaxed(grammar: str, relaxed: str) -> Lark:
    """The parser of an overlay with a fragment appended: the fragment extends and overrides the
    overlay's own rules, which only the same file may do."""
    loader = FromPackageLoader(PACKAGE, ("",))  # lark.load_grammar
    path, overlay = loader(None, grammar)
    _, fragment = loader(None, relaxed)
    return Lark(f"{overlay}\n{fragment}", source_path=path, import_paths=[loader], **PARSER_OPTIONS)


def _python() -> str:
    return f"{sys.version_info.major}{sys.version_info.minor}"


def _save(parser: Lark, folder: Path, path: Path, prefix: str) -> None:
    """Write ``parser`` atomically; remove the stale files of its grammar (decision 0039 item 4)."""
    temporary: str | None = None
    try:
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        handle, temporary = tempfile.mkstemp(dir=folder, prefix=prefix, suffix=".tmp")
        with os.fdopen(handle, "wb") as stream:
            parser.save(stream)
        os.replace(temporary, path)
        temporary = None
        for stale in folder.glob(f"{prefix}*{_SUFFIX}"):
            if stale != path:
                stale.unlink(missing_ok=True)
    except OSError:
        pass
    finally:
        if temporary is not None:
            try:
                os.unlink(temporary)
            except OSError:
                pass
