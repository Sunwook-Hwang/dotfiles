#!/usr/bin/env python3
"""Render an interactive hardware utilization dashboard HTML from a parsed diagram model + util JSON/CSV.

Usage:
  render_dashboard.py --model model.json --util util.json [--top Module] [--aspect 16:9] [--theme dark] [-o dashboard.html] [--png dashboard.png]

Works with model JSON emitted by parse_systemc.py, parse_myhdl.py, or parse_rtl.py.
Zero external runtime dependencies — the output HTML works completely offline.
"""

import argparse
import csv
import html
import json
import math
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

CHAR_W = 6.8
ROW = 28
HEADER = 52
STUB = 18
MARGIN = 44
SLOT = 16
LANE_PITCH = 22


def is_active_low(name):
    low = name.lower()
    return low.endswith(("_n", "_b", "rstn", "resetn")) or (low.startswith("n_") and len(low) > 2)


def is_reset(name):
    low = name.lower()
    return low in ("rst", "reset", "rst_n", "rstn", "reset_n", "resetn", "arst", "srst") or low.endswith(
        ("_rst", "_rst_n", "_reset")
    )


def pin_tier(port):
    low = port["name"].lower()
    if port["clock"] or is_reset(low):
        return 0
    if any(k in low for k in ("dbg", "debug", "jtag", "tck", "tms", "tdi", "tdo", "scan", "dft", "gpio")):
        return 3
    if low in (
        "en", "we", "re", "cs", "ce", "oe", "op", "sel", "start", "done",
        "valid", "ready", "req", "ack", "irq", "cfg", "zero",
    ) or low.endswith(("_en", "_we", "_valid", "_ready", "_addr", "addr", "_sel", "_op")):
        return 1
    return 2


def width_label(width):
    return f"[{width - 1}:0]" if width and width > 1 else ""


def pin_label(port):
    label = port["name"]
    if port.get("array"):
        label += f"[{port['array']}]"
    return label


def count_ports(module):
    counts = {"in": 0, "out": 0, "inout": 0}
    for p in module["ports"]:
        counts[p["dir"]] += p["count"]
    counts["total"] = counts["in"] + counts["out"] + counts["inout"]
    return counts


def expected_pin_total(top_name, model):
    modules = model["modules"]
    total = count_ports(modules[top_name])["total"]
    for inst in modules[top_name]["instances"]:
        total += count_ports(modules[inst["type"]])["total"]
    return total


def util_band(pct):
    """Map utilization % to semantic heat tier: none / low / mid / high."""
    if pct is None:
        return "none"
    if pct >= 80.0:
        return "high"
    if pct >= 50.0:
        return "mid"
    return "low"


def load_util(path):
    """Load utilization data from JSON or CSV into canonical dict."""
    p = Path(path)
    if not p.is_file():
        raise SystemExit(f"Util file not found: {p}")
    if p.suffix.lower() == ".csv":
        data = {"title": p.stem, "cycles": None, "modules": {}, "ports": {}}
        with p.open("r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                kind = (row.get("kind") or "").strip().lower()
                target = (row.get("target") or "").strip()
                if not target:
                    continue
                entry = {}
                for num_key in ("util_pct", "stall_pct", "bw_gbps", "active_cycles"):
                    raw = (row.get(num_key) or "").strip()
                    if raw != "":
                        entry[num_key] = float(raw) if num_key != "active_cycles" else int(float(raw))
                note = (row.get("note") or "").strip()
                if note:
                    entry["note"] = note
                if kind in ("module", "inst", "instance", "block"):
                    data["modules"][target] = entry
                elif kind in ("port", "pin", "net"):
                    data["ports"][target] = entry
        return data
    raw = json.loads(p.read_text(encoding="utf-8"))
    return {
        "title": raw.get("title") or p.stem,
        "cycles": raw.get("cycles"),
        "modules": raw.get("modules") or {},
        "ports": raw.get("ports") or {},
    }


def validate_util_targets(top_name, model, util):
    """Return warnings for util targets that do not exist in the top module."""
    top = model["modules"][top_name]
    inst_types = {i["name"]: i["type"] for i in top["instances"]}
    valid_ports = {f"{top_name}.{p['name']}" for p in top["ports"]} | {p["name"] for p in top["ports"]}
    for iname, mtype in inst_types.items():
        for p in model["modules"][mtype]["ports"]:
            valid_ports.add(f"{iname}.{p['name']}")
    valid_nets = {s["name"] for s in top.get("signals", [])} | {p["name"] for p in top["ports"]}

    warnings = []
    for mkey in util["modules"]:
        if mkey not in inst_types and mkey != top_name:
            warnings.append(f"util module '{mkey}' not found in {top_name} instances")
    for pkey in util["ports"]:
        if pkey not in valid_ports and pkey not in valid_nets:
            warnings.append(f"util port/net '{pkey}' not found in {top_name}")
    return warnings


class Pin:
    def __init__(self, owner, port, side):
        self.owner = owner
        self.port = port
        self.side = side
        self.x = self.y = 0.0
        self.gap = 0
        self.net = None
        self.slot_x = 0.0


class Block:
    def __init__(self, inst, module):
        self.inst = inst
        self.module = module
        self.layer = 0
        self.layer_index = 0
        self.x = self.y = self.w = self.h = 0.0
        self.pins = []


def is_driver(pin):
    if pin.owner == "parent":
        return pin.port["dir"] in ("in", "inout")
    return pin.port["dir"] in ("out", "inout")


def build_nets(top_name, model):
    top = model["modules"][top_name]
    modules = model["modules"]
    blocks = {i["name"]: Block(i["name"], i["type"]) for i in top["instances"]}
    parent_pins = []
    for port in top["ports"]:
        pin = Pin("parent", port, "right_boundary" if port["dir"] != "in" else "left_boundary")
        pin.net = port["name"]
        parent_pins.append(pin)
    bound = {(b["inst"], b["port"]): b["net"] for b in top["bindings"]}
    for name, block in blocks.items():
        for port in sorted(modules[block.module]["ports"], key=pin_tier):
            pin = Pin(name, port, "left" if port["dir"] == "in" else "right")
            pin.net = bound.get((name, port["name"]))
            block.pins.append(pin)
    return blocks, parent_pins


def net_pins(blocks, parent_pins):
    all_nets = {}
    for pin in parent_pins:
        if pin.net:
            all_nets.setdefault(pin.net, []).append(pin)
    for block in blocks.values():
        for pin in block.pins:
            if pin.net:
                all_nets.setdefault(pin.net, []).append(pin)
    return {net: pins for net, pins in all_nets.items() if len(pins) > 1}


def assign_layers(blocks, nets):
    edges = set()
    for pins in nets.values():
        for d in pins:
            if d.owner == "parent" or not is_driver(d):
                continue
            for l in pins:
                if l.owner not in ("parent", d.owner) and l.port["dir"] in ("in", "inout"):
                    edges.add((d.owner, l.owner))
    for _ in range(len(blocks) + 1):
        changed = False
        for src, dst in edges:
            if blocks[dst].layer < blocks[src].layer + 1 and blocks[src].layer < len(blocks):
                blocks[dst].layer = blocks[src].layer + 1
                changed = True
        if not changed:
            break
    layers = {}
    for block in blocks.values():
        layers.setdefault(block.layer, []).append(block)
    return [layers[k] for k in sorted(layers)]


def fold_layers(layers, max_cols):
    if not layers or max_cols is None or max_cols >= len(layers):
        return layers
    cols = [[] for _ in range(max_cols)]
    n = len(layers)
    for i, column in enumerate(layers):
        cols[min(max_cols - 1, (i * max_cols) // n)].extend(column)
    return [c for c in cols if c]


def layout(top_name, model, max_cols=None):
    blocks, parent_pins = build_nets(top_name, model)
    nets = net_pins(blocks, parent_pins)
    layers = fold_layers(assign_layers(blocks, nets) if blocks else [], max_cols)

    for block in blocks.values():
        left = [p for p in block.pins if p.side == "left"]
        right = [p for p in block.pins if p.side == "right"]
        lw = max([len(pin_label(p.port) + " " + width_label(p.port["width"])) for p in left] or [0]) * CHAR_W
        rw = max([len(pin_label(p.port) + " " + width_label(p.port["width"])) for p in right] or [0]) * CHAR_W
        title = max(len(block.inst) + 9, len(block.module) + 2) * 7.4
        block.w = max(196, lw + rw + 68, title + 36)
        block.h = HEADER + max(len(left), len(right), 1) * ROW + 14

    left_ports = [p for p in parent_pins if p.side == "left_boundary"]
    right_ports = [p for p in parent_pins if p.side == "right_boundary"]
    K = len(layers)
    for j, column in enumerate(layers):
        for block in column:
            block.layer_index = j

    def pin_gap(pin):
        if pin.owner == "parent":
            return 0 if pin.side == "left_boundary" else K
        return blocks[pin.owner].layer_index if pin.side == "left" else blocks[pin.owner].layer_index + 1

    slots = {}
    for net, pins in nets.items():
        for pin in pins:
            pin.gap = pin_gap(pin)
            slots.setdefault(pin.gap, [])
            if net not in slots[pin.gap]:
                slots[pin.gap].append(net)

    def port_text(pin):
        return (pin_label(pin.port) + " " + width_label(pin.port["width"])).strip()

    label_left = max([len(port_text(p)) for p in left_ports] or [0]) * 7.4 + 36
    label_right = max([len(port_text(p)) for p in right_ports] or [0]) * 7.4 + 36
    lane_nets = {net for net, pins in nets.items() if len({p.gap for p in pins}) > 1}
    label_need = {}
    for net, pins in nets.items():
        if net in lane_nets:
            continue
        driver = next((p for p in pins if is_driver(p)), pins[0])
        need = STUB + (len(net) + 12) * 6.8 + 24
        label_need[driver.gap] = max(label_need.get(driver.gap, 0), need)
    gap_w = [max(82, label_need.get(g, 0)) + SLOT * len(slots.get(g, [])) for g in range(K + 1)] if K else [80]

    col_w = [max(b.w for b in column) for column in layers]
    x = MARGIN + label_left
    boundary_x0 = x
    gap_x = []
    for g in range(K + 1):
        gap_x.append(x)
        x += gap_w[g]
        if g < K:
            for block in layers[g]:
                block.x = x + (col_w[g] - block.w) / 2
            x += col_w[g]
    boundary_x1 = x if K else boundary_x0 + gap_w[0]

    def slot_x(net, gap):
        return gap_x[gap] + 22 + SLOT * slots[gap].index(net)

    lanes = []
    for net, pins in nets.items():
        xs = {slot_x(net, p.gap) for p in pins}
        for pin in pins:
            pin.slot_x = slot_x(net, pin.gap)
        if net in lane_nets:
            lanes.append((min(xs), max(xs), net))
    lanes.sort(key=lambda lane: (-(lane[1] - lane[0]), lane[0]))
    lane_index = {net: i for i, (_, _, net) in enumerate(lanes)}

    body_h = max([sum(b.h for b in column) + 46 * (len(column) - 1) for column in layers] or [0])
    body_h = max(body_h, max(len(left_ports), len(right_ports), 1) * ROW + 20, 80)
    boundary_y0 = MARGIN + 26
    body_y0 = boundary_y0 + (len(lanes) + 1) * LANE_PITCH + 14
    boundary_y1 = body_y0 + body_h + 32

    for column in layers:
        stack = sum(b.h for b in column) + 46 * (len(column) - 1)
        y = body_y0 + (body_h - stack) / 2
        for block in column:
            block.y = y
            y += block.h + 46

    for block in blocks.values():
        li = ri = 0
        for pin in block.pins:
            if pin.side == "left":
                pin.x, pin.y = block.x, block.y + HEADER + ROW * (li + 0.5)
                li += 1
            else:
                pin.x, pin.y = block.x + block.w, block.y + HEADER + ROW * (ri + 0.5)
                ri += 1

    def spread(ports, x_edge):
        n = len(ports)
        wanted = []
        for i, pin in enumerate(ports):
            ys = [o.y for ps in nets.values() if pin in ps for o in ps if o.owner != "parent"]
            wanted.append(sum(ys) / len(ys) if ys else body_y0 + body_h * (i + 0.5) / n)
        floor = body_y0 + ROW / 2
        for i in sorted(range(n), key=lambda i: wanted[i]):
            ports[i].x = x_edge
            ports[i].y = max(wanted[i], floor)
            floor = ports[i].y + ROW

    spread(left_ports, boundary_x0)
    spread(right_ports, boundary_x1)
    boundary_y1 = max(boundary_y1, max([p.y for p in parent_pins] or [0]) + ROW)

    return {
        "blocks": blocks, "parent_pins": parent_pins, "nets": nets, "layers": layers,
        "lane_index": lane_index, "lane_y0": boundary_y0 + 22,
        "bx0": boundary_x0, "bx1": boundary_x1, "by0": boundary_y0, "by1": boundary_y1,
        "label_right": label_right,
    }


def parse_aspect(text):
    if not text:
        return None
    if ":" in text:
        w, h = text.split(":", 1)
        return float(w) / float(h)
    return float(text)


def choose_plan(top_name, model, aspect=None):
    base = layout(top_name, model)
    if not aspect or len(base["layers"]) <= 1:
        return base
    best, best_err = base, float("inf")
    for cols in range(1, len(base["layers"]) + 1):
        cand = layout(top_name, model, max_cols=cols)
        w = cand["bx1"] + cand["label_right"] + MARGIN
        h = cand["by1"] + MARGIN + 20
        err = abs(math.log((w / h) / aspect))
        if err < best_err:
            best, best_err = cand, err
    return best


def pin_ends(pin):
    if pin.owner == "parent":
        return (pin.x, pin.y), (pin.x, pin.y)
    return ((pin.x, pin.y), (pin.x - STUB, pin.y)) if pin.side == "left" else ((pin.x, pin.y), (pin.x + STUB, pin.y))


def route(net, pins, plan):
    lane = plan["lane_index"].get(net)
    segs = []
    if lane is None:
        trunk_x = next(iter({p.slot_x for p in pins}))
        ys = []
        for pin in pins:
            _, end = pin_ends(pin)
            segs.append([end, (trunk_x, end[1])])
            ys.append(end[1])
        if len(ys) > 1 and max(ys) > min(ys):
            segs.append([(trunk_x, min(ys)), (trunk_x, max(ys))])
        return segs
    lane_y = plan["lane_y0"] + LANE_PITCH * lane
    all_x = []
    for pin in pins:
        _, end = pin_ends(pin)
        segs.append([end, (pin.slot_x, end[1]), (pin.slot_x, lane_y)])
        all_x.append(pin.slot_x)
    segs.append([(min(all_x), lane_y), (max(all_x), lane_y)])
    return segs


def port_util_entry(top_name, pin, util):
    """Look up utilization entry for a pin (inst.port, Top.port, bare port, or net name)."""
    ports = util["ports"]
    if pin.owner == "parent":
        for k in (f"{top_name}.{pin.port['name']}", pin.port["name"]):
            if k in ports:
                return ports[k]
    else:
        for k in (f"{pin.owner}.{pin.port['name']}", pin.net):
            if k and k in ports:
                return ports[k]
    return None


def net_util_pct(top_name, net, pins, util):
    vals = []
    if net in util["ports"] and "util_pct" in util["ports"][net]:
        vals.append(util["ports"][net]["util_pct"])
    for p in pins:
        e = port_util_entry(top_name, p, util)
        if e and "util_pct" in e:
            vals.append(e["util_pct"])
    return max(vals) if vals else None


def build_svg(top_name, model, util, aspect=None):
    plan = choose_plan(top_name, model, aspect=aspect)
    blocks, parent_pins, nets = plan["blocks"], plan["parent_pins"], plan["nets"]
    wired_pins = {id(p) for ps in nets.values() for p in ps}
    bx0, bx1, by0, by1 = plan["bx0"], plan["bx1"], plan["by0"], plan["by1"]
    width = bx1 + plan["label_right"] + MARGIN
    height = by1 + MARGIN + 20

    out = []
    add = out.append
    add(f'<svg id="hw-svg" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:.0f} {height:.0f}" '
        f'width="{width:.0f}" height="{height:.0f}" role="img" aria-label="{html.escape(top_name)} utilization diagram">')
    add('<defs>'
        '<marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
        'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="context-stroke"/></marker>'
        '</defs>')
    add(f'<rect class="boundary" x="{bx0:.1f}" y="{by0:.1f}" width="{bx1 - bx0:.1f}" height="{by1 - by0:.1f}" rx="10"/>')
    add(f'<text class="title" x="{bx0:.1f}" y="{by0 - 8:.1f}">{html.escape(top_name)}</text>')

    drawn = 0
    for net, pins in nets.items():
        clock = any(p.port["clock"] for p in pins)
        reset = (not clock) and (is_reset(net) or any(is_reset(p.port["name"]) for p in pins))
        bus = any((p.port["width"] or 1) > 1 for p in pins)
        upct = net_util_pct(top_name, net, pins, util)
        band = util_band(upct)
        owners = sorted({p.owner for p in pins if p.owner != "parent"})
        wcls = "wire" + (" bus" if bus else "") + (f" heat-{band}" if band != "none" else (" clk" if clock else " rst" if reset else ""))
        add(f'<g class="net-group" data-net="{html.escape(net)}" data-owners="{html.escape(",".join(owners))}" '
            f'data-util="{"" if upct is None else f"{upct:.1f}"}">')
        for seg in route(net, pins, plan):
            pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in seg)
            add(f'<polyline class="{wcls}" points="{pts}"/>')
        if len(pins) > 2:
            for (x, y) in {(round(p.slot_x, 1), round(pin_ends(p)[1][1], 1)) for p in pins}:
                add(f'<circle class="dot {f"dot-{band}" if band != "none" else ""}" cx="{x}" cy="{y}" r="2.8"/>')
        driver = next((p for p in pins if is_driver(p)), pins[0])
        _, end = pin_ends(driver)
        w = max([p.port["width"] or 1 for p in pins])
        lbl = (f"{net} /{w}" if w > 1 else net) + (f" ({upct:.0f}%)" if upct is not None else "")
        lane = plan["lane_index"].get(net)
        if lane is None:
            lx, ly = end[0] + (12 if w > 1 else 6), end[1] - 6
            sx, sy = end[0] + 5, end[1]
        else:
            bx = min(p.slot_x for p in pins)
            ly = plan["lane_y0"] + LANE_PITCH * lane - 5
            lx = bx + (12 if w > 1 else 4)
            sx, sy = bx + 7, plan["lane_y0"] + LANE_PITCH * lane
        if w > 1:
            add(f'<line class="slash" x1="{sx - 3:.1f}" y1="{sy + 4:.1f}" x2="{sx + 3:.1f}" y2="{sy - 4:.1f}"/>')
        ncls = f"net net-{band}" if band != "none" else ("net net-clk" if clock else "net net-rst" if reset else "net")
        add(f'<text class="{ncls}" x="{lx:.1f}" y="{ly:.1f}">{html.escape(lbl)}</text>')
        add('</g>')

    for block in blocks.values():
        mentry = util["modules"].get(block.inst) or {}
        mpct = mentry.get("util_pct")
        band = util_band(mpct)
        add(f'<g class="block-group heat-box-{band}" data-instance="{html.escape(block.inst)}" '
            f'data-module="{html.escape(block.module)}" data-util="{"" if mpct is None else f"{mpct:.1f}"}">')
        add(f'<rect class="box box-{band}" x="{block.x:.1f}" y="{block.y:.1f}" width="{block.w:.1f}" height="{block.h:.1f}" rx="4"/>')
        add(f'<rect class="head head-{band}" x="{block.x:.1f}" y="{block.y:.1f}" width="{block.w:.1f}" height="{HEADER - 6}" rx="4"/>')
        add(f'<text class="inst" x="{block.x + 12:.1f}" y="{block.y + 19:.1f}">{html.escape(block.inst)}</text>')
        add(f'<text class="mod" x="{block.x + 12:.1f}" y="{block.y + 34:.1f}">: {html.escape(block.module)}</text>')
        if mpct is not None:
            badge_w = 48
            bx = block.x + block.w - badge_w - 8
            by = block.y + 8
            add(f'<rect class="badge badge-{band}" x="{bx:.1f}" y="{by:.1f}" width="{badge_w}" height="19" rx="9"/>')
            add(f'<text class="badgetxt" x="{bx + badge_w / 2:.1f}" y="{by + 13:.1f}" text-anchor="middle">{mpct:.1f}%</text>')
            # Utilization bar along bottom of header
            bar_w = max(0.0, min(100.0, mpct)) / 100.0 * (block.w - 4)
            add(f'<rect class="ubar-bg" x="{block.x + 2:.1f}" y="{block.y + HEADER - 10:.1f}" width="{block.w - 4:.1f}" height="3.5" rx="1.5"/>')
            add(f'<rect class="ubar-{band}" x="{block.x + 2:.1f}" y="{block.y + HEADER - 10:.1f}" width="{bar_w:.1f}" height="3.5" rx="1.5"/>')
        for pin in block.pins:
            edge, end = pin_ends(pin)
            port = pin.port
            marker = ' marker-start="url(#arrow)" marker-end="url(#arrow)"' if port["dir"] == "inout" else (
                ' marker-end="url(#arrow)"' if port["dir"] == "in" and pin.side == "left" else "")
            pts = (end, edge) if port["dir"] == "in" else (edge, end)
            if port["dir"] == "inout":
                pts = (edge, end)
            rst_p = (not port["clock"]) and is_reset(port["name"])
            add(f'<polyline class="stub{" clk" if port["clock"] else " rst" if rst_p else ""}" '
                f'points="{pts[0][0]:.1f},{pts[0][1]:.1f} {pts[1][0]:.1f},{pts[1][1]:.1f}"{marker}/>')
            if is_active_low(port["name"]):
                ix = pin.x - 3.5 if pin.side == "left" else pin.x + 3.5
                add(f'<circle class="inv" cx="{ix:.1f}" cy="{pin.y:.1f}" r="3.2"/>')
            if pin.net is None:
                add(f'<circle class="nc" cx="{end[0]:.1f}" cy="{end[1]:.1f}" r="3"/>')
            elif id(pin) not in wired_pins:
                ia, dx = ("end", -4) if pin.side == "left" else ("start", 4)
                add(f'<text class="inet" x="{end[0] + dx:.1f}" y="{end[1] + 3.5:.1f}" text-anchor="{ia}">{html.escape(pin.net)}</text>')
            anchor, dx = ("start", 10) if pin.side == "left" else ("end", -10)
            pentry = port_util_entry(top_name, pin, util)
            ppct = pentry.get("util_pct") if pentry else None
            pband = util_band(ppct)
            add(f'<text class="pin pin-{pband}" x="{pin.x + dx:.1f}" y="{pin.y + 4:.1f}" text-anchor="{anchor}" '
                f'data-pin="{html.escape(block.inst)}.{html.escape(port["name"])}" '
                f'data-dir="{port["dir"]}" data-count="{port["count"]}">'
                f'{html.escape(pin_label(port))}<tspan class="w"> {html.escape(width_label(port["width"]))}</tspan></text>')
            if port["clock"]:
                add(f'<path d="M{pin.x:.1f},{pin.y - 5:.1f} L{pin.x + (6 if pin.side == "left" else -6):.1f},{pin.y:.1f} L{pin.x:.1f},{pin.y + 5:.1f}" class="stub"/>')
            drawn += port["count"]
        add('</g>')

    for pin in parent_pins:
        port = pin.port
        left = pin.side == "left_boundary"
        gx = pin.x
        pentry = port_util_entry(top_name, pin, util)
        ppct = pentry.get("util_pct") if pentry else None
        pband = util_band(ppct)
        add(f'<g class="port-group" data-parent-port="{html.escape(port["name"])}" data-dir="{port["dir"]}" '
            f'data-count="{port["count"]}" data-util="{"" if ppct is None else f"{ppct:.1f}"}">')
        if port["dir"] == "in":
            glyph = f"M{gx - 10:.1f},{pin.y - 6:.1f} L{gx + 8:.1f},{pin.y - 6:.1f} L{gx + 14:.1f},{pin.y:.1f} L{gx + 8:.1f},{pin.y + 6:.1f} L{gx - 10:.1f},{pin.y + 6:.1f} z"
        elif port["dir"] == "out":
            glyph = f"M{gx - 4:.1f},{pin.y - 6:.1f} L{gx + 8:.1f},{pin.y - 6:.1f} L{gx + 14:.1f},{pin.y:.1f} L{gx + 8:.1f},{pin.y + 6:.1f} L{gx - 4:.1f},{pin.y + 6:.1f} z"
        else:
            glyph = f"M{gx - 4:.1f},{pin.y:.1f} L{gx + 2:.1f},{pin.y - 6:.1f} L{gx + 10:.1f},{pin.y - 6:.1f} L{gx + 16:.1f},{pin.y:.1f} L{gx + 10:.1f},{pin.y + 6:.1f} L{gx + 2:.1f},{pin.y + 6:.1f} z"
        add(f'<path class="portglyph port-{pband}" d="{glyph}"/>')
        lbl = pin_label(port) + (" " + width_label(port["width"]) if width_label(port["width"]) else "")
        if left:
            add(f'<text class="portname" x="{gx - 16:.1f}" y="{pin.y + 4:.1f}" text-anchor="end">{html.escape(lbl)}</text>')
        else:
            add(f'<text class="portname" x="{gx + 20:.1f}" y="{pin.y + 4:.1f}">{html.escape(lbl)}</text>')
        add('</g>')
        drawn += port["count"]

    add('</svg>')
    expected = expected_pin_total(top_name, model)
    if drawn != expected:
        raise SystemExit(f"Pin count mismatch: drew {drawn}, parsed {expected}")
    return "\n".join(out), drawn, expected


def render_dashboard(top_name, model, util, aspect=None, theme="dark", custom_css=""):
    svg, drawn, expected = build_svg(top_name, model, util, aspect=aspect)
    top = model["modules"][top_name]
    mod_rows = []
    for inst in top["instances"]:
        m = util["modules"].get(inst["name"], {})
        mod_rows.append({
            "inst": inst["name"],
            "module": inst["type"],
            "util_pct": m.get("util_pct"),
            "stall_pct": m.get("stall_pct"),
            "active_cycles": m.get("active_cycles"),
            "note": m.get("note", ""),
            "ports": [
                {
                    "name": p["name"], "dir": p["dir"], "width": p["width"],
                    **(util["ports"].get(f"{inst['name']}.{p['name']}", {})),
                }
                for p in model["modules"][inst["type"]]["ports"]
            ],
        })
    mod_rows.sort(key=lambda r: -(r["util_pct"] if r["util_pct"] is not None else -1))

    port_rows = []
    for key, val in util["ports"].items():
        if "util_pct" in val:
            port_rows.append({"target": key, **val})
    port_rows.sort(key=lambda r: -r["util_pct"])

    mod_utils = [r["util_pct"] for r in mod_rows if r["util_pct"] is not None]
    port_utils = [r["util_pct"] for r in port_rows]
    max_mod = max(mod_utils) if mod_utils else 0.0
    avg_mod = (sum(mod_utils) / len(mod_utils)) if mod_utils else 0.0
    max_port = max(port_utils) if port_utils else 0.0
    low_count = sum(1 for v in mod_utils + port_utils if v < 50.0)

    payload = json.dumps({"top": top_name, "modules": mod_rows, "ports": port_rows}, ensure_ascii=False)
    title = util.get("title") or f"{top_name} Utilization Dashboard"
    cycles_txt = f"{int(util['cycles']):,} cycles" if util.get("cycles") else "cycles: N/A"

    return f"""<!DOCTYPE html>
<html lang="ko" data-theme="{html.escape(theme)}">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>{html.escape(title)}</title>
<style>
:root {{
  --bg: #ffffff; --panel: #f6f8fa; --border: #d0d7de; --fg: #1f2328; --muted: #59636e;
  --boundary-bg: #fbfcfe; --boundary-stroke: #5b6b82;
  --box-bg: #ffffff; --head-bg: #e8eef7; --box-stroke: #1f3a5f;
  --wire: #2d5fa8; --clk: #2e8b57; --rst: #b45309; --inet: #64748b; --nc: #c0392b;
  --low: #dc2626; --low-bg: #fee2e2; --mid: #d97706; --mid-bg: #fef3c7; --high: #16a34a; --high-bg: #dcfce7;
}}
html[data-theme="dark"] {{
  --bg: #0d1117; --panel: #161b22; --border: #30363d; --fg: #e6edf3; --muted: #8b949e;
  --boundary-bg: #161b22; --boundary-stroke: #6e7681;
  --box-bg: #1c2128; --head-bg: #263040; --box-stroke: #79c0ff;
  --wire: #58a6ff; --clk: #3fb950; --rst: #f0883e; --inet: #8b949e; --nc: #f85149;
  --low: #f85149; --low-bg: #3f181a; --mid: #f0883e; --mid-bg: #3b2614; --high: #3fb950; --high-bg: #163322;
}}
* {{ box-sizing: border-box; }}
body {{ margin: 0; font: 13px/1.45 system-ui, -apple-system, sans-serif; background: var(--bg); color: var(--fg); }}
header {{ display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px; padding: 14px 20px; border-bottom: 1px solid var(--border); background: var(--panel); }}
header h1 {{ margin: 0; font-size: 17px; }}
.meta {{ color: var(--muted); font-size: 12px; }}
.controls {{ display: flex; gap: 8px; align-items: center; }}
button {{ background: var(--bg); color: var(--fg); border: 1px solid var(--border); border-radius: 6px; padding: 5px 10px; font-size: 12px; cursor: pointer; }}
button.active {{ border-color: var(--wire); color: var(--wire); font-weight: 600; }}
.kpis {{ display: grid; grid-template-columns: repeat(4, minmax(140px, 1fr)); gap: 10px; padding: 12px 20px; }}
.kpi {{ background: var(--panel); border: 1px solid var(--border); border-radius: 8px; padding: 10px 14px; }}
.kpi .k {{ font-size: 11px; color: var(--muted); }}
.kpi .v {{ font-size: 20px; font-weight: 700; margin-top: 2px; }}
.kpi.good .v {{ color: var(--high); }}
.kpi.warn .v {{ color: var(--low); }}
.main {{ display: grid; grid-template-columns: minmax(0, 1fr) 360px; gap: 14px; padding: 0 20px 20px; align-items: start; }}
@media (max-width: 1080px) {{ .main {{ grid-template-columns: 1fr; }} }}
.canvas-card {{ background: var(--panel); border: 1px solid var(--border); border-radius: 8px; padding: 12px; overflow: auto; }}
.canvas-card svg {{ max-width: 100%; height: auto; display: block; margin: 0 auto; }}
.legend {{ color: var(--muted); font-size: 11.5px; margin-top: 8px; display: flex; gap: 14px; flex-wrap: wrap; }}
.sw {{ display: inline-block; width: 10px; height: 10px; border-radius: 2px; vertical-align: -1px; margin-right: 4px; }}
.side {{ display: flex; flex-direction: column; gap: 12px; }}
.card {{ background: var(--panel); border: 1px solid var(--border); border-radius: 8px; padding: 12px; }}
.card h2 {{ margin: 0 0 8px; font-size: 13px; text-transform: uppercase; letter-spacing: 0.04em; color: var(--muted); }}
table {{ width: 100%; border-collapse: collapse; font-size: 12px; }}
th, td {{ padding: 5px 6px; border-bottom: 1px solid var(--border); text-align: left; }}
tr.clickable {{ cursor: pointer; }}
tr.clickable:hover, tr.selected {{ background: rgba(88,166,255,0.12); }}
.bar-wrap {{ width: 64px; height: 7px; background: var(--border); border-radius: 4px; overflow: hidden; display: inline-block; vertical-align: middle; margin-right: 6px; }}
.bar {{ height: 100%; border-radius: 4px; }}
.pill {{ display: inline-block; padding: 1px 6px; border-radius: 10px; font-size: 11px; font-weight: 600; }}
.pill-low {{ background: var(--low-bg); color: var(--low); }}
.pill-mid {{ background: var(--mid-bg); color: var(--mid); }}
.pill-high {{ background: var(--high-bg); color: var(--high); }}

/* SVG styles */
.boundary {{ fill: var(--boundary-bg); stroke: var(--boundary-stroke); stroke-width: 1.4; stroke-dasharray: 7 4; }}
.title {{ font: 600 14px system-ui,sans-serif; fill: var(--fg); }}
.box {{ fill: var(--box-bg); stroke: var(--box-stroke); stroke-width: 1.6; cursor: pointer; }}
.head {{ fill: var(--head-bg); stroke: var(--box-stroke); stroke-width: 1.6; cursor: pointer; }}
.box-low {{ stroke: var(--low); }} .head-low {{ fill: var(--low-bg); stroke: var(--low); }}
.box-mid {{ stroke: var(--mid); }} .head-mid {{ fill: var(--mid-bg); stroke: var(--mid); }}
.box-high {{ stroke: var(--high); stroke-width: 2.2; }} .head-high {{ fill: var(--high-bg); stroke: var(--high); stroke-width: 2.2; }}
.badge-low {{ fill: var(--low); }} .badge-mid {{ fill: var(--mid); }} .badge-high {{ fill: var(--high); }}
.badgetxt {{ font: 700 10.5px ui-monospace,Menlo,monospace; fill: #ffffff; }}
.ubar-bg {{ fill: var(--border); }}
.ubar-low {{ fill: var(--low); }} .ubar-mid {{ fill: var(--mid); }} .ubar-high {{ fill: var(--high); }}
.inst {{ font: 600 13px system-ui,sans-serif; fill: var(--fg); pointer-events: none; }}
.mod {{ font: 11.5px ui-monospace,Menlo,monospace; fill: var(--muted); pointer-events: none; }}
.pin {{ font: 11px ui-monospace,Menlo,monospace; fill: var(--fg); }}
.pin-high {{ fill: var(--high); font-weight: 600; }} .pin-mid {{ fill: var(--mid); }}
.w {{ fill: var(--muted); }}
.stub {{ stroke: var(--box-stroke); stroke-width: 1.4; fill: none; }}
.wire {{ stroke: var(--wire); stroke-width: 1.4; fill: none; }}
.bus {{ stroke-width: 2.8; }}
.clk {{ stroke: var(--clk); }} .rst {{ stroke: var(--rst); }}
.heat-low {{ stroke: var(--low); }} .heat-mid {{ stroke: var(--mid); }} .heat-high {{ stroke: var(--high); stroke-width: 3.2; }}
.dot {{ fill: var(--wire); }} .dot-low {{ fill: var(--low); }} .dot-mid {{ fill: var(--mid); }} .dot-high {{ fill: var(--high); }}
.slash {{ stroke: var(--box-stroke); stroke-width: 1.5; }}
.inv {{ fill: var(--box-bg); stroke: var(--box-stroke); stroke-width: 1.4; }}
.net {{ font: 10.5px ui-monospace,Menlo,monospace; fill: var(--wire); paint-order: stroke; stroke: var(--boundary-bg); stroke-width: 3.5px; stroke-linejoin: round; }}
.net-clk {{ fill: var(--clk); }} .net-rst {{ fill: var(--rst); }}
.net-low {{ fill: var(--low); }} .net-mid {{ fill: var(--mid); }} .net-high {{ fill: var(--high); font-weight: 700; }}
.inet {{ font: italic 10px ui-monospace,Menlo,monospace; fill: var(--inet); }}
.nc {{ fill: var(--box-bg); stroke: var(--nc); stroke-width: 1.4; }}
.portglyph {{ fill: var(--box-bg); stroke: var(--box-stroke); stroke-width: 1.5; }}
.port-high {{ stroke: var(--high); fill: var(--high-bg); }} .port-mid {{ stroke: var(--mid); fill: var(--mid-bg); }} .port-low {{ stroke: var(--low); }}
.portname {{ font: 600 12px ui-monospace,Menlo,monospace; fill: var(--fg); }}
.dimmed {{ opacity: 0.22; }}
{custom_css}
</style>
</head>
<body>
<header>
  <div>
    <h1>{html.escape(title)}</h1>
    <div class="meta">{html.escape(top_name)} · {cycles_txt} · Pins drawn: {drawn} = parsed: {expected}</div>
  </div>
  <div class="controls">
    <button data-mode="all" class="active" onclick="setFilter('all')">All</button>
    <button data-mode="high" onclick="setFilter('high')">&ge;80% High</button>
    <button data-mode="low" onclick="setFilter('low')">&lt;50% Low</button>
    <button onclick="toggleTheme()" id="theme-btn">Theme</button>
  </div>
</header>

<section class="kpis">
  <div class="kpi {'good' if max_mod >= 80 else ''}"><div class="k">Peak Module Util</div><div class="v">{max_mod:.1f}%</div></div>
  <div class="kpi {'good' if max_port >= 80 else ''}"><div class="k">Peak Port / Net Util</div><div class="v">{max_port:.1f}%</div></div>
  <div class="kpi"><div class="k">Avg Module Util</div><div class="v">{avg_mod:.1f}%</div></div>
  <div class="kpi {'warn' if low_count > 0 else ''}"><div class="k">Underutilized (&lt;50%)</div><div class="v">{low_count}</div></div>
</section>

<section class="main">
  <div class="canvas-card">
    {svg}
    <div class="legend">
      <span><i class="sw" style="background:var(--high)"></i>&ge;80% High (Good)</span>
      <span><i class="sw" style="background:var(--mid)"></i>50–79% Medium</span>
      <span><i class="sw" style="background:var(--low)"></i>&lt;50% Low (Underutilized)</span>
      <span>Thick wire + <code>/N</code> = N-bit bus · Click any block to inspect</span>
    </div>
  </div>
  <aside class="side">
    <div class="card" id="inspector">
      <h2>Inspector</h2>
      <div id="insp-body" class="meta">Click a module block or table row to inspect ports and utilization.</div>
    </div>
    <div class="card">
      <h2>Module Utilization (Top)</h2>
      <table id="mod-table"><thead><tr><th>Instance</th><th>Util</th><th>Stall</th></tr></thead><tbody></tbody></table>
    </div>
    <div class="card">
      <h2>Port / Net Utilization (Top)</h2>
      <table id="port-table"><thead><tr><th>Port / Net</th><th>Util</th><th>BW</th></tr></thead><tbody></tbody></table>
    </div>
  </aside>
</section>

<script>
const DATA = {payload};
let selectedInst = null;

function bandOf(v) {{ return v == null ? 'none' : (v >= 80 ? 'high' : (v >= 50 ? 'mid' : 'low')); }}
function barHtml(v) {{
  if (v == null) return '<span class="meta">N/A</span>';
  const b = bandOf(v);
  const col = `var(--${{b}})`;
  return `<span class="bar-wrap"><span class="bar" style="width:${{Math.min(100,v)}}%;background:${{col}}"></span></span><span class="pill pill-${{b}}">${{v.toFixed(1)}}%</span>`;
}}

function renderTables() {{
  const mtb = document.querySelector('#mod-table tbody');
  mtb.innerHTML = DATA.modules.map(m =>
    `<tr class="clickable" data-inst="${{m.inst}}" onclick="selectInst('${{m.inst}}')">` +
    `<td><strong>${{m.inst}}</strong><div class="meta">${{m.module}}</div></td>` +
    `<td>${{barHtml(m.util_pct)}}</td>` +
    `<td>${{m.stall_pct != null ? m.stall_pct.toFixed(1)+'%' : '-'}}</td></tr>`
  ).join('');
  const ptb = document.querySelector('#port-table tbody');
  ptb.innerHTML = DATA.ports.slice(0, 12).map(p =>
    `<tr class="clickable" onclick="highlightPort('${{p.target}}')">` +
    `<td><code>${{p.target}}</code></td>` +
    `<td>${{barHtml(p.util_pct)}}</td>` +
    `<td>${{p.bw_gbps != null ? p.bw_gbps.toFixed(2)+' GB/s' : '-'}}</td></tr>`
  ).join('');
}}

function selectInst(inst) {{
  selectedInst = (selectedInst === inst) ? null : inst;
  document.querySelectorAll('#mod-table tr').forEach(r => r.classList.toggle('selected', r.dataset.inst === selectedInst));
  document.querySelectorAll('.block-group').forEach(g => g.classList.toggle('dimmed', selectedInst && g.dataset.instance !== selectedInst));
  document.querySelectorAll('.net-group').forEach(g => {{
    const owners = (g.dataset.owners || '').split(',');
    g.classList.toggle('dimmed', selectedInst && !owners.includes(selectedInst));
  }});
  const body = document.getElementById('insp-body');
  if (!selectedInst) {{ body.textContent = 'Click a module block or table row to inspect ports and utilization.'; return; }}
  const m = DATA.modules.find(x => x.inst === selectedInst);
  if (!m) return;
  const rows = m.ports.map(p =>
    `<tr><td><code>${{p.name}}</code> <span class="meta">${{p.dir}}${{p.width > 1 ? ' ['+(p.width-1)+':0]' : ''}}</span></td>` +
    `<td>${{barHtml(p.util_pct)}}</td></tr>`
  ).join('');
  body.innerHTML = `<div><strong>${{m.inst}}</strong> <span class="meta">: ${{m.module}}</span></div>` +
    `<div style="margin:6px 0">${{barHtml(m.util_pct)}} ${{m.stall_pct != null ? ' · Stall ' + m.stall_pct.toFixed(1) + '%' : ''}}</div>` +
    (m.note ? `<div class="meta" style="margin-bottom:6px">${{m.note}}</div>` : '') +
    `<table><thead><tr><th>Port</th><th>Util</th></tr></thead><tbody>${{rows}}</tbody></table>`;
}}

function highlightPort(target) {{
  const inst = target.includes('.') ? target.split('.')[0] : null;
  if (inst && DATA.modules.some(m => m.inst === inst)) selectInst(inst);
}}

function setFilter(mode) {{
  selectedInst = null;
  document.querySelectorAll('.controls button[data-mode]').forEach(b => b.classList.toggle('active', b.dataset.mode === mode));
  document.querySelectorAll('.block-group, .net-group, .port-group').forEach(el => {{
    const raw = el.dataset.util;
    if (mode === 'all') {{ el.classList.remove('dimmed'); return; }}
    if (raw === '') {{ el.classList.add('dimmed'); return; }}
    const u = parseFloat(raw);
    el.classList.toggle('dimmed', mode === 'high' ? u < 80 : u >= 50);
  }});
}}

function toggleTheme() {{
  const cur = document.documentElement.getAttribute('data-theme');
  document.documentElement.setAttribute('data-theme', cur === 'dark' ? 'light' : 'dark');
}}

document.querySelectorAll('.block-group').forEach(g => g.addEventListener('click', () => selectInst(g.dataset.instance)));
renderTables();
</script>
</body>
</html>
"""


def export_png(html_path, png_path, width=1480, height=960):
    chrome = None
    for c in (
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
        shutil.which("google-chrome"),
        shutil.which("chromium"),
    ):
        if c and Path(c).is_file():
            chrome = c
            break
    if not chrome:
        raise SystemExit("PNG export requires Chrome/Chromium")
    subprocess.run(
        [
            chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars",
            "--force-device-scale-factor=2", f"--window-size={width},{height}",
            f"--screenshot={Path(png_path).resolve()}", Path(html_path).resolve().as_uri(),
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--model", required=True, help="JSON model from parse_systemc.py / parse_myhdl.py / parse_rtl.py")
    ap.add_argument("--util", required=True, help="utilization data (.json or .csv)")
    ap.add_argument("--top", help="module to draw (default: single root in model)")
    ap.add_argument("--aspect", help="diagram aspect ratio, e.g. 16:9, 4:3, 1:1")
    ap.add_argument("--theme", choices=["light", "dark"], default="dark", help="initial dashboard theme")
    ap.add_argument("--css", help="optional CSS file (e.g. tokens derived from DESIGN.md) appended to <style>")
    ap.add_argument("-o", "--output", default="dashboard.html", help="output HTML file")
    ap.add_argument("--png", help="optional 2x screenshot PNG of the dashboard")
    args = ap.parse_args()

    model = json.loads(Path(args.model).read_text(encoding="utf-8"))
    util = load_util(args.util)
    top = args.top
    if top is None:
        if len(model.get("roots", [])) != 1:
            raise SystemExit(f"Pick one with --top; candidates: {', '.join(model.get('roots', []))}")
        top = model["roots"][0]
    if top not in model["modules"]:
        raise SystemExit(f"Unknown module {top}")

    for w in validate_util_targets(top, model, util):
        print(f"WARN: {w}", file=sys.stderr)

    out_path = Path(args.output)
    custom_css = Path(args.css).read_text(encoding="utf-8") if args.css else ""
    out_path.write_text(
        render_dashboard(top, model, util, aspect=parse_aspect(args.aspect), theme=args.theme, custom_css=custom_css),
        encoding="utf-8",
    )
    print(f"OK: {out_path}")
    if args.png:
        export_png(out_path, args.png)
        print(f"OK: {args.png}")


if __name__ == "__main__":
    main()
