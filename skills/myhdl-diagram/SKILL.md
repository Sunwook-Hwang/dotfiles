---
name: myhdl-diagram
description: >-
  Use when the user shares MyHDL Python source (@block, Signal, intbv, modbv)
  and asks for a hardware block diagram, module hierarchy, port list, or wiring
  diagram, including Korean requests like MyHDL 구조도, 블록 다이어그램, 하드웨어
  구조 그림, 포트 연결도.
---

# MyHDL Diagram

Turn MyHDL Python source into a Visio-style block diagram. A Python AST script parses the code, so port counts, inferred directions, widths, and connections come from the source, not from reading it by eye.

## Steps

1. Find the source files or folder. Ask only if the user gave no path.
2. Render:
   ```bash
   python3 "<skill_dir>/scripts/render_html.py" <file-or-dir> [...] [--top <Module>] [-o diagram.html] [--svg diagram.svg] [--png diagram.png --drawio diagram.drawio [--aspect 1:1|16:9|4:3] [--theme light|dark]]
   ```
   Without `--top`, the one `@block` that nothing instantiates is drawn. With several candidates the script lists them; pick one with the user.
3. Read the output:
   - `Pins drawn: N = ports parsed from source: N` appears in the page. The script exits non-zero if the two differ.
   - `WARN:` lines name bindings or expressions it could not resolve statically. Report each one; do not paper over it.
   - A block with sub-blocks is drawn one level deep. Render a sub-block with `--top <Module>`.
4. Open the HTML (`open diagram.html`) and reply with the path, the port-count table (module, IN, OUT, INOUT, total), and any warnings.

For the raw model (modules, ports, widths, instances, bindings) use `scripts/parse_myhdl.py <path> -o model.json`.

## What it reads

- Modules: `@block` / `@myhdl.block` functions, or functions containing `@always*` / `@instance` / `instances()`.
- Ports: function parameters (scalar default config params like `WIDTH=16` not used as signals are excluded).
  - Direction is inferred from `.next =` / `.val =` assignments (`out`), `.driver()` / `TristateSignal` (`inout`), and child port propagation; undriven ports default to `in`.
  - Clock ports are detected from `@always_seq(clk.posedge, ...)` / `@always(clk.posedge)` or standard clock names (`clk`, `*_clk`).
- Widths & arrays: `Signal(intbv(0)[N:])`, `Signal(modbv(0)[N:])`, `Signal(intbv(0, min=..., max=...))`, `Signal(bool(0))`, `ResetSignal(...)`, `TristateSignal(...)`, and `[Signal(...) for _ in range(N)]`, propagated from parent/testbench `Signal` declarations across bindings.
- Instances & bindings: positional and keyword calls to known `@block` functions inside another `@block`.

## Limits

Static AST extraction without executing Python. Not handled: `**kwargs` / `*args` dynamic bindings, ports created dynamically in loops, widths computed by runtime functions, or module imports resolved across external packages not passed on the command line. An unconnected pin is drawn with a red hollow circle.

## Check

`python3 <skill_dir>/../../test/skills/myhdl-diagram/run_tests.py` parses the example designs and compares port counts, instances, bindings, widths, and pins in the HTML with `expected.json`.


## Readability First (가독성 최우선)

Accuracy of port counts is mandatory, and visual readability is equally non-negotiable:
- **Inspect the rendered result before replying**: export `--png` and visually check for overlapping labels, cramped wires, or clipped port names. Fix spacing or aspect ratio before delivering.
- **Avoid skinny strips**: if a multi-stage pipeline becomes overly wide (roughly > 2.5:1), re-render with `--aspect 16:9`, `--aspect 4:3`, or `--aspect 1:1` so blocks fold into balanced columns/rows with generous margins.
- **Keep one hierarchy level per diagram**: do not flatten deep submodules into one crowded view; render the top level cleanly and render dense submodules separately with `--top <Module>`.
- **Provide editable `.drawio` for dense designs**: when a real-world module has heavy wiring or crossings that benefit from manual nudging, also export `--drawio` so blocks can be repositioned with glued orthogonal wires.

## Drawing Conventions (IEEE Std 91 / IEC 60617-12)

Follow [references/hw-diagram-principles.md](./references/hw-diagram-principles.md) (IEEE Std 91 / IEC 60617-12 + ASIC/FPGA microarchitecture rules). `render_html.py` enforces them automatically:
- **Left-to-right flow**: inputs on the left, outputs and inouts on the right.
- **Bus slash (`/N`)**: multi-bit buses (`width > 1`) use a heavy line (`2.8px`) with a diagonal slash `/` and bit-width `/N`; 1-bit scalars use a thin line (`1.4px`).
- **Clock & reset**: clocks use green wires + an interior triangle (`▶`) at the pin; resets (`rst`, `rst_n`, `reset`) use amber wires.
- **External vs. internal connectivity (4-way distinction)**: direct external/block wires = solid line; ternary MUX pass-throughs = IEEE 91 `[N:1]` trapezoid symbol with solid wires per net; internal sequential/FSM nets = italic gray stub label (`internal` on unwired boundary ports, net name on child pins — never a red circle); truly unbound pins (`pin.net is None`) = red hollow circle.
- **Active-low & unconnected**: active-low pins (`*_n`, `*_b`, `n_*`) get a hollow inversion bubble at the pin edge; unconnected pins get a red hollow circle.
- **Wire junctions**: T-junctions only (no 4-way `+` crosses); fan-out > 2 gets a junction dot; crossing wires without a dot do not connect.
- **Logical pin order & CDC**: pins inside each block sort as clock/reset → control/addr → data → debug/test; multi-clock designs tint blocks by clock domain and flag cross-domain wires as dashed magenta `[CDC]`.

## Companion Skill (`archify`)

Use this skill for **pin-accurate hardware block diagrams** (exact port counts, widths, and net wiring). If the user instead asks for a **system-level architecture overview, dataflow, FSM lifecycle, or sequence/waterfall diagram** (where individual pins are noise), hand off to the `archify` skill (when installed) using the parsed JSON from `parse_*.py` as ground-truth module/edge evidence.
