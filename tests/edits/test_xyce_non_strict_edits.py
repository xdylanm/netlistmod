"""The line additions of ``test_non_strict_edits.py`` on xyce (M23). Its functions without
parentheses are strict syntax, so they have no case here."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from netlistmod.dialects import _XYCE
from tests.edits import test_non_strict_edits as cases
from tests.support import dialects


@pytest.fixture(autouse=True)
def on_xyce(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(dialects, "_current", _XYCE)
    yield


@pytest.mark.parametrize("newline", ["\n", "\r\n"], ids=["lf", "crlf"])
def test_lines_added_without_end_on_xyce(newline: str) -> None:
    cases.check_lines_are_added_at_the_end(newline)


def test_the_slot_checks_hold_with_the_added_line_end_on_xyce() -> None:
    cases.check_the_slot_checks_hold_with_the_added_line_end()
