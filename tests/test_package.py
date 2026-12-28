from __future__ import annotations

import importlib
import pkgutil
from importlib.metadata import version

import netlistmod
import netlistmod.document.document
import netlistmod.grammar


def test_package_and_subpackages_import() -> None:
    names = [
        module.name for module in pkgutil.walk_packages(netlistmod.__path__, prefix="netlistmod.")
    ]
    assert "netlistmod.source" in names

    for name in names:
        importlib.import_module(name)


def test_public_exports_and_version() -> None:
    expected = {
        "BlankLine",
        "CommentLine",
        "Dialect",
        "EditError",
        "EncodingError",
        "End",
        "OpaqueBlock",
        "OpaqueStatement",
        "ParseError",
        "ParseResult",
        "SourceText",
        "Span",
        "SpiceNetlistError",
        "TopologyError",
        "TopologyViolation",
        "Title",
        "TitleDirective",
        "UnsupportedConstruct",
        "UnknownDirective",
        "AcSpec",
        "Capacitor",
        "Component",
        "CurrentSource",
        "BehavioralSource",
        "BipolarTransistor",
        "Diode",
        "Jfet",
        "Mesfet",
        "Mosfet",
        "ElementReference",
        "Flag",
        "Formula",
        "Inductor",
        "ModelReference",
        "MutualCoupling",
        "Node",
        "NumericValue",
        "ParamAssignment",
        "Resistor",
        "SourceSpec",
        "SubcktInstance",
        "Transistor",
        "TransmissionLine",
        "LosslessLine",
        "LossyLine",
        "RcLine",
        "TxlLine",
        "CoupledLine",
        "LumpedLine",
        "IdealDelay",
        "LinearDevice",
        "AcceleratedMass",
        "Memristor",
        "DigitalDevice",
        "CodeModelConnection",
        "CodeModelDevice",
        "CodeModelPort",
        "FraProbe",
        "FrequencyAnalyzer",
        "OsdiDevice",
        "SpecialFunction",
        "Cccs",
        "ControlledSource",
        "Ccvs",
        "CurrentSwitch",
        "ExpressionSwitch",
        "Switch",
        "Table",
        "TablePoint",
        "Vccs",
        "Vcvs",
        "VoltageSwitch",
        "SubcktReference",
        "Value",
        "VoltageSource",
        "AcDirective",
        "Connection",
        "ExpressionRead",
        "Diagnostic",
        "DiagnosticCode",
        "GlobalDirective",
        "Line",
        "Lines",
        "Net",
        "Library",
        "LibSection",
        "LibraryBatch",
        "Section",
        "SectionBatch",
        "Netlist",
        "Reference",
        "ReferenceKind",
        "ScopePath",
        "Severity",
        "BodyItem",
        "TopLevelItem",
        "Scope",
        "TopologySignature",
        "TopologyView",
        "DcDirective",
        "DcSweep",
        "Directive",
        "EndsLine",
        "IcDirective",
        "Identifier",
        "MeasureDirective",
        "ModelStatement",
        "NodeCondition",
        "NodesetDirective",
        "OpDirective",
        "OptionItem",
        "OptionsDirective",
        "OutputVector",
        "ParamStatement",
        "SaveDirective",
        "StepDirective",
        "ValueList",
        "SubcktDefinition",
        "TempDirective",
        "TranDirective",
        "Batch",
        "DirectiveEditor",
        "Edit",
        "EditPlan",
        "ParamTable",
        "Placement",
        "SlotCheck",
        # The xyce classes of the public unions and fields (decision 0035 item 3).
        "DataTable",
        "FuncStatement",
        "FunctionDefinition",
        "GlobalParamStatement",
        "IndentedLine",
        "LibCall",
        "PortSource",
        "PreprocessDirective",
        "PrintDirective",
        "__version__",
        "parse",
    }
    assert set(netlistmod.__all__) == expected
    assert netlistmod.__all__ == sorted(netlistmod.__all__)
    assert len(netlistmod.__all__) == len(expected)
    assert netlistmod.__version__ == version("netlistmod")
    assert all(hasattr(netlistmod, name) for name in expected)
    assert netlistmod.Netlist is netlistmod.edit.Netlist
    assert issubclass(netlistmod.Netlist, netlistmod.document.document.Netlist)


def test_internal_names_do_not_leak() -> None:
    assert not hasattr(netlistmod, "version")
    assert not hasattr(netlistmod, "apply_edits")
    assert not hasattr(netlistmod.document, "Netlist")
    for package in (netlistmod.document, netlistmod.edit, netlistmod.model):
        assert set(package.__all__) <= set(netlistmod.__all__)
    assert netlistmod.grammar.__all__ == []


_XYCE_EXPORTS = (
    "DataTable",
    "FuncStatement",
    "FunctionDefinition",
    "GlobalParamStatement",
    "IndentedLine",
    "LibCall",
    "PortSource",
    "PreprocessDirective",
    "PrintDirective",
)


def test_the_xyce_classes_are_exported_from_both_packages() -> None:
    # Decision 0035 item 3: one class under each name, the one the parser builds.
    import netlistmod.model

    for name in _XYCE_EXPORTS:
        assert name in netlistmod.__all__
        assert name in netlistmod.model.__all__
        assert getattr(netlistmod, name) is getattr(netlistmod.model, name)
    assert netlistmod.model.__all__ == sorted(netlistmod.model.__all__)


def test_each_xyce_class_matches_a_parsed_item_from_a_public_import() -> None:
    from netlistmod import (
        DataTable,
        Dialect,
        FuncStatement,
        FunctionDefinition,
        GlobalParamStatement,
        IndentedLine,
        LibCall,
        Netlist,
        ParamStatement,
        PortSource,
        PreprocessDirective,
        PrintDirective,
    )

    text = (
        "t\n"
        ".PREPROCESS REPLACEGROUND TRUE\n"
        ".GLOBAL_PARAM g=1\n"
        ".PARAM a=1 h(y)={y}\n"
        ".FUNC f(x) {x+1}\n"
        ".DATA d a\n+ 1 2\n.ENDDATA\n"
        ".LIB lib.cir e\n"
        "P1 a 0 port=1 z0=50\n"
        "R1 a 0 1k\n"
        "  an indented line\n"
        ".PRINT TRAN V(a)\n"
        ".END\n"
    )
    netlist = Netlist.from_text(text, dialect=Dialect.XYCE)
    items = [line.item for line in netlist.lines]
    for klass in (
        PreprocessDirective,
        GlobalParamStatement,
        FuncStatement,
        DataTable,
        LibCall,
        PortSource,
        IndentedLine,
        PrintDirective,
    ):
        assert sum(isinstance(item, klass) for item in items) == 1, klass
    (param,) = (
        item
        for item in items
        if isinstance(item, ParamStatement) and not isinstance(item, GlobalParamStatement)
    )
    (function,) = param.functions
    assert isinstance(function, FunctionDefinition)
