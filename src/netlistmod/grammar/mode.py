"""How a source is read: one value that every parse and re-parse of a netlist carries."""

from __future__ import annotations

from dataclasses import dataclass

from netlistmod.dialects import Dialect


@dataclass(frozen=True, slots=True)
class ReadMode:
    """The dialect, whether RKM values are read, and whether only the strict grammar is used."""

    dialect: Dialect
    rkm: bool = False
    strict: bool = True
