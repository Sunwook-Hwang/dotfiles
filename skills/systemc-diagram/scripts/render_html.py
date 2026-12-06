#!/usr/bin/env python3
"""Draw a SystemC module hierarchy level as a block diagram in one self-contained HTML file.

Usage: render_html.py <file-or-dir> [...] [--top Module] [-o diagram.html]

One diagram shows the top module's boundary, its child instances as blocks with every
declared port drawn as a pin (inputs left, outputs and inouts right), and the nets between
them as orthogonal wires. The number of pins drawn is checked against the parsed ports and
the script exits non-zero if they differ.
"""

import argparse
import html
import math
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from parse_systemc import count_ports, parse_sources

CHAR_W = 6.8
ROW = 28
HEADER = 48
STUB = 18
MARGIN = 44
SLOT = 16
LANE_PITCH = 22

THEMES = {
    "light": {
        "bg": "#ffffff", "page_fg": "#1f2d3d", "sub": "#5b6b82",
        "wrap_border": "#e1e6ee", "th_bg": "#eef2f7", "td_border": "#c8d1dc",
        "boundary_bg": "#fbfcfe", "boundary_stroke": "#5b6b82",
        "box_bg": "#ffffff", "head_bg": "#e8eef7", "box_stroke": "#1f3a5f",
        "title": "#1f2d3d", "inst": "#10243f", "mod": "#4a5b73", "pin": "#1b2a3d", "w": "#7a8798",
        "wire": "#2d5fa8", "clk": "#2e8b57", "rst": "#b45309", "cdc": "#c026d3",
        "asgn": "#475569", "inet": "#64748b", "nc": "#c0392b", "nc_bg": "#fff5f5",
        "mux_bg": "#f8fafc", "port_bg": "#ffffff", "warn_fg": "#8a5a00",
        "clk_tints": ["#e8eef7", "#e6f4ea", "#fef3c7", "#f3e8ff"],
    },
    "dark": {
        "bg": "#0d1117", "page_fg": "#e6edf3", "sub": "#8b949e",
        "wrap_border": "#30363d", "th_bg": "#21262d", "td_border": "#30363d",
        "boundary_bg": "#161b22", "boundary_stroke": "#6e7681",
        "box_bg": "#1c2128", "head_bg": "#263040", "box_stroke": "#79c0ff",
        "title": "#f0f6fc", "inst": "#f0f6fc", "mod": "#9da7b3", "pin": "#e6edf3", "w": "#8b949e",
        "wire": "#58a6ff", "clk": "#3fb950", "rst": "#f0883e", "cdc": "#e879f9",
        "asgn": "#8b949e", "inet": "#8b949e", "nc": "#f85149", "nc_bg": "#3c1c1e",
        "mux_bg": "#263040", "port_bg": "#1c2128", "warn_fg": "#e3b341",
        "clk_tints": ["#263040", "#1b3326", "#3b2c1a", "#322242"],
    },
}


def is_active_low(name):
    low = name.lower()
    return low.endswith(("_n", "_b", "rstn", "resetn")) or (low.startswith("n_") and len(low) > 2)


def is_reset(name):
    low = name.lower()
    return low in ("rst", "reset", "rst_n", "rstn", "reset_n", "resetn", "arst", "srst") or low.endswith(("_rst", "_rst_n", "_reset"))


def pin_tier(port):
    """Logical ASIC/FPGA pin order: 0=clk/rst, 1=control/addr, 2=data, 3=debug/test."""
    low = port["name"].lower()
    if port["clock"] or is_reset(low):
        return 0
    if any(k in low for k in ("dbg", "debug", "jtag", "tck", "tms", "tdi", "tdo", "scan", "dft", "gpio")):
        return 3
    if low in ("en", "we", "re", "cs", "ce", "oe", "op", "sel", "start", "done", "valid", "ready", "req", "ack", "irq", "cfg", "zero") or low.endswith(("_en", "_we", "_valid", "_ready", "_addr", "addr", "_sel", "_op")):
        return 1
    return 2


def width_label(width):
    return f"[{width - 1}:0]" if width and width > 1 else ""


def pin_label(port):
    label = port["name"]
    if port["array"]:
        label += f"[{port['array']}]"
    return label


def pin_suffix(port):
    return width_label(port["width"])


def left_side(port):
    return port["dir"] == "in"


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
    def __init__(self, inst, module, is_boundary_port=False):
        self.inst = inst
        self.module = module
        self.layer = 0
        self.x = self.y = 0.0
        self.w = self.h = 0.0
        self.pins = []


def build_nets(top_name, model):
    top = model["modules"][top_name]
    modules = model["modules"]
    blocks = {i["name"]: Block(i["name"], i["type"]) for i in top["instances"]}
    parent_pins = []
    for port in top["ports"]:
        pin = Pin("parent", port, "right_boundary" if port["dir"] != "in" else "left_boundary")
        pin.net = port["name"]
        parent_pins.append(pin)
    bound = {}
    for b in top["bindings"]:
        bound[(b["inst"], b["port"])] = b["net"]
    for name, block in blocks.items():
        ordered_ports = sorted(modules[block.module]["ports"], key=pin_tier)
        for port in ordered_ports:
            pin = Pin(name, port, "left" if left_side(port) else "right")
            pin.net = bound.get((name, port["name"]))
            block.pins.append(pin)
    return blocks, parent_pins


def net_pins(blocks, parent_pins, assigns=None):
    all_nets = {}
    for pin in parent_pins:
        if pin.net:
            all_nets.setdefault(pin.net, []).append(pin)
    for block in blocks.values():
        for pin in block.pins:
            if pin.net:
                all_nets.setdefault(pin.net, []).append(pin)
    # Direct pin-to-pin nets
    nets = {net: pins for net, pins in all_nets.items() if len(pins) > 1}
    # Combinational assign / MUX bridges: only link an unwired child-block pin to an unwired boundary port (or another unwired child pin)
    assign_meta = {}
    for a in (assigns or []):
        dst_pins = all_nets.get(a["dst"], [])
        if len(dst_pins) != 1:
            continue
        dst_pin = dst_pins[0]
        for src in a["srcs"]:
            src_pins = all_nets.get(src, [])
            if len(src_pins) != 1:
                continue
            src_pin = src_pins[0]
            # Never bridge boundary-to-boundary or self-to-self; require at least one child block pin
            if src_pin is dst_pin or (src_pin.owner == "parent" and dst_pin.owner == "parent"):
                continue
            # Skip wide status-concatenation readback registers whose width differs from a 1-bit tap
            sw, dw = src_pin.port.get("width") or 1, dst_pin.port.get("width") or 1
            if sw != dw:
                continue
            vname = f"{src}->{a['dst']}"
            if vname not in nets:
                nets[vname] = [src_pin, dst_pin]
                assign_meta[vname] = {"src": src, "dst": a["dst"], "mux": a.get("mux", False), "mux_n": a.get("mux_n", 2), "sel": a.get("sel")}
    return nets, assign_meta


def is_driver(pin):
    if pin.owner == "parent":
        return pin.port["dir"] in ("in", "inout")
    return pin.port["dir"] in ("out", "inout")


def assign_layers(blocks, nets):
    edges = set()
    for pins in nets.values():
        for d in pins:
            if d.owner == "parent" or not is_driver(d):
                continue
            for l in pins:
                if l.owner not in ("parent", d.owner) and (l.port["dir"] in ("in", "inout")):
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


def order_layers(layers, nets):
    position = {}
    for column in layers:
        for i, block in enumerate(column):
            position[block.inst] = i
    for _ in range(2):
        for column in layers:
            def barycenter(block):
                values = []
                for pin in block.pins:
                    for other in nets.get(pin.net, []):
                        if other.owner not in ("parent", block.inst):
                            values.append(position[other.owner])
                return sum(values) / len(values) if values else position[block.inst]
            column.sort(key=barycenter)
            for i, block in enumerate(column):
                position[block.inst] = i



def parse_aspect(text):
    """Parse 'W:H' (e.g. '1:1', '16:9', '4:3') or float string into width/height ratio."""
    if not text:
        return None
    if ":" in text:
        w_s, h_s = text.split(":", 1)
        w, h = float(w_s), float(h_s)
        if w <= 0 or h <= 0:
            raise SystemExit(f"Invalid --aspect '{text}'")
        return w / h
    val = float(text)
    if val <= 0:
        raise SystemExit(f"Invalid --aspect '{text}'")
    return val


def fold_layers(layers, max_cols):
    """Group ordered layers into at most max_cols columns, preserving left-to-right order."""
    if not layers or max_cols is None or max_cols >= len(layers):
        return layers
    cols = [[] for _ in range(max_cols)]
    n = len(layers)
    for i, column in enumerate(layers):
        bucket = min(max_cols - 1, (i * max_cols) // n)
        cols[bucket].extend(column)
    return [c for c in cols if c]

def layout(top_name, model, max_cols=None):
    blocks, parent_pins = build_nets(top_name, model)
    nets, assign_meta = net_pins(blocks, parent_pins, model["modules"][top_name].get("assigns"))
    layers = assign_layers(blocks, nets) if blocks else []
    layers = fold_layers(layers, max_cols)
    order_layers(layers, nets)

    for block in blocks.values():
        left = [p for p in block.pins if p.side == "left"]
        right = [p for p in block.pins if p.side == "right"]
        lw = max([len(pin_label(p.port) + " " + pin_suffix(p.port)) for p in left] or [0]) * CHAR_W
        rw = max([len(pin_label(p.port) + " " + pin_suffix(p.port)) for p in right] or [0]) * CHAR_W
        title = max(len(block.inst), len(block.module) + 2) * 7.4
        block.w = max(176, lw + rw + 64, title + 36)
        block.h = HEADER + max(len(left), len(right), 1) * ROW + 14

    left_ports = [p for p in parent_pins if p.side == "left_boundary"]
    right_ports = [p for p in parent_pins if p.side == "right_boundary"]
    K = len(layers)

    # gap bookkeeping: gap g sits left of layer g; gap K sits right of the last layer
    def pin_gap(pin):
        if pin.owner == "parent":
            return 0 if pin.side == "left_boundary" else K
        layer = blocks[pin.owner].layer_index
        return layer if pin.side == "left" else layer + 1

    for j, column in enumerate(layers):
        for block in column:
            block.layer_index = j
    slots = {}
    for net, pins in nets.items():
        for pin in pins:
            pin.gap = pin_gap(pin)
            slots.setdefault(pin.gap, [])
            if net not in slots[pin.gap]:
                slots[pin.gap].append(net)

    def port_text(pin):
        return (pin_label(pin.port) + " " + width_label(pin.port["width"])).strip()

    label_left = max([len(port_text(p)) for p in left_ports] or [0]) * 7.4 + 34
    label_right = max([len(port_text(p)) for p in right_ports] or [0]) * 7.4 + 34
    lane_nets = {net for net, pins in nets.items() if len({p.gap for p in pins}) > 1}
    label_need = {}
    for net, pins in nets.items():
        if net in lane_nets:
            continue
        driver = next((p for p in pins if is_driver(p)), pins[0])
        width = max([(p.port["width"] or 1) for p in pins])
        if net in assign_meta and assign_meta[net]["mux"]:
            am = assign_meta[net]
            need = STUB + (len(am["src"]) + len(am["dst"])) * 6.8 + 66
        else:
            text = net + (" " + width_label(width) if width > 1 else "")
            need = STUB + len(text) * 6.8 + 24
        label_need[driver.gap] = max(label_need.get(driver.gap, 0), need)
    wired_ids = {id(q) for ps in nets.values() for q in ps}
    for block in blocks.values():
        for pin in block.pins:
            if pin.net is not None and id(pin) not in wired_ids:
                g = pin_gap(pin)
                need = STUB + len(pin.net) * 6.2 + 18
                label_need[g] = max(label_need.get(g, 0), need)
    if blocks:
        for pin in parent_pins:
            if id(pin) not in wired_ids:
                g = pin_gap(pin)
                need = STUB + len("internal") * 6.2 + 24
                label_need[g] = max(label_need.get(g, 0), need)
    gap_w = [max(76, label_need.get(g, 0)) + SLOT * len(slots.get(g, [])) for g in range(K + 1)]
    if K == 0:
        gap_w = [80]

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
    if K == 0:
        gap_x = [boundary_x0]
        boundary_x1 = boundary_x0 + gap_w[0]

    # lanes: nets whose pins use more than one channel x run through a horizontal lane above the blocks
    def slot_x(net, gap):
        return gap_x[gap] + 22 + SLOT * slots[gap].index(net)

    lanes = []
    for net, pins in nets.items():
        xs = {slot_x(net, p.gap) for p in pins}
        for pin in pins:
            pin.slot_x = slot_x(net, pin.gap)
        if net in lane_nets:
            lanes.append((min(xs), max(xs), net))
    # widest spans on top so a drop line crosses as few lanes as possible
    lanes.sort(key=lambda lane: (-(lane[1] - lane[0]), lane[0]))
    lane_y0 = 0
    lane_index = {net: i for i, (_, _, net) in enumerate(lanes)}

    body_h = max([sum(b.h for b in column) + 46 * (len(column) - 1) for column in layers] or [0])
    port_rows = max(len(left_ports), len(right_ports), 1) * ROW + 20
    body_h = max(body_h, port_rows, 80)
    boundary_y0 = MARGIN + 26
    lane_band = (len(lanes) + 1) * LANE_PITCH + 14
    body_y0 = boundary_y0 + lane_band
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
                pin.x = block.x
                pin.y = block.y + HEADER + ROW * (li + 0.5)
                li += 1
            else:
                pin.x = block.x + block.w
                pin.y = block.y + HEADER + ROW * (ri + 0.5)
                ri += 1

    def spread(ports, x_edge):
        n = len(ports)
        wanted = []
        for i, pin in enumerate(ports):
            ys = [o.y for ps in nets.values() if pin in ps for o in ps if o.owner != "parent"]
            wanted.append(sum(ys) / len(ys) if ys else body_y0 + body_h * (i + 0.5) / n)
        order = sorted(range(n), key=lambda i: wanted[i])
        floor = body_y0 + ROW / 2
        for i in order:
            ports[i].x = x_edge
            ports[i].y = max(wanted[i], floor)
            floor = ports[i].y + ROW

    spread(left_ports, boundary_x0)
    spread(right_ports, boundary_x1)
    lowest = max([p.y for p in parent_pins] or [0])
    boundary_y1 = max(boundary_y1, lowest + ROW)

    return {
        "blocks": blocks, "parent_pins": parent_pins, "nets": nets, "assign_meta": assign_meta, "layers": layers,
        "lanes": lanes, "lane_index": lane_index, "lane_y0": boundary_y0 + 22,
        "bx0": boundary_x0, "bx1": boundary_x1, "by0": boundary_y0, "by1": boundary_y1,
        "label_right": label_right, "slot_x": slot_x,
    }


def pin_ends(pin):
    """(box-edge point, stub-end point) for a pin."""
    if pin.owner == "parent":
        return (pin.x, pin.y), (pin.x, pin.y)
    if pin.side == "left":
        return (pin.x, pin.y), (pin.x - STUB, pin.y)
    return (pin.x, pin.y), (pin.x + STUB, pin.y)


def route(net, pins, plan):
    """Polylines (list of point lists) for one net."""
    lane = plan["lane_index"].get(net)
    segs = []
    xs = {p.slot_x for p in pins}
    if lane is None:
        trunk_x = next(iter(xs))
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



def choose_plan(top_name, model, aspect=None):
    base = layout(top_name, model)
    if not aspect or len(base["layers"]) <= 1:
        return base
    best_plan = base
    best_err = float("inf")
    for cols in range(1, len(base["layers"]) + 1):
        cand = layout(top_name, model, max_cols=cols)
        w = cand["bx1"] + cand["label_right"] + MARGIN
        h = cand["by1"] + MARGIN + 20
        err = abs(math.log((w / h) / aspect))
        if err < best_err:
            best_err = err
            best_plan = cand
    return best_plan

def svg_for(top_name, model, aspect=None, theme="light"):
    th = THEMES[theme]
    plan = choose_plan(top_name, model, aspect=aspect)
    blocks, parent_pins, nets, assign_meta = plan["blocks"], plan["parent_pins"], plan["nets"], plan["assign_meta"]
    wired_pins = {id(p) for ps in nets.values() for p in ps}
    out = []
    add = out.append
    by0, by1, bx0, bx1 = plan["by0"], plan["by1"], plan["bx0"], plan["bx1"]
    nat_w = bx1 + plan["label_right"] + MARGIN
    nat_h = by1 + MARGIN + 20
    width, height = nat_w, nat_h
    ox = oy = 0.0
    if aspect:
        if nat_w / nat_h > aspect:
            height = math.ceil(nat_w / aspect)
            oy = (height - nat_h) / 2.0
        else:
            width = math.ceil(nat_h * aspect)
            ox = (width - nat_w) / 2.0
    add(f'<svg xmlns="http://www.w3.org/2000/svg" width="{width:.0f}" height="{height:.0f}" '
        f'viewBox="0 0 {width:.0f} {height:.0f}" role="img" aria-label="{html.escape(top_name)} block diagram">')
    add('<defs>'
        '<marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
        'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="context-stroke"/></marker>'
        '</defs>')
    add(f'<style>'
        f'.boundary{{fill:{th["boundary_bg"]};stroke:{th["boundary_stroke"]};stroke-width:1.4;stroke-dasharray:7 4}}'
        f'.title{{font:600 14px system-ui,sans-serif;fill:{th["title"]}}}'
        f'.box{{fill:{th["box_bg"]};stroke:{th["box_stroke"]};stroke-width:1.6}}'
        f'.head{{fill:{th["head_bg"]};stroke:{th["box_stroke"]};stroke-width:1.6}}'
        f'.inst{{font:600 13px system-ui,sans-serif;fill:{th["inst"]}}}'
        f'.mod{{font:12px ui-monospace,Menlo,monospace;fill:{th["mod"]}}}'
        f'.pin{{font:11px ui-monospace,Menlo,monospace;fill:{th["pin"]}}}'
        f'.w{{fill:{th["w"]}}}'
        f'.stub{{stroke:{th["box_stroke"]};stroke-width:1.4;fill:none}}'
        f'.wire{{stroke:{th["wire"]};stroke-width:1.4;fill:none}}'
        f'.bus{{stroke-width:2.8}}'
        f'.clk{{stroke:{th["clk"]}}}'
        f'.rst{{stroke:{th["rst"]}}}'
        f'.cdc{{stroke:{th["cdc"]};stroke-dasharray:5 3}}'
        f'.asgn{{stroke:{th["asgn"]};stroke-dasharray:5 3}}'
        f'.mux{{fill:{th["mux_bg"]};stroke:{th["box_stroke"]};stroke-width:1.4}}'
        f'.muxtxt{{font:600 8.5px system-ui,sans-serif;fill:{th["inst"]}}}'
        f'.net-asgn{{fill:{th["asgn"]}}}'
        f'.net-cdc{{fill:{th["cdc"]}}}'
        f'.slash{{stroke:{th["box_stroke"]};stroke-width:1.5}}'
        f'.inv{{fill:{th["box_bg"]};stroke:{th["box_stroke"]};stroke-width:1.4}}'
        f'.net{{font:10.5px ui-monospace,Menlo,monospace;fill:{th["wire"]};paint-order:stroke;stroke:{th["boundary_bg"]};stroke-width:3.5px;stroke-linejoin:round}}'
        f'.net-clk{{fill:{th["clk"]}}}'
        f'.net-rst{{fill:{th["rst"]}}}'
        f'.inet{{font:italic 10px ui-monospace,Menlo,monospace;fill:{th["inet"]};paint-order:stroke;stroke:{th["boundary_bg"]};stroke-width:3px;stroke-linejoin:round}}'
        f'.nc{{fill:{th["box_bg"]};stroke:{th["nc"]};stroke-width:1.4}}'
        f'.dot{{fill:{th["wire"]}}}'
        f'.portglyph{{fill:{th["port_bg"]};stroke:{th["box_stroke"]};stroke-width:1.5}}'
        f'.portname{{font:600 12px ui-monospace,Menlo,monospace;fill:{th["inst"]}}}'
        f'</style>')
    add(f'<rect x="0" y="0" width="{width:.0f}" height="{height:.0f}" fill="{th["bg"]}"/>')
    if ox or oy:
        add(f'<g transform="translate({ox:.1f},{oy:.1f})">')
    add(f'<rect class="boundary" x="{bx0:.1f}" y="{by0:.1f}" width="{bx1 - bx0:.1f}" '
        f'height="{by1 - by0:.1f}" rx="10"/>')
    add(f'<text class="title" x="{bx0:.1f}" y="{by0 - 8:.1f}">{html.escape(top_name)}</text>')

    drawn = 0
    # Detect clock domain per block for multi-clock CDC highlighting
    block_clk = {}
    for bname, blk in blocks.items():
        clks = sorted({p.net for p in blk.pins if p.port["clock"] and p.net})
        if clks:
            block_clk[bname] = clks[0]
    distinct_clks = sorted(set(block_clk.values()))
    clk_tints = th["clk_tints"]
    multi_clk = len(distinct_clks) > 1

    for net, pins in nets.items():
        clock = any(p.port["clock"] for p in pins)
        reset = (not clock) and (is_reset(net) or any(is_reset(p.port["name"]) for p in pins))
        doms = {block_clk[p.owner] for p in pins if p.owner in block_clk}
        cdc = multi_clk and (not clock) and (not reset) and len(doms) > 1
        bus = any((p.port["width"] or 1) > 1 for p in pins)
        ameta = assign_meta.get(net)
        is_mux = bool(ameta and ameta["mux"])
        cls = "wire" + (" bus" if bus else "") + (" clk" if clock else " rst" if reset else " cdc" if cdc else " asgn" if (ameta and not is_mux) else "")
        segs = route(net, pins, plan)
        for seg in segs:
            points = " ".join(f"{x:.1f},{y:.1f}" for x, y in seg)
            add(f'<polyline class="{cls}" points="{points}"/>')
        # junction dots where a trunk or lane has more than two branches
        if len(pins) > 2:
            seen = {}
            for pin in pins:
                _, end = pin_ends(pin)
                key = (round(pin.slot_x, 1), round(end[1], 1))
                seen[key] = seen.get(key, 0) + 1
            for (x, y), _ in seen.items():
                add(f'<circle class="dot" cx="{x}" cy="{y}" r="2.6"/>')
        driver = next((p for p in pins if is_driver(p)), pins[0])
        _, end = pin_ends(driver)
        w = max([p["width"] or 1 for p in (q.port for q in pins)])
        base_lbl = (f"{ameta['src']} (mux)" if ameta["mux"] else f"{ameta['src']} (assign)") if ameta else net
        label = (f"{base_lbl} /{w}" if w > 1 else base_lbl) + (" [CDC]" if cdc else "")
        lane = plan["lane_index"].get(net)
        if lane is None:
            lx, ly = end[0] + 12 if w > 1 else end[0] + 6, end[1] - 6
            sx, sy = end[0] + 5, end[1]
        else:
            base_x = min(p.slot_x for p in pins)
            ly = plan["lane_y0"] + LANE_PITCH * lane - 5
            lx = base_x + 12 if w > 1 else base_x + 4
            sx, sy = base_x + 7, plan["lane_y0"] + LANE_PITCH * lane
        if is_mux and lane is None and len(pins) == 2:
            _, p0 = pin_ends(pins[0])
            _, p1 = pin_ends(pins[1])
            xl, xr = (p0[0], p1[0]) if p0[0] <= p1[0] else (p1[0], p0[0])
            mx = (xl + xr) / 2.0
            my = p0[1]
            # Standard IEEE 91 trapezoid MUX: wider left (inputs), narrower right (output)
            pts = f"{mx - 13:.1f},{my - 10:.1f} {mx + 13:.1f},{my - 6:.1f} {mx + 13:.1f},{my + 6:.1f} {mx - 13:.1f},{my + 10:.1f}"
            add(f'<polygon class="mux" points="{pts}"/>')
            mux_lbl = f"{ameta.get('mux_n', 2)}:1"
            add(f'<text class="muxtxt" x="{mx:.1f}" y="{my + 3:.1f}" text-anchor="middle">{mux_lbl}</text>')
            if ameta.get("sel"):
                add(f'<line class="stub" x1="{mx:.1f}" y1="{my - 14:.1f}" x2="{mx:.1f}" y2="{my - 8:.1f}"/>')
            add(f'<text class="net" x="{mx - 18:.1f}" y="{my - 4:.1f}" text-anchor="end">{html.escape(ameta["src"])}</text>')
            add(f'<text class="net" x="{mx + 18:.1f}" y="{my - 4:.1f}" text-anchor="start">{html.escape(ameta["dst"])}</text>')
        else:
            if w > 1:
                add(f'<line class="slash" x1="{sx - 3:.1f}" y1="{sy + 4:.1f}" x2="{sx + 3:.1f}" y2="{sy - 4:.1f}"/>')
            ncls = "net net-clk" if clock else ("net net-rst" if reset else ("net net-cdc" if cdc else ("net net-asgn" if ameta else "net")))
            add(f'<text class="{ncls}" x="{lx:.1f}" y="{ly:.1f}">{html.escape(label)}</text>')

    for block in blocks.values():
        add(f'<g data-instance="{html.escape(block.inst)}" data-module="{html.escape(block.module)}">')
        add(f'<rect class="box" x="{block.x:.1f}" y="{block.y:.1f}" width="{block.w:.1f}" height="{block.h:.1f}" rx="3"/>')
        tint = clk_tints[distinct_clks.index(block_clk[block.inst]) % len(clk_tints)] if (multi_clk and block.inst in block_clk) else th["head_bg"]
        add(f'<rect class="head" style="fill:{tint}" x="{block.x:.1f}" y="{block.y:.1f}" width="{block.w:.1f}" height="{HEADER - 6}" rx="3"/>')
        add(f'<text class="inst" x="{block.x + block.w / 2:.1f}" y="{block.y + 19:.1f}" text-anchor="middle">{html.escape(block.inst)}</text>')
        add(f'<text class="mod" x="{block.x + block.w / 2:.1f}" y="{block.y + 34:.1f}" text-anchor="middle">: {html.escape(block.module)}</text>')
        for pin in block.pins:
            edge, end = pin_ends(pin)
            port = pin.port
            marker = ' marker-start="url(#arrow)" marker-end="url(#arrow)"' if port["dir"] == "inout" else (
                ' marker-end="url(#arrow)"' if port["dir"] == "in" and pin.side == "left" else "")
            points = (end, edge) if port["dir"] == "in" else (edge, end)
            if port["dir"] == "inout":
                points = (edge, end)
            rst_pin = (not port["clock"]) and is_reset(port["name"])
            add(f'<polyline class="stub{" clk" if port["clock"] else " rst" if rst_pin else ""}" points="{points[0][0]:.1f},{points[0][1]:.1f} {points[1][0]:.1f},{points[1][1]:.1f}"{marker}/>')
            if is_active_low(port["name"]):
                bx = pin.x - 3.5 if pin.side == "left" else pin.x + 3.5
                add(f'<circle class="inv" cx="{bx:.1f}" cy="{pin.y:.1f}" r="3.2"/>')
            if pin.net is None:
                add(f'<circle class="nc" cx="{end[0]:.1f}" cy="{end[1]:.1f}" r="3"/>')
            elif id(pin) not in wired_pins:
                ianchor, idx_x = ("end", -4) if pin.side == "left" else ("start", 4)
                add(f'<text class="inet" x="{end[0] + idx_x:.1f}" y="{end[1] + 3.5:.1f}" text-anchor="{ianchor}">{html.escape(pin.net)}</text>')
            anchor, dx = ("start", 10) if pin.side == "left" else ("end", -10)
            add(f'<text class="pin" x="{pin.x + dx:.1f}" y="{pin.y + 4:.1f}" text-anchor="{anchor}"'
                f' data-pin="{html.escape(block.inst)}.{html.escape(port["name"])}"'
                f' data-dir="{port["dir"]}" data-count="{port["count"]}">'
                f'{html.escape(pin_label(port))}<tspan class="w"> {html.escape(pin_suffix(port))}</tspan></text>')
            if port["clock"]:
                x0 = pin.x + (0 if pin.side == "left" else -0)
                add(f'<path d="M{x0:.1f},{pin.y - 5:.1f} L{x0 + (6 if pin.side == "left" else -6):.1f},{pin.y:.1f} L{x0:.1f},{pin.y + 5:.1f}" class="stub"/>')
            drawn += port["count"]
        add('</g>')

    for pin in parent_pins:
        port = pin.port
        left = pin.side == "left_boundary"
        gx = pin.x
        add(f'<g data-parent-port="{html.escape(port["name"])}" data-dir="{port["dir"]}" data-count="{port["count"]}">')
        if port["dir"] == "in":
            tip = gx + 10
            glyph = f"M{gx - 10:.1f},{pin.y - 6:.1f} L{tip - 2:.1f},{pin.y - 6:.1f} L{tip + 4:.1f},{pin.y:.1f} L{tip - 2:.1f},{pin.y + 6:.1f} L{gx - 10:.1f},{pin.y + 6:.1f} z"
        elif port["dir"] == "out":
            glyph = f"M{gx - 4:.1f},{pin.y - 6:.1f} L{gx + 8:.1f},{pin.y - 6:.1f} L{gx + 14:.1f},{pin.y:.1f} L{gx + 8:.1f},{pin.y + 6:.1f} L{gx - 4:.1f},{pin.y + 6:.1f} z"
        else:
            glyph = f"M{gx - 4:.1f},{pin.y:.1f} L{gx + 2:.1f},{pin.y - 6:.1f} L{gx + 10:.1f},{pin.y - 6:.1f} L{gx + 16:.1f},{pin.y:.1f} L{gx + 10:.1f},{pin.y + 6:.1f} L{gx + 2:.1f},{pin.y + 6:.1f} z"
        add(f'<path class="portglyph" d="{glyph}"/>')
        label = pin_label(port) + (" " + width_label(port["width"]) if width_label(port["width"]) else "")
        if left:
            add(f'<text class="portname" x="{gx - 16:.1f}" y="{pin.y + 4:.1f}" text-anchor="end">{html.escape(label)}</text>')
            if blocks and id(pin) not in wired_pins:
                rst_p = (not port["clock"]) and is_reset(port["name"])
                scls = "stub clk" if port["clock"] else ("stub rst" if rst_p else "stub")
                add(f'<line class="{scls}" x1="{gx + 14:.1f}" y1="{pin.y:.1f}" x2="{gx + 14 + STUB:.1f}" y2="{pin.y:.1f}"/>')
                add(f'<text class="inet" x="{gx + 18 + STUB:.1f}" y="{pin.y + 3.5:.1f}" text-anchor="start">internal</text>')
        else:
            add(f'<text class="portname" x="{gx + 20:.1f}" y="{pin.y + 4:.1f}">{html.escape(label)}</text>')
            if blocks and id(pin) not in wired_pins:
                add(f'<line class="stub" x1="{gx - 4 - STUB:.1f}" y1="{pin.y:.1f}" x2="{gx - 4:.1f}" y2="{pin.y:.1f}"/>')
                add(f'<text class="inet" x="{gx - 8 - STUB:.1f}" y="{pin.y + 3.5:.1f}" text-anchor="end">internal</text>')
        add('</g>')
        drawn += port["count"]
    if ox or oy:
        add('</g>')
    add('</svg>')
    return "\n".join(out), drawn


def summary_table(top_name, model):
    modules = model["modules"]
    shown = [top_name] + sorted({i["type"] for i in modules[top_name]["instances"]} - {top_name})
    rows = []
    for name in shown:
        counts = count_ports(modules[name])
        instances = sum(1 for i in modules[top_name]["instances"] if i["type"] == name)
        rows.append(
            f"<tr><td>{html.escape(name)}{' (top)' if name == top_name else ''}</td>"
            f"<td>{counts['in']}</td><td>{counts['out']}</td><td>{counts['inout']}</td>"
            f"<td><strong>{counts['total']}</strong></td>"
            f"<td>{'' if name == top_name else instances}</td></tr>")
    return ("<table><thead><tr><th>Module</th><th>IN</th><th>OUT</th><th>INOUT</th>"
            "<th>Total ports</th><th>Instances</th></tr></thead><tbody>" + "".join(rows) + "</tbody></table>")


def expected_pin_total(top_name, model):
    modules = model["modules"]
    total = count_ports(modules[top_name])["total"]
    for inst in modules[top_name]["instances"]:
        total += count_ports(modules[inst["type"]])["total"]
    return total


def render(top_name, model, aspect=None, theme="light"):
    th = THEMES[theme]
    svg, drawn = svg_for(top_name, model, aspect=aspect, theme=theme)
    expected = expected_pin_total(top_name, model)
    if drawn != expected:
        raise SystemExit(f"Pin count mismatch: drew {drawn}, parsed {expected}")
    warnings = model["warnings"]
    deep = [i["name"] for i in model["modules"][top_name]["instances"]
            if model["modules"][i["type"]]["instances"]]
    notes = []
    if deep:
        notes.append("Has submodules, render with --top &lt;Module&gt; to open: " + ", ".join(map(html.escape, deep)))
    notes += [f"Warning: {html.escape(w)}" for w in warnings]
    notes_html = "".join(f"<li>{n}</li>" for n in notes)
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>{html.escape(top_name)} block diagram</title>
<style>
body{{font:14px system-ui,sans-serif;margin:24px;color:{th['page_fg']};background:{th['bg']}}}
h1{{font-size:18px;margin:0 0 4px}}
.sub{{color:{th['sub']};margin:0 0 16px}}
table{{border-collapse:collapse;margin:16px 0}}
th,td{{border:1px solid {th['td_border']};padding:5px 12px;text-align:center}}
th{{background:{th['th_bg']}}}
td:first-child{{text-align:left}}
.legend{{color:{th['sub']};font-size:12px}}
ul{{color:{th['warn_fg']};font-size:13px}}
.wrap{{overflow:auto;border:1px solid {th['wrap_border']};border-radius:6px;padding:8px;background:{th['bg']}}}
</style></head><body>
<h1>{html.escape(top_name)}</h1>
<p class="sub">Pins drawn: {drawn} = ports parsed from source: {expected} (top module plus one block per instance)</p>
<div class="wrap">{svg}</div>
<p class="legend">IEEE 91 / IEC 60617-12 conventions: left-to-right flow (IN left, OUT/INOUT right),
thick wire + diagonal slash (<code>/N</code>) = N-bit bus, green + <code>&#9654;</code> = clock,
amber = reset, hollow circle at pin = active-low (<code>*_n</code>), trapezoid [N:1] = N:1 MUX (solid wire per net), italic gray stub label = internal sequential/FSM net, red hollow circle = unconnected pin.
Array ports are drawn as one pin and counted as N.</p>
{summary_table(top_name, model)}
{f"<ul>{notes_html}</ul>" if notes_html else ""}
</body></html>
"""



def find_chrome():
    for candidate in (
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
        shutil.which("google-chrome"),
        shutil.which("chromium"),
        shutil.which("chromium-browser"),
    ):
        if candidate and Path(candidate).is_file():
            return candidate
    return None


def export_png(svg_text, png_path, width, height, scale=2, bg="#ffffff"):
    rsvg = shutil.which("rsvg-convert")
    if rsvg:
        subprocess.run(
            [rsvg, "-z", str(scale), "-o", str(png_path)],
            input=svg_text.encode("utf-8"),
            check=True,
        )
        return
    chrome = find_chrome()
    if not chrome:
        raise SystemExit("PNG export requires rsvg-convert or Chrome/Chromium")
    with tempfile.TemporaryDirectory() as tmp:
        html_file = Path(tmp) / "diagram.html"
        html_file.write_text(
            f"<!DOCTYPE html><html><body style=\"margin:0;background:{bg}\">{svg_text}</body></html>",
            encoding="utf-8",
        )
        subprocess.run(
            [
                chrome,
                "--headless=new",
                "--disable-gpu",
                "--hide-scrollbars",
                f"--force-device-scale-factor={scale}",
                f"--window-size={int(width)},{int(height)}",
                f"--screenshot={Path(png_path).resolve()}",
                html_file.as_uri(),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )


def render_svg(top_name, model, aspect=None, theme="light"):
    import re
    svg, drawn = svg_for(top_name, model, aspect=aspect, theme=theme)
    expected = expected_pin_total(top_name, model)
    if drawn != expected:
        raise SystemExit(f"Pin count mismatch: drew {drawn}, parsed {expected}")
    m = re.search(r'width="(\d+)" height="(\d+)"', svg)
    w, h = (int(m.group(1)), int(m.group(2))) if m else (1200, 800)
    return svg, w, h



def render_drawio(top_name, model, aspect=None, theme="light"):
    """Emit an editable draw.io (.drawio / mxGraphModel XML) file with glued orthogonal connectors."""
    th = THEMES[theme]
    plan = choose_plan(top_name, model, aspect=aspect)
    blocks, parent_pins, nets, assign_meta = plan["blocks"], plan["parent_pins"], plan["nets"], plan["assign_meta"]
    wired_pins = {id(p) for ps in nets.values() for p in ps}
    bx0, bx1, by0, by1 = plan["bx0"], plan["bx1"], plan["by0"], plan["by1"]
    width = int(bx1 + plan["label_right"] + MARGIN)
    height = int(by1 + MARGIN + 20)

    cells = []
    cid = [2]

    def next_id():
        v = str(cid[0])
        cid[0] += 1
        return v

    def esc(val):
        return html.escape(str(val), quote=True)

    # Top module dashed boundary
    bid = next_id()
    cells.append(
        f'<mxCell id="{bid}" value="{esc(top_name)}" '
        f'style="rounded=1;whiteSpace=wrap;html=1;dashed=1;dashPattern=6 4;fillColor={th["boundary_bg"]};'
        f'strokeColor={th["boundary_stroke"]};strokeWidth=1.4;verticalAlign=top;align=left;spacingLeft=10;'
        f'spacingTop=6;fontStyle=1;fontSize=13;fontColor={th["title"]};container=0;" '
        f'vertex="1" parent="1">'
        f'<mxGeometry x="{bx0:.1f}" y="{by0:.1f}" width="{bx1 - bx0:.1f}" height="{by1 - by0:.1f}" as="geometry"/>'
        f'</mxCell>'
    )

    pin_cell_id = {}
    drawn = 0

    # Child instance blocks (swimlane containers) + child pin cells glued inside each block
    for block in blocks.values():
        gid = next_id()
        title = f"{block.inst}&#10;: {block.module}"
        cells.append(
            f'<mxCell id="{gid}" value="{esc(title)}" '
            f'style="swimlane;startSize={HEADER - 6};rounded=1;arcSize=4;whiteSpace=wrap;html=1;'
            f'fillColor={th["head_bg"]};swimlaneFillColor={th["box_bg"]};strokeColor={th["box_stroke"]};strokeWidth=1.6;'
            f'fontStyle=1;fontSize=12;fontColor={th["inst"]};collapsible=0;" '
            f'vertex="1" parent="1">'
            f'<mxGeometry x="{block.x:.1f}" y="{block.y:.1f}" width="{block.w:.1f}" height="{block.h:.1f}" as="geometry"/>'
            f'</mxCell>'
        )
        pin_w = min(block.w * 0.48, 120.0)
        for pin in block.pins:
            port = pin.port
            pid = next_id()
            pin_cell_id[id(pin)] = pid
            left = pin.side == "left"
            px = 2.0 if left else (block.w - pin_w - 2.0)
            py = (pin.y - block.y) - (ROW * 0.4)
            ph = ROW * 0.8
            suffix = pin_suffix(port)
            prefix = "&#9654; " if port["clock"] else ("&#9675; " if is_active_low(port["name"]) else "")
            label = f"{prefix}{pin_label(port)}" + (f" {suffix}" if suffix else "")
            align = "left" if left else "right"
            unconn = pin.net is None
            stroke = th["nc"] if unconn else "none"
            fill = th["nc_bg"] if unconn else "none"
            font_col = th["clk"] if port["clock"] else (th["rst"] if is_reset(port["name"]) else th["pin"])
            cells.append(
                f'<mxCell id="{pid}" value="{esc(label)}" '
                f'style="text;html=1;align={align};verticalAlign=middle;spacingLeft=4;spacingRight=4;'
                f'fontFamily=monospace;fontSize=11;fontColor={font_col};fillColor={fill};strokeColor={stroke};'
                f'portConstraint={"west" if left else "east"};" '
                f'vertex="1" parent="{gid}" data-count="{port["count"]}">'
                f'<mxGeometry x="{px:.1f}" y="{py:.1f}" width="{pin_w:.1f}" height="{ph:.1f}" as="geometry"/>'
                f'</mxCell>'
            )
            drawn += port["count"]

    # Top boundary ports
    for pin in parent_pins:
        port = pin.port
        pid = next_id()
        pin_cell_id[id(pin)] = pid
        left = pin.side == "left_boundary"
        pw, ph = 110.0, 22.0
        px = (pin.x - pw - 6.0) if left else (pin.x + 6.0)
        py = pin.y - ph / 2
        label = pin_label(port) + (" " + width_label(port["width"]) if width_label(port["width"]) else "")
        align = "right" if left else "left"
        font_col = th["clk"] if port["clock"] else (th["rst"] if is_reset(port["name"]) else th["inst"])
        cells.append(
            f'<mxCell id="{pid}" value="{esc(label)}" '
            f'style="rounded=1;whiteSpace=wrap;html=1;fillColor={th["port_bg"]};strokeColor={th["box_stroke"]};strokeWidth=1.4;'
            f'align={align};verticalAlign=middle;spacingLeft=6;spacingRight=6;fontFamily=monospace;'
            f'fontStyle=1;fontSize=11;fontColor={font_col};" '
            f'vertex="1" parent="1" data-count="{port["count"]}">'
            f'<mxGeometry x="{px:.1f}" y="{py:.1f}" width="{pw:.1f}" height="{ph:.1f}" as="geometry"/>'
            f'</mxCell>'
        )
        drawn += port["count"]

    expected = expected_pin_total(top_name, model)
    if drawn != expected:
        raise SystemExit(f"Pin count mismatch in drawio: drew {drawn}, parsed {expected}")

    # Glued orthogonal connectors per net (driver -> each load)
    block_clk = {}
    for bname, blk in blocks.items():
        clks = sorted({p.net for p in blk.pins if p.port["clock"] and p.net})
        if clks:
            block_clk[bname] = clks[0]
    multi_clk = len(set(block_clk.values())) > 1
    for net, pins in nets.items():
        clock = any(p.port["clock"] for p in pins)
        reset = (not clock) and (is_reset(net) or any(is_reset(p.port["name"]) for p in pins))
        doms = {block_clk[p.owner] for p in pins if p.owner in block_clk}
        cdc = multi_clk and (not clock) and (not reset) and len(doms) > 1
        bus = any((p.port["width"] or 1) > 1 for p in pins)
        w = max([p.port["width"] or 1 for p in pins])
        bidir = any(p.port["dir"] == "inout" for p in pins)
        ameta = assign_meta.get(net)
        color = th["clk"] if clock else (th["rst"] if reset else (th["cdc"] if cdc else (th["asgn"] if ameta else th["wire"])))
        dashed = "dashed=1;" if (cdc or ameta) else ""
        sw = 2.6 if bus else 1.4
        base_lbl = (f"{ameta['src']} (mux)" if ameta["mux"] else f"{ameta['src']} (assign)") if ameta else net
        label = (f"{base_lbl} /{w}" if w > 1 else base_lbl) + (" [CDC]" if cdc else "")
        driver = next((p for p in pins if is_driver(p)), pins[0])
        targets = [p for p in pins if p is not driver]
        for idx, dst in enumerate(targets):
            eid = next_id()
            src_id = pin_cell_id[id(driver)]
            dst_id = pin_cell_id[id(dst)]
            exit_x = 1 if driver.side in ("right", "left_boundary") else 0
            entry_x = 0 if dst.side in ("left", "right_boundary") else 1
            arrows = "startArrow=classic;endArrow=classic;" if bidir else "startArrow=none;endArrow=classic;"
            edge_label = label if idx == 0 else ""
            cells.append(
                f'<mxCell id="{eid}" value="{esc(edge_label)}" '
                f'style="edgeStyle=orthogonalEdgeStyle;rounded=0;orthogonalLoop=1;jettySize=auto;html=1;'
                f'exitX={exit_x};exitY=0.5;exitDx=0;exitDy=0;entryX={entry_x};entryY=0.5;entryDx=0;entryDy=0;'
                f'{arrows}{dashed}strokeColor={color};strokeWidth={sw};fontFamily=monospace;fontSize=10;fontColor={color};'
                f'labelBackgroundColor={th["boundary_bg"]};" '
                f'edge="1" parent="1" source="{src_id}" target="{dst_id}">'
                f'<mxGeometry relative="1" as="geometry"/>'
                f'</mxCell>'
            )

    body = "\n        ".join(cells)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<mxfile host="app.diagrams.net" agent="hardware-diagram-skill" version="24.0.0">\n'
        f'  <diagram id="hw-{esc(top_name)}" name="{esc(top_name)}">\n'
        f'    <mxGraphModel dx="{width}" dy="{height}" grid="1" gridSize="10" guides="1" tooltips="1" '
        f'connect="1" arrows="1" fold="1" page="1" pageScale="1" pageWidth="{width}" pageHeight="{height}" '
        f'background="{th["bg"]}">\n'
        '      <root>\n'
        '        <mxCell id="0"/>\n'
        '        <mxCell id="1" parent="0"/>\n'
        f'        {body}\n'
        '      </root>\n'
        '    </mxGraphModel>\n'
        '  </diagram>\n'
        '</mxfile>\n'
    )

def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--top", help="module to draw (default: the only module nothing instantiates)")
    ap.add_argument("-o", "--output", help="output file (.html, .svg, .png, or .drawio; default: <top>.html)")
    ap.add_argument("--svg", help="also export standalone vector SVG here")
    ap.add_argument("--png", help="also export 2x raster PNG here")
    ap.add_argument("--drawio", help="also export editable draw.io XML here")
    ap.add_argument("--aspect", help="target width:height aspect ratio, e.g. 1:1, 16:9, 4:3")
    ap.add_argument("--theme", choices=["light", "dark"], default="light", help="color theme (light or dark)")
    args = ap.parse_args()
    model = parse_sources(args.paths)
    if not model["modules"]:
        raise SystemExit("No SystemC modules found")
    top = args.top
    if top is None:
        if len(model["roots"]) != 1:
            raise SystemExit(f"Pick one with --top; candidates: {', '.join(model['roots']) or '(none)'}")
        top = model["roots"][0]
    if top not in model["modules"]:
        raise SystemExit(f"Unknown module {top}; found: {', '.join(sorted(model['modules']))}")

    aspect = parse_aspect(args.aspect)
    outputs = []
    if args.output or (not args.svg and not args.png and not args.drawio):
        out_path = Path(args.output or f"{top}.html")
        suf = out_path.suffix.lower()
        if suf == ".svg":
            svg, _, _ = render_svg(top, model, aspect=aspect, theme=args.theme)
            out_path.write_text(svg, encoding="utf-8")
        elif suf == ".png":
            svg, w, h = render_svg(top, model, aspect=aspect, theme=args.theme)
            export_png(svg, out_path, w, h, bg=THEMES[args.theme]["bg"])
        elif suf == ".drawio":
            out_path.write_text(render_drawio(top, model, aspect=aspect, theme=args.theme), encoding="utf-8")
        else:
            out_path.write_text(render(top, model, aspect=aspect, theme=args.theme), encoding="utf-8")
        outputs.append(out_path)
    if args.svg:
        svg_path = Path(args.svg)
        svg, _, _ = render_svg(top, model, aspect=aspect, theme=args.theme)
        svg_path.write_text(svg, encoding="utf-8")
        outputs.append(svg_path)
    if args.png:
        png_path = Path(args.png)
        svg, w, h = render_svg(top, model, aspect=aspect, theme=args.theme)
        export_png(svg, png_path, w, h, bg=THEMES[args.theme]["bg"])
        outputs.append(png_path)
    if args.drawio:
        drawio_path = Path(args.drawio)
        drawio_path.write_text(render_drawio(top, model, aspect=aspect, theme=args.theme), encoding="utf-8")
        outputs.append(drawio_path)
    for out_path in outputs:
        print(f"OK: {out_path}")
    for w in model["warnings"]:
        print(f"WARN: {w}", file=sys.stderr)

if __name__ == "__main__":
    main()
