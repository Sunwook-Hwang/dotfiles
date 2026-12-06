#!/usr/bin/env python3
"""Verify hw-util-dashboard against soc_top with both JSON and CSV utilization inputs."""

import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[2]
sys.path.insert(0, str(REPO_ROOT / "skills" / "rtl-diagram" / "scripts"))
sys.path.insert(0, str(REPO_ROOT / "skills" / "hw-util-dashboard" / "scripts"))

from parse_rtl import parse_sources  # noqa: E402
from render_dashboard import load_util, render_dashboard, validate_util_targets  # noqa: E402

failures = []


def check(label, actual, expected):
    if actual != expected:
        failures.append(f"{label}: expected {expected!r}, got {actual!r}")


model = parse_sources([HERE.parent / "rtl-diagram" / "examples" / "soc_top"])
for fname in ("soc_top_util.json", "soc_top_util.csv"):
    util = load_util(HERE / "examples" / fname)
    warns = validate_util_targets("Top", model, util)
    check(f"{fname} warnings", warns, [])
    page = render_dashboard("Top", model, util, theme="dark")
    pins = sum(int(n) for n in re.findall(r'data-count="(\d+)"', page))
    check(f"{fname} pins drawn", pins, 32)
    check(f"{fname} has 93.5% badge", "93.5%" in page, True)
    check(f"{fname} has heat-high wire", "heat-high" in page, True)

# Custom CSS / DESIGN.md token injection check
styled = render_dashboard("Top", model, util, theme="dark", custom_css=":root { --panel: #111216; }")
check("custom_css injected", "--panel: #111216;" in styled, True)

# Typo warning check
bad_util = {"title": "bad", "cycles": 10, "modules": {"u_ghost": {"util_pct": 50.0}}, "ports": {"u_alu.nope": {"util_pct": 10.0}}}
bad_warns = validate_util_targets("Top", model, bad_util)
check("typo warnings count", len(bad_warns), 2)

if failures:
    print("FAIL")
    for f in failures:
        print(" -", f)
    sys.exit(1)
print("OK: 2 util formats + custom_css + typo check")
