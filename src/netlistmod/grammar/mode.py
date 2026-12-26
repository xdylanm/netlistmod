"""How a source is read: one value that every parse and re-parse of a document carries."""

from __future__ import annotations

from dataclasses import dataclass

from netlistmod.dialects import Dialect


@dataclass(frozen=True, slots=True)
class ReadMode:
    """The dialect, whether RKM values are read, whether only the strict grammar is used, and
    whether the source is a library file: no title, and `.end` optional."""

    dialect: Dialect
    rkm: bool = False
    strict: bool = True
    library: bool = False

    @property
    def noun(self) -> str:
        """What messages call the source."""
        return "library" if self.library else "netlist"
