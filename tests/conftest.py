"""Pytest setup for local solver integration tests."""

from __future__ import annotations

import os
import shutil
import tempfile
from collections.abc import Iterator

import pytest
from hypothesis import settings

from netlistmod.grammar._parser_cache import CACHE_ENV
from tests.support.dialects import deselect_other_dialect
from tests.support.solvers import SOLVER_NAMES, Solver, SolverName, discover_solver

# CI selects this with --hypothesis-profile=ci; local runs stay random (decision 0011).
settings.register_profile("ci", derandomize=True)

_PARSER_CACHE = pytest.StashKey[str]()


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--require-solver",
        action="append",
        choices=SOLVER_NAMES,
        default=[],
        help="fail instead of skipping tests when this solver is unavailable (may be repeated)",
    )


def pytest_report_header(config: pytest.Config) -> list[str]:
    """Name each solver the solver tests will use, with its version (architecture §10.3)."""
    lines = []
    for name in SOLVER_NAMES:
        try:
            found = discover_solver(name)
        except (OSError, RuntimeError) as error:
            lines.append(f"solver {name}: discovery failed: {error}")
            continue
        if found is None:
            lines.append(f"solver {name}: not found")
        else:
            lines.append(f"solver {name}: {found.version} at {found.path}")
    return lines


def pytest_configure(config: pytest.Config) -> None:
    # Every run builds the parsers from scratch, with every strict check (decision 0039 item 6).
    folder = tempfile.mkdtemp(prefix="netlistmod-parsers-")
    config.stash[_PARSER_CACHE] = folder
    os.environ[CACHE_ENV] = folder
    config.addinivalue_line(
        "markers",
        "solver(name): test requiring a local solver (ngspice, ltspice or xyce)",
    )


def pytest_unconfigure(config: pytest.Config) -> None:
    folder = config.stash.get(_PARSER_CACHE, None)
    if folder is not None:
        shutil.rmtree(folder, ignore_errors=True)


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    deselect_other_dialect(config, items)


@pytest.fixture
def solver(request: pytest.FixtureRequest) -> Iterator[Solver]:
    marker = request.node.get_closest_marker("solver")
    if marker is None or len(marker.args) != 1 or marker.args[0] not in SOLVER_NAMES:
        raise pytest.UsageError(
            "The solver fixture requires @pytest.mark.solver('ngspice'|'ltspice'|'xyce')"
        )

    name: SolverName = marker.args[0]
    solver_info = discover_solver(name)
    if solver_info is None:
        message = f"{name} not found; set {name.upper()}_EXE or add it to PATH"
        if name in request.config.getoption("--require-solver"):
            pytest.fail(message, pytrace=False)
        pytest.skip(message)
    yield solver_info
