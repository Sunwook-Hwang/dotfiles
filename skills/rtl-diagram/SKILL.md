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
   - Report every `WARN:` line verbatim (unknown nets, complex port expressions, unresolved array ranges).
   - If a child block itself has submodules, note that `--top <Module>` opens that level.
4. Open the HTML (`open diagram.html`) and reply with the output path, the per-module port count table (`IN`, `OUT`, `INOUT`, `Total`), and any warnings.

## Common Mistakes

| Mistake | Fix |
|---|---|
| Hand-writing SVG instead of running `render_html.py` | Always invoke `python3 "<skill_dir>/scripts/render_html.py"`. |
| Silently dropping `WARN:` lines | Report every warning; regex extraction does not evaluate `generate` blocks, macros, or struct/interface ports. |
| Expecting multi-level flattening in one image | Each render draws one hierarchy level; run `--top <SubModule>` for deeper levels. |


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

## Companion Skills (`graphify`, `archify` — optional soft links)

This skill works standalone with zero hard dependencies. When `graphify` or `archify` is installed, combine them as soft-linked companions:
- **`graphify` (structure discovery before parsing)**: for large or unfamiliar multi-directory RTL repos (or when `graphify-out/` already exists), query `graphify` first to map module/file relationships, locate the true top module and include/submodule paths, and scope the exact files passed to `parse_rtl.py` / `render_html.py`. Keep `parse_rtl.py` as the sole source of truth for exact ports, widths, and pin wiring — never infer pins from a graph summary.
- **`archify` (high-level views alongside/after parsing)**: use this skill for **pin-accurate IEEE 91 hardware block diagrams** (exact port counts, widths, and net wiring). If the user instead or additionally asks for a **system-level architecture overview, dataflow, FSM lifecycle, sequence/waterfall diagram, PR diff visual, or one-page explainer** (where individual pins are noise), hand off to `archify` using the parsed JSON from `parse_rtl.py` as ground-truth module/edge evidence.
