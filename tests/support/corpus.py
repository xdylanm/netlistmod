"""Corpus helpers shared by the tests that read every accept file of a dialect.

A fixture whose manifest entry holds ``"pending": "<milestone>"`` is a file written ahead of the
milestone that makes it load (M15 decision 1: the files of M15b's forms). Until then it is left
out of the accept lists, and the solver sweeps skip it through its ``solver.skip`` field.

A fixture whose entry holds ``"strict": false`` loads only with ``strict=False``; it is left out of
the accept lists too, and ``non_strict_files`` lists those.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=None)
def pending_files(family: Path) -> frozenset[str]:
    """The names of a family's fixtures that wait for a later milestone."""
    manifest = family / "manifest.json"
    if not manifest.is_file():
        return frozenset()
    fixtures = json.loads(manifest.read_text(encoding="utf-8")).get("fixtures", {})
    return frozenset(
        name for name, entry in fixtures.items() if isinstance(entry, dict) and "pending" in entry
    )


@lru_cache(maxsize=None)
def _non_strict(family: Path) -> frozenset[str]:
    """The names of a family's fixtures that only ``strict=False`` reads."""
    manifest = family / "manifest.json"
    if not manifest.is_file():
        return frozenset()
    fixtures = json.loads(manifest.read_text(encoding="utf-8")).get("fixtures", {})
    return frozenset(
        name
        for name, entry in fixtures.items()
        if isinstance(entry, dict) and entry.get("strict") is False
    )


def non_strict_files(root: Path) -> list[Path]:
    """Every fixture under ``root`` that loads only with ``strict=False``."""
    return sorted(
        family / name
        for family in root.iterdir()
        if family.is_dir()
        for name in _non_strict(family)
    )


def accept_files(root: Path, suffixes: tuple[str, ...] = (".cir",)) -> list[Path]:
    """Every accept file under ``root`` (a dialect's corpus folder) that strict mode loads,
    without the pending ones."""
    return sorted(
        path
        for family in root.iterdir()
        if family.is_dir() and not family.name.endswith("_rejects")
        for path in family.iterdir()
        if path.suffix in suffixes
        and path.name not in pending_files(family)
        and path.name not in _non_strict(family)
    )
