---
name: systemc-diagram
description: >-
  Use when the user shares SystemC source (SC_MODULE, sc_module, sc_in/sc_out,
  sc_signal) and asks for a hardware block diagram, module hierarchy, port list,
  or wiring diagram, including Korean requests like SystemC 구조도, 블록
  다이어그램, 하드웨어 구조 그림, 포트 연결도.
---

# SystemC Diagram

Turn SystemC source into a Visio-style block diagram. A script parses the code, so port counts and connections come from the source, not from reading it by eye.

## Steps

1. Find the source files or folder. Ask only if the user gave no path.
2. Render:
   ```bash
   python3 "<skill_dir>/scripts/render_html.py" <file-or-dir> [...] [--top <Module>] [-o diagram.html] [--svg diagram.svg] [--png diagram.png --drawio diagram.drawio [--aspect 1:1|16:9|4:3] [--theme light|dark]]
   ```
   Without `--top`, the one module that nothing instantiates is drawn. With several candidates the script lists them; pick one with the user.
3. Read the output:
   - `Pins drawn: N = ports parsed from source: N` appears in the page. The script exits non-zero if the two differ.
   - `WARN:` lines name ports or nets it could not resolve. Report each one; do not paper over it.
   - A module with submodules is drawn one level deep. Render a submodule with `--top <Module>`.
4. Open the HTML (`open diagram.html`) and reply with the path, the port-count table (module, IN, OUT, INOUT, total), and any warnings.

For the raw model (modules, ports, widths, instances, bindings) use `scripts/parse_systemc.py <path> -o model.json`.

## What it reads

- Modules: `SC_MODULE(Name)`, `struct|class Name : public sc_module`.
- Ports: `sc_in`, `sc_out`, `sc_inout`, `sc_in_clk`, `sc_out_clk`, `sc_fifo_in`, `sc_fifo_out`, including `a, b;` lists and `p[N]` arrays (one pin, counted as N). An `sc_in<bool>` named like a clock (`clk`, `*_clk`, `clk_*`) is drawn as a clock.
- Widths: `sc_uint<N>`, `sc_int`, `sc_biguint`, `sc_bv`, `sc_lv`, `bool`, `int` and similar, with `const int` names resolved.
- Instances: members, `Type* p` with `new Type(...)`, and `Type name("name");`.
- Bindings: `inst.port(net);`, `inst->port(net);`, `inst.port.bind(net);`, in the class body, the constructor, or an out-of-line constructor.
- Signals: `sc_signal`, `sc_buffer`, `sc_fifo`, `sc_clock`.

## Limits

This is regex extraction, not a C++ parser. Not handled: templated modules, `sc_vector`, positional binding `inst(a, b, c)`, ports created by macros, `sc_main`-level wiring. A pin whose net could not be found is drawn with a red hollow circle.

## Check

`python3 <skill_dir>/../../test/skills/systemc-diagram/run_tests.py` parses the example designs and compares port counts, instances, bindings, and pins in the HTML with `expected.json`.


## Requirements

Node.js on `PATH` (layout runs on the bundled elkjs in `rtl-diagram/scripts/vendor/`, so keep `rtl-diagram` installed next to this skill). PNG export needs Chrome/Chromium or `rsvg-convert`.

## Readability First (가독성 최우선)

Accuracy of port counts is mandatory, and visual readability is equally non-negotiable:
- **Consider the layout every time**: export `--png`, open the image and look at it before replying. Check the shape (neither a long horizontal strip nor a tall column), even spacing, no tangled wire bundles, and readable text.
- **Shape is balanced by default**: the script tries several foldings and picks one near 1.6:1 with few wire crossings. If the result is still wider than about 2.5:1 or taller than 1:1.3, or the user has a slide or page in mind, re-render with `--aspect 16:9`, `4:3`, or `1:1` and keep the better image.
- **Name tags replace long wires**: clock/reset, nets with many pins, and connections that would cross the drawing appear as boxed net names. Pins with the same boxed name are connected. Say so in the reply when a diagram uses many of them.
- **Too big to read**: when a level has dozens of blocks or 100+ pins per block, deliver the overview and also render the submodules the user cares about with `--top <Module>`.
- **Keep one hierarchy level per diagram**: do not flatten deep submodules into one crowded view; render the top level cleanly and render dense submodules separately with `--top <Module>`.
- **Provide editable `.drawio` for dense designs**: when a real-world module has heavy wiring or crossings that benefit from manual nudging, also export `--drawio` so blocks can be repositioned with glued orthogonal wires.

## Drawing Conventions (IEEE Std 91 / IEC 60617-12)

Follow [references/hw-diagram-principles.md](./references/hw-diagram-principles.md) (IEEE Std 91 / IEC 60617-12 + ASIC/FPGA microarchitecture rules). `render_html.py` enforces them automatically:
- **Left-to-right flow**: inputs on the left, outputs and inouts on the right.
- **Bus slash (`/N`)**: multi-bit buses (`width > 1`) use a heavy line (`2.8px`) with a diagonal slash `/` and bit-width `/N`; 1-bit scalars use a thin line (`1.4px`).
- **Clock & reset**: clocks use green wires + an interior triangle (`▶`) at the pin; resets (`rst`, `rst_n`, `reset`) use amber wires.
- **How a pin is connected**: wire = connection drawn directly; boxed net name = connected to every pin with the same tag; dashed wire = plain `assign` alias; trapezoid `N:1` = ternary MUX, rounded `logic` box = other `assign` expression; italic gray = internal net or the port expression itself (`internal` on unwired boundary ports); red hollow circle = truly unbound pin.
- **Active-low & unconnected**: active-low pins (`*_n`, `n_*`, 1-bit `*_b`) get a hollow inversion bubble at the pin edge; unconnected pins get a red hollow circle.
- **Wire junctions**: T-junctions only (no 4-way `+` crosses); fan-out > 2 gets a junction dot; crossing wires without a dot do not connect.
- **Logical pin order & CDC**: pins inside each block sort as clock/reset → control/addr → data → debug/test; multi-clock designs tint blocks by clock domain and flag cross-domain wires as dashed magenta `[CDC]`.

## Companion Skills (Optional)

- **OPTIONAL COMPANION (`graphify`):** If `graphify` is installed AND (`graphify-out/` exists OR the target directory contains >20 source files), query `graphify` first to identify the top `SC_MODULE` and submodule file paths before running `parse_systemc.py` / `render_html.py`. Otherwise skip `graphify` and run `render_html.py` directly. Never infer port counts, widths, or pin wiring from `graphify`; `parse_systemc.py` is the sole source of truth.
- **OPTIONAL COMPANION (`archify`):** If `archify` is installed AND the user asks for a non-pin-level view (system overview, sequence/dataflow, FSM lifecycle, PR diff diagram, or one-page explainer), pass `parse_systemc.py` JSON as module/edge evidence to `archify`. For pin-accurate block diagrams, stay in `systemc-diagram`.
