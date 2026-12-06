#!/usr/bin/env python3
"""Parse Verilog / SystemVerilog RTL sources into modules, ports, signals, instances and bindings.

Usage: parse_rtl.py <file-or-dir> [...] [-o model.json]

Regex-based extraction (not a full SV parser). Handles ANSI and Verilog-1995 port lists,
parameters/localparams, packed bit-widths, unpacked port arrays, named/positional/implicit
(.name, .*) port bindings. Unresolved constructs are reported in "warnings".
Outputs the same JSON schema as parse_systemc.py and parse_myhdl.py.
"""

import argparse
import ast
import json
import re
import sys
from pathlib import Path

SOURCE_SUFFIXES = {".v", ".sv", ".vh", ".svh"}
CLOCK_NAMES = {"clk", "clock", "aclk", "hclk", "pclk", "sclk"}
DIR_MAP = {"input": "in", "output": "out", "inout": "inout"}
MODULE_RE = re.compile(r"\bmodule\s+(\w+)\b")
ENDMODULE_RE = re.compile(r"\bendmodule\b")
PARAM_RE = re.compile(
    r"\b(?:parameter|localparam)\s+(?:(?:int|integer|unsigned|signed|logic|bit|reg)\s+)?(?:\[[^\]]+\]\s+)?(\w+)\s*=\s*([^,;)]+)"
)
PORT_DECL_RE = re.compile(
    r"\b(input|output|inout)\b"
    r"(?:\s+(?:wire|reg|logic|bit|tri|uwire|signed|unsigned))*"
    r"(?:\s*\[\s*([^\]]+)\s*\])?"
    r"\s+([^;)]+)"
)
SIGNAL_DECL_RE = re.compile(
    r"(?:^|(?<=[;{}]))\s*(wire|reg|logic|tri|bit)\b"
    r"(?:\s+(?:signed|unsigned))*"
    r"(?:\s*\[\s*([^\]]+)\s*\])?"
    r"\s+([^;]+);",
    flags=re.M,
)



def preprocess_verilog(text, defines):
    """Evaluate simple `define / `ifdef / `ifndef / `else / `endif and expand object-like macros."""
    out = []
    stack = []  # list of (parent_active, branch_active, any_taken)
    for line in text.splitlines():
        s = line.strip()
        m_ifdef = re.match(r"^`(ifdef|ifndef)\s+(\w+)", s)
        if m_ifdef:
            parent_on = all(b for _, b, _ in stack)
            cond = (m_ifdef.group(2) in defines) if m_ifdef.group(1) == "ifdef" else (m_ifdef.group(2) not in defines)
            active = parent_on and cond
            stack.append([parent_on, active, cond])
            continue
        m_elsif = re.match(r"^`elsif\s+(\w+)", s)
        if m_elsif and stack:
            parent_on, _, taken = stack[-1]
            cond = (m_elsif.group(1) in defines) and not taken
            stack[-1][1] = parent_on and cond
            stack[-1][2] = taken or cond
            continue
        if re.match(r"^`else\b", s) and stack:
            parent_on, _, taken = stack[-1]
            stack[-1][1] = parent_on and (not taken)
            stack[-1][2] = True
            continue
        if re.match(r"^`endif\b", s) and stack:
            stack.pop()
            continue
        if not all(b for _, b, _ in stack):
            continue
        m_def = re.match(r"^`define\s+(\w+)(?:\s+(.*))?$", s)
        if m_def and "(" not in m_def.group(1):
            val = (m_def.group(2) or "").strip()
            defines[m_def.group(1)] = val
            continue
        if re.match(r"^`(?:timescale|default_nettype|include|undef|celldefine|endcelldefine)\b", s):
            continue
        # Expand object-like `MACRO references
        def repl(match):
            name = match.group(1)
            return defines[name] if name in defines else match.group(0)
        line = re.sub(r"`(\w+)\b", repl, line)
        out.append(line)
    return "\n".join(out)

def strip_comments(text):
    text = re.sub(r"/\*.*?\*/", lambda m: re.sub(r"[^\n]", "", m.group()), text, flags=re.S)
    return re.sub(r"//[^\n]*", "", text)


def balanced(text, start, open_ch, close_ch):
    depth = 0
    for i in range(start, len(text)):
        if text[i] == open_ch:
            depth += 1
        elif text[i] == close_ch:
            depth -= 1
            if depth == 0:
                return i
    return -1


def eval_expr(expr, constants):
    """Safely evaluate simple integer arithmetic like DATA_W-1, 8, 2*LANES."""
    if not expr:
        return None
    s = expr.strip()
    # Strip Verilog integer literals like 8'd16 or 32'h10
    m = re.fullmatch(r"\d*'([dDhHbBoO])([0-9a-fA-F_]+)", s)
    if m:
        base = {"d": 10, "h": 16, "b": 2, "o": 8}[m.group(1).lower()]
        return int(m.group(2).replace("_", ""), base)
    try:
        node = ast.parse(s, mode="eval").body
    except SyntaxError:
        return None

    def _eval(n):
        if isinstance(n, ast.Constant) and isinstance(n.value, int) and not isinstance(n.value, bool):
            return n.value
        if isinstance(n, ast.Name):
            return constants.get(n.id)
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub):
            v = _eval(n.operand)
            return -v if v is not None else None
        if isinstance(n, ast.BinOp):
            l, r = _eval(n.left), _eval(n.right)
            if l is None or r is None:
                return None
            if isinstance(n.op, ast.Add):
                return l + r
            if isinstance(n.op, ast.Sub):
                return l - r
            if isinstance(n.op, ast.Mult):
                return l * r
            if isinstance(n.op, ast.FloorDiv) and r != 0:
                return l // r
            if isinstance(n.op, ast.Div) and r != 0:
                return l // r
            if isinstance(n.op, ast.LShift):
                return l << r
            if isinstance(n.op, ast.Pow):
                return l ** r
        return None

    return _eval(node)


def range_size(range_text, constants):
    """Evaluate [MSB:LSB] or [N] into an integer size, or None."""
    if not range_text:
        return 1
    if ":" in range_text:
        hi_s, lo_s = range_text.split(":", 1)
        hi = eval_expr(hi_s, constants)
        lo = eval_expr(lo_s, constants)
        if hi is not None and lo is not None:
            return abs(hi - lo) + 1
        return None
    val = eval_expr(range_text, constants)
    return val if val and val > 0 else None


def split_top_level(text, sep=","):
    parts, depth, cur = [], 0, ""
    for ch in text:
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        if ch == sep and depth == 0:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    if cur.strip():
        parts.append(cur)
    return parts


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


def extract_modules(text, file_path):
    found = {}
    pos = 0
    while True:
        m = MODULE_RE.search(text, pos)
        if not m:
            break
        name = m.group(1)
        end_m = ENDMODULE_RE.search(text, m.end())
        if not end_m:
            break
        cursor = m.end()
        param_text = ""
        port_header = ""
        # Optional #( ... )
        ws = re.match(r"\s*#\s*\(", text[cursor:])
        if ws:
            open_idx = cursor + ws.end() - 1
            close_idx = balanced(text, open_idx, "(", ")")
            if close_idx != -1:
                param_text = text[open_idx + 1:close_idx]
                cursor = close_idx + 1
        # Optional ( ... )
        ws2 = re.match(r"\s*\(", text[cursor:])
        if ws2:
            open_idx = cursor + ws2.end() - 1
            close_idx = balanced(text, open_idx, "(", ")")
            if close_idx != -1:
                port_header = text[open_idx + 1:close_idx]
                cursor = close_idx + 1
        semi = text.find(";", cursor)
        body_start = semi + 1 if semi != -1 and semi < end_m.start() else cursor
        body = text[body_start:end_m.start()]
        found[name] = {
            "file": file_path,
            "param_text": param_text,
            "port_header": port_header,
            "body": body,
        }
        pos = end_m.end()
    return found


def parse_params(text, base_consts):
    consts = dict(base_consts)
    for m in PARAM_RE.finditer(text):
        v = eval_expr(m.group(2), consts)
        if v is not None:
            consts[m.group(1)] = v
    return consts


def parse_port_item(item, default_dir, default_width, default_type, constants, warnings, mod_name):
    """Parse one comma-separated port entry (ANSI or continuation)."""
    item = item.strip()
    if not item:
        return None, default_dir, default_width, default_type
    m = re.match(
        r"^(input|output|inout)\b"
        r"(?:\s+(?:wire|reg|logic|bit|tri|uwire|signed|unsigned))*"
        r"(?:\s*\[\s*([^\]]+)\s*\])?"
        r"\s+(.+)$",
        item,
        flags=re.S,
    )
    if m:
        direction = DIR_MAP[m.group(1)]
        rng = m.group(2)
        width = range_size(rng, constants) if rng else 1
        typ = f"logic[{width - 1}:0]" if width and width > 1 else "logic"
        rest = m.group(3).strip()
    else:
        if default_dir is None:
            return None, default_dir, default_width, default_type
        direction = default_dir
        width = default_width
        typ = default_type
        rest = item

    # Strip default assignment if any
    rest = rest.split("=", 1)[0].strip()
    nm = re.match(r"^(\w+)(?:\s*\[\s*([^\]]+)\s*\])?", rest)
    if not nm:
        return None, direction, width, typ
    pname = nm.group(1)
    arr_rng = nm.group(2)
    arr = None
    count = 1
    if arr_rng:
        arr = range_size(arr_rng, constants)
        if arr is None:
            warnings.append(f"{mod_name}.{pname}: array range '[{arr_rng}]' unknown, counted as 1")
            count = 1
        else:
            count = arr
    return {
        "name": pname,
        "dir": direction,
        "kind": f"rtl_{direction}",
        "type": typ,
        "width": width,
        "array": arr,
        "count": count,
        "clock": False,
    }, direction, width, typ


def parse_ports(port_header, body, constants, warnings, mod_name):
    ports = []
    # Check if ANSI-style (header contains input/output/inout)
    if re.search(r"\b(input|output|inout)\b", port_header):
        cur_dir, cur_w, cur_t = None, 1, "logic"
        for item in split_top_level(port_header, ","):
            p, cur_dir, cur_w, cur_t = parse_port_item(
                item, cur_dir, cur_w, cur_t, constants, warnings, mod_name
            )
            if p:
                ports.append(p)
    else:
        # Non-ANSI Verilog-1995: port order from header, declarations in body
        order = [x.strip() for x in split_top_level(port_header, ",") if x.strip()]
        decl_map = {}
        for m in PORT_DECL_RE.finditer(body):
            direction = DIR_MAP[m.group(1)]
            rng = m.group(2)
            width = range_size(rng, constants) if rng else 1
            typ = f"logic[{width - 1}:0]" if width and width > 1 else "logic"
            for name_item in split_top_level(m.group(3), ","):
                nm = re.match(r"^\s*(\w+)(?:\s*\[\s*([^\]]+)\s*\])?", name_item)
                if nm:
                    pname = nm.group(1)
                    arr_rng = nm.group(2)
                    arr = range_size(arr_rng, constants) if arr_rng else None
                    decl_map[pname] = {
                        "name": pname,
                        "dir": direction,
                        "kind": f"rtl_{direction}",
                        "type": typ,
                        "width": width,
                        "array": arr,
                        "count": arr if arr else 1,
                        "clock": False,
                    }
        for pname in order:
            if pname in decl_map:
                ports.append(decl_map[pname])
            else:
                warnings.append(f"{mod_name}: port '{pname}' in header has no direction declaration")

    # Mark clocks from posedge/negedge or clock names
    edge_clks = set(re.findall(r"\b(?:posedge|negedge)\s+(\w+)", body))
    for p in ports:
        if p["dir"] == "in" and (
            p["name"] in edge_clks
            or p["name"].lower() in CLOCK_NAMES
            or p["name"].lower().endswith("_clk")
        ):
            p["clock"] = True
    return ports



def parse_assigns(body, known_nets):
    """Extract combinational `assign dst = rhs;` links between known nets/ports."""
    assigns = []
    seen = set()
    for m in re.finditer(r"\bassign\s+(\w+)\s*(?:\[[^\]]+\])?\s*=\s*([^;]+);", body):
        dst = m.group(1)
        rhs = m.group(2)
        if dst not in known_nets:
            continue
        srcs = []
        for tok in re.findall(r"\b([A-Za-z_]\w*)\b", rhs):
            if tok != dst and tok in known_nets and tok not in srcs:
                srcs.append(tok)
        if srcs:
            key = (dst, tuple(srcs))
            if key not in seen:
                seen.add(key)
                qcount = rhs.count("?")
                sel = rhs.split("?", 1)[0].strip() if qcount else None
                assigns.append({"dst": dst, "srcs": srcs, "mux": qcount > 0, "mux_n": (qcount + 1) if qcount else 0, "sel": sel})
    return assigns

def parse_signals(body, constants, port_names):
    signals = []
    seen = set(port_names)
    for m in SIGNAL_DECL_RE.finditer(body):
        kind = m.group(1)
        rng = m.group(2)
        width = range_size(rng, constants) if rng else 1
        typ = f"{kind}[{width - 1}:0]" if width and width > 1 else kind
        for item in split_top_level(m.group(3), ","):
            item = item.split("=", 1)[0].strip()
            nm = re.match(r"^(\w+)(?:\s*\[\s*([^\]]+)\s*\])?", item)
            if not nm:
                continue
            sname = nm.group(1)
            if sname in seen:
                continue
            seen.add(sname)
            arr_rng = nm.group(2)
            arr = range_size(arr_rng, constants) if arr_rng else None
            signals.append({
                "name": sname,
                "kind": kind,
                "type": typ,
                "width": width,
                "array": arr,
            })
    return signals


def parse_instances_and_bindings(body, mod_name, all_modules, parent_nets, warnings):
    other_mods = [m for m in all_modules if m != mod_name]
    if not other_mods:
        return [], []
    alt = "|".join(sorted(map(re.escape, other_mods), key=len, reverse=True))
    inst_re = re.compile(
        rf"(?:^|(?<=[;}}]))\s*({alt})\s*(?:#\s*\((?:[^()]|\([^()]*\))*\)\s*)?(\w+)\s*\(",
        flags=re.M,
    )
    instances = []
    bindings = []
    for m in inst_re.finditer(body):
        mtype = m.group(1)
        iname = m.group(2)
        open_idx = m.end() - 1
        close_idx = balanced(body, open_idx, "(", ")")
        if close_idx == -1:
            continue
        conn_text = body[open_idx + 1:close_idx].strip()
        instances.append({"name": iname, "type": mtype})
        child_ports = [p["name"] for p in all_modules[mtype]["ports"]]
        child_port_set = set(child_ports)

        if not conn_text:
            continue
        items = split_top_level(conn_text, ",")
        bound_ports = set()
        pos_idx = 0
        has_wildcard = False
        for item in items:
            s = item.strip()
            if not s:
                continue
            if s == ".*":
                has_wildcard = True
                continue
            # Named binding: .port(net) or .port() or implicit .port
            nm = re.match(r"^\.\s*(\w+)\s*(?:\((.*)\))?$", s, flags=re.S)
            if nm:
                pname = nm.group(1)
                expr = nm.group(2)
                if pname not in child_port_set:
                    warnings.append(f"{mod_name}: {iname}.{pname} is not a port of {mtype}")
                    continue
                if expr is None:
                    # SystemVerilog implicit .name
                    net = pname
                else:
                    expr = expr.strip()
                    if not expr:
                        # Explicitly unconnected .port()
                        continue
                    net_m = re.match(r"^(\w+)(?:\s*\[[^\]]+\])?$", expr)
                    if not net_m:
                        warnings.append(f"{mod_name}: complex expression '{expr}' bound to {iname}.{pname}")
                        continue
                    net = net_m.group(1)
                bound_ports.add(pname)
                bindings.append({"inst": iname, "port": pname, "net": net})
            else:
                # Positional binding
                if pos_idx >= len(child_ports):
                    warnings.append(f"{mod_name}: extra positional arg '{s}' on {iname} ({mtype})")
                    continue
                pname = child_ports[pos_idx]
                pos_idx += 1
                net_m = re.match(r"^(\w+)(?:\s*\[[^\]]+\])?$", s)
                if not net_m:
                    warnings.append(f"{mod_name}: complex expression '{s}' bound to {iname}.{pname}")
                    continue
                bound_ports.add(pname)
                bindings.append({"inst": iname, "port": pname, "net": net_m.group(1)})
        if has_wildcard:
            for pname in child_ports:
                if pname not in bound_ports and pname in parent_nets:
                    bindings.append({"inst": iname, "port": pname, "net": pname})
    return instances, bindings


def parse_sources(paths):
    files = collect_files(paths)
    raw_modules = {}
    global_consts = {}
    defines = {}
    for f in files:
        text = preprocess_verilog(strip_comments(f.read_text(encoding="utf-8", errors="replace")), defines)
        global_consts.update(parse_params(text, global_consts))
        raw_modules.update(extract_modules(text, str(f)))

    warnings = []
    modules = {}
    for name, info in raw_modules.items():
        consts = parse_params(info["param_text"] + "\n" + info["body"], global_consts)
        ports = parse_ports(info["port_header"], info["body"], consts, warnings, name)
        port_names = {p["name"] for p in ports}
        signals = parse_signals(info["body"], consts, port_names)
        modules[name] = {
            "file": info["file"],
            "ports": ports,
            "signals": signals,
            "instances": [],
            "bindings": [],
        }

    for name, info in raw_modules.items():
        parent_nets = {p["name"] for p in modules[name]["ports"]} | {s["name"] for s in modules[name]["signals"]}
        insts, binds = parse_instances_and_bindings(info["body"], name, modules, parent_nets, warnings)
        modules[name]["instances"] = insts
        modules[name]["bindings"] = binds
        modules[name]["assigns"] = parse_assigns(info["body"], parent_nets)
        for b in binds:
            if b["net"] not in parent_nets:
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
