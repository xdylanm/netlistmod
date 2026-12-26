"""Whether a field's text reads as a number: the shared test of decision 0024 item 7, used by the
element rules (a number is never a model), the document layer (an xyce `.model` named as a number)
and the edit layer. Internal to the package."""

from __future__ import annotations

_DIGITS = frozenset("0123456789")
_LETTERS = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZµ")
# ngspice's scale factors (manual §2.1.3.3), lower case.
_SCALE_FACTORS = frozenset({"", "t", "g", "meg", "k", "mil", "m", "u", "n", "p", "f", "a"})


def _is_letter(char: str) -> bool:
    """Whether ``char`` is a letter of LTspice's NUMBER and FIELD_NUMBER (``[^\\W\\d_]``)."""
    return char.isalnum() and not char.isdecimal()


def reads_as_number(text: str, *, any_letter: bool = False) -> bool:
    """Whether ``text`` is core.lark's FIELD_NUMBER: a number, then letters only (``2``, ``1k``).

    With ``any_letter``, the letters are any Unicode letter, as in LTspice's NUMBER (``1μ``,
    ``2Ω``): a field written so is a number in the model's place on either dialect, never a
    model name (M18 A1-4).
    """
    end = _number_end(text)
    return end is not None and all(
        char in _LETTERS or (any_letter and _is_letter(char)) for char in text[end:]
    )


def is_scaled_number(text: str) -> bool:
    """Whether ``text`` is a number with at most a scale factor after it (``2``, ``1k``, ``2meg``,
    ``1e3``), and no other letter: ngspice 47 reads it as a value after an R's value, but
    ``4093B`` and ``1kohm`` as a model there (#48)."""
    end = _number_end(text)
    return end is not None and text[end:].lower() in _SCALE_FACTORS


def _number_end(text: str) -> int | None:
    """Where the sign, mantissa and exponent of ``text`` end, or ``None`` without a digit."""
    i = 1 if text[:1] in ("+", "-") else 0
    start = i
    while i < len(text) and text[i] in _DIGITS:
        i += 1
    digits = i - start
    if i < len(text) and text[i] == ".":
        i += 1
        while i < len(text) and text[i] in _DIGITS:
            i += 1
            digits += 1
    if digits == 0:
        return None
    if i < len(text) and text[i] in "eE":
        j = i + 1 + (text[i + 1 : i + 2] in ("+", "-"))
        if j < len(text) and text[j] in _DIGITS:
            i = j
            while i < len(text) and text[i] in _DIGITS:
                i += 1
    return i


_MAGNITUDES = {
    "t": 1e12,
    "g": 1e9,
    "k": 1e3,
    "m": 1e-3,
    "u": 1e-6,
    "µ": 1e-6,
    "n": 1e-9,
    "p": 1e-12,
    "f": 1e-15,
}


def scaled_value(text: str) -> float | None:
    """The value of a number with a scale factor and unit letters after it (``2k``, ``1meg``,
    ``2V``), or ``None`` without a digit."""
    end = _number_end(text)
    if end is None:
        return None
    suffix = text[end:].lower()
    if suffix.startswith("meg"):
        return float(text[:end]) * 1e6
    return float(text[:end]) * _MAGNITUDES.get(suffix[:1], 1.0)
