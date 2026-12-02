"""The xyce ``.MODEL``, Y-device and U parameters whose value need not be a number (decision 0033
items 8 and 9, decision 0034 item 4).

The table is data (``xyce-values.json``; the maintainer at X-M6 G1): a model type, a Y device's type
or the letter U, folded, maps to the manual's table that lists its parameters and to the kind of
each parameter it lists. The kind ``logical`` takes ``TRUE`` or ``FALSE`` in any case, read as a
name, or a number, a braced or a quoted expression; ``path`` takes a file's path, bare without
blanks or in double quotes, kept as text and never read. Every other parameter takes a number, a
braced or a quoted expression (on an instance line also a bare one, decision X-D5). The parser reads
a word or a string as a ``.MODEL`` value by it (XY-MOD-002), and the logical values of a Y device
(XY-YDL-001) and of a U (XY-DIG-001). Internal to the package until X-M8 (xyce-plan.md section 8.2).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from importlib.resources import files
from typing import Any, Literal

_VALUES = "xyce-values.json"
_KINDS = ("logical", "path")
_SECTIONS = ("models", "devices")

Kind = Literal["logical", "path"]


@dataclass(frozen=True, slots=True)
class ModelValues:
    """The parameters of one model or device type that are not numbers: ``kinds`` maps each
    folded name to its kind; ``reference`` is the manual's table that lists them."""

    reference: str
    kinds: dict[str, Kind]


@lru_cache(maxsize=1)
def _table() -> dict[str, dict[str, ModelValues]]:
    resource = files("netlistmod.model") / _VALUES
    return _read(json.loads(resource.read_text(encoding="utf-8")))


def _read(parsed: dict[str, Any]) -> dict[str, dict[str, ModelValues]]:
    """The tables of a parsed ``xyce-values.json``, by section (``models``, ``devices``);
    ``ValueError`` if it does not have the shape the module docstring gives."""
    if not isinstance(parsed.get("models"), dict):
        raise ValueError(f"{_VALUES} must map model types under `models`")
    tables: dict[str, dict[str, ModelValues]] = {}
    for section in _SECTIONS:
        entries = parsed.get(section, {})
        if not isinstance(entries, dict):
            raise ValueError(f"{_VALUES} must map types under `{section}`")
        tables[section] = {name.lower(): _entry(name, entry) for name, entry in entries.items()}
    return tables


def _entry(name: str, entry: Any) -> ModelValues:
    if not isinstance(entry, dict) or not isinstance(entry.get("reference"), str):
        raise ValueError(f"{_VALUES}: `{name}` must give its manual `reference`")
    kinds: dict[str, Kind] = {}
    for kind, names in entry.items():
        if kind == "reference":
            continue
        if kind not in _KINDS or not isinstance(names, list):
            raise ValueError(f"{_VALUES}: `{name}`: a kind is one of {_KINDS}")
        for parameter in names:
            kinds[str(parameter).lower()] = "logical" if kind == "logical" else "path"
    return ModelValues(entry["reference"], kinds)


def model_values(model_type: str) -> ModelValues | None:
    """The parameters of ``model_type`` (as written) that are not numbers; ``None`` if it has
    none."""
    return _table()["models"].get(model_type.lower())


def device_values(device_type: str) -> ModelValues | None:
    """The instance parameters of the Y device type ``device_type`` (as written, ``YDELAY``), or of
    ``U``, that are not numbers; ``None`` if it has none."""
    return _table()["devices"].get(device_type.lower())


# The words a logical parameter takes, folded (decision 0033 item 8).
LOGICAL_WORDS = frozenset({"true", "false"})


def logical_refusal(word: str, name: str, reference: str, *, reads_names: bool = False) -> str:
    """Why the word ``word`` (as written) is refused as the value of the logical parameter
    ``name`` (as written), whose manual table is ``reference``: Xyce 7.10 stops on every word but
    ``TRUE`` and ``FALSE``, ``T`` and ``F`` among them (decision 0033 item 8). On a ``.MODEL``
    line and in a U's ``IC=`` (``reads_names``) it reads a `.param` name too, which the library
    refuses (X-M6 R1; X-M7 B2)."""
    if word.lower() in ("t", "f"):
        why = (
            "Xyce stops on `T` and `F`, although its manual writes the logical values as T/F "
            f"(Xyce reference manual {reference})"
        )
    elif reads_names:
        why = (
            "a logical value is `TRUE` or `FALSE`, in any case, or a number; Xyce reads a "
            f"parameter name there (write `{{{word}}}` for one) and stops on any other word "
            f"(Xyce reference manual {reference})"
        )
    else:
        why = (
            "a logical value is `TRUE` or `FALSE`, in any case, or a number, and Xyce stops on "
            f"any other word (Xyce reference manual {reference})"
        )
    return f"`{word}` for `{name}=`: {why}; write `TRUE` or `FALSE`, or `1` or `0`"
