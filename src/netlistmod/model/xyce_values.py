"""The xyce ``.MODEL`` parameters whose value need not be a number (decision 0033 item 8).

The table is data (``xyce-values.json``; the maintainer at X-M6 G1): a model type, folded, maps to
the manual's table that lists its parameters and to the kind of each parameter it lists. The kind
``logical`` takes ``TRUE`` or ``FALSE`` in any case, read as a name, or a number, a braced or a
quoted expression; every other parameter takes a number, a braced or a quoted expression. The
parser reads a word as a ``.MODEL`` value by it (XY-MOD-002). Internal to the package until X-M8
(xyce-plan.md section 8.2).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from importlib.resources import files
from typing import Any, Literal

_VALUES = "xyce-values.json"
_KINDS = ("logical",)

Kind = Literal["logical"]


@dataclass(frozen=True, slots=True)
class ModelValues:
    """The parameters of one model type that are not numbers: ``kinds`` maps each folded name to
    its kind; ``reference`` is the manual's table that lists them."""

    reference: str
    kinds: dict[str, Kind]


@lru_cache(maxsize=1)
def _table() -> dict[str, ModelValues]:
    resource = files("netlistmod.model") / _VALUES
    return _read(json.loads(resource.read_text(encoding="utf-8")))


def _read(parsed: dict[str, Any]) -> dict[str, ModelValues]:
    """The table of a parsed ``xyce-values.json``; ``ValueError`` if it does not have the shape
    the module docstring gives."""
    models = parsed.get("models")
    if not isinstance(models, dict):
        raise ValueError(f"{_VALUES} must map model types under `models`")
    table: dict[str, ModelValues] = {}
    for model_type, entry in models.items():
        if not isinstance(entry, dict) or not isinstance(entry.get("reference"), str):
            raise ValueError(f"{_VALUES}: `{model_type}` must give its manual `reference`")
        kinds: dict[str, Kind] = {}
        for kind, names in entry.items():
            if kind == "reference":
                continue
            if kind != "logical" or not isinstance(names, list):
                raise ValueError(f"{_VALUES}: `{model_type}`: a kind is one of {_KINDS}")
            for name in names:
                kinds[str(name).lower()] = "logical"
        table[model_type.lower()] = ModelValues(entry["reference"], kinds)
    return table


def model_values(model_type: str) -> ModelValues | None:
    """The parameters of ``model_type`` (as written) that are not numbers; ``None`` if it has
    none."""
    return _table().get(model_type.lower())
