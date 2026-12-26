"""A title that starts with a dot-command (NG-TTL-002, LT-TTL-002, XY-TTL-002; decision 0043).

Line 1 of a netlist is still the title; its `command_span` lets the document layer say that the
file may be a library.
"""

from __future__ import annotations

import re

import pytest

from netlistmod import Dialect, SourceText, Title, parse
from netlistmod.grammar.loader import build_parser

_NGSPICE = (
    "sndparam sndprint control csparam include incpslt measure nodeset options elseif global "
    "option subckt disto endif model noise param print probe width else endc endl ends four "
    "func meas plot save sens temp tran end inc lib pss ac dc ic if op pz sp tf"
)
_LTSPICE = (
    "endmachine loadstate savestate backanno savebias include machine measure nodeset options "
    "global option subckt model noise param endl ends four func meas save step temp tran wave "
    "end fra inc lib net opt ac dc ic op tf"
)
_XYCE = (
    "embeddedsampling global_param preprocess sampling enddata include measure nodeset options "
    "dcvolt global option result subckt model noise param print data endl ends four func incl "
    "meas save sens step tran end fft inc lib lin pce ac dc hb ic op"
)
_COMMANDS = {
    Dialect.NGSPICE: _NGSPICE.split(),
    Dialect.LTSPICE: _LTSPICE.split(),
    Dialect.XYCE: _XYCE.split(),
}
# What may stand after the command on line 1. The netlist below ends line 1.
_AFTER = ["", "  ", "\t", " D1 D(Is=1e-14)", " a ; c", ";c", "\r x"]


def _title(text: str, dialect: Dialect) -> Title:
    item = parse(SourceText(text), dialect).items[0]
    assert isinstance(item, Title)
    return item


@pytest.mark.parametrize("newline", ["\n", "\r\n"], ids=["lf", "crlf"])
@pytest.mark.parametrize(
    ("command", "dialect"),
    [
        pytest.param(command, dialect, id=f"{dialect.value}-{command}")
        for dialect, commands in _COMMANDS.items()
        for command in commands
    ],
)
def test_a_command_on_line_1_is_a_title_with_a_command_span(
    command: str, dialect: Dialect, newline: str
) -> None:
    for after in _AFTER:
        line = f".{command}{after}"
        title = _title(f"{line}{newline}.end{newline}", dialect)
        assert (title.text, title.explicit) == (line, False), repr(after)
        assert title.command_span is not None, repr(after)
        assert title.command_span.start == 0
        assert title.command_span.end == len(command) + 1, repr(after)
    # The name is read without regard to case, and may be indented.
    indented = _title(f"  .{command.upper()} x{newline}.end{newline}", dialect)
    assert indented.command_span is not None
    assert (indented.command_span.start, indented.command_span.end) == (2, len(command) + 3)


@pytest.mark.parametrize(
    "line",
    [".title x", ".TITLE", ".foo", ".models", ".5 V supply", "* .model", "V1 .model", "x .end"],
)
@pytest.mark.parametrize("dialect", list(Dialect), ids=lambda dialect: dialect.value)
def test_another_line_1_has_no_command_span(line: str, dialect: Dialect) -> None:
    assert _title(f"{line}\n.end\n", dialect).command_span is None


def test_a_dot_after_the_name_is_part_of_a_xyce_word() -> None:
    assert _title(".model.x\n.end\n", Dialect.XYCE).command_span is None


def _terminal_commands(dialect: Dialect) -> set[str]:
    """The dot-commands that the terminals of a dialect's strict parser name."""
    found: set[str] = set()
    for terminal in build_parser(dialect).terminals:
        if terminal.name in ("TITLE_COMMAND", "TITLE_KW"):
            continue
        pattern = terminal.pattern.to_regexp().replace("(?i:", "(?:").lower()
        for match in re.finditer(r"\\\.(?:\(\?:([a-z_|]+)\)|([a-z_]+))", pattern):
            found.update((match[1] or match[2]).split("|"))
    return found


@pytest.mark.parametrize("dialect", [Dialect.LTSPICE, Dialect.XYCE], ids=["ltspice", "xyce"])
def test_every_command_of_the_overlay_is_in_its_list(dialect: Dialect) -> None:
    assert _terminal_commands(dialect) == set(_COMMANDS[dialect])
