"""The topology properties of ``test_topology.py`` on xyce (X-M8 B4; decision 0035 item 9).

The same generator and checks, with the xyce renderer: `+` continuations only (no backslash),
`.options device temp=27` for the options line, an X line with or without `PARAMS:`, and only `0`
as ground (names.md N1). As a ``test_xyce_*`` module it is not run once per ngspice and LTspice.
"""

from __future__ import annotations

from hypothesis import given, settings

from netlistmod.dialects import _XYCE
from tests.document.test_topology import (
    _STYLES,
    _Circuit,
    _circuits,
    _Style,
    check_nets_agree_with_the_generator,
    check_signature_changes_with_topology,
    check_signature_ignores_formatting,
)


@settings(max_examples=150, deadline=None)
@given(_circuits(), _STYLES, _STYLES)
def test_signature_ignores_formatting_values_and_directives_on_xyce(
    circuit: _Circuit, first: _Style, second: _Style
) -> None:
    check_signature_ignores_formatting(_XYCE, circuit, first, second)


@settings(max_examples=100, deadline=None)
@given(_circuits(), _STYLES)
def test_signature_changes_with_any_topology_token_on_xyce(
    circuit: _Circuit, style: _Style
) -> None:
    check_signature_changes_with_topology(_XYCE, circuit, style)


@settings(max_examples=150, deadline=None)
@given(_circuits(), _STYLES)
def test_nets_agree_with_the_generator_on_xyce(circuit: _Circuit, style: _Style) -> None:
    check_nets_agree_with_the_generator(_XYCE, circuit, style)
