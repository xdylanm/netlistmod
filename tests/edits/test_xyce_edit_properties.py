"""The edit invariants of ``test_edit_properties.py`` on xyce (X-M8 B4; decision 0035 item 9).

The same circuits, operations and checks, with the xyce renderer of ``test_topology.py`` (`+`
continuations only, `.options device temp=27`, X lines with and without `PARAMS:`, where
``set_instance_param`` appends after the parameters written) and two xyce operations: a
``directives.set(".ac ...")`` for ngspice's ``.temp``, which Xyce does not have, and ``.print`` for
``.save``. As a ``test_xyce_*`` module it is not run once per ngspice and LTspice. The last tests
run the checks on the body as a ``Library`` (M25), and as a section of one (M26).
"""

from __future__ import annotations

from hypothesis import given, settings
from hypothesis import strategies as st

from netlistmod import Library
from netlistmod.dialects import _XYCE
from tests.document.test_topology import _STYLES, _Circuit, _circuits, _Style
from tests.edits.test_edit_properties import (
    _VALUES,
    Case,
    NonStrictCase,
    _cases,
    _non_strict_cases,
    check_an_addition_and_its_removal_give_the_original,
    check_an_edit_then_to_strict_gives_the_text_back,
    check_an_empty_plan_returns_identical_bytes,
    check_each_operation_is_idempotent,
    check_edits_in_a_section_are_those_of_the_library,
    check_edits_preserve_the_signature,
    check_save_then_load_gives_the_same_items,
    check_text_outside_the_edited_spans_is_unchanged,
)


@settings(max_examples=120, deadline=None)
@given(_cases(_XYCE))
def test_any_sequence_of_allowed_edits_preserves_the_signature_on_xyce(case: Case) -> None:
    check_edits_preserve_the_signature(_XYCE, case)


@settings(max_examples=120, deadline=None)
@given(_cases(_XYCE))
def test_each_operation_is_idempotent_on_xyce(case: Case) -> None:
    check_each_operation_is_idempotent(_XYCE, case)


@settings(max_examples=60, deadline=None)
@given(_circuits(), _STYLES)
def test_an_empty_plan_returns_identical_bytes_on_xyce(circuit: _Circuit, style: _Style) -> None:
    check_an_empty_plan_returns_identical_bytes(_XYCE, circuit, style)


@settings(max_examples=120, deadline=None)
@given(_circuits(), _STYLES, st.sampled_from(_VALUES))
def test_text_outside_the_edited_spans_is_unchanged_on_xyce(
    circuit: _Circuit, style: _Style, value: str
) -> None:
    check_text_outside_the_edited_spans_is_unchanged(_XYCE, circuit, style, value)


@settings(max_examples=60, deadline=None)
@given(_cases(_XYCE))
def test_save_then_load_gives_the_same_items_on_xyce(case: Case) -> None:
    check_save_then_load_gives_the_same_items(_XYCE, case)


@settings(max_examples=60, deadline=None)
@given(_circuits(), _STYLES, st.sampled_from(_VALUES))
def test_an_addition_and_its_removal_give_the_original_on_xyce(
    circuit: _Circuit, style: _Style, value: str
) -> None:
    check_an_addition_and_its_removal_give_the_original(_XYCE, circuit, style, value)


@settings(max_examples=60, deadline=None)
@given(_non_strict_cases(_XYCE))
def test_an_edit_then_to_strict_gives_the_text_back_on_xyce(case: NonStrictCase) -> None:
    check_an_edit_then_to_strict_gives_the_text_back(_XYCE, case)


@settings(max_examples=60, deadline=None)
@given(_cases(_XYCE))
def test_any_sequence_of_edits_of_a_library_preserves_the_signature_on_xyce(case: Case) -> None:
    check_edits_preserve_the_signature(_XYCE, case, Library)
    check_each_operation_is_idempotent(_XYCE, case, Library)
    check_save_then_load_gives_the_same_items(_XYCE, case, Library)


@settings(max_examples=60, deadline=None)
@given(_circuits(), _STYLES, st.sampled_from(_VALUES))
def test_text_around_the_edits_of_a_library_is_unchanged_on_xyce(
    circuit: _Circuit, style: _Style, value: str
) -> None:
    check_an_empty_plan_returns_identical_bytes(_XYCE, circuit, style, Library)
    check_text_outside_the_edited_spans_is_unchanged(_XYCE, circuit, style, value, Library)
    check_an_addition_and_its_removal_give_the_original(_XYCE, circuit, style, value, Library)


@settings(max_examples=60, deadline=None)
@given(_cases(_XYCE))
def test_edits_in_a_section_are_those_of_a_library_of_its_lines_on_xyce(case: Case) -> None:
    check_edits_in_a_section_are_those_of_the_library(_XYCE, case)


@settings(max_examples=60, deadline=None)
@given(_non_strict_cases(_XYCE))
def test_an_edit_of_a_library_then_to_strict_gives_the_text_back_on_xyce(
    case: NonStrictCase,
) -> None:
    check_an_edit_then_to_strict_gives_the_text_back(_XYCE, case, Library)
