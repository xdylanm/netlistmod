"""Run this folder's tests once per dialect (M8 decision 16), except the xyce modules (X-M8 B4)."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from netlistmod import Dialect
from tests.support.dialect_runs import parametrize_both_dialects
from tests.support.dialects import dialect_fixture


def pytest_generate_tests(metafunc: pytest.Metafunc) -> None:
    parametrize_both_dialects(metafunc)


@pytest.fixture(autouse=True)
def both_dialects(request: pytest.FixtureRequest) -> Iterator[Dialect | None]:
    # A `test_xyce_*` module is not parametrised: its tests choose `_XYCE` themselves.
    if not hasattr(request, "param"):
        yield None
        return
    yield from dialect_fixture(request)
