#!/usr/bin/env python3
"""Check the systemc-diagram parser and renderer against the example designs.

Run: python3 run_tests.py
expected.json holds port counts written by hand from the example sources, so a parser
that drops or invents a port fails here.
"""

import json
import re
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[2]
sys.path.insert(0, str(REPO_ROOT / "skills" / "systemc-diagram" / "scripts"))

from parse_systemc import count_ports, parse_sources  # noqa: E402
from render_html import render, render_drawio  # noqa: E402

failures = []


def check(label, actual, expected):
    if actual != expected:
        failures.append(f"{label}: expected {expected!r}, got {actual!r}")


def run_example(name, expected):
    model = parse_sources([HERE / "examples" / name])
    modules = model["modules"]
    check(f"{name} warnings", model["warnings"], [])
    check(f"{name} roots", model["roots"], expected["roots"])
    for module, counts in expected["modules"].items():
        got = count_ports(modules[module])
        check(f"{name} {module} ports", {k: got[k] for k in counts}, counts)
    for module, insts in expected["instances"].items():
        got = sorted(f"{i['name']}:{i['type']}" for i in modules[module]["instances"])
        check(f"{name} {module} instances", got, sorted(insts))
    for module, n in expected["bindings"].items():
        check(f"{name} {module} bindings", len(modules[module]["bindings"]), n)
    for key, width in expected.get("widths", {}).items():
        module, port = key.split(".")
        got = next(p["width"] for p in modules[module]["ports"] if p["name"] == port)
        check(f"{name} width {key}", got, width)

    page = render(model["roots"][0], model)
    drawn = sum(int(n) for n in re.findall(r'data-count="(\d+)"', page))
    check(f"{name} pins in HTML", drawn, expected["pins_drawn"])
    check(f"{name} unconnected pins", len(re.findall(r'class="nc"', page)), expected["unconnected_pins"])
    drawio = render_drawio(model["roots"][0], model)
    droot = ET.fromstring(drawio)
    dpins = sum(int(el.attrib["data-count"]) for el in droot.iter("mxCell") if "data-count" in el.attrib)
    check(f"{name} pins in drawio", dpins, expected["pins_drawn"])
    dedges = sum(1 for el in droot.iter("mxCell") if el.attrib.get("edge") == "1")
    check(f"{name} drawio has edges", dedges > 0, True)


expected_all = json.loads((HERE / "expected.json").read_text(encoding="utf-8"))
for example, expected in expected_all.items():
    run_example(example, expected)

def model_of(name, source):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / name
        path.write_text(source, encoding="utf-8")
        return parse_sources([path])


# The usual clock port is a plain sc_in<bool>, and *_b on a bus or next to *_a is a channel, not active-low
model = model_of("rgb.h", """
SC_MODULE(Mix) { sc_in<bool> clk; sc_in<sc_uint<8> > gain_r, gain_b; sc_in<bool> we_a, we_b, cs_b; };
SC_MODULE(Top) { sc_in<bool> clk; sc_in<sc_uint<8> > r, b; sc_in<bool> wa, wb, sel; Mix u;
  SC_CTOR(Top) : u("u") { u.clk(clk); u.gain_r(r); u.gain_b(b); u.we_a(wa); u.we_b(wb); u.cs_b(sel); } };
""")
ports = {p["name"]: p for p in model["modules"]["Mix"]["ports"]}
check("sc_in<bool> clk is a clock", [n for n, p in ports.items() if p["clock"]], ["clk"])
drawio = render_drawio("Top", model)
check("active-low pins", [n for n in ports if f"\u25cb {n}" in drawio], ["cs_b"])

if failures:
    print("FAIL")
    for f in failures:
        print(" -", f)
    sys.exit(1)
print(f"OK: {len(expected_all)} examples")
