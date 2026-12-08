"""The xyce grammar README's lookaround tables match the grammar (X-M8 B5; A1.17).

The first table of "Lookaround terminals" reviews the terminals Lark's strict mode skips in its
collision check, so it names exactly ``UNCHECKED_TERMINALS[_XYCE]``. The second, "Lookahead
terminals Lark checks", names only terminals of the grammar that are not in that set. Each row
writes its terminals as ```NAME.N```, with N the terminal's priority.
"""

from __future__ import annotations

import re
from pathlib import Path

from netlistmod.dialects import _XYCE
from netlistmod.grammar.loader import build_parser
from tests.architecture.test_contracts import UNCHECKED_TERMINALS

README = Path(__file__).parents[2] / "docs" / "grammars" / "xyce" / "README.md"
_NAME = re.compile(r"`([A-Z][A-Z0-9_]*)\.(\d+)`")


def _tables() -> tuple[list[tuple[str, int]], list[tuple[str, int]]]:
    """The terminals named in the first cell of each row: the unchecked table, the checked one."""
    text = README.read_text(encoding="utf-8")
    section = text[text.index("## Lookaround terminals") :]
    unchecked, _, checked = section.partition("### Lookahead terminals Lark checks")
    assert checked, "no table of the terminals Lark checks"

    def names(part: str) -> list[tuple[str, int]]:
        found: list[tuple[str, int]] = []
        for line in part.splitlines():
            if line.startswith("| `"):
                first = line.split(" | ")[0]
                found += [(name, int(priority)) for name, priority in _NAME.findall(first)]
        return found

    return names(unchecked), names(checked)


def test_the_unchecked_table_names_exactly_the_unchecked_terminals() -> None:
    unchecked, _ = _tables()
    names = [name for name, _ in unchecked]
    assert len(names) == len(set(names))
    assert set(names) == UNCHECKED_TERMINALS[_XYCE]


def test_every_terminal_is_in_the_grammar_with_its_priority() -> None:
    priorities = {item.name: item.priority for item in build_parser(_XYCE).terminals}
    unchecked, checked = _tables()
    for name, priority in unchecked + checked:
        assert priorities.get(name) == priority, name
    assert not {name for name, _ in checked} & UNCHECKED_TERMINALS[_XYCE]
