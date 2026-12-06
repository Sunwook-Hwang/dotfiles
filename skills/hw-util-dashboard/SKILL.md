---
name: hw-util-dashboard
description: >-
  Use when the user wants to overlay per-module or per-port utilization,
  bandwidth, or stall metrics from a workload onto a hardware block diagram as
  an interactive HTML dashboard, including Korean requests like 하드웨어 유틸
  대시보드, 포트 유틸, 모듈 유틸, 병목 시각화, 워크로드 다이어그램.
---

# Hardware Utilization Dashboard

## Overview

Overlay workload utilization metrics (per-module `%`, stall `%`, per-port/net `%`, bandwidth) onto a pin-accurate IEEE 91 hardware block diagram as one offline-capable interactive HTML dashboard. Keep the **hardware SVG & numbers strictly script-verified**, while keeping the **surrounding dashboard layout and styling flexible** to match the user's requirements and `DESIGN.md`.

## Workflow

1. **Get the canonical hardware model JSON** from the matching language skill:
   - SystemC: `python3 "<skill_dir>/../systemc-diagram/scripts/parse_systemc.py" <src> -o model.json`
   - MyHDL: `python3 "<skill_dir>/../myhdl-diagram/scripts/parse_myhdl.py" <src> -o model.json`
   - RTL: `python3 "<skill_dir>/../rtl-diagram/scripts/parse_rtl.py" <src> -o model.json`
2. **Prepare the utilization file** (JSON or CSV) from the user's profiler/simulator data without fabricating missing numbers:
   - **JSON**: `{"title": "...", "cycles": 100000, "modules": {"u_mem": {"util_pct": 93.5, "stall_pct": 18.2, "note": "..."}}, "ports": {"u_mem.rdata": {"util_pct": 91.4, "bw_gbps": 7.31}}}`
   - **CSV**: `kind,target,util_pct,stall_pct,bw_gbps,note` (`kind` is `module` or `port`).
3. **Consult `DESIGN.md` before styling (required when available)**:
   - If `./DESIGN.md` exists in the workspace, read it and extract its surface, background, border, text, typography, and radius tokens.
   - Else if `awesome-design-md` is installed, read the user's requested brand (or a clean technical UI such as `linear`, `vercel`, or `sentry` from `<skill_dir>/../awesome-design-md/design-md/`) and apply its tokens.
   - Always preserve the semantic heatmap colors below regardless of brand accent.
4. **Render & tailor the dashboard**:
   - **Standard view**: run `render_dashboard.py` directly, passing `DESIGN.md` tokens via `--css`:
     ```bash
     python3 "<skill_dir>/scripts/render_dashboard.py" \
       --model model.json --util util.json \
       [--top <Module>] [--aspect 1:1|16:9|4:3] [--theme dark|light] \
       [--css design_tokens.css] -o dashboard.html [--png dashboard.png]
     ```
   - **Tailored layout** (e.g. A/B workload comparison, custom KPIs, tabs, extra charts, or executive layout): generate the baseline HTML with `render_dashboard.py` first, then **keep the generated `<svg>` block (`Pins drawn == parsed`) verbatim** while freely reshaping the surrounding HTML/CSS/JS panels to fit the user's request and `DESIGN.md`.
5. **Verify & inspect**:
   - Report every `WARN:` line verbatim (e.g. typo in an instance or `inst.port` name not in `model.json`).
   - Confirm `Pins drawn == parsed` and visually inspect `--png` (or open `dashboard.html`) before replying.

## Heatmap Thresholds

- **High (`≥ 80%`)**: green (good — well-utilized / saturated)
- **Medium (`50% – 79.9%`)**: amber
- **Low (`< 50%`)**: red (underutilized / starved)
- **No data**: neutral slate (never invent `0%` for unmeasured ports)

## Common Mistakes

| Mistake | Fix |
|---|---|
| Coloring `≥ 80%` red as "overload" | In HW profiling, high util (`≥ 80%`) is green (good); low util (`< 50%`) is red (underutilized). |
| Hand-drawing the HW block SVG | Always generate the `<svg>` via `render_dashboard.py` so `Pins drawn == parsed`. |
| Forcing one rigid layout for every request | Keep the `<svg>` exact, but adapt KPIs, panels, tabs, and comparisons to the user's request. |
| Ignoring `./DESIGN.md` or `awesome-design-md` | Apply surface/font/border tokens via `--css` or custom shell CSS while preserving heatmap colors. |

## Check

`python3 <skill_dir>/../../test/skills/hw-util-dashboard/run_tests.py` verifies JSON/CSV inputs, pin counts, bottleneck counts, typo warnings, and `--css` token injection.

## Companion Skills (Optional)

- **OPTIONAL COMPANION (`awesome-design-md`):** If `./DESIGN.md` is absent and `awesome-design-md` is installed, pick a matching brand `DESIGN.md` for dashboard typography, surface palette, and card styling.
- **OPTIONAL COMPANION (`graphify`):** If `graphify` is installed AND (`graphify-out/` exists OR the target directory contains >20 source files), query `graphify` first to locate the top module and submodule files before generating `model.json` with `parse_*.py`. Otherwise skip `graphify` and run `parse_*.py` directly. Never fabricate utilization metrics or pins from `graphify`.
- **OPTIONAL COMPANION (`archify`):** If `archify` is installed AND the user asks for a narrative walkthrough, comparison explainer page, or sequence/dataflow view alongside the heatmap, pass `model.json` and the verified utilization table to `archify`. For interactive pin/block heatmaps, stay in `hw-util-dashboard`.
