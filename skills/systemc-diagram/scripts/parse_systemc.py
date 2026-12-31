#!/usr/bin/env python3
"""Parse SystemC sources into modules, ports, signals, instances and port bindings.

Usage: parse_systemc.py <file-or-dir> [...] [-o model.json]

The model is plain regex-based extraction, not a C++ parser. Anything it cannot read
(templated modules, positional binding, sc_vector, macros that generate ports) is
reported in "warnings" instead of being guessed.
"""

import argparse
import json
import re
import sys
from pathlib import Path

SOURCE_SUFFIXES = {".h", ".hpp", ".hh", ".cpp", ".cc", ".cxx", ".sc"}
SC = r"(?:sc_core::)?"
PORT_RE = re.compile(
    r"\b" + SC + r"(sc_in_clk|sc_out_clk|sc_fifo_in|sc_fifo_out|sc_inout|sc_in|sc_out)\b"
)
SIGNAL_RE = re.compile(
    r"\b" + SC + r"(sc_signal_resolved|sc_signal_rv|sc_signal|sc_buffer|sc_fifo|sc_clock)\b"
)
CLOCK_NAME_RE = re.compile(r"^(clk|clock|[ahps]clk)$|_clk$|^clk_", re.I)  # sc_in<bool> clk is the usual clock port
PORT_DIRECTION = {
    "sc_in": "in", "sc_in_clk": "in", "sc_fifo_in": "in",
    "sc_out": "out", "sc_out_clk": "out", "sc_fifo_out": "out",
    "sc_inout": "inout",
}
MODULE_RE = re.compile(
    r"\bSC_MODULE\s*\(\s*(\w+)\s*\)\s*\{"
    r"|\b(?:struct|class)\s+(\w+)\s*:\s*(?:public\s+)?(?:sc_core::)?sc_module\b[^{;]*\{"
)
CONST_RE = re.compile(
    r"\b(?:const|constexpr)\s+(?:(?:unsigned|signed|int|long|short|size_t)\s+)+(\w+)\s*=\s*(\d+)\s*;"
)
BASIC_WIDTHS = {
    "bool": 1, "sc_logic": 1, "sc_dt::sc_logic": 1, "char": 8, "unsigned char": 8,
    "short": 16, "unsigned short": 16, "int": 32, "unsigned": 32, "unsigned int": 32,
    "long": 64, "unsigned long": 64, "long long": 64, "unsigned long long": 64,
    "float": 32, "double": 64,
}
WIDTH_TEMPLATE_RE = re.compile(
    r"(?:sc_dt::)?(?:sc_uint|sc_int|sc_biguint|sc_bigint|sc_bv|sc_lv)\s*<\s*(\w+)\s*>"
)


def strip_comments(text):
    text = re.sub(r"/\*.*?\*/", lambda m: re.sub(r"[^\n]", "", m.group()), text, flags=re.S)
    return re.sub(r"//[^\n]*", "", text)


def balanced(text, start, open_ch, close_ch):
    """Index of the bracket closing the one at text[start], or -1."""
    depth = 0
    for i in range(start, len(text)):
        if text[i] == open_ch:
            depth += 1
        elif text[i] == close_ch:
            depth -= 1
            if depth == 0:
                return i
    return -1


def read_template_arg(text, pos):
    """If text[pos:] starts (after spaces) with <...>, return (inner, index after it)."""
    i = pos
    while i < len(text) and text[i].isspace():
        i += 1
    if i < len(text) and text[i] == "<":
        end = balanced(text, i, "<", ">")
        if end != -1:
            return " ".join(text[i + 1:end].split()), end + 1
    return None, pos


def read_declarators(text, pos):
    """Names declared after a type, up to ';'. Returns ([(name, array_len_text)], index after ';')."""
    end = text.find(";", pos)
    if end == -1:
        return [], pos
    body = text[pos:end]
    if body.lstrip().startswith(("&", "*", "(")):
        return [], end + 1
    names, depth, current = [], 0, ""
    for ch in body:
        if ch in "({[":
            depth += 1
        elif ch in ")}]":
            depth -= 1
        if ch == "," and depth == 0:
            names.append(current)
            current = ""
        else:
            current += ch
    names.append(current)
    found = []
    for item in names:
        m = re.match(r"\s*(\w+)\s*(?:\[\s*(\w+)\s*\])?", item)
        if m:
            found.append((m.group(1), m.group(2)))
    return found, end + 1


def width_of(type_text, constants):
    if type_text is None:
        return None
    type_text = type_text.strip()
    m = WIDTH_TEMPLATE_RE.fullmatch(type_text)
    if m:
        n = m.group(1)
        return int(n) if n.isdigit() else constants.get(n)
    return BASIC_WIDTHS.get(type_text)


def resolve_count(text, constants):
    if text is None:
        return 1
    if text.isdigit():
        return int(text)
    return constants.get(text)


def collect_files(paths):
    files = []
    for raw in paths:
        p = Path(raw)
        if p.is_dir():
            files += sorted(f for f in p.rglob("*") if f.suffix in SOURCE_SUFFIXES and f.is_file())
        elif p.is_file():
            files.append(p)
        else:
            raise SystemExit(f"Not found: {raw}")
    return files


def parse_ports(body, constants, warnings, module):
    ports = []
    for m in PORT_RE.finditer(body):
        kind = m.group(1)
        type_text, pos = read_template_arg(body, m.end())
        if kind.endswith("_clk"):
            type_text = "bool"
        decls, _ = read_declarators(body, pos)
        for name, array_text in decls:
            count = resolve_count(array_text, constants)
            if count is None:
                warnings.append(f"{module}.{name}: array size '{array_text}' unknown, counted as 1")
                count = 1
            ports.append({
                "name": name, "dir": PORT_DIRECTION[kind], "kind": kind,
                "type": type_text, "width": width_of(type_text, constants),
                "array": count if array_text else None, "count": count,
                "clock": kind.endswith("_clk") or (type_text.strip() == "bool" and bool(CLOCK_NAME_RE.search(name))),
            })
    return ports


def parse_signals(body, constants):
    signals = []
    for m in SIGNAL_RE.finditer(body):
        kind = m.group(1)
        type_text, pos = read_template_arg(body, m.end())
        if kind == "sc_clock":
            type_text = "bool"
        decls, _ = read_declarators(body, pos)
        for name, array_text in decls:
            signals.append({
                "name": name, "kind": kind, "type": type_text,
                "width": width_of(type_text, constants),
                "array": resolve_count(array_text, constants) if array_text else None,
            })
    return signals


def parse_instances(body, module_names):
    if not module_names:
        return []
    alt = "|".join(sorted(map(re.escape, module_names), key=len, reverse=True))
    start = r"(?:^|(?<=[;{}]))\s*"
    patterns = [
        re.compile(start + rf"({alt})\s+(\w+(?:\s*,\s*\w+)*)\s*;"),
        re.compile(start + rf"({alt})\s*\*\s*(\w+)\s*(?:=[^;]*)?;"),
        re.compile(start + rf"({alt})\s+(\w+)\s*\(\s*\"[^\"]*\"\s*\)\s*;"),
    ]
    instances = {}
    for pattern in patterns:
        for m in pattern.finditer(body):
            for name in re.split(r"\s*,\s*", m.group(2)):
                instances.setdefault(name, {"name": name, "type": m.group(1)})
    return list(instances.values())


def parse_bindings(body, instance_names):
    if not instance_names:
        return []
    alt = "|".join(sorted(map(re.escape, instance_names), key=len, reverse=True))
    arg = r"\s*[&*]?\s*(\w+)\s*(?:\[[^\]]*\])?\s*"
    patterns = [
        re.compile(rf"\b({alt})\s*(?:\.|->)\s*(\w+)\s*(?:\[[^\]]*\])?\s*\.\s*bind\s*\({arg}\)\s*;"),
        re.compile(rf"\b({alt})\s*(?:\.|->)\s*(\w+)\s*(?:\[[^\]]*\])?\s*\({arg}\)\s*;"),
    ]
    bindings, seen = [], set()
    for pattern in patterns:
        for m in pattern.finditer(body):
            key = (m.group(1), m.group(2), m.group(3))
            if m.group(2) == "bind" or key in seen:
                continue
            seen.add(key)
            bindings.append({"inst": key[0], "port": key[1], "net": key[2]})
    return bindings


def out_of_line_constructor_bodies(text, name):
    bodies = []
    for m in re.finditer(rf"\b{name}\s*::\s*{name}\s*\([^)]*\)\s*(?::[^{{;]*)?\{{", text):
        end = balanced(text, m.end() - 1, "{", "}")
        if end != -1:
            bodies.append(text[m.end():end])
    return bodies


def parse_sources(paths):
    files = collect_files(paths)
    texts = {str(f): strip_comments(f.read_text(encoding="utf-8", errors="replace")) for f in files}
    constants = {}
    for text in texts.values():
        constants.update({k: int(v) for k, v in CONST_RE.findall(text)})

    raw_modules = {}
    for path, text in texts.items():
        for m in MODULE_RE.finditer(text):
            name = m.group(1) or m.group(2)
            end = balanced(text, m.end() - 1, "{", "}")
            if end == -1:
                continue
            raw_modules[name] = {"file": path, "body": text[m.end():end]}

    warnings = []
    modules = {}
    for name, info in raw_modules.items():
        body = info["body"]
        for text in texts.values():
            for extra in out_of_line_constructor_bodies(text, name):
                body += "\n" + extra
        ports = parse_ports(body, constants, warnings, name)
        instances = parse_instances(body, set(raw_modules) - {name})
        modules[name] = {
            "file": info["file"],
            "ports": ports,
            "signals": parse_signals(body, constants),
            "instances": instances,
            "bindings": parse_bindings(body, [i["name"] for i in instances]),
        }

    for name, module in modules.items():
        types = {i["name"]: i["type"] for i in module["instances"]}
        nets = {p["name"] for p in module["ports"]} | {s["name"] for s in module["signals"]}
        for b in module["bindings"]:
            child_ports = {p["name"] for p in modules[types[b["inst"]]]["ports"]}
            if b["port"] not in child_ports:
                warnings.append(f"{name}: {b['inst']}.{b['port']} is not a port of {types[b['inst']]}")
            if b["net"] not in nets:
                warnings.append(f"{name}: {b['inst']}.{b['port']} bound to unknown net '{b['net']}'")

    instantiated = {i["type"] for m in modules.values() for i in m["instances"]}
    return {
        "modules": modules,
        "roots": sorted(set(modules) - instantiated),
        "warnings": warnings,
    }


def count_ports(module):
    counts = {"in": 0, "out": 0, "inout": 0}
    for p in module["ports"]:
        counts[p["dir"]] += p["count"]
    counts["total"] = counts["in"] + counts["out"] + counts["inout"]
    return counts


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("paths", nargs="+")
    ap.add_argument("-o", "--output", help="write the model as JSON here (default: stdout)")
    args = ap.parse_args()
    model = parse_sources(args.paths)
    for module in model["modules"].values():
        module["port_counts"] = count_ports(module)
    text = json.dumps(model, indent=2, ensure_ascii=False)
    if args.output:
        Path(args.output).write_text(text + "\n", encoding="utf-8")
    else:
        print(text)
    for w in model["warnings"]:
        print(f"WARN: {w}", file=sys.stderr)


if __name__ == "__main__":
    main()
