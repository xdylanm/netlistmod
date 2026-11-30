"""Rules for the xyce Y devices: the designator `Y<type>!<name>` (decision 0033 items 2 and 3,
decision X-D4).

A Y line writes its type and its name as two fields; everywhere else Xyce names the device
`Y<type>!<name>`, so the designator joins the two as written (`YDELAY d1` is `"YDELAY!d1"`) and its
span runs from the type's first character to the name's last: its slice is the two fields as
written, with the gap between them (decision 0033 item 2). The device rules build their element
with :meth:`YDeviceRules._y_element`, which also keeps the comments of that gap.
"""

from __future__ import annotations

from typing import Any, NoReturn

from lark import Token

from netlistmod.grammar.loader import device_matrix
from netlistmod.model._rules_elements import ElementsRules
from netlistmod.model._tree import _Element, _Field


def y_designator(kind: Token, name: Token) -> Token:
    """The designator of a Y line: its type and its name as written, joined by `!`, as one token
    whose positions run from the type's first character to the name's last."""
    return Token(
        "Y_DESIGNATOR",
        f"{kind}!{name}",
        start_pos=kind.start_pos,
        line=kind.line,
        column=kind.column,
        end_line=name.end_line,
        end_column=name.end_column,
        end_pos=name.end_pos,
    )


class YDeviceRules(ElementsRules):
    """Rules for the Y line's designator, and the Y devices X-M6 B4 reads."""

    def y_name(self, children: list[Any]) -> _Field:
        return self._field(children, lambda token: token)

    def y_rest(self, children: list[Any]) -> None:
        return None

    def _y_element(self, children: list[Any]) -> _Element:
        """The element of a Y line, whose first two children are its type and its ``y_name``: the
        designator is joined, and the comments of the gap between them come first."""
        kind, name = children[0], children[1]
        assert isinstance(kind, Token) and isinstance(name, _Field)
        assert isinstance(name.node, Token)
        element = _Element([y_designator(kind, name.node), *children[2:]])
        element.comments = (*name.comments, *element.comments)
        return element

    def y_planned(self, children: list[Any]) -> NoReturn:
        # Until X-M6 B4 reads the five devices, each is refused by its type's entry in
        # xyce-devices.json (decision 0033 item 3).
        element = self._y_element(children)
        kind = str(children[0]).upper()
        entry = device_matrix(self._dialect)[kind]
        raise self._unsupported(
            element.designator,
            f"{kind} device `{element.designator}`, not yet supported on "
            f"{self._dialect.display_name} (planned for {entry['milestone']})",
        )
