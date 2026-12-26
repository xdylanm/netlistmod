"""A netlist without `.end`, read with ``strict=False`` (NG-NST-001, LT-NST-001, XY-NST-001).

The last lines are those every solver runs the same with and without `.end` (the probes of the
non-strict solver tests); each is read with and without its line end.
"""

from __future__ import annotations

import re
from pathlib import Path
from random import Random

import pytest

from netlistmod import Dialect, ParseError, SourceText, UnsupportedConstruct, parse
from netlistmod.model.nodes import BlankLine, End, ParseResult, TopLevelItem

_DIALECTS = [Dialect.NGSPICE, Dialect.LTSPICE, Dialect.XYCE]
CORPUS = Path(__file__).parents[1] / "corpus"

# The last lines, after the title. A case is (id, body, dialects).
_ALL = tuple(_DIALECTS)
_BOTH = (Dialect.NGSPICE, Dialect.LTSPICE)
_HEAD = "V1 a 0 2\nR1 a b 1k\n"
_CASES: list[tuple[str, str, tuple[Dialect, ...]]] = [
    ("title only", "", _ALL),
    ("element", "R1 a 0 1k", _ALL),
    ("op", _HEAD + ".op", _ALL),
    ("model", _HEAD + "D1 b 0 dm\n.model dm D(is=1e-14)", _ALL),
    ("param", _HEAD + ".param r=1k", _ALL),
    ("ends", "X1 a b s\n.subckt s p q\nR1 p q 1k\n.ends", _ALL),
    ("ends with a name", "X1 a b s\n.subckt s p q\nR1 p q 1k\n.ends s", _ALL),
    ("trailing comment", "R1 a 0 1k ; c", _ALL),
    ("comment line", "R1 a 0 1k\n* last", _ALL),
    ("only blanks", "R1 a 0 1k\n  ", _ALL),
    ("open plus", "R1 a 0 1k\n+", _ALL),
    ("plus line", "R1 a 0\n+ 1k", _ALL),
    ("function", "V1 a 0 SIN 0 1 1k", _BOTH),
    ("control block", _HEAD + ".control\nrun\n.endc", (Dialect.NGSPICE,)),
    ("tran", _HEAD + ".tran 1u 1m", _ALL),
    ("ac", _HEAD + ".ac dec 5 1 1k", (Dialect.LTSPICE,)),
    ("dc", _HEAD + ".dc V1 0 1 0.1", (Dialect.LTSPICE,)),
    ("options", _HEAD + ".options reltol=1e-3", (Dialect.LTSPICE,)),
    ("meas", _HEAD + ".meas tran x max v(a)", (Dialect.LTSPICE,)),
    ("step", _HEAD + ".step param r 1 2 1", (Dialect.LTSPICE,)),
    ("save", _HEAD + ".save v(a)", (Dialect.LTSPICE,)),
    ("temp", _HEAD + ".temp 27", (Dialect.LTSPICE,)),
    ("ic", _HEAD + ".ic v(a)=1", (Dialect.LTSPICE,)),
]


def _text(body: str) -> str:
    return "t\n" + body if body else "t"


def _items(items: tuple[TopLevelItem, ...], length: int) -> str:
    """The items but the `.end`, with every span cut at ``length``."""
    found = repr(tuple(item for item in items if not isinstance(item, End)))
    return re.sub(r"end=(\d+)", lambda match: f"end={min(int(match[1]), length)}", found)


def _spans_end(result: ParseResult) -> int:
    return max(int(end) for end in re.findall(r"end=(\d+)", repr(result.items)))


@pytest.mark.parametrize("newline", ["\n", "\r\n"], ids=["lf", "crlf"])
@pytest.mark.parametrize(
    ("body", "dialect"),
    [
        pytest.param(body, dialect, id=f"{dialect.value}-{name}")
        for name, body, dialects in _CASES
        for dialect in dialects
    ],
)
def test_a_netlist_without_end_is_read(body: str, dialect: Dialect, newline: str) -> None:
    open_text = _text(body).replace("\n", newline)
    for text in (open_text, open_text + newline):
        result = parse(SourceText(text), dialect, strict=False)
        whole = parse(SourceText(open_text + newline + ".end" + newline), dialect, strict=False)
        assert not any(isinstance(item, End) for item in result.items)
        wanted = whole.items
        length = len(text)
        if text.endswith(" "):
            # Blanks at the end of a text with no line end after them are no line of their own:
            # they belong to the item before, as after `.end` in strict mode.
            wanted = tuple(item for item in wanted if not isinstance(item, BlankLine))
            assert result.items[-1].span.end == len(text)
            length = len(text.rstrip(" "))
        assert _items(result.items, length) == _items(wanted, length)
        assert _spans_end(result) <= len(text)
        with pytest.raises(ParseError):
            parse(SourceText(text), dialect)


_REFUSED: list[tuple[str, str, tuple[Dialect, ...]]] = [
    ("empty", "", _ALL),
    ("unfinished line", "t\nR1 a 0", _ALL),
    ("unfinished line with a line end", "t\nR1 a 0\n", _ALL),
    ("open subcircuit", "t\n.subckt s a\nR1 a 0 1", _ALL),
    ("open control block", "t\n.control\nrun", (Dialect.NGSPICE,)),
    ("text after end", "t\n.end\nR1 a 0 1k", _ALL),
    ("text after end with a line end", "t\n.end\nR1 a 0 1k\n", _ALL),
]


@pytest.mark.parametrize(
    ("text", "dialect"),
    [
        pytest.param(text, dialect, id=f"{dialect.value}-{name}")
        for name, text, dialects in _REFUSED
        for dialect in dialects
    ],
)
def test_more_than_a_missing_end_stays_refused(text: str, dialect: Dialect) -> None:
    with pytest.raises((ParseError, UnsupportedConstruct)):
        parse(SourceText(text), dialect, strict=False)


@pytest.mark.parametrize("dialect", _DIALECTS)
@pytest.mark.parametrize("ending", ["\n", ""], ids=["lf", "eof"])
def test_end_with_text_after_it_reads_as_in_strict_mode(dialect: Dialect, ending: str) -> None:
    text = "t\n.end junk" + ending
    try:
        parse(SourceText("t\n.end junk\n"), dialect)
    except ParseError:
        with pytest.raises(ParseError):
            parse(SourceText(text), dialect, strict=False)
    else:
        parse(SourceText(text), dialect, strict=False)


# A terminal that looks ahead for a line end must see the end of the text as one.
_AT_THE_END = [
    "B1 a 0 V={1+",
    ".print dc v(a)\\\\",
    ".lib extras\\\\",
    "B1 a 0 V=1\\\\",
]


@pytest.mark.parametrize("line", _AT_THE_END)
def test_the_end_of_the_text_counts_as_a_line_end(line: str) -> None:
    for text in (f"t\n{line}", f"t\n{line}\n", f"t\n{line}\r\n"):
        with pytest.raises(ParseError):
            parse(SourceText(text), Dialect.NGSPICE, strict=False)


def _corpus_statements(dialect: Dialect) -> list[str]:
    """Each distinct statement of the dialect's corpus, with its `+` lines."""
    found: set[str] = set()
    for path in (CORPUS / dialect.value).rglob("*"):
        if path.suffix.lower() not in (".cir", ".net"):
            continue
        lines = SourceText.read(path).text.replace("\r\n", "\n").split("\n")[1:]
        for index, line in enumerate(lines):
            if line.lstrip().startswith("+"):
                continue
            end = index + 1
            while end < len(lines) and lines[end].lstrip().startswith("+"):
                end += 1
            found.add("\n".join(lines[index:end]))
    return sorted(found)


def _outcome(text: str, dialect: Dialect) -> str | None:
    """The items, without blank lines and with spans cut at the last character that is not a
    blank or a line end, or ``None`` if the text is refused."""
    try:
        result = parse(SourceText(text), dialect, strict=False)
    except (ParseError, UnsupportedConstruct):
        return None
    items = tuple(item for item in result.items if not isinstance(item, BlankLine))
    return _items(items, len(text.rstrip(" \t\r\n"))).replace("\\r", "").replace("\\n", "")


@pytest.mark.parametrize("dialect", _DIALECTS)
def test_a_last_line_reads_the_same_with_and_without_its_line_end(dialect: Dialect) -> None:
    random = Random(23)
    statements = _corpus_statements(dialect)
    assert len(statements) > 100
    tails = ("", "\\", "\\\\", " \\\\", " ,", " {", " '", " ; c", "\n+", "\n+ {1+")
    lines = [
        cut + random.choice(tails)
        for line in random.sample(statements, min(len(statements), 400))
        for cut in (line, line[: random.randint(1, max(1, len(line)))])
    ]
    different = []
    for line in lines:
        text = "t\n" + line
        if text.endswith("\r"):
            continue
        outcomes = {_outcome(end, dialect) for end in (text, text + "\n", text + "\r\n")}
        if len(outcomes) != 1:
            different.append(text)
    assert different == []


def test_the_widened_terminals_are_the_overlays_own_otherwise() -> None:
    """The fragment repeats three terminals of the ngspice overlay: only the lookahead for a
    line end differs, so a change to one of them must reach its copy."""
    grammar = Path(__file__).parents[2] / "src" / "netlistmod" / "grammar"

    def terminal(file: str, name: str) -> str:
        lines = (grammar / file).read_text(encoding="utf-8").splitlines()
        (line,) = [one for one in lines if one.removeprefix("%override ").startswith(name)]
        return line.removeprefix("%override ")

    widened = {
        "TEXT.2:": (r"\\(?!\\\r?\n)", r"\\(?!\\(?:\r?\n|$))"),
        "B_PIECE.4:": (r"\\(?!\\\r?\n)", r"\\(?!\\(?:\r?\n|$))"),
        "OPEN_FORMULA.5:": (r"(?=\r?\n)", r"(?![^\r\n]|\r[^\n])"),
    }
    for name, (strict, relaxed) in widened.items():
        expected = terminal("ngspice.lark", name).replace(strict, relaxed)
        assert terminal("ngspice-relaxed.lark", name) == expected
