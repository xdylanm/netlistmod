"""Queries on corpus circuits (M5 exit): document_basic expectations and every accept corpus."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from netlistmod import DiagnosticCode, Dialect, Netlist
from tests.support.corpus import accept_files

pytestmark = pytest.mark.ngspice_only

CORPUS_ROOT = Path(__file__).parents[1] / "corpus" / "ngspice"
FAMILY = CORPUS_ROOT / "document_basic"
MANIFEST: dict[str, Any] = json.loads((FAMILY / "manifest.json").read_text(encoding="utf-8"))
ACCEPT_FILES = accept_files(CORPUS_ROOT)
_UNRESOLVED = {
    "model": DiagnosticCode.UNRESOLVED_MODEL,
    "subckt": DiagnosticCode.UNRESOLVED_SUBCKT,
    "param": DiagnosticCode.UNRESOLVED_PARAM,
    "element": DiagnosticCode.UNRESOLVED_ELEMENT,
}


def _path(scope: str) -> tuple[str, ...]:
    return tuple(scope.split("/")) if scope else ()


@pytest.mark.parametrize("name", sorted(MANIFEST["fixtures"]))
def test_document_basic_queries_match_the_manifest(name: str) -> None:
    expected = MANIFEST["fixtures"][name]
    netlist = Netlist.load(FAMILY / name, dialect=Dialect.NGSPICE, rkm=expected.get("rkm", False))
    assert {"/".join(scope.path) for scope in netlist.scopes} == set(expected["nets"])
    for scope, nets in expected["nets"].items():
        found = netlist.nets(scope=_path(scope))
        assert [[net.name, "/".join(net.scope)] for net in found] == nets
    for designator, nets in expected["connections"].items():
        assert [c.net.name for c in netlist.connections(designator)] == nets
    assert [
        [ref.kind, ref.name, "/".join(ref.scope), ref.target is not None]
        for ref in netlist.references
    ] == expected["references"]
    assert [[d.code.value, d.severity, d.line, d.column] for d in netlist.diagnostics] == expected[
        "diagnostics"
    ]


def test_every_diagnostic_code_occurs_in_the_corpus() -> None:
    codes = {
        code for fixture in MANIFEST["fixtures"].values() for code, *_ in fixture["diagnostics"]
    }
    # NODE_INTO_INSTANCE and the FRA codes are LTspice's (tests/document/test_ltspice_document.py,
    # tests/document/test_ltspice_fra_diagnostics.py); INDENTED_LINE_IGNORED, LIB_EXTRA_ENTRIES and
    # NUMERIC_MODEL_NAME xyce's (tests/document/test_xyce_names.py,
    # tests/grammar/xyce/test_xyce_statements.py, tests/document/test_xyce_document.py), as are
    # the X-M2 directive codes and X-M2.1's PRINT_TYPE_MISMATCH
    # (tests/document/test_xyce_directive_findings.py), and X-M4's NODE_COUNT_MISMATCH
    # (tests/document/test_xyce_transistor_models.py). MISSING_INSTANCE_PARAM is never ngspice's
    # (tests/document/test_instance_params.py). NON_STRICT_SYNTAX needs strict=False, which no
    # manifest fixture is loaded with (tests/document/test_non_strict.py). TITLE_IGNORED is a
    # library's on xyce, and no manifest fixture is a library
    # (tests/document/test_library_document.py). ENDL_NAME_MISMATCH is on a section of a library
    # (tests/document/test_library_sections_document.py).
    assert codes == {code.value for code in DiagnosticCode} - {
        "NODE_INTO_INSTANCE",
        "FRA_PROBE_IN_IMPEDANCE_MODE",
        "FRA_RANGE_MISSING",
        "INDENTED_LINE_IGNORED",
        "LIB_EXTRA_ENTRIES",
        "NUMERIC_MODEL_NAME",
        "UNRESOLVED_DATA",
        "ANALYSIS_IGNORED",
        "STEPPED_ANALYSIS_FIELD",
        "STEP_IGNORED",
        "STEPS_WITH_OP",
        "IC_WITH_NODESET",
        "MEASURE_MODE_MISMATCH",
        "CONDITION_IGNORED",
        "PRINT_TYPE_MISMATCH",
        "NODE_COUNT_MISMATCH",
        "MISSING_INSTANCE_PARAM",
        "NON_STRICT_SYNTAX",
        "TITLE_IGNORED",
        "ENDL_NAME_MISMATCH",
    }


@pytest.mark.parametrize("path", ACCEPT_FILES, ids=lambda path: f"{path.parent.name}/{path.name}")
def test_queries_run_on_every_accept_corpus_file(path: Path) -> None:
    netlist = Netlist.load(path, dialect=Dialect.NGSPICE, rkm=True)
    diagnosed = {(d.code, d.span) for d in netlist.diagnostics if d.code in _UNRESOLVED.values()}
    for reference in netlist.references:
        if reference.target is None and reference.kind in _UNRESOLVED:
            assert (_UNRESOLVED[reference.kind], reference.span) in diagnosed, reference
    for scope in netlist.scopes:
        for net in netlist.nets(scope=scope.path):
            assert netlist.elements_on_net(net, scope=scope.path) or scope.definition is not None
        for element in netlist.elements(scope=scope.path):
            assert len(netlist.connections(element.designator, scope=scope.path)) == len(
                element.nodes
            )
    assert len(netlist.signature().digest()) == 64
    assert netlist.to_bytes() == path.read_bytes()
