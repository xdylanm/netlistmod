"""The restricted public edit API (architecture §7.2, decision 0007).

:class:`Netlist` extends the read-only :class:`netlistmod.document.document.Netlist` with the edit
operations. Editing is immutable and eager: each operation builds a plan against the current
text, applies and verifies it (:mod:`netlistmod.edit.verify`) and returns a **new** netlist;
the old one is unchanged. :meth:`Netlist.batch` collects several operations into one plan with
one verification. Topology has no setter (P4); the forbidden operations of §7.3 have no API.
"""

from __future__ import annotations

import os
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from types import MappingProxyType, TracebackType
from typing import Any, Generic, Literal, Self

from typing_extensions import TypeVar

from netlistmod.dialects import Dialect
from netlistmod.document import Line, ScopePath, TopologySignature, TopologyView
from netlistmod.document.document import Document
from netlistmod.document.document import Netlist as ReadOnlyNetlist
from netlistmod.document.index import Index
from netlistmod.edit import conventions, operations
from netlistmod.edit.operations import DirectiveText, UpsertTarget
from netlistmod.edit.placement import Placement
from netlistmod.edit.plan import Edit, EditPlan
from netlistmod.edit.verify import apply_plan
from netlistmod.errors import EditError
from netlistmod.model.nodes import LibSection, ParseResult
from netlistmod.model.values import ParamAssignment
from netlistmod.source import DEFAULT_FALLBACKS, SourceText

_R = TypeVar("_R")
# The document an edit returns.
_D = TypeVar("_D", bound="_Editable[Any]")


class _Operations(Generic[_R]):
    """The edit operations, shared by :class:`Netlist` (each returns a new netlist) and
    :class:`Batch` (each adds its edits to the batch and returns ``None``).

    Every element operation addresses its element by designator and definition scope. A
    non-empty ``scope`` edits the definition, and so every instance; it requires
    ``in_definition=True`` (architecture §7.4, P11).
    """

    __slots__ = ()

    def _target(self) -> Document:
        raise NotImplementedError

    def _submit(self, edits: Sequence[Edit], target: UpsertTarget | None = None) -> _R:
        raise NotImplementedError

    def set_value(
        self, designator: str, value: str, *, scope: ScopePath = (), in_definition: bool = False
    ) -> _R:
        """Set the value of an R, C or L line (adding it after the model when the line has only a
        model), replace the DC value of a V or I line, or replace the gain of an E, F, G or H
        line.

        ``value`` is written as given into exactly the value's span (for ``r=1k``, only
        ``1k``). ``EditError`` for a line without a value slot: D, Q, M, J, Z, S, W, X and B;
        K (use :meth:`set_coupling`); T, U, Y, P, ngspice N and LTspice A and ``@`` (use
        :meth:`set_param`); O and ngspice A (use :meth:`set_model_param`). Also an
        ``EditError``: a source without a DC value (use :meth:`set_dc`), and an E, F, G or H
        line written without a gain, whose message names :meth:`set_expression`,
        :meth:`set_poly_coefficients` or :meth:`set_table`. A C line written with its charge
        (``q=``, ``Q=``) takes no value either: use :meth:`set_expression`.

        On xyce an R, C or L line with only a model takes the value after the model
        (``R1 a b rmod`` → ``R1 a b rmod 2k``); a P (port) line is a source, whose DC value is
        replaced (:meth:`set_dc` adds one); and T, O, U and the Y devices have no value slot.
        """
        return self._submit(
            operations.set_value(
                self._target(), designator, value, scope=scope, in_definition=in_definition
            )
        )

    def set_formula(
        self,
        designator: str,
        text: str,
        *,
        scope: ScopePath = (),
        in_definition: bool = False,
    ) -> _R:
        """Like :meth:`set_value`, writing the value as the brace formula ``{text}``."""
        return self._submit(
            operations.set_value(
                self._target(),
                designator,
                conventions.formula(text),
                scope=scope,
                in_definition=in_definition,
                reason=f"set_formula {designator}",
            )
        )

    def set_param(
        self,
        designator: str,
        name: str,
        value: str,
        *,
        scope: ScopePath = (),
        in_definition: bool = False,
    ) -> _R:
        """Set an instance parameter of an R, C, L, D, Q, M, J or Z line, ``m=`` of an ngspice F
        or G line, a parameter of a B line (``tc1=``, ``ic=``, ``Rpar=``, ...), of an LTspice V
        or I line, or of a T, U, Y or P line (``TD=``, ``l=``, ``len=``, ngspice's ``IC=`` as a
        whole list), or add ``name=value`` after the line's last field. A T line keeps its
        spelling of the impedance: ``z0`` sets ``Zo=`` on a line that writes ``Zo=``. On LTspice a
        flag takes its value in place (``noiseless`` → ``noiseless=1``).

        ``area`` goes in the positional slot where the dialect writes one (J and Z, and an
        LTspice D or Q), unless the line already writes ``area=``. A name that is the line's
        value keyword (``r``, ``resistance``, …) sets the value when it is written that way,
        otherwise ``EditError`` (use :meth:`set_value`). E, H, S and W, and on LTspice F and G,
        take no parameter, nor does an O line (its values are in its LTRA model). On LTspice,
        ``Laplace`` on an E or G line is its form, not a parameter: ``EditError`` (use
        :meth:`set_expression` for its transfer function). Nor is ``q`` on a C line, which is its
        charge form: :meth:`set_expression` changes the charge of a line written ``q=``, and no
        operation adds one to a line with a value or a model. A repeated parameter is an
        ``EditError``; an X line takes :meth:`set_instance_param`.

        On xyce a missing area of Q, J or Z is added as ``area=v`` at the end (a written
        positional area is replaced in place), D's goes in the positional slot, and M takes none.
        The linear E, F and H, and S and W, take no parameter; G takes ``m=``. A T line takes
        only ``Z0=`` (or ``ZO=``), ``TD=``, ``F=`` and ``NL=``: to switch between ``TD=`` and
        ``F=``, set one and remove the other in one :meth:`Netlist.batch`. A P line takes ``port``
        and ``z0``. A YLIN takes no parameter (use :meth:`set_model_param`). A U's ``IC1``,
        ``IC2`` or ``IC`` is replaced, or removed by :meth:`remove_param`, as a whole.
        """
        return self._submit(
            operations.set_param(
                self._target(), designator, name, value, scope=scope, in_definition=in_definition
            ),
            operations.upsert_target(self._target(), "set_param", scope, designator, name),
        )

    def set_model(
        self,
        designator: str,
        model: str,
        *,
        scope: ScopePath = (),
        in_definition: bool = False,
        allow_external: bool | None = None,
    ) -> _R:
        """Replace the model name of an R, C, L, D, Q, M, J, Z, S, W, O, U, Y or P line, or add one
        to an R, C or L line that has none. On ngspice it goes right after the nodes, before the
        value (``C1 a b 1n`` → ``C1 a b cmod 1n``). A name that starts with a digit goes after
        the plain number of an R (``R1 a b 1k`` → ``R1 a b 1k 2N2222``), the only place ngspice
        uses it, and the result has a ``DIGIT_LEADING_MODEL`` warning.

        The model must resolve from the element's scope with a type allowed for the element
        (R → ``R``, C → ``C``, L → ``L``, D → ``D``, Q → ``NPN`` or ``PNP``, M → ``NMOS``,
        ``PMOS`` or ``VDMOS``, J → ``NJF`` or ``PJF``, Z → ``NMF`` or ``PMF`` and on LTspice
        ``NIGBT`` or ``PIGBT``, S → ``SW``, W → ``CSW``, O → ``LTRA``, U → ``URC``, Y → ``TXL``,
        P → ``CPL``), otherwise ``EditError``. A model that is not visible is an ``EditError``
        unless it is allowed, for one defined in an ``.include`` or ``.lib`` file or added later:
        ``allow_external=True`` allows it and ``False`` refuses it, and the default, ``None``,
        allows it only in a netlist read with ``strict=False``. The result has
        ``UNRESOLVED_MODEL``, a warning, or ``info`` when a searched scope has an unread source
        (decision 0040 item 7). On ngspice an L whose
        value is written ``l=1u`` takes no model, nor does a C written with its charge (``q=``).
        ngspice uses a given value over the model's geometry; see :meth:`remove_value`. LTspice
        has no R, C or L model, so there an R, C or L line is an ``EditError``.

        On xyce an added model goes right after the nodes, before the value (``R1 a b 1k`` →
        ``R1 a b rmod 1k``), and the types are Xyce's: R → ``R`` or ``RES``, C → ``C`` or ``CAP``,
        L → ``L`` or ``IND``, M → ``NMOS`` or ``PMOS`` (a VDMOS is ``LEVEL=18``), S and W →
        ``VSWITCH``, ``ISWITCH`` or ``SWITCH``, O → ``LTRA``, U → ``DIG``, YTRANSLINE →
        ``TRANSLINE``, YLIN → ``LIN`` and YMEMRISTOR → ``MEMRISTOR``. An M may name a set of
        binned models (``nch`` for ``nch.1``, ``nch.2``). YDELAY and YACC have no model.
        """
        return self._submit(
            operations.set_model(
                self._target(),
                designator,
                model,
                scope=scope,
                in_definition=in_definition,
                allow_external=allow_external,
            )
        )

    def set_expression(
        self,
        designator: str,
        text: str,
        *,
        scope: ScopePath = (),
        in_definition: bool = False,
    ) -> _R:
        """Replace the text of a line's expression, keeping its delimiters (braces, quotes or
        none) as written (decision 0016 item 7).

        It covers a B line, the expression forms of E, F, G and H (``vol=``, ``cur=``,
        ``value``), a C line's charge (``q=``, LTspice ``Q=``), an LTspice L line's ``Flux=``,
        an xyce S's ``CONTROL=``, and an R, C or L value written as a formula. The quantity
        (``V=``) and the form are not changed; trailing parameters use :meth:`set_param`.
        ``EditError`` for a line with no expression (a gain: use :meth:`set_value`; a number: use
        :meth:`set_formula`).
        """
        return self._submit(
            operations.set_expression(
                self._target(), designator, text, scope=scope, in_definition=in_definition
            ),
            operations.upsert_target(self._target(), "set_expression", scope, designator),
        )

    def set_table(
        self,
        designator: str,
        points: Sequence[Sequence[str]],
        *,
        scope: ScopePath = (),
        in_definition: bool = False,
    ) -> _R:
        """Replace the points of an ngspice ``TABLE``, ``FREQ`` or gate line, of an LTspice
        ``table=``, or of an xyce E or G ``TABLE`` (decision 0017 item 6).

        ``points`` holds one sequence of value texts for each point: two values, or three for
        FREQ (frequency, magnitude, phase). The points are written in the layout the line has,
        each in its own parentheses or one flat list, reusing the separators the line wrote, and
        their number may change (refused over a comment among the points, or over lines that
        do not each hold one point). ``EditError`` before anything is written
        for a point of the wrong width, fewer points than the form takes (two for a gate or
        ``table=``, one for ngspice TABLE and FREQ), a value that is not a number on an ngspice
        TABLE. The expression of TABLE and FREQ is
        :meth:`set_expression`; the dimension, the nodes, a gate's inputs and FREQ's format words
        are not editable.
        """
        return self._submit(
            operations.set_table(
                self._target(), designator, points, scope=scope, in_definition=in_definition
            ),
            operations.upsert_target(self._target(), "set_table", scope, designator),
        )

    def set_poly_coefficients(
        self,
        designator: str,
        values: Sequence[str],
        *,
        scope: ScopePath = (),
        in_definition: bool = False,
    ) -> _R:
        """Replace the coefficients of an E, F, G or H line written ``POLY(N)``, from the first to
        the last (decision 0017 item 6).

        The count may change, down to the fewest the dialect takes (two on ngspice, one on
        LTspice and xyce); ``m=`` stays as it is. The dimension, the control nodes and the
        controlling sources are topology and are not editable (``TopologyViolation``).
        """
        return self._submit(
            operations.set_poly_coefficients(
                self._target(), designator, values, scope=scope, in_definition=in_definition
            ),
            operations.upsert_target(self._target(), "set_poly_coefficients", scope, designator),
        )

    def set_switch_state(
        self,
        designator: str,
        state: Literal["on", "off"] | None,
        *,
        scope: ScopePath = (),
        in_definition: bool = False,
    ) -> _R:
        """Set the initial state of an S or W line to ``"on"`` or ``"off"``, or remove it with
        ``None`` (decision 0015 item 10).

        An existing state is replaced; a new one goes right after the model, and removing takes
        the gap before it too. ``EditError`` for any other line or any other state.
        """
        return self._submit(
            operations.set_switch_state(
                self._target(), designator, state, scope=scope, in_definition=in_definition
            ),
            operations.upsert_target(self._target(), "set_switch_state", scope, designator),
        )

    def remove_value(
        self, designator: str, *, scope: ScopePath = (), in_definition: bool = False
    ) -> _R:
        """Remove the value of an R, C or L line that names a model, so the model's geometry
        applies (``R1 a b 1k rmod l=20u w=1u`` → ``R1 a b  rmod l=20u w=1u``).

        Where the value comes before the model, only its text is removed and the blank before it
        stays; after the model the whole field goes (``C1 a b cmod 1n`` → ``C1 a b cmod``).
        ``EditError`` if the line
        has no value or no model (it would have neither, which the grammar forbids), and always
        on LTspice, which has no R, C or L model.
        """
        return self._submit(
            operations.remove_value(
                self._target(), designator, scope=scope, in_definition=in_definition
            )
        )

    def remove_model(
        self, designator: str, *, scope: ScopePath = (), in_definition: bool = False
    ) -> _R:
        """Remove the model name of an R, C or L line that is complete without it, one with a
        value or a charge: the inverse of :meth:`set_model` adding a model (decision 0038 item 3).
        The name goes with the separator before it (``C1 a b cmod q={1p*V(a)}`` →
        ``C1 a b q={1p*V(a)}``).

        On the ngspice charge form, which ngspice 47 runs without the model (the warning
        ``MODEL_IGNORED``), this changes nothing in the simulation. On a plain R, C or L it can:
        the model's parameters, a temperature coefficient say, no longer apply. ``l=`` and ``w=``
        stay on the line, where ngspice 47 ignores them without a model; :meth:`remove_param`
        removes them.

        ``EditError`` on a line that needs its model (D, the transistors, an R or C whose value
        the model gives, and so on) or names none, and always on LTspice, which has no R, C or L
        model.
        """
        return self._submit(
            operations.remove_model(
                self._target(), designator, scope=scope, in_definition=in_definition
            )
        )

    def remove_param(
        self,
        designator: str,
        name: str,
        *,
        scope: ScopePath = (),
        in_definition: bool = False,
    ) -> _R:
        """Remove the named parameter ``name`` of an element line (decision 0019): any line on
        which :meth:`set_param` sets one, and an X line's instance parameters. In a batch,
        removing neighbours separated by a comma can be refused; use separate calls.

        The field goes with the separator before it (``R1 a b 1k m=2 tc1=1`` gives
        ``R1 a b 1k tc1=1``). A field that starts a ``+`` line with more after it takes the
        separator after it instead; a field alone on its line takes the line break before it, so
        a comment after it moves to the line before. A list such as ``IC=`` goes whole; on a T
        line ``z0`` and ``zo`` name one parameter. ``EditError`` for a value keyword (``r=1k``:
        use :meth:`remove_value`), a positional area, a flag, a parameter the line does not
        have and an O line; no removal touches a comment. A parameter the line needs
        (a T's ``Z0=``, a U's ``l=``) is refused by the verification, which re-parses the
        result. To switch a T from ``TD=`` to ``F=``, set ``F=`` and remove ``TD=`` in one
        :meth:`Netlist.batch`.

        On an X line the first parameter goes with the separator after it when that holds a
        comma, and ``params:`` stays when its last parameter goes. On LTspice and xyce, a
        parameter the subcircuit reads without a default then has ``MISSING_INSTANCE_PARAM``.
        """
        return self._submit(
            operations.remove_param(
                self._target(), designator, name, scope=scope, in_definition=in_definition
            )
        )

    def remove_model_param(
        self,
        model: str,
        name: str,
        *,
        scope: ScopePath = (),
        in_definition: bool = False,
    ) -> _R:
        """Remove parameter ``name`` of the ``.model`` defined in ``scope`` (decision 0019).

        The field goes with the separator before it; as the first parameter inside parentheses,
        with the separator after it (``ltra(r=10 len=1)`` gives ``ltra(len=1)``), and the last
        one leaves the parentheses (``d(is=1e-14)`` gives ``d()``). A CPL matrix goes whole.
        A comma beside the parameter goes with it, and comments are kept. LTspice's flag
        ``noiseless`` is removed like a parameter.
        ``EditError`` for any other flag, a parameter the model does not have, and a CPL matrix
        with a comment inside it (over ``+`` lines), which the removal would lose; the
        separator is chosen as for :meth:`remove_param`. Model contents are not checked.
        """
        return self._submit(
            operations.remove_model_param(
                self._target(), model, name, scope=scope, in_definition=in_definition
            )
        )

    def set_dc(
        self, designator: str, value: str, *, scope: ScopePath = (), in_definition: bool = False
    ) -> _R:
        """Replace the DC value of a V or I line (on xyce also a P port), or add ``DC value`` after
        its nodes."""
        return self._submit(
            operations.set_dc(
                self._target(), designator, value, scope=scope, in_definition=in_definition
            ),
            operations.upsert_target(self._target(), "set_dc", scope, designator),
        )

    def set_ac(
        self,
        designator: str,
        magnitude: str,
        phase: str | None = None,
        *,
        scope: ScopePath = (),
        in_definition: bool = False,
    ) -> _R:
        """Set the AC magnitude (and phase, if given) of a V or I line (on xyce also a P port).

        Without an AC part, ``AC magnitude [phase]`` is added after the DC part (or the
        nodes); with one, the magnitude is replaced and the phase replaced or added.
        """
        return self._submit(
            operations.set_ac(
                self._target(),
                designator,
                magnitude,
                phase,
                scope=scope,
                in_definition=in_definition,
            ),
            operations.upsert_target(self._target(), "set_ac", scope, designator),
        )

    def set_stimulus(
        self, designator: str, text: str, *, scope: ScopePath = (), in_definition: bool = False
    ) -> _R:
        """Replace the function of a V or I line (on xyce also a P port), such as
        ``"PULSE(0 1 1u)"``, or add one after its DC and AC parts. ``set_dc`` and ``set_ac`` edit
        those parts; this leaves them as they are. ``DISTOF1`` or ``DISTOF2`` text sets that
        distortion input instead."""
        return self._submit(
            operations.set_stimulus(
                self._target(), designator, text, scope=scope, in_definition=in_definition
            ),
            operations.stimulus_target(self._target(), scope, designator, text),
        )

    def set_stimulus_arg(
        self,
        designator: str,
        key: int | str,
        value: str,
        *,
        function: str | None = None,
        scope: ScopePath = (),
        in_definition: bool = False,
    ) -> _R:
        """Set one argument of a V or I line's function (on xyce also a P port), by 0-based
        position or written name (``td``, ``Trigger``, ``chan``).

        A position one past the end appends; a further one is an ``EditError``. On xyce a name
        that is not written is added only where the function takes it by name (PWL's ``TD=`` and
        ``R=``, PAT's ``R=``); the others take their arguments by position. ``function``
        names a distortion input (``"DISTOF1"``) instead of the source function.
        """
        return self._submit(
            operations.set_stimulus_arg(
                self._target(),
                designator,
                key,
                value,
                function=function,
                scope=scope,
                in_definition=in_definition,
            ),
            operations.upsert_target(
                self._target(), "set_stimulus_arg", scope, designator, function or "", str(key)
            ),
        )

    def remove_stimulus(
        self,
        designator: str,
        *,
        function: str | None = None,
        scope: ScopePath = (),
        in_definition: bool = False,
    ) -> _R:
        """Remove the function of a V or I line (on xyce also a P port), or the distortion input
        ``function`` names. Its DC and AC parts stay."""
        return self._submit(
            operations.remove_stimulus(
                self._target(),
                designator,
                function=function,
                scope=scope,
                in_definition=in_definition,
            )
        )

    def set_coupling(
        self, designator: str, value: str, *, scope: ScopePath = (), in_definition: bool = False
    ) -> _R:
        """Replace the coupling value of a K line."""
        return self._submit(
            operations.set_coupling(
                self._target(), designator, value, scope=scope, in_definition=in_definition
            )
        )

    def set_instance_param(
        self,
        designator: str,
        name: str,
        value: str,
        *,
        scope: ScopePath = (),
        in_definition: bool = False,
    ) -> _R:
        """Set or add a parameter override on an X line, which changes one instance only
        (architecture §7.4). A string value is quoted by the caller (``'"text"'``)."""
        return self._submit(
            operations.set_instance_param(
                self._target(), designator, name, value, scope=scope, in_definition=in_definition
            ),
            operations.upsert_target(self._target(), "set_instance_param", scope, designator, name),
        )

    def set_model_param(
        self,
        model: str,
        name: str,
        value: str,
        *,
        scope: ScopePath = (),
        in_definition: bool = False,
    ) -> _R:
        """Set a parameter of the ``.model`` defined in ``scope``, or add ``name=value`` after
        its last parameter (inside the parentheses, if any).

        A CPL matrix is replaced as a whole list (``"50n 10n 50n"``). When a comment lies inside
        it (over ``+`` lines), a list of as many values replaces each value in place, so the
        comment stays, and another count is an ``EditError``.

        On xyce a parameter that takes a file's path (LIN's ``TSTONEFILE``) or a logical word
        (``TRUE`` or ``FALSE``) takes it as written; a path with a blank is passed in double quotes
        (``'"my dir/x.s2p"'``), otherwise ``EditError``.
        """
        return self._submit(
            operations.set_model_param(
                self._target(), model, name, value, scope=scope, in_definition=in_definition
            ),
            operations.upsert_target(self._target(), "set_model_param", scope, model, name),
        )

    def remove_param_statement(
        self, name: str, *, scope: ScopePath = (), in_definition: bool = False
    ) -> _R:
        """Remove the ``.param`` assignment of ``name`` in ``scope`` (on xyce also a
        ``.GLOBAL_PARAM`` one), and the whole statement when nothing else is on it (decision
        0040).

        ``EditError`` for a name the scope does not assign or assigns more than once (a
        ``.subckt`` default counts), a ``.subckt`` default (change it with ``params.set``) and
        an xyce function. Reads of the parameter that are left have ``UNRESOLVED_PARAM``. To
        remove every assignment of one statement, use separate calls. In a batch, removing
        neighbours separated by a comma can be refused; use separate calls.
        """
        return self._submit(
            operations.remove_param_statement(
                self._target(), name, scope=scope, in_definition=in_definition
            )
        )

    def add_model_statement(
        self,
        name: str,
        model_type: str,
        params: Mapping[str, str] | None = None,
        *,
        scope: ScopePath = (),
        in_definition: bool = False,
        placement: Placement | None = None,
    ) -> _R:
        """Add ``.model name model_type(p1=v1 p2=v2)`` to ``scope``, in the order of
        ``params``; ``.model name model_type`` without parameters (decision 0040).

        The line goes after the last ``.model`` of the scope, else before its ``.end`` or
        ``.ends``; ``placement`` overrides that (``BEFORE_END`` and ``AFTER_TITLE`` apply only
        to the top level). ``EditError`` for a name the scope already defines (the same name in
        an enclosing scope is allowed, and is then masked), and for a name, type, parameter
        name or value that does not re-parse as that one field. The type and the parameters are
        not validated, and flags (``pchan``) and LTspice's ``ako:`` cannot be written. In a
        :meth:`Netlist.batch`, :meth:`set_model` to the added name needs
        ``allow_external=True``.
        """
        return self._submit(
            operations.add_model_statement(
                self._target(),
                name,
                model_type,
                params,
                scope=scope,
                in_definition=in_definition,
                placement=placement,
            ),
            operations.upsert_target(self._target(), "add_model_statement", scope, name),
        )

    def remove_model_statement(
        self, name: str, *, scope: ScopePath = (), in_definition: bool = False
    ) -> _R:
        """Remove the ``.model`` that defines ``name`` in ``scope``, with its ``+`` lines and
        comments (decision 0040).

        ``EditError`` for a name the scope does not define or defines twice, and for the name
        of an xyce set of binned models (name one bin). References left behind are diagnosed,
        not refused: ``UNRESOLVED_MODEL``. To replace a model, remove it and add it in separate
        calls.
        """
        return self._submit(
            operations.remove_model_statement(
                self._target(), name, scope=scope, in_definition=in_definition
            )
        )

    def add_include(self, path: str, *, placement: Placement = Placement.AFTER_TITLE) -> _R:
        """Add ``.include "path"`` for a harness file (architecture §7.9).

        The path is written as given and never read; ngspice resolves a relative path from the
        netlist file's folder. An include with the same statement text is an ``EditError``.
        The line goes to ``placement`` (keyword-only; after the title by default).
        """
        return self._submit(
            operations.add_include(self._target(), path, placement=placement),
            operations.include_target(path),
        )


class ParamTable(Mapping[str, tuple[ParamAssignment, ...]], Generic[_R]):
    """The top-level parameters by folded name (as in the read-only netlist), plus
    :meth:`set`."""

    __slots__ = ("_operations", "_table")

    def __init__(
        self,
        table: Mapping[str, tuple[ParamAssignment, ...]],
        operations_: _Operations[_R],
    ) -> None:
        """Wrap the read-only table and the operations that submit edits."""
        self._table = table
        self._operations = operations_

    def __getitem__(self, name: str) -> tuple[ParamAssignment, ...]:
        """Every assignment of a folded name, in source order."""
        return self._table[name]

    def __iter__(self) -> Iterator[str]:
        """Iterate over the folded names."""
        return iter(self._table)

    def __len__(self) -> int:
        """Return the number of names."""
        return len(self._table)

    def set(
        self,
        name: str,
        value: str,
        *,
        scope: ScopePath = (),
        in_definition: bool = False,
        placement: Placement | None = None,
    ) -> _R:
        """Set a parameter: replace the value of its effective (last) assignment in ``scope``,
        or add ``.param name=value`` (decision 0007 item 7). On xyce the effective
        assignment is the first, as Xyce 7.10 uses it.

        A new line goes to ``placement``: by default after the last ``.param`` of the scope
        (after the title, or at the start of a definition's body, when there is none). The
        default is ``None`` rather than a ``Placement`` because it depends on ``scope``, which no
        fixed ``Placement`` can express.
        ``value`` is written as given; on ngspice a bare expression does not parse (write
        ``{…}``); LTspice reads one, and xyce one without blanks (``2*p``).
        """
        return self._operations._submit(
            operations.set_param_statement(
                self._operations._target(),
                name,
                value,
                scope=scope,
                in_definition=in_definition,
                placement=placement,
            ),
            operations.upsert_target(self._operations._target(), "params.set", scope, name),
        )


class DirectiveEditor(Generic[_R]):
    """Add, replace, remove and upsert top-level directives and whole opaque items
    (decision 0007 items 6 and 7).

    ``text`` is one physical line, or a sequence of physical lines for a continued statement
    or a block (``[".tran 1u 10m", "+ 0 1u"]``); the lines are joined with the line ending of
    the insertion point. It must parse as exactly one typed directive, unknown dot-command,
    whole ``.control``, ``.if`` or ``.lib`` block, or ``.lib`` statement. An element, ``.subckt``,
    ``.global`` or xyce ``.PREPROCESS`` is a ``TopologyError``; an ``.include`` is added with
    ``add_include``; anything else is an ``EditError``. The contents of an opaque item are never
    edited: it is added, replaced or removed whole.
    """

    __slots__ = ("_operations",)

    def __init__(self, operations_: _Operations[_R]) -> None:
        """Bind the editor to the operations that submit edits."""
        self._operations = operations_

    def add(self, text: DirectiveText, *, placement: Placement = Placement.BEFORE_END) -> _R:
        """Insert one directive or opaque item (before ``.end`` by default). The line is written
        even if one of its kind exists; ``set`` is the upsert (decision 0012)."""
        return self._operations._submit(
            operations.add_directive(self._operations._target(), text, placement=placement)
        )

    def replace(self, line: Line | object, text: DirectiveText) -> _R:
        """Replace a whole directive line or opaque item (a ``Line`` or its item) with one
        directive or opaque item."""
        return self._operations._submit(
            operations.replace_directive(self._operations._target(), line, text)
        )

    def remove(self, line: Line | object) -> _R:
        """Remove a whole directive line, opaque block or ``.include``/``.lib``
        statement (a ``Line`` or its item). What a removed include defined is not checked
        (architecture §7.8)."""
        return self._operations._submit(
            operations.remove_directive(self._operations._target(), line)
        )

    def set(self, text: DirectiveText) -> _R:
        """Upsert a singleton directive (``.tran``, ``.ac``, ``.dc``, ``.op``, ``.temp``):
        replace the one line of its kind or add one before ``.end``. An LTspice or xyce
        ``.step`` is upserted by the quantity it sweeps, so ``.step`` lines of different quantities
        coexist (on xyce ``R2`` and ``R2:R`` are one quantity).

        ``EditError`` with two or more lines of the kind (or of the quantity), or for a
        repeatable kind.
        """
        target = self._operations._target()
        return self._operations._submit(
            operations.set_directive(target, text), operations.directive_target(target, text)
        )


class _Editable(ReadOnlyNetlist, _Operations[_D], Generic[_D]):
    """What :class:`Netlist` and :class:`Library` share: loading, editing and saving. ``_D`` is
    the class itself, which every edit returns."""

    __slots__ = ("_baseline", "_path")

    def __init__(
        self,
        source: SourceText,
        result: ParseResult,
        *,
        dialect: Dialect,
        rkm: bool,
        strict: bool = True,
        baseline: TopologySignature | None = None,
        path: Path | None = None,
    ) -> None:
        """Wrap a source and its parse; use the class constructors instead."""
        super().__init__(source, result, dialect=dialect, rkm=rkm, strict=strict)
        self._baseline = self.signature() if baseline is None else baseline
        self._path = path
        self._bind_sections()

    def _bind_sections(self) -> None:
        """Make the views of a library's sections; a netlist has none."""

    @classmethod
    def load(
        cls,
        path: str | os.PathLike[str],
        *,
        dialect: Dialect,
        rkm: bool = False,
        strict: bool = True,
        fallback_encodings: Sequence[str] = DEFAULT_FALLBACKS,
    ) -> Self:
        """Read and parse a file; :meth:`save` without a path writes back to it."""
        netlist = super().load(
            path, dialect=dialect, rkm=rkm, strict=strict, fallback_encodings=fallback_encodings
        )
        netlist._path = Path(path)
        return netlist

    @property
    def path(self) -> Path | None:
        """The file the original netlist was loaded from, or ``None``."""
        return self._path

    @property
    def baseline(self) -> TopologySignature:
        """The topology signature of the original load, which every edit is verified against."""
        return self._baseline

    @property
    def params(self) -> ParamTable[_D]:
        """Top-level parameters by folded name; ``params.set`` upserts one."""
        return ParamTable(super().params, self)

    @property
    def directives(self) -> DirectiveEditor[_D]:
        """Add, replace, remove and upsert directives."""
        return DirectiveEditor(self)

    def batch(self) -> Batch[_D]:
        """Collect several operations into one plan, applied with one verification.

        Use it as a context manager; on a clean exit the plan is applied and the new netlist
        is :attr:`Batch.result`. It is all or nothing: if an operation or the verification
        fails, nothing is applied and this netlist is unchanged.
        """
        return Batch(self._target())

    def apply(self, plan: EditPlan | Iterable[Edit]) -> _D:
        """Apply a plan with the full verification (decision 0007 item 8); a new netlist.

        This is the only way a hand-built plan reaches a netlist, so it cannot bypass the
        topology check. An empty plan returns this netlist.
        """
        plan = plan if isinstance(plan, EditPlan) else EditPlan(plan)
        if not plan.edits:
            return self._target()
        return apply_plan(
            self.source,
            self.parse_result,
            plan,
            mode=self._mode,
            baseline=self._baseline,
            build=self._derive,
            sections=self._index.sections,
        )

    def to_strict(self) -> _D:
        """The netlist in strict form, a new netlist; itself if it was read in strict mode.

        Each non-strict form (``NON_STRICT_SYNTAX``) is rewritten: parentheses go around a
        source function's arguments (``SIN 0 1 1k`` becomes ``SIN(0 1 1k)``; the ``(`` takes the
        place of plain blanks) and ``.end`` is added as the last line. Nothing else changes. The
        result is parsed with the strict grammar and verified like any edit; the file path and
        the baseline signature stay, so :meth:`save` writes to the loaded file. ``EditError``,
        listing every such line, if a form has no strict form.
        """
        if self.strict:
            return self._target()
        return apply_plan(
            self.source,
            self.parse_result,
            operations.strict_plan(self),
            mode=replace(self._mode, strict=True),
            baseline=self._baseline,
            build=lambda source, result: self._derive(source, result, strict=True),
            sections=self._index.sections,
        )

    def verify(self) -> None:
        """Re-parse the current text and compare its signature with the load baseline.

        ``EditError`` if it does not parse, ``TopologyViolation`` if the topology differs.
        """
        apply_plan(
            self.source,
            self.parse_result,
            EditPlan(),
            mode=self._mode,
            baseline=self._baseline,
            build=self._derive,
            sections=self._index.sections,
        )

    def save(self, path: str | os.PathLike[str] | None = None) -> None:
        """Verify, then write the text atomically in the original encoding, BOM and line
        endings (P3); ``path`` defaults to the file the netlist was loaded from.

        ``EncodingError`` if the text cannot be encoded, raised before anything is written. An
        unedited netlist writes its original bytes.
        """
        target = path if path is not None else self._path
        if target is None:
            raise EditError(
                f"save() needs a path: this {self._mode.noun} was not loaded from a file"
            )
        self.verify()
        self.source.write(target)

    def _derive(self, source: SourceText, result: ParseResult, strict: bool | None = None) -> _D:
        return self._document()(
            source,
            result,
            dialect=self.dialect,
            rkm=self.rkm,
            strict=self.strict if strict is None else strict,
            baseline=self._baseline,
            path=self._path,
        )

    def _document(self) -> type[_D]:
        raise NotImplementedError

    def _target(self) -> _D:
        raise NotImplementedError

    def _submit(self, edits: Sequence[Edit], target: UpsertTarget | None = None) -> _D:
        return self.apply(EditPlan(edits))


class Netlist(_Editable["Netlist"]):
    """A parsed netlist that can be edited; build it with ``load``, ``from_text`` or
    ``from_source``.

    Every edit method returns a **new** netlist, re-parsed and verified against the topology
    signature taken when the original file was loaded (decision 0007). Lines and nodes belong
    to the netlist they came from: look them up again in the netlist being edited.
    """

    __slots__ = ()

    def _document(self) -> type[Netlist]:
        return Netlist

    def _target(self) -> Netlist:
        return self


class Library(_Editable["Library"]):
    """A library file that can be edited: models, subcircuits and parameters that netlists
    include. Build it with ``load``, ``from_text`` or ``from_source``.

    It is read and edited as a :class:`Netlist` is, with these differences. The file has no title:
    line 1 is a line like any other. ``.end`` may be missing, and is never added. A name that the
    file does not define may be defined by the netlist that includes it, so an ``UNRESOLVED_*``
    diagnostic for one is information, not a warning. ``Placement.AFTER_TITLE`` is the start of
    the file, and ``Placement.BEFORE_END`` its end when there is no ``.end``.

    A ``Library`` is not a ``Netlist``: ``isinstance`` tells them apart. A ``.lib name`` ...
    ``.endl`` section is one line, a :class:`LibSection`: what it holds is read and edited through
    :meth:`section`, and every other property and method is about the lines outside the sections.
    """

    __slots__ = ("_sections",)
    _library = True

    @property
    def sections(self) -> Mapping[str, tuple[Section, ...]]:
        """The sections by folded name, in source order; two under one name are a
        ``DUPLICATE_DEFINITION`` warning."""
        return self._sections

    def section(self, name: str) -> Section:
        """The section ``.lib name`` ... ``.endl`` (the first one if the name is repeated);
        ``KeyError`` if there is none. Names are compared as the dialect does."""
        found = self._sections.get(self._index.root.fold(name))
        if found is None:
            names = ", ".join(f"`{part[0].name}`" for part in self._sections.values())
            raise KeyError(
                f"no section {name!r} in this library; "
                + (f"its sections are {names}" if names else "it has none")
            )
        return found[0]

    def batch(self) -> LibraryBatch:
        """As :meth:`Netlist.batch`; :meth:`LibraryBatch.section` adds edits in a section."""
        return LibraryBatch(self)

    def _bind_sections(self) -> None:
        sections: dict[str, tuple[Section, ...]] = {}
        for part in self._index.sections:
            section = Section(self, part)
            name = part.root.fold(section.name)
            sections[name] = (*sections.get(name, ()), section)
        self._sections = MappingProxyType(sections)

    def _document(self) -> type[Library]:
        return Library

    def _target(self) -> Library:
        return self


class Section(Document, _Operations[Library]):
    """One ``.lib name`` ... ``.endl`` section of a :class:`Library`; get it from
    :meth:`Library.section`.

    It has the read and edit methods of a :class:`Library`, limited to the lines of the section:
    ``scope=()`` is the section itself. Its names are looked up in the section alone. Each edit
    returns a new **library**, in which every other section is unchanged; get the section from
    that library again to edit further. An edit in a section whose name another one has is an
    ``EditError``. Loading, saving, ``batch()``, ``apply()`` and ``to_strict()`` belong to the
    library.
    """

    __slots__ = ("_library_",)

    def __init__(self, library: Library, index: Index) -> None:
        """Wrap a section of ``library``; use :meth:`Library.section` instead."""
        self._library_ = library
        self._source = library.source
        self._mode = library._mode
        self._index = index
        self._topology = TopologyView(index)
        span = self.item.span
        self._diagnostics = tuple(
            entry
            for entry in library.diagnostics
            if span.start <= entry.span.start and entry.span.start < span.end
        )

    @property
    def item(self) -> LibSection:
        """The node of the section, which ``library.directives`` replaces or removes whole."""
        assert self._index.section is not None
        return self._index.section

    @property
    def name(self) -> str:
        """The name of the section, as its ``.lib`` line writes it."""
        return self.item.name

    @property
    def text(self) -> str:
        """The text of the section, from its ``.lib`` line to its ``.endl`` line. Spans refer to
        the text of the library: ``slice(span)`` gives the text of one."""
        return self.slice(self.item.span)

    @property
    def params(self) -> ParamTable[Library]:
        """The parameters of the section by folded name; ``params.set`` upserts one."""
        return ParamTable(super().params, self)

    @property
    def directives(self) -> DirectiveEditor[Library]:
        """Add, replace, remove and upsert directives of the section."""
        return DirectiveEditor(self)

    def _target(self) -> Section:
        _one_section(self)
        return self

    def _submit(self, edits: Sequence[Edit], target: UpsertTarget | None = None) -> Library:
        return self._library_.apply(EditPlan(edits))

    def __repr__(self) -> str:
        """Show the name, dialect and size."""
        return f"Section({self.name!r}, {self.dialect.value}, {len(self.lines)} lines)"


def _one_section(section: Section) -> None:
    """``EditError`` if another section of the library has the name of ``section``."""
    same = section._library_.sections[section._index.root.fold(section.name)]
    if len(same) > 1:
        lines = " and ".join(str(p.source.position(p.item.span.start)[0]) for p in same)
        raise EditError(
            f"section `{section.name}` is defined {len(same)} times in this library (lines "
            f"{lines}), so the section to edit is ambiguous; library.directives.remove(item) "
            "removes one of them whole"
        )


# The document a batch edits. Its default, so that ``Batch`` alone means a netlist's, needs the
# class itself: mypy 1.18, the pre-commit hook's, does not resolve a default named ahead.
# ``typing.TypeVar`` takes a default only from Python 3.13 (decision 0045).
_B = TypeVar("_B", bound="_Editable[Any]", default=Netlist)


class Batch(_Operations[None], Generic[_B]):
    """Operations collected into one plan (decision 0007 item 1).

    Each operation is computed against the netlist the batch was opened on and adds its edits;
    two edits of the same span are an ``EditError`` when the plan is applied. A second upsert
    of one target is an ``EditError`` when it is submitted, whether or not the target exists
    yet (decision 0010 item 5).
    """

    __slots__ = ("_closed", "_edits", "_netlist", "_result", "_targets")

    def __init__(self, netlist: _B) -> None:
        """Open a batch on ``netlist``; prefer :meth:`Netlist.batch`."""
        self._netlist = netlist
        self._edits: list[Edit] = []
        self._targets: set[UpsertTarget] = set()
        self._result: _B | None = None
        self._closed = False

    def __enter__(self) -> Self:
        """Return the batch."""
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Apply the collected plan unless the block raised."""
        self._closed = True
        if exc_type is None:
            self._result = self._netlist.apply(EditPlan(self._edits))

    @property
    def params(self) -> ParamTable[None]:
        """The top-level parameters; ``params.set`` adds an upsert to the batch."""
        return ParamTable(self._netlist.params, self)

    @property
    def directives(self) -> DirectiveEditor[None]:
        """Directive operations that add to the batch."""
        return DirectiveEditor(self)

    @property
    def plan(self) -> EditPlan:
        """The edits collected so far."""
        return EditPlan(self._edits)

    @property
    def result(self) -> _B:
        """The edited netlist; ``EditError`` until the batch has been applied."""
        if self._result is None:
            raise EditError("the batch has not been applied (use it in a `with` block)")
        return self._result

    def _target(self) -> Document:
        return self._netlist

    def _submit(self, edits: Sequence[Edit], target: UpsertTarget | None = None) -> None:
        if self._closed:
            raise EditError("the batch is closed; open a new one with netlist.batch()")
        if target is not None:
            if target in self._targets:
                raise EditError(
                    f"{target.label}: this batch already sets this target, and each operation "
                    "is computed against the netlist the batch was opened on; make one upsert "
                    "per target"
                )
            self._targets.add(target)
        self._edits.extend(edits)


class LibraryBatch(Batch[Library]):
    """The :class:`Batch` of a :class:`Library`: its own operations edit the lines outside the
    sections, and those of :meth:`section` one section. All are applied together."""

    __slots__ = ()

    def section(self, name: str) -> SectionBatch:
        """The edit operations of the section ``name``, which add to this batch; ``KeyError`` if
        there is no such section."""
        return SectionBatch(self, self._netlist.section(name))


class SectionBatch(_Operations[None]):
    """The edit operations of one section, collected in a :class:`LibraryBatch`; get it from
    :meth:`LibraryBatch.section`."""

    __slots__ = ("_batch", "_section")

    def __init__(self, batch: LibraryBatch, section: Section) -> None:
        """Wrap a section of the library that ``batch`` was opened on."""
        self._batch = batch
        self._section = section

    @property
    def params(self) -> ParamTable[None]:
        """The parameters of the section; ``params.set`` adds an upsert to the batch."""
        return ParamTable(self._section.params, self)

    @property
    def directives(self) -> DirectiveEditor[None]:
        """Directive operations on the section that add to the batch."""
        return DirectiveEditor(self)

    def _target(self) -> Section:
        return self._section._target()

    def _submit(self, edits: Sequence[Edit], target: UpsertTarget | None = None) -> None:
        if target is not None:
            key = ("section", self._section.item.span.start, *target.key)
            target = UpsertTarget(key, target.label)
        self._batch._submit(edits, target)
