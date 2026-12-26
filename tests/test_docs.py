"""Documentation checks: relative links resolve, and the error reference is complete (M9)."""

from __future__ import annotations

import inspect
import re
from pathlib import Path

import pytest

import netlistmod
from netlistmod import DiagnosticCode, SpiceNetlistError

ROOT = Path(__file__).parents[1]
DOCUMENTS = sorted(
    path
    for path in [*ROOT.glob("*.md"), *(ROOT / "docs").rglob("*.md")]
    if "prototype" not in path.parts
)
LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
FENCE = re.compile(r"^```.*?^```", re.MULTILINE | re.DOTALL)
ERRORS = (ROOT / "docs" / "usage" / "errors.md").read_text(encoding="utf-8")
EXCEPTIONS = [
    name
    for name in netlistmod.__all__
    if inspect.isclass(getattr(netlistmod, name))
    and issubclass(getattr(netlistmod, name), SpiceNetlistError)
]


@pytest.mark.parametrize("document", DOCUMENTS, ids=lambda path: path.relative_to(ROOT).as_posix())
def test_relative_links_resolve(document: Path) -> None:
    text = FENCE.sub("", document.read_text(encoding="utf-8"))
    missing = [
        target
        for target in LINK.findall(text)
        if not re.match(r"[a-z]+:|#", target)
        and not (document.parent / target.split("#")[0]).exists()
    ]
    assert not missing


@pytest.mark.parametrize("name", [*EXCEPTIONS, *(code.name for code in DiagnosticCode)])
def test_error_reference_has_an_entry(name: str) -> None:
    assert f"### `{name}`" in ERRORS


def test_the_non_strict_guide_lists_each_form() -> None:
    """Non-strict mode reads a closed list: each spec id marked in a fragment is in the guide."""
    fragments = (ROOT / "src" / "netlistmod" / "grammar").glob("*-relaxed.lark")
    marked = [
        identifier
        for fragment in fragments
        for identifier in re.findall(r"^// spec: (\S+)$", fragment.read_text("utf-8"), re.MULTILINE)
    ]
    guide = (ROOT / "docs" / "usage" / "non-strict.md").read_text(encoding="utf-8")
    header = (
        "| Form | Dialects | Spec entry | Strict mode | Non-strict write | `to_strict()` writes |"
    )
    assert header in guide
    table = guide.split(header, 1)[1].split("\n\n", 1)[0].splitlines()
    rows = [[cell.strip() for cell in line.split("|")[1:-1]] for line in table[2:]]
    assert all(len(row) == 6 and all(row) for row in rows)
    listed = [identifier for row in rows for identifier in re.findall(r"[A-Z]{2}-NST-\d+", row[2])]
    assert sorted(listed) == sorted(marked)
    forms = [{identifier[-3:] for identifier in re.findall(r"NST-\d+", row[2])} for row in rows]
    assert sorted(forms, key=sorted) == [{"001"}, {"002"}, {"003"}]
