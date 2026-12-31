#!/usr/bin/env python3
"""Check that diagrams stay readable as designs grow, for the renderer shared by the three diagram skills.

Each generated design must come out in a balanced shape, with no two nets drawn on top of each other
and no wire running through a block.
"""

import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "skills" / "rtl-diagram" / "scripts"))

from parse_rtl import parse_sources  # noqa: E402
from render_html import layout, net_source, wire_overlaps  # noqa: E402

failures = []


def check(label, ok, detail=""):
    if not ok:
        failures.append(f"{label}: {detail}")


def chain(n):
    """n blocks of different sizes, each fed by several earlier ones."""
    sizes = [3, 5, 8, 10, 7, 12]
    lines, nets, insts = [], ["ext_in"], []
    for k, size in enumerate(sizes):
        ports = ["input logic clk", "input logic rst_n"]
        ports += [f"input logic [31:0] i{p}" for p in range(size)] + [f"output logic [31:0] o{p}" for p in range(size)]
        lines.append(f"module m{k} ({', '.join(ports)}); endmodule")
    for j in range(n):
        size = sizes[j % 6]
        conns = [".clk(clk)", ".rst_n(rst_n)"]
        conns += [f".i{p}({nets[-(1 + p * 3 % len(nets))]})" for p in range(size)]
        new = [f"stage{j}_out{p}" for p in range(size)]
        conns += [f".o{p}({net})" for p, net in enumerate(new)]
        nets += new
        insts.append(f"m{j % 6} u{j} ({', '.join(conns)});")
    return "\n".join(lines) + ("\nmodule top (input logic clk, input logic rst_n, input logic [31:0] ext_in);\nlogic [31:0] "
                               + ", ".join(nets[1:]) + ";\n" + "\n".join(insts) + "\nendmodule")


def star(n):
    """n independent blocks, which a naive layout stacks into one tall column."""
    ports = ", ".join(f"input logic [7:0] a{i}, output logic [7:0] y{i}" for i in range(n))
    return ("module leaf (input logic clk, input logic [7:0] a, output logic [7:0] y); endmodule\n"
            f"module top (input logic clk, {ports});\n"
            + "\n".join(f"leaf u{i} (.clk(clk), .a(a{i}), .y(y{i}));" for i in range(n)) + "\nendmodule")


def feedback():
    return ("module s (input logic clk, input logic [7:0] a, b, output logic [7:0] y, z); endmodule\n"
            "module top (input logic clk);\nlogic [7:0] w0, w1, w2, x0, x1, x2;\n"
            "s u0 (.clk, .a(w2), .b(x1), .y(w0), .z(x0));\ns u1 (.clk, .a(w0), .b(x2), .y(w1), .z(x1));\n"
            "s u2 (.clk, .a(w1), .b(x0), .y(w2), .z(x2));\nendmodule")


def wires_through_blocks(plan):
    hits = 0
    for routes in plan["wires"].values():
        for route in routes:
            for (ax, ay), (bx, by) in zip(route["points"], route["points"][1:]):
                hits += any(min(ax, bx) < b.x + b.w - 1 and max(ax, bx) > b.x + 1
                            and min(ay, by) < b.y + b.h - 1 and max(ay, by) > b.y + 1 for b in plan["blocks"].values())
    return hits


def every_net_joined(plan):
    """Each load is wired to its source or carries a name tag that also sits at (or labels) the source."""
    lost = []
    for net, pins in plan["nets"].items():
        source = net_source(pins)
        if source is None:
            continue
        wired = {id(w["load"]) for w in plan["wires"].get(net, [])}
        for pin in pins:
            named = pin.tag and (source.tag or id(source) in plan["labels"])
            if pin is not source and id(pin) not in wired and not named:
                lost.append(f"{net}->{pin.owner}.{pin.port['name']}")
    return lost


def run(case):
    name, source, aspect, low, high = case
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "design.sv"
        path.write_text(source, encoding="utf-8")
        model = parse_sources([path])
    plan = layout("top", model, aspect)
    ratio = plan["width"] / plan["height"]
    check(f"{name} shape", low <= ratio <= high, f"{plan['width']:.0f}x{plan['height']:.0f} is {ratio:.2f}, want {low}-{high}")
    check(f"{name} overlapping nets", not wire_overlaps(plan), wire_overlaps(plan)[:3])
    check(f"{name} wires through blocks", wires_through_blocks(plan) == 0, wires_through_blocks(plan))
    check(f"{name} lost connections", not every_net_joined(plan), every_net_joined(plan)[:3])
    on_frame = [net for net, wires in plan["wires"].items() for w in wires for p, q in zip(w["points"], w["points"][1:])
                if p[0] == q[0] and min(abs(p[0] - plan["bx0"]), abs(p[0] - plan["bx1"])) < 6]
    check(f"{name} wires on the frame", not on_frame, on_frame[:3])


cases = [(f"chain {n}", chain(n), None, 0.8, 2.7) for n in (4, 12, 24, 40)]
cases += [(f"star {n}", star(n), None, 0.8, 2.7) for n in (12, 30)]
cases += [("feedback", feedback(), None, 0.8, 3.0), ("chain 12 square", chain(12), 1.0, 0.7, 1.4)]
with ThreadPoolExecutor(4) as pool:
    list(pool.map(run, cases))

# The three skills carry the same renderer; only the parser they call differs
texts = set()
for lang, name in (("RTL", "rtl"), ("MyHDL", "myhdl"), ("SystemC", "systemc")):
    text = (REPO_ROOT / "skills" / f"{name}-diagram" / "scripts" / "render_html.py").read_text(encoding="utf-8")
    texts.add(text.replace(f"parse_{name}", "parse_X").replace(f"a {lang} module", "a X module").replace(f"No {lang} modules", "No X modules"))
check("renderer copies", len(texts) == 1, "render_html.py differs between the diagram skills")

if failures:
    print("FAIL")
    for f in failures:
        print(" -", f)
    sys.exit(1)
print(f"OK: {len(cases)} layouts")
