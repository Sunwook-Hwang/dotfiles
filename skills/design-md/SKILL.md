---
name: design-md
description: >-
  Use when the user wants to apply a brand design system (DESIGN.md from
  VoltAgent/awesome-design-md) to a project or UI — including Korean requests
  like 디자인 시스템 적용, DESIGN.md 가져와, 브랜드 스타일, Linear 스타일,
  Stripe 스타일, awesome-design-md.
---

# Design System (`DESIGN.md`)

## Overview

Fetch a curated brand `DESIGN.md` (colors, typography, spacing, component rules) from [VoltAgent/awesome-design-md](https://github.com/VoltAgent/awesome-design-md) into the current project root and follow it when building or styling UI.

## Quick Reference

| Task | Command |
|---|---|
| List all brands (134+) | `python3 "<skill_dir>/scripts/fetch_design_md.py" --list` |
| Filter brands by name | `python3 "<skill_dir>/scripts/fetch_design_md.py" --list linear` |
| Download into `./DESIGN.md` | `python3 "<skill_dir>/scripts/fetch_design_md.py" --brand <name> -o DESIGN.md` |

## Workflow

1. If the user did not name a specific brand, run `--list` (or `--list <query>`) and suggest 3–5 fitting brands.
2. Download the chosen brand's `DESIGN.md` into the project root (`./DESIGN.md`, or the path the user requested).
3. Read the downloaded `DESIGN.md` and apply its exact color tokens, typography scale, radius, spacing, and layout rules to the UI being built or updated.
4. Keep `DESIGN.md` faithful to the fetched spec — do not invent generic default colors when the file specifies exact tokens.
