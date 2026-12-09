"""Load, edit, save and simulate a netlist with netlistmod, and print one net's voltage.

The library never launches a solver, so this script does it. It prints the voltage before and
after the edit, read from each run's raw file. Results are printed only, never stored.

Run from the repository root. Without a netlist it sets ``R2`` of a built-in voltage divider to
3k and probes ``out``::

    uv run --env-file .env python docs/usage/examples/edit_and_simulate.py --dialect ngspice
    uv run --env-file .env python docs/usage/examples/edit_and_simulate.py --dialect ltspice
    uv run --env-file .env python docs/usage/examples/edit_and_simulate.py --dialect xyce

To use a netlist, add its path and a probe; the edit is optional::

    my.cir --dialect ltspice --edit-value="R2,3k" --probe="out"

It runs only ``.op``: the line is added to the run files if it is missing, and a netlist with
another analysis is refused. An analysis inside an ``.include`` is not seen, because the library
does not read included files. ``--probe`` names a top-level net.

``--rkm`` accepts ngspice values such as ``2k7``. Without ``ngbehavior=lt`` in its ``.spiceinit``,
ngspice reads that value as 2k, so the voltages are wrong; the script prints a line for each value.

The input file is not changed. The run files go beside it, so that relative includes resolve, and
are removed afterwards. The solver is ``NGSPICE_EXE``, ``LTSPICE_EXE`` or ``XYCE_EXE``; ngspice
and Xyce are also looked up on ``PATH``. Each runs in batch mode with its own command line and
writes an ASCII raw file, which the script reads.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from netlistmod import (
    AcDirective,
    DcDirective,
    DiagnosticCode,
    Dialect,
    Net,
    Netlist,
    OpaqueBlock,
    OpDirective,
    SpiceNetlistError,
    StepDirective,
    TranDirective,
    UnknownDirective,
)

TEXT = "divider\nV1 in 0 DC 3\nR1 in out 1k\nR2 out 0 1k\n.op\n.end\n"
DEFAULT_EDIT = ("R2", "3k")
DEFAULT_PROBE = "out"
# Analyses the library keeps as untyped text, so they are recognised by name.
UNTYPED_ANALYSES = {
    *(".disto", ".four", ".net", ".noise", ".pss", ".pz", ".sens", ".sp", ".tf"),
    # Xyce's (decision 0028): ``.fft`` needs ``.tran``, and the others are analyses of their own.
    *(".embeddedsampling", ".fft", ".hb", ".lin", ".pce", ".sampling"),
}
# Info that can change the voltages: the solver may not read this syntax as the library does.
SHOWN_INFO = {DiagnosticCode.DIALECT_GATED_SYNTAX}
SOLVER_TIMEOUT = 60
LOG_LINES = 15


class DemoError(Exception):
    """A problem this script reports itself, outside the library's own errors."""


@dataclass(frozen=True)
class SolverCommand:
    """How one dialect's solver is found and run in batch mode."""

    variable: str
    """The environment variable that names the solver's path."""
    on_path: str | None
    """The name looked up on ``PATH`` when the variable is not set, or ``None``."""
    switches: Callable[[Path, Path], list[str]]
    """The switches before the netlist, given the raw file and the log the run writes."""
    environment: dict[str, str] = field(default_factory=dict)
    """Variables added to the environment of the run."""


# ngspice writes an ASCII raw file only when SPICE_ASCIIRAWFILE is set. LTspice writes
# <netlist>.raw and <netlist>.log beside the netlist. Xyce writes its log to stdout unless -l
# names a file.
SOLVERS = {
    Dialect.NGSPICE: SolverCommand(
        "NGSPICE_EXE",
        "ngspice",
        lambda raw, log: ["-b", "-r", str(raw), "-o", str(log)],
        {"SPICE_ASCIIRAWFILE": "1"},
    ),
    Dialect.LTSPICE: SolverCommand("LTSPICE_EXE", None, lambda raw, log: ["-b", "-ascii"]),
    Dialect.XYCE: SolverCommand(
        "XYCE_EXE", "Xyce", lambda raw, log: ["-r", str(raw), "-a", "-l", str(log)]
    ),
}


def with_op(netlist: Netlist) -> Netlist:
    """``netlist`` with an ``.op`` line, added if missing; refuse any other analysis."""
    for line in netlist.lines:
        item = line.item
        if isinstance(item, TranDirective | AcDirective | DcDirective | StepDirective):
            name = type(item).__name__.removesuffix("Directive").lower()
        elif isinstance(item, UnknownDirective) and item.name.lower() in UNTYPED_ANALYSES:
            name = item.name.lower().removeprefix(".")
        elif isinstance(item, OpaqueBlock):
            # Its contents are not read, so it may hold an analysis.
            name = f"{item.kind} block"
        else:
            continue
        raise DemoError(f"line {line.first_line}: this script runs only .op, and found .{name}")
    if any(isinstance(line.item, OpDirective) for line in netlist.lines):
        return netlist
    return netlist.directives.add(".op")


def versions(netlist: Netlist, edit: tuple[str, str] | None) -> list[tuple[str, Netlist]]:
    """The netlists to run, each with a label: as written, then with ``edit`` made."""
    before = with_op(netlist)
    if edit is None:
        return [("as written", before)]
    reference, value = edit
    # A new netlist, re-parsed and checked against the topology of the original.
    after = before.set_value(reference, value)
    element = before.element(reference)
    old = getattr(element, "value", None) or getattr(element, "dc", None)
    old_label = f"{reference}={old.text}" if old is not None else f"{reference} as written"
    return [(old_label, before), (f"{reference}={value}", after)]


def find_net(netlist: Netlist, probe: str) -> Net:
    """The top-level net with this name, in any spelling or case."""
    for net in netlist.nets():
        if probe.casefold() in {net.name, *(name.casefold() for name in net.spellings)}:
            return net
    names = ", ".join(sorted(net.spellings[0] for net in netlist.nets()))
    raise DemoError(f"no net {probe!r} at the top level; the nets are: {names}")


def find_solver(dialect: Dialect) -> str | None:
    """The solver's path from the environment or ``PATH``, or ``None``."""
    solver = SOLVERS[dialect]
    found = os.environ.get(solver.variable)
    if not found and solver.on_path is not None:
        found = shutil.which(solver.on_path)
    return found or None


def simulate(solver: str, dialect: Dialect, netlist: Path) -> Path:
    """Run ``netlist`` in batch mode and return its ASCII raw file."""
    raw = netlist.with_suffix(".raw")
    log = netlist.with_suffix(".log")
    command = SOLVERS[dialect]
    try:
        result = subprocess.run(
            [solver, *command.switches(raw, log), str(netlist)],
            check=False,
            capture_output=True,
            cwd=netlist.parent,
            env={**os.environ, **command.environment},
            timeout=SOLVER_TIMEOUT,
        )
    except subprocess.TimeoutExpired as error:
        raise DemoError(f"the solver did not finish in {SOLVER_TIMEOUT} s") from error
    if result.returncode != 0 or not raw.exists():
        raise DemoError(f"the solver failed (exit {result.returncode}):\n{_log_tail(log)}")
    return raw


def _log_tail(log: Path) -> str:
    """The end of a solver log, which may be UTF-16 (LTspice) or a single-byte encoding."""
    if not log.exists():
        return "(no log file)"
    text = log.read_bytes().decode("latin-1").replace("\0", "")
    return "\n".join([line for line in text.splitlines() if line.strip()][-LOG_LINES:])


def net_voltage(raw: Path, net: Net) -> float:
    """The voltage of ``net`` from an ASCII raw file with one point.

    ngspice may name the variable just ``out`` rather than ``v(out)``, and Xyce names it ``OUT``
    after a first variable ``sweep`` (it writes ``.op`` as a one-point DC sweep). Ground has no
    variable.
    """
    if net.name == "0":
        return 0.0
    lines = raw.read_bytes().decode("latin-1").splitlines()
    first_variable = lines.index("Variables:") + 1
    values_at = lines.index("Values:")
    names = [line.split()[1].lower() for line in lines[first_variable:values_at]]
    # The first value shares its line with the point number.
    values = [lines[values_at + 1].split()[-1], *lines[values_at + 2 :]]
    for name, value in zip(names, values, strict=False):
        if name in {f"v({net.name})", net.name}:
            return float(value.strip())
    raise DemoError(f"no voltage for {net.name!r} among {names}")


def run(
    solver: str,
    dialect: Dialect,
    runs: list[tuple[str, Netlist]],
    net: Net,
    probe: str,
    folder: Path,
) -> None:
    """Save and simulate each version in ``folder``, print the voltage, and remove the run files."""
    prefix = f"_edit_and_simulate_{uuid4().hex[:8]}_"
    try:
        for number, (label, version) in enumerate(runs):
            saved = folder / f"{prefix}{number}.cir"
            version.save(saved)
            voltage = net_voltage(simulate(solver, dialect, saved), net)
            print(f"{label}: v({probe}) = {voltage:.4f} V")
    finally:
        for leftover in folder.glob(f"{prefix}*"):
            leftover.unlink()


def main(
    dialect: Dialect,
    path: Path | None = None,
    edit: tuple[str, str] | None = None,
    probe: str | None = None,
    *,
    rkm: bool = False,
) -> int:
    """Print the voltage at ``probe`` before and after ``edit``; 1 if anything fails."""
    if path is None:
        edit, probe = edit or DEFAULT_EDIT, probe or DEFAULT_PROBE
    if probe is None:
        print("error: a netlist needs --probe", file=sys.stderr)
        return 1
    try:
        if path is None:
            netlist = Netlist.from_text(TEXT, dialect=dialect)
        else:
            netlist = Netlist.load(path, dialect=dialect, rkm=rkm)
        for diagnostic in netlist.diagnostics:
            if diagnostic.severity != "info" or diagnostic.code in SHOWN_INFO:
                print(
                    f"{diagnostic.line}:{diagnostic.column} {diagnostic.severity} "
                    f"{diagnostic.code.value}: {diagnostic.message}",
                    file=sys.stderr,
                )
        net = find_net(netlist, probe)
        runs = versions(netlist, edit)
        solver = find_solver(dialect)
        if solver is None:
            raise DemoError(f"{dialect.value}: no solver found; set {SOLVERS[dialect].variable}")
        if path is not None:
            run(solver, dialect, runs, net, probe, path.resolve().parent)
        else:
            with TemporaryDirectory() as name:
                run(solver, dialect, runs, net, probe, Path(name))
    except (SpiceNetlistError, DemoError, OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


def _edit_value(text: str) -> tuple[str, str]:
    """``reference,new_value`` as a pair."""
    reference, _, value = text.partition(",")
    if not reference.strip() or not value.strip():
        raise argparse.ArgumentTypeError(f"expected <reference>,<new_value>, not {text!r}")
    return reference.strip(), value.strip()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("netlist", nargs="?", type=Path, help="default: a built-in divider")
    parser.add_argument(
        "--dialect", choices=[d.value for d in Dialect], default=Dialect.NGSPICE.value
    )
    parser.add_argument(
        "--edit-value", type=_edit_value, metavar="REFERENCE,VALUE", help="the value to change"
    )
    parser.add_argument("--probe", metavar="NET", help="the net whose voltage is printed")
    parser.add_argument("--rkm", action="store_true", help="accept ngspice RKM values such as 2k7")
    args = parser.parse_args()
    sys.exit(main(Dialect(args.dialect), args.netlist, args.edit_value, args.probe, rkm=args.rkm))
