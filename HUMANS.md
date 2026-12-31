# Overview

This library is written and updated by AI agents (primarily Claude Code/Opus 5.5). I chose this approach for three reasons: 

* the purpose of the library was well defined in my conception of it,
* I could explore a new pattern of working on a project like this, and
* I don't think it would have been possible do with this scope otherwise.

The library is open-source and developed intentionally to provide a (hopefully) useful resource to the community. I am tremendously grateful to the many that have contributed to projects like [KiCad](https://www.kicad.org/), [ngspice](https://ngspice.sourceforge.io/), and [spicelib](https://github.com/nunobrum/spicelib), and in that spirit I am contributing another component.    

# Principle

The library itself has a specific purpose: edit SPICE netlists while maintaining the topology of the circuit. The motivation for this comes from my current design workflow for analog circuits. In that workflow, there is a 1:1 correspondence between the schematic and layout. The schematic contains the collection of parts and their connections; the layout is the physical arrangement of those parts and the physical instanciation of those connections. I didn't want to break that relationship, but I did want to add simulation as an additional means of validating the design before I built it. 

Simulation adds a layer on top of (or view into) the schematic: behavioral models are associated with parts, but not all parts are required in each simulation view (i.e. I might want to just simulate the behavior of a filter in isolation). Simulation can also lead to design refinement, identifying the right part choices to obtain some desired performance, which when confirmed should annotated back to the schematic (as the single record of parts and connections).

Taken together, schematic and layout encapsulate the circuit topology (parts, values, connectivity) and simulation models the behaviour of selected views into that circuit for given stimuli. The view for the simulation tool is represented by the netlist data structure, which is genereated from the schematic. To avoid encoding simulation-specific constructs in the schematic (e.g. parameterized values, control statements for certain analyses), the schematic only exports its netlist, which a separate simulation controller can partition, edit, and execute. The `netlistmod` library is there to handle the editing.

# Observations

There are a few related projects out there already, with the leading candidate being [spicelib](https://github.com/nunobrum/spicelib). So why not just use that? 

* it conflates running solvers & editing netlists
* it uses hand-rolled regexs for parsing (which now having seen the effort to extract grammars for the various SPICE dialects, I find amazing that the author has had the patience and persistence to uncover and maintain). 

So why not just fork that? Making changes in the direction of either of the two points felt like it would completely change a library that already works for a lot of people. Claude and I dug up a few other options: 

* NetlistParse.rs (which might end up being this thing but in Rust), based on Rowan, which gave Claude the idea to make a Lark transformer behave like a CST to produce byte-exact round-trips and minimal edits.  
* a Lark grammar for a Verilog A parser ([circuitgraph/parsing](https://github.com/circuitgraph/circuitgraph/tree/main/circuitgraph/parsing))
* [pyspice](https://github.com/PySpice-org/PySpice) -- more of a Pythonic way to interact with SPICE solvers

I reached the conclusion that spicelib was the closest thing to what I was looking for. In the before times, the idea of starting an "improved" or "modernized" version of something was usually the best bet for generating a soon-to-be abandonded project crushed under the weight of its ambition (or at least that's how mine went). Now it's different. Aside: after I started this project, I was browsing the `spicelib` repo and noticed that a branch had been started several months ago to implement a Lark version of the grammar.

# Process

The development process for this project was driven by the question "what's feasible to get done in about a month on the Claude Pro plan (Nov 2026), and the intention was to treat the agents as a software development team and interact with those agents in that frame. I didn't write or review code. I didn't write or review tests, but I did create some test assets manually.

I started with the definition of what the library was supposed to do, and expanded that into the architecture document with the agent. At that point, I also established the technical basis for the project (Python, Lark grammar) as well as the validation pattern (PyTest, CI workflows). Validation is important. In this project, the principle is straightfoward: "do edits properly preserve netlist syntax and remain minimal?" The scope is informed by what `spicelib` supports: ngspice, LTSpice, Xyce, and QSpice. Each of those SPICE solvers is freely available, but under different platform and licensing conditions

| Solver | License | Platform | Notes |
|--------|---------|----------|-------|
| ngspice | BSD, manual CC-BY-SA 4.0| All | broad support for SPICE with extensions for digital (XSPICE) and AMS (OSDI/OpenVAF) |
| LTSpice | Proprietary freeware (Analog Devices); reference Apache-2.0 | Windows, macOS | fast SPICE with awful schematic capture and a large vendor model library |
| Xyce | GPL-3.0; manuals are Sandia SAND reports | Linux, Windows, macOS | parallel (MPI) simulation for large circuits; mostly SPICE-compatible, with its own extensions (e.g. .step/.sampling, harmonic balance, Verilog-A via ADMS) |
| QSPICE | Proprietary freeware (Qorvo); help is proprietary, all rights reserved | Windows | mixed-mode simulation with C/C++ and Verilog blocks compiled into the circuit; non-ASCII device letters (¥, Ã, €, £, ×, Ø) |

I have only really used ngspice. LTSpice seems popular because it does come with a large model library, which is a major challenge for any simulation solution (maybe the next side-quest). However, this is another area where agentic development shines: I can automate the process of testing the supported grammars against their solvers to a level of coverage that, for a personal project, would otherwise be impractical. 

From the architecture document, I asked the agent to develop a detailed high-level roadmap (milestones). For each milestone, the pattern is similar:

1. develop a detailed plan with a task list
2. implement that (code and tests)
3. review and decide

The elaboration process at any stage was useful and productive: the agents raise good questions. As a practical matter, there is a difference between what the manuals document for the syntax and what the solvers accept. I adopted the general principle that the manual should be the primary reference and the grammar should be as strict as possible within reason: anything generating a netlist should be able to implement conforming syntax and be more explicit where doing so removes ambiguity. On the other hand, solvers are likely more permissive to account for other syntax conventions or common shorthand. In practice, I've seen the following:

|manual/solver | precise | permissive | wrong/bug |
|--------------|---------|------------|-----------|
| precise      | good    | manual     | manual    |
| ambiguous    | observed| manual/observed | manual/observed |
| wrong        | observed| observed | observed |

An example of an ambiguous entry in the manual often looks like a well defined syntax description followed by examples that violate or extend it. The challenging cases come when both manual and solver are ambiguous and I have to guess the intent. Another category outside of this table is an intentional limitation of the library: to ensure that all grammar is described in Lark, some disambiguation isn't feasible. All of these cases end up documented in a discrepancies document, which might be useful to someone someday?

