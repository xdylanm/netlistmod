"""Every corpus family has a row in ``docs/provenance.md``, and every row names a family that
exists (architecture §10.5 and §12; X-M8 A4.24)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
CORPUS = ROOT / "tests" / "corpus"
PROVENANCE = ROOT / "docs" / "provenance.md"


def _families() -> list[str]:
    return sorted(
        f"{dialect.name}/{family.name}"
        for dialect in CORPUS.iterdir()
        if dialect.is_dir()
        for family in dialect.iterdir()
        if family.is_dir() and family.name != "__pycache__"
    )


def _rows() -> set[str]:
    """The families named in the first column of the "Corpus families" table."""
    text = PROVENANCE.read_text(encoding="utf-8")
    section = text.split("## Corpus families", 1)[1].split("\n## ", 1)[0]
    names: set[str] = set()
    for line in section.splitlines():
        if line.startswith("| `"):
            names.update(re.findall(r"`([a-z]+/[a-z0-9_]+)`", line.split(" | ", 1)[0]))
    return names


FAMILIES = _families()
ROWS = _rows()


@pytest.mark.parametrize("family", FAMILIES)
def test_corpus_family_has_a_provenance_row(family: str) -> None:
    assert family in ROWS, f"{family} has no row in docs/provenance.md"


def test_every_provenance_row_names_a_corpus_family() -> None:
    assert FAMILIES
    assert sorted(ROWS - set(FAMILIES)) == []
