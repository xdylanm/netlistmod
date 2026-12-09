"""Which dialects a parametrised test runs on (X-M8 B4).

The xyce dialect is the member ``Dialect.XYCE`` (decision 0035 item 1), and the internal alias
``netlistmod.dialects._XYCE`` is the same object. These lists name each dialect once, so no test
runs twice on xyce or silently gains it.
"""

from __future__ import annotations

import pytest

from netlistmod import Dialect
from netlistmod.dialects import _XYCE

# The suites of tests/edits and tests/document run once per dialect of this pair (M8 decision 16).
# So the device, transistor, line, controlled and behavioural edit properties stay ngspice and
# LTspice only, a documented limit (decision 0035 item 9), as does the device oracle
# (tests/grammar/test_device_oracle.py, pinned to the pair itself).
NGSPICE_AND_LTSPICE: tuple[Dialect, ...] = (Dialect.NGSPICE, Dialect.LTSPICE)


def _deduplicated(dialects: list[Dialect]) -> tuple[Dialect, ...]:
    found: list[Dialect] = []
    for dialect in dialects:
        if all(dialect is not seen for seen in found):
            found.append(dialect)
    return tuple(found)


# Every dialect once: `_XYCE` and the member `Dialect.XYCE` are one object, listed once.
ALL_DIALECTS: tuple[Dialect, ...] = _deduplicated([*NGSPICE_AND_LTSPICE, _XYCE, *Dialect])


def is_xyce(dialect: Dialect) -> bool:
    """Whether ``dialect`` is xyce, ``Dialect.XYCE`` (its alias ``_XYCE``)."""
    return dialect is _XYCE


def runs_on_one_dialect(module_name: str) -> bool:
    """Whether a module of tests/edits or tests/document tests one dialect's own behaviour.

    Its tests write xyce text and parse it with xyce themselves, so the ``[ngspice]`` and
    ``[ltspice]`` runs of the folder fixture would repeat each test unchanged (A2.4.2).
    """
    return module_name.rpartition(".")[2].startswith("test_xyce_")


def parametrize_both_dialects(metafunc: pytest.Metafunc) -> None:
    """Run a test of tests/edits or tests/document once per dialect, unless its module is xyce's."""
    if "both_dialects" in metafunc.fixturenames and not runs_on_one_dialect(
        metafunc.module.__name__
    ):
        metafunc.parametrize(
            "both_dialects", NGSPICE_AND_LTSPICE, ids=["ngspice", "ltspice"], indirect=True
        )
