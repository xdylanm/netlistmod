from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

CORPUS = Path(__file__).parent / "corpus"
NGSPICE = CORPUS / "ngspice"
STUBS = NGSPICE / "solver_stubs"
# Library files hold no netlist, so no solver sweep runs them (tests/solver/test_library_runs.py).
LIBRARIES = "library_files"


def test_every_corpus_family_has_a_manifest_and_matching_hashes() -> None:
    # A family is a folder holding netlists, or one holding a manifest (the solver stubs).
    families = {
        path.parent
        for path in CORPUS.rglob("*")
        if path.is_file()
        and (path.suffix.lower() in {".cir", ".net", ".sp"} or path.name == "manifest.json")
    }
    assert STUBS in families and STUBS / "raw" in families

    for family in families:
        manifest_path = family / "manifest.json"
        assert manifest_path.is_file(), f"Missing corpus manifest: {family}"
        manifest: dict[str, Any] = json.loads(manifest_path.read_text(encoding="utf-8"))
        assert manifest["origin"]
        assert manifest["license"]
        assert manifest["author"]
        assert manifest["date"]

        fixtures: dict[str, str | dict[str, Any]] = manifest["fixtures"]
        actual_names = {
            path.name for path in family.iterdir() if path.is_file() and path != manifest_path
        }
        assert set(fixtures) == actual_names
        for filename, fixture_metadata in fixtures.items():
            actual_hash = hashlib.sha256((family / filename).read_bytes()).hexdigest()
            expected_hash = (
                fixture_metadata
                if isinstance(fixture_metadata, str)
                else fixture_metadata["sha256"]
            )
            assert actual_hash == expected_hash, f"Fixture hash changed: {family / filename}"


def test_every_accept_fixture_runs_in_ltspice_or_has_a_reason() -> None:
    """The fields of decision 0008, and ``warning``: the one message the run may write."""
    from tests.solver.test_ltspice_solver_corpus import FAMILIES, STUBS, solver_fields

    ltspice = CORPUS / "ltspice"
    families = {
        family.name
        for family in ltspice.iterdir()
        if family.is_dir()
        and not family.name.endswith("_rejects")
        and family.name != LIBRARIES
        and family != STUBS
    }
    assert set(FAMILIES) == families
    fields = solver_fields()
    assert {path.parent.name for path in fields} == families
    for path, field in fields.items():
        assert set(field) <= {"skip", "stubs", "harness", "warning", "external"}, path
        for variable in field.get("external", {}).values():
            assert re.fullmatch(r"[A-Z][A-Z0-9_]*", variable), f"{path}: {variable!r}"
        if "skip" in field:
            assert set(field) == {"skip"} and len(field["skip"]) > 20, path
        for stub in [*field.get("stubs", {}).values(), *filter(None, [field.get("harness")])]:
            assert (STUBS / stub).is_file(), f"{path}: missing stub {stub}"


def test_every_accept_fixture_runs_in_ngspice_or_has_a_reason() -> None:
    """Decision 0008: a fixture's optional ``solver`` field is ``{"skip": reason}``, or names
    stub files for its includes (``stubs``), an included harness (``harness``), and files from
    outside the repository that its includes name, each by an environment variable
    (``external``)."""
    families = sorted(
        family.name
        for family in NGSPICE.iterdir()
        if family.is_dir()
        and not family.name.endswith("_rejects")
        and family.name != LIBRARIES
        and family != STUBS
    )
    from tests.solver.test_ngspice_corpus import FAMILIES, solver_fields

    assert sorted(FAMILIES) == families
    fields = solver_fields()
    assert {path.parent.name for path in fields} == set(families)
    for path, field in fields.items():
        assert set(field) <= {"skip", "stubs", "harness", "external", "osdi", "data"}, path
        for name in field.get("data", ()):
            assert (path.parent / name).is_file(), f"{path}: missing data file {name}"
        for variable in field.get("external", {}).values():
            assert re.fullmatch(r"[A-Z][A-Z0-9_]*", variable), f"{path}: {variable!r}"
        if "skip" in field:
            assert set(field) == {"skip"} and isinstance(field["skip"], str), path
            assert len(field["skip"]) > 20, f"give the reason: {path}"
        for stub in [*field.get("stubs", {}).values(), *filter(None, [field.get("harness")])]:
            assert (STUBS / stub).is_file(), f"{path}: missing stub {stub}"


def test_every_xyce_fixture_names_its_solver_outcome_or_role() -> None:
    """X-M1 B7: an accept netlist runs in Xyce unless its ``solver`` field is ``{"skip": reason}``,
    or runs without ``-r`` when it is ``{"mode": "print"}`` (X-M2 B6);
    a file it includes names its ``role``; a rejection gives its position, its error and, when
    probed, what Xyce does with it (``xyce``: ``stops`` or ``runs``)."""
    from tests.solver.test_xyce_solver_corpus import FAMILIES, REJECT_FAMILIES, solver_fields

    xyce = CORPUS / "xyce"
    found = {family.name for family in xyce.iterdir()}
    assert found == {*FAMILIES, *REJECT_FAMILIES, LIBRARIES}
    for path, field in solver_fields().items():
        assert set(field) <= {"skip", "mode"} and len(field) <= 1, path
        assert field.get("mode", "print") == "print", path
        if "skip" in field:
            assert len(field["skip"]) > 20, f"give the reason: {path}"
    for family in FAMILIES:
        manifest = json.loads((xyce / family / "manifest.json").read_text(encoding="utf-8"))
        for name, entry in manifest["fixtures"].items():
            if not name.endswith(".cir"):
                assert isinstance(entry, dict) and set(entry) == {"sha256", "role"}, name
    for family in REJECT_FAMILIES:
        manifest = json.loads((xyce / family / "manifest.json").read_text(encoding="utf-8"))
        for name, entry in manifest["fixtures"].items():
            assert {"sha256", "line", "column", "error", "note"} <= set(entry), name
            assert set(entry) <= {"sha256", "line", "column", "error", "note", "xyce"}, name
            assert entry["error"] in {"ParseError", "UnsupportedConstruct"}, name
            assert entry.get("xyce", "stops") in {"stops", "runs"}, name
