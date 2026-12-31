---
name: rtl-diagram
description: >-
  Use when the user shares Verilog or SystemVerilog RTL (.v, .sv, .vh, .svh)
  and asks for a hardware block diagram, module hierarchy, port list, or wiring
  diagram, including Korean requests like RTL 구조도, 베릴로그 블록 다이어그램,
  하드웨어 구조 그림, 포트 연결도.
---

# RTL Diagram

## Overview

Generate a deterministic, Visio-style hardware block diagram in one standalone HTML file from Verilog/SystemVerilog RTL. Always run the bundled parser and renderer script instead of hand-writing SVG so every port count, direction, bit-width, and net binding comes directly from source.

## When to Use

- User shares `.v`, `.sv`, `.vh`, or `.svh` files or a directory and wants a block diagram, port-count check, or wiring view.
- User wants to compare an RTL design against SystemC or MyHDL using the same diagram layout.
- **When NOT to use:** waveform/timing diagrams, FSM state transition graphs, or gate-level netlists with thousands of cells.

## Quick Reference

| Task | Command |
|---|---|
| Render HTML diagram (auto top) | `python3 "<skill_dir>/scripts/render_html.py" <path> -o diagram.html` |
| Export SVG / 2x PNG / editable draw.io | `python3 "<skill_dir>/scripts/render_html.py" <path> -o diagram.html --svg diagram.svg --png diagram.png --drawio diagram.drawio [--aspect 1:1|16:9|4:3] [--theme light|dark]` |
| Render specific submodule | `python3 "<skill_dir>/scripts/render_html.py" <path> --top <Module> -o sub.html` |
| Dump parsed JSON model | `python3 "<skill_dir>/scripts/parse_rtl.py" <path> -o model.json` |
| Run bundled test suite | `python3 "<skill_dir>/../../test/skills/rtl-diagram/run_tests.py"` |

## Workflow

1. Locate the RTL file(s) or directory. Ask only if no path was provided.
2. Run `python3 "<skill_dir>/scripts/render_html.py" <path> [...] [--top <Module>] [-o diagram.html]`.
   - Do not hand-write SVG/HTML from scratch; the script guarantees `Pins drawn == ports parsed` (exits non-zero on mismatch) and keeps layout identical across RTL, SystemC, and MyHDL.
   - Without `--top`, the single uninstantiated root module is drawn. If multiple roots exist, the script lists them; ask which one to draw.
3. Inspect stdout/stderr:
   - Report every `WARN:` line verbatim (unknown nets or widths, modules without source, generate loops drawn once, duplicate generate branches).
   - If a child block itself has submodules, note that `--top <Module>` opens that level.
4. Open the HTML (`open diagram.html`) and reply with the output path, the per-module port count table (`IN`, `OUT`, `INOUT`, `Total`), and any warnings.

## Common Mistakes

| Mistake | Fix |
|---|---|
| Hand-writing SVG instead of running `render_html.py` | Always invoke `python3 "<skill_dir>/scripts/render_html.py"`. |
| Silently dropping `WARN:` lines | Report every warning; `generate` conditions and function-like macros are not evaluated, and ports of modules without source are guessed. |
| Expecting multi-level flattening in one image | Each render draws one hierarchy level; run `--top <SubModule>` for deeper levels. |


## Requirements

Node.js on `PATH` (layout runs on the bundled elkjs in `scripts/vendor/`). PNG export needs Chrome/Chromium or `rsvg-convert`.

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

- **OPTIONAL COMPANION (`graphify`):** If `graphify` is installed AND (`graphify-out/` exists OR the target directory contains >20 RTL files), query `graphify` first to identify the top module and submodule file paths before running `parse_rtl.py` / `render_html.py`. Otherwise skip `graphify` and run `render_html.py` directly. Never infer port counts, widths, or pin wiring from `graphify`; `parse_rtl.py` is the sole source of truth.
- **OPTIONAL COMPANION (`archify`):** If `archify` is installed AND the user asks for a non-pin-level view (system overview, sequence/dataflow, FSM lifecycle, PR diff diagram, or one-page explainer), pass `parse_rtl.py` JSON as module/edge evidence to `archify`. For pin-accurate block diagrams, stay in `rtl-diagram`.
