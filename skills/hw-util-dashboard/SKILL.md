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

Overlay workload utilization metrics (per-module `%`, stall `%`, per-port/net `%`, bandwidth) directly onto a pin-accurate IEEE 91 hardware block diagram as one offline-capable interactive HTML dashboard (heatmap blocks/wires, Top-N bottleneck tables, click-to-inspect panel, threshold filter, light/dark toggle).

## Workflow

1. **Get the canonical hardware model JSON** from the matching language skill:
   - SystemC: `python3 "<skills>/systemc-diagram/scripts/parse_systemc.py" <src> -o model.json`
   - MyHDL: `python3 "<skills>/myhdl-diagram/scripts/parse_myhdl.py" <src> -o model.json`
   - RTL: `python3 "<skills>/rtl-diagram/scripts/parse_rtl.py" <src> -o model.json`
2. **Prepare the utilization file** (JSON or CSV). If the user gives a simulator log or custom table, convert it into either schema below without fabricating missing numbers:
   - **JSON**:
     ```json
     {
       "title": "Workload A — soc_top",
       "cycles": 100000,
       "modules": {
         "u_mem": { "util_pct": 93.5, "stall_pct": 18.2, "note": "SRAM read contention" }
       },
       "ports": {
         "u_mem.rdata": { "util_pct": 91.4, "bw_gbps": 7.31 }
       }
     }
     ```
   - **CSV** (`kind,target,util_pct,stall_pct,bw_gbps,note` where `kind` is `module` or `port`).
3. **Render the dashboard**:
   ```bash
   python3 "<skill_dir>/scripts/render_dashboard.py" \
     --model model.json --util util.json \
     [--top <Module>] [--aspect 1:1|16:9|4:3] [--theme dark|light] \
     -o dashboard.html [--png dashboard.png]
   ```
4. **Verify & open**:
   - Report every `WARN:` line verbatim (e.g., typo in an instance or `inst.port` name that does not exist in `model.json`).
   - Confirm `Pins drawn == parsed` and visually inspect `--png` (or open `dashboard.html`) for readability before replying.

## Heatmap Thresholds

- **High (`≥ 80%`)**: green (good — well-utilized / saturated)
- **Medium (`50% – 79.9%`)**: amber
- **Low (`< 50%`)**: red (underutilized / starved)
- **No data**: neutral slate (never invent 0% for unmeasured ports)

## Check

`python3 <skill_dir>/../../test/skills/hw-util-dashboard/run_tests.py` verifies JSON and CSV inputs against `soc_top`, checks pin counts and bottleneck counts, and verifies typo warnings.

## Companion Skills (`graphify`, `archify` — optional soft links)

This skill works standalone with zero hard dependencies. When `graphify` or `archify` is installed, combine them as soft-linked companions:
- **`graphify` (structure discovery before parsing)**: for large or unfamiliar HW repos (or when `graphify-out/` already exists), query `graphify` first to locate the top module and submodule files before generating `model.json` with `parse_*.py`. Never fabricate utilization metrics or pins from a graph summary.
- **`archify` (narrative report alongside the dashboard)**: use `render_dashboard.py` for interactive pin/block utilization heatmaps. If the user also wants a **high-level bottleneck walkthrough, comparison explainer page, or sequence/dataflow narrative**, hand off to `archify` using `model.json` and the verified utilization table as ground-truth evidence.
