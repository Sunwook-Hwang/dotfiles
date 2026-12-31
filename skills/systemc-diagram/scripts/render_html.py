#!/usr/bin/env python3
"""Draw a SystemC module hierarchy level as a block diagram in one self-contained HTML file.

Usage: render_html.py <file-or-dir> [...] [--top Module] [-o diagram.html]

One diagram shows the top module's boundary, its child instances as blocks with every
declared port drawn as a pin (inputs left, outputs and inouts right), and the nets between
them as orthogonal wires. The number of pins drawn is checked against the parsed ports and
the script exits non-zero if they differ.
"""

import argparse
import bisect
import html
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from parse_systemc import count_ports, parse_sources

CHAR_W = 6.8
TAG_CHAR_W = 6.4
ROW = 24
HEADER = 48
STUB = 22
MARGIN = 44
BLOCK_GAP = 36
ROW_GAP = 40
PORT_GAP = 6
MAX_WIRED_PINS = 6      # nets with more pins are joined by name tags
DEFAULT_ASPECT = 1.6

# elkjs (EPL-2.0) places the blocks and routes the wires. One copy serves the sibling diagram skills.
ELK_JS = Path(__file__).resolve().parents[2] / "rtl-diagram" / "scripts" / "vendor" / "elk.bundled.js"
ELK_RUNNER = """
const ELK = require(process.argv[1]);
const graphs = JSON.parse(require('fs').readFileSync(0, 'utf8'));
const elk = new ELK();
(async () => {
  const out = [];
  for (const graph of graphs) out.push(await elk.layout(graph));
  process.stdout.write(JSON.stringify(out));
})().catch(e => { console.error(String(e)); process.exit(1); });
"""
ELK_OPTIONS = {
    "elk.algorithm": "layered",
    "elk.direction": "RIGHT",
    "elk.edgeRouting": "ORTHOGONAL",
    "elk.partitioning.activate": "true",
    "elk.separateConnectedComponents": "false",
    "elk.padding": "[top=12,left=12,bottom=12,right=12]",
    "elk.spacing.nodeNode": str(BLOCK_GAP),
    "elk.spacing.edgeEdge": "12",
    "elk.spacing.edgeNode": "18",
    "elk.layered.spacing.nodeNodeBetweenLayers": "36",
    "elk.layered.spacing.edgeEdgeBetweenLayers": "12",
    "elk.layered.spacing.edgeNodeBetweenLayers": "14",
    "elk.layered.nodePlacement.strategy": "NETWORK_SIMPLEX",
    "elk.layered.thoroughness": "20",
}
_plans = {}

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


def is_active_low(port, pins):
    low = port["name"].lower()
    if low.endswith("_b"):  # a bus, or one of a pair such as we_a/we_b, is a channel name
        return port["width"] == 1 and not any(p.port["name"].lower() == low[:-1] + "a" for p in pins)
    return low.endswith(("_n", "_ni", "_no", "rstn", "resetn")) or (low.startswith("n_") and len(low) > 2)


def is_reset(name):
    low = name.lower()
    return bool(re.search(r"(^|_)[a-z]?(rst|reset)(_?n)?(_?[io])?$", low))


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
    return port["dir"] == "in" or port.get("side") == "left"


class Pin:
    def __init__(self, owner, port, side):
        self.owner = owner
        self.port = port
        self.side = side
        self.x = self.y = 0.0   # on the block edge
        self.end_x = 0.0        # where the wire takes over from the stub
        self.net = None
        self.tag = None         # text shown instead of a wire


class Block:
    def __init__(self, inst, module, gate=None):
        self.inst = inst
        self.module = module
        self.gate = gate        # "2:1" / "logic" for a symbol made from an assign, else None
        self.x = self.y = 0.0
        self.w = self.h = 0.0
        self.pad_l = self.pad_r = STUB
        self.pins = []


def build_nets(top_name, model):
    """Blocks with their pins, the top module's own pins, and every net's pins."""
    top = model["modules"][top_name]
    modules = model["modules"]
    blocks = {i["name"]: Block(i["name"], i["type"]) for i in top["instances"]}
    parent_pins = []
    for port in top["ports"]:
        pin = Pin("parent", port, "left_boundary" if left_side(port) else "right_boundary")
        pin.net = port["name"]
        parent_pins.append(pin)
    bound = {(b["inst"], b["port"]): b["net"] for b in top["bindings"]}
    for name, block in blocks.items():
        for port in sorted(modules[block.module]["ports"], key=pin_tier):
            pin = Pin(name, port, "left" if left_side(port) else "right")
            pin.net = bound.get((name, port["name"]))
            block.pins.append(pin)
    nets = {}
    for pin in parent_pins + [p for b in blocks.values() for p in b.pins]:
        if pin.net:
            nets.setdefault(pin.net, []).append(pin)
    assigned = add_assigns(blocks, nets, top.get("assigns") or [])
    return blocks, parent_pins, nets, assigned


def net_source(pins):
    """The pin a net's wires start from, or None when nothing drawn drives it."""
    child = [p for p in pins if p.side == "right" and p.port["dir"] in ("out", "inout")]
    child.sort(key=lambda p: p.port["dir"] != "out")
    return child[0] if child else next((p for p in pins if p.side == "left_boundary"), None)


def add_assigns(blocks, nets, assigns):
    """Link nets joined by `assign`: one source extends the source net (dashed), more go through a gate."""
    assigned = set()
    by_dst = {}
    for a in assigns:
        by_dst.setdefault(a["dst"], []).append(a)
    original = {net: list(pins) for net, pins in nets.items()}
    for dst, entries in by_dst.items():
        dst_pins = original.get(dst)
        if not dst_pins or net_source(dst_pins):
            continue
        width = max(p.port["width"] or 1 for p in dst_pins)
        dst_is_top = all(p.owner == "parent" for p in dst_pins)
        srcs = []
        for src in dict.fromkeys(s for a in entries for s in a["srcs"]):
            pins = original.get(src, [])
            source = net_source(pins)
            # A width change means a slice, compare or concatenation, not a pass-through
            if source is None or (source.port["width"] or 1) != width:
                continue
            if dst_is_top and all(p.owner == "parent" for p in pins):
                continue
            srcs.append(src)
        if not srcs:
            continue
        mux = len(entries) == 1 and entries[0].get("mux")
        if len(srcs) == 1 and all(a.get("plain", not a.get("mux")) for a in entries):
            nets[srcs[0]] += dst_pins
            assigned |= {id(p) for p in dst_pins}
            nets.pop(dst)
            continue
        gate = Block(f"assign {dst}", None, gate=f"{entries[0].get('mux_n', 2)}:1" if mux else "logic")
        blocks[gate.inst] = gate
        for src in srcs:
            port = {"name": src, "dir": "in", "width": width, "array": None, "count": 0, "clock": False}
            pin = Pin(gate.inst, port, "left")
            pin.net = src
            gate.pins.append(pin)
            nets[src].append(pin)
        port = {"name": dst, "dir": "out", "width": width, "array": None, "count": 0, "clock": False}
        pin = Pin(gate.inst, port, "right")
        pin.net = dst
        gate.pins.append(pin)
        nets[dst] = dst_pins + [pin]
    return assigned


def net_style(net, pins, block_clk):
    clock = any(p.port["clock"] for p in pins)
    reset = not clock and (is_reset(net) or any(is_reset(p.port["name"]) for p in pins))
    domains = {block_clk[p.owner] for p in pins if p.owner in block_clk}
    cdc = not clock and not reset and len(domains) > 1
    return "clk" if clock else "rst" if reset else "cdc" if cdc else ""


def clock_domains(blocks):
    domains = {}
    for block in blocks.values():
        clks = sorted({p.net for p in block.pins if p.port["clock"] and p.net})
        if clks:
            domains[block.inst] = clks[0]
    return domains


def columns_of(blocks, nets):
    """Longest-path columns over driver -> load edges, ignoring edges that close a loop."""
    succ = {name: [] for name in blocks}
    fed = set()
    for pins in nets.values():
        source = net_source(pins)
        if source is None or source.owner == "parent":
            continue
        for pin in pins:
            if pin.owner not in ("parent", source.owner) and pin.owner not in succ[source.owner]:
                succ[source.owner].append(pin.owner)
                fed.add(pin.owner)
    state, order, forward = {}, [], {name: [] for name in blocks}

    for root in sorted(blocks, key=lambda n: n in fed):
        if root in state:
            continue
        state[root] = "open"
        stack = [(root, iter(succ[root]))]
        while stack:
            name, targets = stack[-1]
            target = next(targets, None)
            if target is None:
                state[name] = "done"
                order.append(name)
                stack.pop()
            elif state.get(target) != "open":
                forward[name].append(target)
                if target not in state:
                    state[target] = "open"
                    stack.append((target, iter(succ[target])))
    depth = dict.fromkeys(blocks, 0)
    for name in reversed(order):
        for target in forward[name]:
            depth[target] = max(depth[target], depth[name] + 1)
    # A block fed by nothing sits right before its first load instead of far left
    for name in order:
        if name not in fed and forward[name]:
            depth[name] = min(depth[t] for t in forward[name]) - 1
    columns = {}
    for name in blocks:
        columns.setdefault(depth[name], []).append(blocks[name])
    return [columns[d] for d in sorted(columns)]


def split_columns(columns, max_h):
    """Break columns taller than max_h into neighbours."""
    out = []
    for column in columns:
        total = sum(b.h + BLOCK_GAP for b in column)
        parts = min(len(column), math.ceil(total / max_h))
        chunk, used = [], 0
        for block in column:
            if chunk and used + block.h / 2 > total / parts:
                out.append(chunk)
                chunk, used = [], 0
            chunk.append(block)
            used += block.h + BLOCK_GAP
        out.append(chunk)
    return out


def split_rows(columns, n_rows):
    """Fold the column sequence into n_rows rows of similar width."""
    widths = [max(b.w for b in c) + 220 for c in columns]
    target = sum(widths) / n_rows
    rows, used = [[]], 0
    for column, width in zip(columns, widths):
        if rows[-1] and used + width / 2 > target and len(rows) < n_rows:
            rows.append([])
            used = 0
        rows[-1].append(column)
        used += width
    return rows


def label_of(net, pins, style):
    width = max(p.port["width"] or 1 for p in pins)
    return net + (f" /{width}" if width > 1 else "") + (" [CDC]" if style == "cdc" else "")


def plan_wires(rows, span, blocks, parent_pins, nets, assigned, styles):
    """Decide per net what is wired inside a row and what is joined by name tag.

    Wires reaching over more than `span` columns become tags too.
    """
    col_of = {b.inst: c for row in rows for c, column in enumerate(row, 1) for b in column}
    row_of = {b.inst: r for r, row in enumerate(rows) for column in row for b in column}
    pin_row, edges, tags, labels = {}, [], {}, {}
    for net, pins in nets.items():
        source = net_source(pins)
        loads = [p for p in pins if p is not source]
        if source is None or not loads:
            continue
        if source.owner == "parent":
            source_row = min((row_of[p.owner] for p in loads if p.owner != "parent"), default=0)
        else:
            source_row = row_of[source.owner]
        pin_row[id(source)] = source_row
        by_name = len(pins) > MAX_WIRED_PINS or (styles[net] in ("clk", "rst") and len(loads) > 1)
        text = label_of(net, pins, styles[net])
        wired = 0
        for load in loads:
            row = source_row if load.owner == "parent" else row_of[load.owner]
            pin_row[id(load)] = row
            a = 0 if source.owner == "parent" else col_of[source.owner]
            b = len(rows[row]) + 1 if load.owner == "parent" else col_of[load.owner]
            if by_name or row != source_row or not -span < b - a <= span:
                tags[id(load)] = (text, styles[net])
            else:
                edges.append((net, source, load, id(load) in assigned))
                wired += 1
        if not wired:
            tags[id(source)] = (text, styles[net])
        elif source.owner != "parent" or wired < len(loads):
            labels[id(source)] = text
    for net, pins in nets.items():
        if net_source(pins) is None and len(pins) > 1:
            for pin in pins:
                tags[id(pin)] = (label_of(net, pins, styles[net]), styles[net])
    wired_ids = {id(p) for _, s, l, _ in edges for p in (s, l)}
    for pin in [p for b in blocks.values() for p in b.pins]:
        if pin.net and id(pin) not in wired_ids and id(pin) not in tags:
            text = pin.net if len(pin.net) <= 36 else pin.net[:35] + "…"
            tags[id(pin)] = (text, "inet")
    if blocks:
        for pin in parent_pins:
            if id(pin) not in wired_ids and id(pin) not in tags:
                tags[id(pin)] = ("internal", "inet")
    # Boundary pins without a wire fill whichever row is shortest on that side
    heights = [max(sum(b.h + BLOCK_GAP for b in c) for c in row) if row else 0 for row in rows]
    for side in ("left_boundary", "right_boundary"):
        used = [0.0] * len(rows)
        mine = [p for p in parent_pins if p.side == side]
        for pin in mine:
            if id(pin) in wired_ids:
                used[pin_row[id(pin)]] += ROW
        for pin in mine:
            if id(pin) not in wired_ids:
                row = next((r for r in range(len(rows)) if used[r] + ROW <= heights[r]),
                           min(range(len(rows)), key=lambda r: used[r] - heights[r]))
                pin_row[id(pin)] = row
                used[row] += ROW
    return edges, tags, labels, pin_row


def elk_graph(row_index, row, parent_pins, edges, tags, labels, pin_row):
    """One row as an ELK graph. Stubs, labels and tags live inside the node, so wires never cross them."""
    def pad(pins):
        need = [STUB]
        for pin in pins:
            if id(pin) in tags:
                need.append(STUB + len(tags[id(pin)][0]) * TAG_CHAR_W + 16)
            elif id(pin) in labels:
                need.append(18 + len(labels[id(pin)]) * TAG_CHAR_W)
        return max(need)

    def port(pin, x, y, side):
        return {"id": str(id(pin)), "x": x, "y": y, "width": 0, "height": 0, "layoutOptions": {"elk.port.side": side}}

    children, pads = [], {}
    for col, column in enumerate(row):
        for block in column:
            left = [p for p in block.pins if p.side == "left"]
            right = [p for p in block.pins if p.side == "right"]
            pl, pr = pad(left), pad(right)
            pads[block.inst] = (pl, pr)
            total = pl + block.w + pr
            ports = [port(p, 0, pin_offset(block, i, len(left)), "WEST") for i, p in enumerate(left)]
            ports += [port(p, total, pin_offset(block, i, len(right)), "EAST") for i, p in enumerate(right)]
            children.append({"id": "b:" + block.inst, "width": total, "height": block.h, "ports": ports,
                             "layoutOptions": {"elk.portConstraints": "FIXED_POS",
                                               "elk.partitioning.partition": str(col + 1)}})
    for side, partition in (("left_boundary", 0), ("right_boundary", len(row) + 1)):
        mine = [p for p in parent_pins if p.side == side]
        width = pad(mine) + 14
        for pin in mine:
            if pin_row.get(id(pin), 0) == row_index:
                at = (width, "EAST") if side == "left_boundary" else (0, "WEST")
                children.append({"id": f"p:{id(pin)}", "width": width, "height": ROW - PORT_GAP,
                                 "ports": [port(pin, at[0], (ROW - PORT_GAP) / 2, at[1])],
                                 "layoutOptions": {"elk.portConstraints": "FIXED_POS",
                                                   "elk.spacing.individual": f"elk.spacing.nodeNode:{PORT_GAP}",
                                                   "elk.partitioning.partition": str(partition)}})
    ids = {p["id"] for c in children for p in c["ports"]}
    graph = {"id": "root", "layoutOptions": ELK_OPTIONS, "children": children,
             "edges": [{"id": str(i), "sources": [str(id(s))], "targets": [str(id(l))]}
                       for i, (_, s, l, _) in enumerate(edges) if str(id(s)) in ids]}
    return graph, pads


def pin_offset(block, index, count):
    if block.gate:
        return block.h * (index + 1) / (count + 1)
    return HEADER + ROW * (index + 0.5)


def run_elk(graphs):
    node = shutil.which("node")
    if not node:
        raise SystemExit("Diagram layout needs Node.js (`node` on PATH)")
    proc = subprocess.run([node, "-e", ELK_RUNNER, str(ELK_JS)], input=json.dumps(graphs),
                          capture_output=True, text=True, encoding="utf-8")
    if proc.returncode:
        raise SystemExit(f"ELK layout failed: {proc.stderr.strip()[-600:]}")
    return json.loads(proc.stdout)


def candidate_foldings(blocks, nets):
    """Different ways to break the design into rows of columns."""
    if not blocks:
        return [[[]]]
    columns = columns_of(blocks, nets)
    area = sum((b.w + 220) * (b.h + BLOCK_GAP) for b in blocks.values())
    tallest = max(b.h for b in blocks.values()) + BLOCK_GAP
    seen, out = set(), []
    for scale in (0.35, 0.6, 1.0, 100):
        cols = split_columns(columns, max(tallest, scale * math.sqrt(area)))
        for n_rows in range(1, min(len(cols), 8) + 1):
            rows = split_rows(cols, n_rows)
            key = str([[[b.inst for b in c] for c in row] for row in rows])
            if key not in seen:
                seen.add(key)
                out.append(rows)
    # Rough size first, so only the promising shapes reach ELK
    def rough(rows):
        w = max(sum(max(b.w for b in c) + 260 for c in row) for row in rows) + 300
        h = sum(max(sum(b.h + BLOCK_GAP for b in c) for c in row) + ROW_GAP for row in rows)
        return abs(math.log(w / h / DEFAULT_ASPECT)), len(rows)
    return sorted(out, key=rough)[:6]


def count_crossings(graph):
    """How often wires of different sources cross in one laid-out row."""
    across, down = [], []
    for edge in graph["edges"]:
        section = edge["sections"][0]
        path = [section["startPoint"], *section.get("bendPoints", []), section["endPoint"]]
        for a, b in zip(path, path[1:]):
            if abs(a["y"] - b["y"]) < 0.5:
                across.append((a["y"], min(a["x"], b["x"]), max(a["x"], b["x"]), edge["sources"][0]))
            else:
                down.append((a["x"], min(a["y"], b["y"]), max(a["y"], b["y"]), edge["sources"][0]))
    across, down = sorted(set(across)), set(down)
    ys = [seg[0] for seg in across]
    return sum(1 for x, top, bottom, net in down
               for y, lo, hi, other in across[bisect.bisect_right(ys, top):bisect.bisect_left(ys, bottom)]
               if lo < x < hi and other != net)


def layout(top_name, model, aspect=None):
    key = (top_name, id(model), aspect)
    if key not in _plans:
        _plans[key] = compute_layout(top_name, model, aspect)
    return _plans[key]


def compute_layout(top_name, model, aspect):
    blocks, parent_pins, nets, assigned = build_nets(top_name, model)
    domains = clock_domains(blocks)
    styles = {net: net_style(net, pins, domains) for net, pins in nets.items()}
    for block in blocks.values():
        left = [p for p in block.pins if p.side == "left"]
        right = [p for p in block.pins if p.side == "right"]
        if block.gate:
            block.w, block.h = 40, max(30, 18 * len(left) + 12)
            continue
        text = lambda pins: max([len((pin_label(p.port) + " " + pin_suffix(p.port)).strip()) for p in pins] or [0]) * CHAR_W
        title = max(len(block.inst), len(block.module) + 2) * 7.6
        block.w = max(140, text(left) + text(right) + 48, title + 28)
        block.h = HEADER + max(len(left), len(right), 1) * ROW + 8

    candidates = []
    for rows in candidate_foldings(blocks, nets):
        previous = None
        for span in (99, 2, 1):
            edges, tags, labels, pin_row = plan_wires(rows, span, blocks, parent_pins, nets, assigned, styles)
            if len(edges) == previous:
                continue
            previous = len(edges)
            graphs = [elk_graph(r, row, parent_pins, edges, tags, labels, pin_row) for r, row in enumerate(rows)]
            candidates.append((rows, edges, tags, labels, graphs))
    laid = iter(run_elk([g for c in candidates for g, _ in c[4]]))
    best = None
    for rows, edges, tags, labels, graphs in candidates:
        results = [next(laid) for _ in graphs]
        width = max(g["width"] for g in results)
        height = sum(g["height"] for g in results) + ROW_GAP * (len(results) - 1)
        off = abs(math.log((width + 200) / (height + 100) / (aspect or DEFAULT_ASPECT)))
        possible = sum(len(pins) - 1 for net, pins in nets.items() if net_source(pins) and len(pins) <= MAX_WIRED_PINS
                       and (len(pins) == 2 or styles[net] not in ("clk", "rst")))
        cut = 1 - len(edges) / possible if possible else 0
        tangle = sum(count_crossings(g) for g in results) / max(1, len(edges))
        score = 3.0 * max(0.0, off - (0.1 if aspect else 0.45)) + 1.5 * cut + 0.4 * math.log(width * height) + 0.25 * tangle
        if best is None or score < best[0]:
            best = (score, results, edges, tags, labels, [p for _, p in graphs])
    _, results, edges, tags, labels, pads = best
    return place(blocks, parent_pins, nets, styles, domains, results, edges, tags, labels, pads)


def place(blocks, parent_pins, nets, styles, domains, results, edges, tags, labels, pads):
    """Turn ELK coordinates into final positions, stacking the rows."""
    port_text = lambda p: (pin_label(p.port) + " " + width_label(p.port["width"])).strip()
    text_w = lambda side: max([len(port_text(p)) for p in parent_pins if p.side == side] or [0]) * 7.4 + 34
    x0, y0 = MARGIN + text_w("left_boundary"), MARGIN + 26
    x1 = x0 + max([g["width"] for g in results] + [160])
    pins = {str(id(p)): p for p in parent_pins + [p for b in blocks.values() for p in b.pins]}
    wires = {}
    y = y0 + 16
    for graph, row_pads in zip(results, pads):
        for child in graph["children"]:
            cx, cy = x0 + child["x"], y + child["y"]
            if child["id"].startswith("b:"):
                block = blocks[child["id"][2:]]
                block.pad_l, block.pad_r = row_pads[block.inst]
                block.x, block.y = cx + block.pad_l, cy
                for port in child["ports"]:
                    pin = pins[port["id"]]
                    pin.y = cy + port["y"]
                    pin.end_x = cx + port["x"]
                    pin.x = block.x if pin.side == "left" else block.x + block.w
            else:
                pin = pins[child["id"][2:]]
                pin.y = cy + child["ports"][0]["y"]
                pin.x = x0 if pin.side == "left_boundary" else x1
                pin.end_x = cx + child["ports"][0]["x"]
        for edge in graph["edges"]:
            net, source, load, dashed = edges[int(edge["id"])]
            section = edge["sections"][0]
            path = [section["startPoint"], *section.get("bendPoints", []), section["endPoint"]]
            wires.setdefault(net, []).append({
                "source": source, "load": load, "dashed": dashed,
                "points": [(x0 + p["x"], y + p["y"]) for p in path],
                "dots": [(x0 + p["x"], y + p["y"]) for p in edge.get("junctionPoints", [])]})
        y += graph["height"] + ROW_GAP
    y1 = y - ROW_GAP + 16
    for pin in pins.values():
        pin.tag = tags.get(str(id(pin))) or tags.get(id(pin))
    return {"blocks": blocks, "parent_pins": parent_pins, "nets": nets, "styles": styles, "domains": domains,
            "wires": wires, "labels": labels, "bx0": x0, "bx1": x1, "by0": y0, "by1": y1,
            "width": x1 + text_w("right_boundary") + MARGIN, "height": y1 + MARGIN}


def wire_overlaps(plan):
    """Pairs of different nets drawn on top of each other. Readers would take these for connections."""
    lines = {}
    for net, routes in plan["wires"].items():
        for route in routes:
            for (ax, ay), (bx, by) in zip(route["points"], route["points"][1:]):
                if abs(ay - by) < 0.5:
                    lines.setdefault("h", []).append((ay, min(ax, bx), max(ax, bx), net))
                else:
                    lines.setdefault("v", []).append((ax, min(ay, by), max(ay, by), net))
    found = set()
    for group in lines.values():
        group.sort()
        for i, (pos, lo, hi, net) in enumerate(group):
            for pos2, lo2, hi2, net2 in group[i + 1:]:
                if pos2 - pos >= 2:
                    break
                if net != net2 and min(hi, hi2) - max(lo, lo2) > 1:
                    found.add(tuple(sorted((net, net2))))
    return sorted(found)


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


def points_attr(points):
    return " ".join(f"{x:.1f},{y:.1f}" for x, y in points)


def tag_svg(pin, x, going_right):
    """Net name at the end of a stub: a boxed tag joins pins by name, plain italics are internal nets."""
    text, style = pin.tag
    y = pin.y
    if style == "inet":
        return (f'<text class="inet" x="{x + (4 if going_right else -4):.1f}" y="{y + 3.5:.1f}" '
                f'text-anchor="{"start" if going_right else "end"}">{html.escape(text)}</text>')
    width = len(text) * TAG_CHAR_W + 10
    left = x if going_right else x - width
    return (f'<rect class="tag {style}" x="{left:.1f}" y="{y - 7.5:.1f}" width="{width:.1f}" height="15" rx="3"/>'
            f'<text class="net {"net-" + style if style else ""}" x="{left + 5:.1f}" y="{y + 3.5:.1f}">{html.escape(text)}</text>')


def svg_for(top_name, model, aspect=None, theme="light"):
    th = THEMES[theme]
    plan = layout(top_name, model, aspect)
    blocks, parent_pins, nets, styles = plan["blocks"], plan["parent_pins"], plan["nets"], plan["styles"]
    out = []
    add = out.append
    by0, by1, bx0, bx1 = plan["by0"], plan["by1"], plan["bx0"], plan["bx1"]
    nat_w, nat_h = plan["width"], plan["height"]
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
        '<marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="9" markerHeight="9" '
        'markerUnits="userSpaceOnUse" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="context-stroke"/></marker>'
        '</defs>')
    add(f'<style>'
        f'.boundary{{fill:{th["boundary_bg"]};stroke:{th["boundary_stroke"]};stroke-width:1.4;stroke-dasharray:7 4}}'
        f'.title{{font:600 14px system-ui,sans-serif;fill:{th["title"]}}}'
        f'.box{{fill:{th["box_bg"]};stroke:{th["box_stroke"]};stroke-width:1.6}}'
        f'.head{{fill:{th["head_bg"]};stroke:{th["box_stroke"]};stroke-width:1.6}}'
        f'.nosrc{{stroke-dasharray:4 3}}'
        f'.inst{{font:600 13px system-ui,sans-serif;fill:{th["inst"]}}}'
        f'.mod{{font:12px ui-monospace,Menlo,monospace;fill:{th["mod"]}}}'
        f'.pin{{font:11px ui-monospace,Menlo,monospace;fill:{th["pin"]}}}'
        f'.w{{fill:{th["w"]}}}'
        f'.stub{{stroke:{th["box_stroke"]};stroke-width:1.4;fill:none}}'
        f'.wire{{stroke:{th["wire"]};stroke-width:1.4;fill:none;stroke-linejoin:round}}'
        f'.bus{{stroke-width:2.6}}'
        f'.clk{{stroke:{th["clk"]}}}'
        f'.rst{{stroke:{th["rst"]}}}'
        f'.cdc{{stroke:{th["cdc"]};stroke-dasharray:5 3}}'
        f'.asgn{{stroke-dasharray:5 3}}'
        f'.mux{{fill:{th["mux_bg"]};stroke:{th["box_stroke"]};stroke-width:1.4}}'
        f'.muxtxt{{font:600 10px system-ui,sans-serif;fill:{th["inst"]}}}'
        f'.slash{{stroke:{th["box_stroke"]};stroke-width:1.5}}'
        f'.inv{{fill:{th["box_bg"]};stroke:{th["box_stroke"]};stroke-width:1.4}}'
        f'.net{{font:10.5px ui-monospace,Menlo,monospace;fill:{th["wire"]}}}'
        f'.net-clk{{fill:{th["clk"]}}}'
        f'.net-rst{{fill:{th["rst"]}}}'
        f'.net-cdc{{fill:{th["cdc"]}}}'
        f'.tag{{fill:{th["box_bg"]};stroke-width:1}}'
        f'.tag:not(.clk):not(.rst):not(.cdc){{stroke:{th["wire"]}}}'
        f'.inet{{font:italic 10px ui-monospace,Menlo,monospace;fill:{th["inet"]}}}'
        f'.nc{{fill:{th["box_bg"]};stroke:{th["nc"]};stroke-width:1.4}}'
        f'.dot{{fill:{th["wire"]}}}.dot.clk{{fill:{th["clk"]}}}.dot.rst{{fill:{th["rst"]}}}.dot.cdc{{fill:{th["cdc"]}}}'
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
    domains = plan["domains"]
    distinct_clks = sorted(set(domains.values()))
    clk_tints = th["clk_tints"]
    multi_clk = len(distinct_clks) > 1

    pin_cls = {}
    for net, pins in nets.items():
        bus = any((p.port["width"] or 1) > 1 for p in pins)
        cls = "wire" + (" bus" if bus else "") + (f" {styles[net]}" if styles[net] else "")
        for pin in pins:
            pin_cls[id(pin)] = cls
        routes = plan["wires"].get(net)
        if not routes:
            continue
        add(f'<g data-net="{html.escape(net)}"><title>{html.escape(net)}</title>')
        for route in routes:
            add(f'<polyline class="{cls}{" asgn" if route["dashed"] else ""}" points="{points_attr(route["points"])}"/>')
        for x, y in sorted({(round(x, 1), round(y, 1)) for route in routes for x, y in route["dots"]}):
            add(f'<circle class="dot {styles[net]}" cx="{x}" cy="{y}" r="3"/>')
        add('</g>')

    for block in blocks.values():
        if block.gate:
            x, y, w, h = block.x, block.y, block.w, block.h
            add(f'<g data-gate="{html.escape(block.inst)}">')
            if block.gate == "logic":
                add(f'<rect class="mux" x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="8"/>')
            else:
                # IEEE 91 trapezoid MUX: wide input side, narrow output side
                corners = [(x, y), (x + w, y + h * 0.2), (x + w, y + h * 0.8), (x, y + h)]
                add(f'<polygon class="mux" points="{points_attr(corners)}"/>')
            add(f'<text class="muxtxt" x="{x + w / 2:.1f}" y="{y + h / 2 + 3.5:.1f}" text-anchor="middle">{block.gate}</text>')
        else:
            nosrc = " nosrc" if model["modules"][block.module].get("blackbox") else ""
            add(f'<g data-instance="{html.escape(block.inst)}" data-module="{html.escape(block.module)}">')
            add(f'<rect class="box{nosrc}" x="{block.x:.1f}" y="{block.y:.1f}" width="{block.w:.1f}" height="{block.h:.1f}" rx="3"/>')
            tint = clk_tints[distinct_clks.index(domains[block.inst]) % len(clk_tints)] if (multi_clk and block.inst in domains) else th["head_bg"]
            add(f'<rect class="head{nosrc}" style="fill:{tint}" x="{block.x:.1f}" y="{block.y:.1f}" width="{block.w:.1f}" height="{HEADER - 6}" rx="3"/>')
            add(f'<text class="inst" x="{block.x + block.w / 2:.1f}" y="{block.y + 18:.1f}" text-anchor="middle">{html.escape(block.inst)}</text>')
            add(f'<text class="mod" x="{block.x + block.w / 2:.1f}" y="{block.y + 33:.1f}" text-anchor="middle">: {html.escape(block.module)}</text>')
        for pin in block.pins:
            port = pin.port
            left = pin.side == "left"
            out_dir = -1 if left else 1
            wired = pin.net is not None and pin.tag is None
            end_x = pin.end_x if wired else pin.x + out_dir * STUB
            marker = ""
            if not block.gate:
                if port["dir"] == "inout":
                    marker = ' marker-start="url(#arrow)"'
                elif port["dir"] == "in":
                    marker = ' marker-end="url(#arrow)"'
            cls = pin_cls.get(id(pin), "stub")
            edge_x = pin.x + (out_dir * 6.7 if is_active_low(port, block.pins) and not block.gate else 0)
            start, stop = ((end_x, pin.y), (edge_x, pin.y)) if port["dir"] == "in" else ((edge_x, pin.y), (end_x, pin.y))
            add(f'<polyline class="{cls}" points="{points_attr([start, stop])}"{marker}/>')
            label = plan["labels"].get(id(pin))
            if label:
                style = styles[pin.net]
                add(f'<text class="net {"net-" + style if style else ""}" x="{pin.x + 14:.1f}" y="{pin.y - 4:.1f}">{html.escape(label)}</text>')
            if wired and not left and (port["width"] or 1) > 1:
                add(f'<line class="slash" x1="{pin.x + 5:.1f}" y1="{pin.y + 4:.1f}" x2="{pin.x + 11:.1f}" y2="{pin.y - 4:.1f}"/>')
            if pin.net is None:
                add(f'<circle class="nc" cx="{end_x:.1f}" cy="{pin.y:.1f}" r="3"/>')
            elif pin.tag:
                add(tag_svg(pin, end_x, going_right=not left))
            if block.gate:
                continue
            if is_active_low(port, block.pins):
                add(f'<circle class="inv" cx="{pin.x + out_dir * 3.5:.1f}" cy="{pin.y:.1f}" r="3.2"/>')
            anchor, dx = ("start", 10) if left else ("end", -10)
            add(f'<text class="pin" x="{pin.x + dx:.1f}" y="{pin.y + 4:.1f}" text-anchor="{anchor}"'
                f' data-pin="{html.escape(block.inst)}.{html.escape(port["name"])}"'
                f' data-dir="{port["dir"]}" data-count="{port["count"]}">'
                f'{html.escape(pin_label(port))}<tspan class="w"> {html.escape(pin_suffix(port))}</tspan></text>')
            if port["clock"]:
                add(f'<path d="M{pin.x:.1f},{pin.y - 5:.1f} L{pin.x - out_dir * 6:.1f},{pin.y:.1f} L{pin.x:.1f},{pin.y + 5:.1f}" class="stub"/>')
            drawn += port["count"]
        add('</g>')

    for pin in parent_pins:
        port = pin.port
        left = pin.side == "left_boundary"
        gx, y = pin.x, pin.y
        add(f'<g data-parent-port="{html.escape(port["name"])}" data-dir="{port["dir"]}" data-count="{port["count"]}">')
        if blocks:
            end_x = gx + (14 + STUB if left else -(4 + STUB)) if pin.tag else pin.end_x
            add(f'<polyline class="{pin_cls[id(pin)]}" points="{points_attr([(gx, y), (end_x, y)])}"/>')
            if pin.tag:
                add(tag_svg(pin, end_x, going_right=left))
            elif left and (port["width"] or 1) > 1:
                add(f'<line class="slash" x1="{gx + 19:.1f}" y1="{y + 4:.1f}" x2="{gx + 25:.1f}" y2="{y - 4:.1f}"/>')
            label = plan["labels"].get(id(pin))
            if label:
                add(f'<text class="net" x="{gx + 28:.1f}" y="{y - 4:.1f}">{html.escape(label)}</text>')
        if port["dir"] == "in":
            glyph = f"M{gx - 10:.1f},{y - 6:.1f} L{gx + 8:.1f},{y - 6:.1f} L{gx + 14:.1f},{y:.1f} L{gx + 8:.1f},{y + 6:.1f} L{gx - 10:.1f},{y + 6:.1f} z"
        elif port["dir"] == "out":
            glyph = f"M{gx - 4:.1f},{y - 6:.1f} L{gx + 8:.1f},{y - 6:.1f} L{gx + 14:.1f},{y:.1f} L{gx + 8:.1f},{y + 6:.1f} L{gx - 4:.1f},{y + 6:.1f} z"
        else:
            sx = -12 if left else 0
            glyph = (f"M{gx + sx - 4:.1f},{y:.1f} L{gx + sx + 2:.1f},{y - 6:.1f} L{gx + sx + 10:.1f},{y - 6:.1f} "
                     f"L{gx + sx + 16:.1f},{y:.1f} L{gx + sx + 10:.1f},{y + 6:.1f} L{gx + sx + 2:.1f},{y + 6:.1f} z")
        add(f'<path class="portglyph" d="{glyph}"/>')
        label = (pin_label(port) + " " + pin_suffix(port)).strip()
        if left:
            add(f'<text class="portname" x="{gx - 20:.1f}" y="{y + 4:.1f}" text-anchor="end">{html.escape(label)}</text>')
        else:
            add(f'<text class="portname" x="{gx + 20:.1f}" y="{y + 4:.1f}">{html.escape(label)}</text>')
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
amber = reset, hollow circle at pin = active-low (<code>*_n</code>), boxed name = tag (every pin with the same tag is connected), dashed wire = through <code>assign</code>, trapezoid N:1 = MUX, italic gray = internal net or port expression, dashed block = module without source, magenta dashed = clock-domain crossing, red hollow circle = unconnected pin.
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
    # Chrome cuts screenshots off beyond 16384 px
    scale = min(scale, 16000 / max(width, height))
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
    plan = layout(top_name, model, aspect)
    blocks, parent_pins, styles = plan["blocks"], plan["parent_pins"], plan["styles"]
    bx0, bx1, by0, by1 = plan["bx0"], plan["bx1"], plan["by0"], plan["by1"]
    width, height = int(plan["width"]), int(plan["height"])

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
    colors = {"clk": th["clk"], "rst": th["rst"], "cdc": th["cdc"], "inet": th["inet"], "": th["wire"]}

    def tag_cell(pin, going_right):
        text, style = pin.tag
        w = len(text) * TAG_CHAR_W + 14
        x = pin.x + (STUB if going_right else -STUB - w)
        frame = "strokeColor=none;fillColor=none;fontStyle=2;" if style == "inet" else (
            f'rounded=1;strokeColor={colors[style]};fillColor={th["box_bg"]};')
        cells.append(
            f'<mxCell id="{next_id()}" value="{esc(text)}" style="{frame}html=1;align=center;verticalAlign=middle;'
            f'fontFamily=monospace;fontSize=10;fontColor={colors[style]};" vertex="1" parent="1">'
            f'<mxGeometry x="{x:.1f}" y="{pin.y - 8:.1f}" width="{w:.1f}" height="16" as="geometry"/></mxCell>')
        cells.append(
            f'<mxCell id="{next_id()}" style="endArrow=none;html=1;strokeColor={colors[style]};" edge="1" parent="1">'
            f'<mxGeometry relative="1" as="geometry">'
            f'<mxPoint x="{x if going_right else x + w:.1f}" y="{pin.y:.1f}" as="sourcePoint"/>'
            f'<mxPoint x="{pin.x:.1f}" y="{pin.y:.1f}" as="targetPoint"/></mxGeometry></mxCell>')

    # Child instance blocks (swimlane containers) + child pin cells glued inside each block
    for block in blocks.values():
        gid = next_id()
        for pin in block.pins:
            if pin.tag:
                tag_cell(pin, going_right=pin.side == "right")
        if block.gate:
            shape = "rounded=1;" if block.gate == "logic" else "shape=trapezoid;direction=south;size=0.2;"
            cells.append(
                f'<mxCell id="{gid}" value="{esc(block.gate)}" style="{shape}html=1;fontSize=10;fontStyle=1;'
                f'fillColor={th["mux_bg"]};strokeColor={th["box_stroke"]};fontColor={th["inst"]};" vertex="1" parent="1">'
                f'<mxGeometry x="{block.x:.1f}" y="{block.y:.1f}" width="{block.w:.1f}" height="{block.h:.1f}" as="geometry"/></mxCell>')
            for pin in block.pins:
                pin_cell_id[id(pin)] = gid
            continue
        title = f"{block.inst} : {block.module}"
        cells.append(
            f'<mxCell id="{gid}" value="{esc(title)}" '
            f'style="swimlane;startSize={HEADER - 6};rounded=1;arcSize=4;whiteSpace=wrap;html=1;'
            f'fillColor={th["head_bg"]};swimlaneFillColor={th["box_bg"]};strokeColor={th["box_stroke"]};strokeWidth=1.6;'
            f'fontStyle=1;fontSize=12;fontColor={th["inst"]};collapsible=0;" '
            f'vertex="1" parent="1">'
            f'<mxGeometry x="{block.x:.1f}" y="{block.y:.1f}" width="{block.w:.1f}" height="{block.h:.1f}" as="geometry"/>'
            f'</mxCell>'
        )
        pin_w = block.w * 0.5
        for pin in block.pins:
            port = pin.port
            pid = next_id()
            pin_cell_id[id(pin)] = pid
            left = pin.side == "left"
            px = 0.0 if left else (block.w - pin_w)
            py = (pin.y - block.y) - (ROW * 0.4)
            ph = ROW * 0.8
            suffix = pin_suffix(port)
            prefix = "\u25b6 " if port["clock"] else ("\u25cb " if is_active_low(port, block.pins) else "")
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
        if pin.tag:
            tag_cell(pin, going_right=left)
        pw, ph = max(60.0, len(pin_label(port) + pin_suffix(port)) * 7.0 + 20), 18.0
        px = (pin.x - pw) if left else pin.x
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

    # Glued orthogonal connectors along the routed path
    def attach(pin, prefix):
        side = 1 if pin.side in ("right", "left_boundary") else 0
        gate = pin.owner in blocks and blocks[pin.owner].gate
        rel = (pin.y - blocks[pin.owner].y) / blocks[pin.owner].h if gate else 0.5
        return f"{prefix}X={side};{prefix}Y={rel:.3f};{prefix}Dx=0;{prefix}Dy=0;{prefix}Perimeter=0;"

    for net, routes in plan["wires"].items():
        color = colors[styles[net]]
        bus = any((p.port["width"] or 1) > 1 for p in plan["nets"][net])
        for idx, wire in enumerate(routes):
            src, dst = wire["source"], wire["load"]
            edge_label = label_of(net, plan["nets"][net], styles[net]) if idx == 0 else ""
            dashed = "dashed=1;" if (styles[net] == "cdc" or wire["dashed"]) else ""
            bidir = src.port["dir"] == dst.port["dir"] == "inout"
            arrows = "startArrow=classic;endArrow=classic;" if bidir else "startArrow=none;endArrow=classic;"
            points = "".join(f'<mxPoint x="{x:.1f}" y="{y:.1f}"/>' for x, y in wire["points"][1:-1])
            cells.append(
                f'<mxCell id="{next_id()}" value="{esc(edge_label)}" '
                f'style="edgeStyle=orthogonalEdgeStyle;rounded=0;html=1;{attach(src, "exit")}{attach(dst, "entry")}'
                f'{arrows}{dashed}strokeColor={color};strokeWidth={2.6 if bus else 1.4};fontFamily=monospace;'
                f'fontSize=10;fontColor={color};labelBackgroundColor={th["boundary_bg"]};" '
                f'edge="1" parent="1" source="{pin_cell_id[id(src)]}" target="{pin_cell_id[id(dst)]}">'
                f'<mxGeometry relative="1" as="geometry"><Array as="points">{points}</Array></mxGeometry>'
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
    for a, b in wire_overlaps(layout(top, model, aspect)):
        print(f"WARN: wires of {a} and {b} are drawn on top of each other", file=sys.stderr)
    for w in model["warnings"]:
        print(f"WARN: {w}", file=sys.stderr)

if __name__ == "__main__":
    main()
