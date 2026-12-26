"""Every library file and include fragment of the corpus, byte for byte as a ``Library``
(decision 0043; P3)."""

from __future__ import annotations

from pathlib import Path

import pytest

from netlistmod import Dialect, Library

CORPUS = Path(__file__).parents[1] / "corpus"
_FILES = [
    (path, dialect)
    for dialect in Dialect
    for path in sorted((CORPUS / dialect.value).rglob("*"))
    if path.suffix in {".lib", ".inc"}
]


def test_every_dialect_has_its_library_files() -> None:
    for dialect in Dialect:
        found = {path.name for path, of in _FILES if of is dialect and path.suffix == ".lib"}
        assert found >= {"parts.lib", "titled.lib", "corners.lib", "edited_parts.lib"}


@pytest.mark.parametrize(
    ("path", "dialect"),
    [pytest.param(p, d, id=f"{d.value}-{p.parent.name}-{p.name}") for p, d in _FILES],
)
def test_a_library_file_round_trips_byte_exactly(
    path: Path, dialect: Dialect, tmp_path: Path
) -> None:
    library = Library.load(path, dialect=dialect)
    assert library.to_bytes() == path.read_bytes()
    library.save(tmp_path / path.name)
    assert (tmp_path / path.name).read_bytes() == path.read_bytes()
