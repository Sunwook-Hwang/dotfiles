#!/usr/bin/env python3
"""Parse Verilog / SystemVerilog RTL sources into modules, ports, signals, instances and bindings.

Usage: parse_rtl.py <file-or-dir> [...] [-o model.json]

Text-based extraction (not a full SV parser). Handles ANSI and Verilog-1995 port lists, package
imports, typedef/struct/enum and interface ports, multi-dimensional ranges, parameters, $clog2/$bits,
named/positional/implicit (.name, .*) bindings and instances whose module source is missing.
Whatever it cannot resolve is reported in "warnings", never dropped silently.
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
DIR_MAP = {"input": "in", "output": "out", "inout": "inout", "ref": "inout"}
BUILTIN_WIDTH = {"byte": 8, "shortint": 16, "int": 32, "integer": 32, "longint": 64, "time": 64,
                 "logic": 1, "reg": 1, "bit": 1, "wire": 1, "tri": 1, "uwire": 1, "wand": 1, "wor": 1,
                 "tri0": 1, "tri1": 1, "supply0": 1, "supply1": 1}
MODIFIERS = {"var", "signed", "unsigned", "const", "static", "automatic"}
GATES = {"and", "or", "not", "nand", "nor", "xor", "xnor", "buf", "bufif0", "bufif1", "notif0", "notif1",
         "pullup", "pulldown", "tran", "nmos", "pmos", "cmos"}
KEYWORDS = set(BUILTIN_WIDTH) | MODIFIERS | {
    "module", "endmodule", "interface", "endinterface", "package", "endpackage", "program", "endprogram",
    "input", "output", "inout", "ref", "parameter", "localparam", "defparam", "specparam", "assign", "deassign",
    "always", "always_ff", "always_comb", "always_latch", "initial", "final", "begin", "end", "fork", "join",
    "if", "else", "for", "foreach", "while", "do", "repeat", "forever", "case", "casez", "casex", "endcase",
    "default", "return", "break", "continue", "generate", "endgenerate", "genvar", "function", "endfunction",
    "task", "endtask", "typedef", "enum", "struct", "union", "packed", "import", "export", "extern", "virtual",
    "class", "endclass", "extends", "new", "modport", "clocking", "endclocking", "property", "endproperty",
    "sequence", "endsequence", "assert", "assume", "cover", "covergroup", "endgroup", "restrict", "disable",
    "unique", "unique0", "priority", "posedge", "negedge", "or", "wait", "bind", "alias", "force", "release",
    "real", "shortreal", "realtime", "string", "event", "chandle", "void", "type", "inside", "with", "specify", "endspecify"}
LEFT_MODPORT_RE = re.compile(r"^(s|slv|slave|sub|subordinate|sink|target|tgt|consumer|rx|in|i)$|_(s|slv|slave|sink|target|in)$", re.I)
OUTPUT_NAME_RE = re.compile(r"^(q|z|zn|y|o|out|dout|rdata|rd|douta|doutb|qa|qb|locked)$|(_o|_out|_q|_no)$|^(o_|out_|dout|q)", re.I)
DIM = r"\[(?:[^\[\]]|\[[^\[\]]*\])*\]"
DIMS = rf"(?:\s*{DIM})*"
MODULE_RE = re.compile(r"\bmodule\s+(?:automatic\s+|static\s+)?(\w+)")
NET_REF_RE = re.compile(rf"^(\w+)((?:\s*{DIM}|\s*\.\s*\w+)*)$")
CONST_RE = re.compile(r"^(?:\d*\s*'\s*[sS]?[dDhHbBoO]?\s*[0-9a-fA-FxXzZ?_]+|\d[\d_]*|'[01xzXZ])$")


class Scope:
    """Constants and type widths visible while reading one module."""

    def __init__(self, constants=None, types=None):
        self.constants = dict(constants or {})
        self.types = dict(types or {})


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


def eval_expr(expr, scope):
    """Evaluate constant integer expressions such as DATA_W-1, 8'd16, $clog2(DEPTH), N > 1 ? N : 1."""
    if not expr or not expr.strip():
        return None
    s = re.sub(r"\b\w+::", "", expr.strip())
    s = re.sub(r"\d*\s*'\s*[sS]?([dDhHbBoO])\s*([0-9a-fA-F_]+)",
               lambda m: str(int(m.group(2).replace("_", ""), {"d": 10, "h": 16, "b": 2, "o": 8}[m.group(1).lower()]))
               if re.fullmatch({"d": r"[\d_]+", "h": r"[\da-fA-F_]+", "b": r"[01_]+", "o": r"[0-7_]+"}[m.group(1).lower()], m.group(2))
               else "None", s)
    s = re.sub(r"'([01])\b", r"\1", s)
    s = re.sub(r"\b(?:int|integer|unsigned|signed)\s*'\s*(?=\()", "", s)
    q = find_top(s, "?")
    if q != -1:
        c = find_top(s, ":", q)
        cond = eval_expr(s[:q], scope)
        if c == -1 or cond is None:
            return None
        return eval_expr(s[q + 1:c] if cond else s[c + 1:], scope)
    s = s.replace("$", "sys_").replace("&&", " and ").replace("||", " or ")
    s = re.sub(r"!(?!=)", " not ", s)
    try:
        node = ast.parse(" ".join(s.split()), mode="eval").body
    except (SyntaxError, ValueError):
        return None
    return eval_node(node, scope)


def eval_node(node, scope):
    ev = lambda n: eval_node(n, scope)
    if isinstance(node, ast.Constant) and isinstance(node.value, int):
        return int(node.value)
    if isinstance(node, ast.Name):
        return scope.constants.get(node.id)
    if isinstance(node, ast.UnaryOp):
        v = ev(node.operand)
        if v is None:
            return None
        return -v if isinstance(node.op, ast.USub) else int(not v) if isinstance(node.op, ast.Not) else v if isinstance(node.op, ast.UAdd) else None
    if isinstance(node, ast.BoolOp):
        vals = [ev(v) for v in node.values]
        if None in vals:
            return None
        return int(all(vals) if isinstance(node.op, ast.And) else any(vals))
    if isinstance(node, ast.Compare) and len(node.ops) == 1:
        l, r = ev(node.left), ev(node.comparators[0])
        if l is None or r is None:
            return None
        ops = {ast.Eq: l == r, ast.NotEq: l != r, ast.Lt: l < r, ast.LtE: l <= r, ast.Gt: l > r, ast.GtE: l >= r}
        return int(ops[type(node.ops[0])]) if type(node.ops[0]) in ops else None
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and len(node.args) == 1:
        if node.func.id == "sys_clog2":
            v = ev(node.args[0])
            return None if v is None or v < 0 else max(0, (v - 1).bit_length()) if v else 0
        if node.func.id == "sys_bits" and isinstance(node.args[0], ast.Name):
            return scope.types.get(node.args[0].id, BUILTIN_WIDTH.get(node.args[0].id))
        return None
    if isinstance(node, ast.BinOp):
        l, r = ev(node.left), ev(node.right)
        if l is None or r is None:
            return None
        op = type(node.op)
        if op in (ast.Div, ast.FloorDiv, ast.Mod):
            return None if r == 0 else l % r if op is ast.Mod else l // r
        if op in (ast.LShift, ast.RShift, ast.Pow) and not 0 <= r <= 64:
            return None
        ops = {ast.Add: lambda: l + r, ast.Sub: lambda: l - r, ast.Mult: lambda: l * r, ast.Pow: lambda: l ** r,
               ast.LShift: lambda: l << r, ast.RShift: lambda: l >> r, ast.BitAnd: lambda: l & r, ast.BitOr: lambda: l | r}
        return ops[op]() if op in ops else None
    return None


def find_top(text, char, start=0):
    """Index of char outside brackets; for ':' skip the ones owned by nested '?'."""
    depth = nested = 0
    for i in range(start + (1 if start else 0), len(text)):
        ch = text[i]
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        elif depth == 0:
            if ch == char and not nested and text[i:i + 2] != "::" and text[i - 1:i + 1] != "::":
                return i
            if char == ":" and ch == "?":
                nested += 1
            elif char == ":" and ch == ":" and nested:
                nested -= 1
    return -1


def range_size(range_text, scope):
    """Size of MSB:LSB or N, or None when it cannot be evaluated."""
    colon = -1
    # The range colon is the last top-level one; earlier ones belong to ?:
    depth = 0
    for i, ch in enumerate(range_text):
        depth += (ch in "([{") - (ch in ")]}")
        if ch == ":" and depth == 0 and range_text[i:i + 2] != "::" and range_text[i - 1:i + 1] != "::":
            colon = i
    if colon != -1:
        hi, lo = eval_expr(range_text[:colon], scope), eval_expr(range_text[colon + 1:], scope)
        return None if hi is None or lo is None else abs(hi - lo) + 1
    val = eval_expr(range_text, scope)
    return val if val and val > 0 else None


def dims_size(dims_text, scope):
    """Product of all [..] ranges, or None when one is unknown."""
    total = 1
    for dim in re.findall(DIM, dims_text or ""):
        size = range_size(dim[1:-1], scope)
        if size is None:
            return None
        total *= size
    return total


def type_width(type_text, scope):
    """(width, display type) of e.g. 'logic signed [7:0]', 'pkg::req_t', 'state_e [3:0]', ''."""
    dims = "".join(re.findall(DIM, type_text))
    words = [w for w in re.sub(DIM, " ", type_text).split() if w not in MODIFIERS]
    base = words[-1].split("::")[-1] if words else "logic"
    unit = BUILTIN_WIDTH.get(base, scope.types.get(base))
    size = dims_size(dims, scope)
    width = None if unit is None or size is None else unit * size
    if base in BUILTIN_WIDTH:
        shown = "logic" if BUILTIN_WIDTH[base] == 1 else base
        return width, (f"{shown}[{width - 1}:0]" if width and width > 1 and shown == "logic" else shown)
    return width, base


def parse_typedefs(text, scope):
    """Record the widths of typedef names (enum, struct, union, alias)."""
    for m in re.finditer(r"\btypedef\s+", text):
        rest = text[m.end():]
        brace = re.match(r"(enum|struct|union)\b([^{;]*)\{", rest)
        if brace:
            close = balanced(rest, brace.end() - 1, "{", "}")
            if close == -1:
                continue
            tail = re.match(rf"({DIMS})\s*(\w+)", rest[close + 1:])
            if not tail:
                continue
            if brace.group(1) == "enum":
                width = type_width(brace.group(2), scope)[0] if brace.group(2).strip() else 32
            else:
                widths = []
                for field in rest[brace.end():close].split(";"):
                    names = split_top_level(field)
                    fm = re.match(rf"^(.*?)(\w+)({DIMS})\s*$", names[0].strip(), flags=re.S) if field.strip() else None
                    if fm:
                        w, n = type_width(fm.group(1), scope)[0], dims_size(fm.group(3), scope)
                        widths += [None if w is None or n is None else w * n] * len(names)
                width = None if None in widths else (max(widths, default=0) if brace.group(1) == "union" else sum(widths))
            size = dims_size(tail.group(1), scope)
            scope.types[tail.group(2)] = None if width is None or size is None else width * size
        else:
            alias = re.match(rf"([^;{{}}]*?)(\w+)({DIMS})\s*;", rest)
            if alias:
                scope.types[alias.group(2)] = type_width(alias.group(1), scope)[0]


def parse_param_list(text, scope):
    """`parameter int A = 1, B = A*2, type T = logic [3:0]` -> scope entries."""
    for item in split_top_level(text):
        name, eq, value = item.partition("=")
        words = re.sub(DIM, " ", name).split()
        if not eq or not words:
            continue
        if "type" in words[:-1]:
            scope.types[words[-1]] = type_width(value, scope)[0]
            continue
        v = eval_expr(value, scope)
        if v is not None:
            scope.constants[words[-1]] = v


def parse_params(text, scope):
    for m in re.finditer(r"\b(?:parameter|localparam)\b([^;]*);", text):
        parse_param_list(m.group(1), scope)


def extract_modules(text, file_path):
    """Split text into modules and the text outside them."""
    found, outside, pos = {}, [], 0
    while True:
        m = MODULE_RE.search(text, pos)
        end = re.compile(r"\bendmodule\b").search(text, m.end()) if m else None
        if not end:
            outside.append(text[pos:])
            return found, "\n".join(outside)
        outside.append(text[pos:m.start()])
        cursor = m.end()
        imports = re.compile(r"(?:\s*import\s+[^;]+;)*").match(text, cursor)
        cursor = imports.end()
        param_text = port_header = ""
        ws = re.compile(r"\s*#\s*\(").match(text, cursor)
        if ws:
            close = balanced(text, ws.end() - 1, "(", ")")
            if close != -1:
                param_text = text[ws.end():close]
                cursor = close + 1
        ws = re.compile(r"\s*\(").match(text, cursor)
        if ws:
            close = balanced(text, ws.end() - 1, "(", ")")
            if close != -1:
                port_header = text[ws.end():close]
                cursor = close + 1
        semi = text.find(";", cursor)
        body_start = semi + 1 if semi != -1 and semi < end.start() else cursor
        found[m.group(1)] = {"file": file_path, "param_text": param_text, "port_header": port_header,
                             "body": text[body_start:end.start()]}
        pos = end.end()


def make_port(name, direction, width, typ, unpacked, scope, warnings, owner):
    array, count = None, 1
    if unpacked and unpacked.strip():
        array = dims_size(unpacked, scope)
        if array is None:
            warnings.append(f"{owner}.{name}: array range '{unpacked.strip()}' unknown, counted as 1")
        else:
            count = array
    if width is None:
        warnings.append(f"{owner}.{name}: width of '{typ}' unknown")
    return {"name": name, "dir": direction, "kind": f"rtl_{direction}", "type": typ, "width": width,
            "array": array, "count": count, "clock": False}


def parse_ports(port_header, body, scope, warnings, owner, interfaces):
    ports = []
    ansi = re.search(r"\b(input|output|inout|ref)\b", port_header) or any(
        re.match(r"^\s*\w+\s*(\.\s*\w+)?\s+\w+", item) for item in split_top_level(port_header))
    if ansi:
        direction, width, typ = None, 1, "logic"
        for item in split_top_level(port_header):
            item = re.sub(r"\(\*.*?\*\)", "", item, flags=re.S)
            decl = item[:find_top(item, "=")] if find_top(item, "=") != -1 else item
            m = re.match(rf"^\s*(?:(input|output|inout|ref)\b)?(.*?)(\w+)({DIMS})\s*$", decl, flags=re.S)
            if not m:
                if item.strip():
                    warnings.append(f"{owner}: port '{' '.join(item.split())}' not understood")
                continue
            keyword, type_text, name, unpacked = m.groups()
            type_text = type_text.strip()
            iface = re.match(r"^(\w+)\s*(?:\.\s*(\w+))?$", type_text)
            if not keyword and iface and (iface.group(2) or iface.group(1) in interfaces | {"interface"}):
                port = make_port(name, "inout", 1, type_text.replace(" ", ""), unpacked, scope, warnings, owner)
                port["kind"] = "rtl_interface"
                if iface.group(2) and LEFT_MODPORT_RE.search(iface.group(2)):
                    port["side"] = "left"
                ports.append(port)
                direction = None
                continue
            if keyword:
                direction = DIR_MAP[keyword]
            if keyword or type_text:
                width, typ = type_width(type_text, scope)
            if direction is None:
                warnings.append(f"{owner}: port '{' '.join(item.split())}' has no direction")
                continue
            ports.append(make_port(name, direction, width, typ, unpacked, scope, warnings, owner))
    else:
        # Verilog-1995: order from the header, declarations in the body
        declared = {}
        for m in re.finditer(r"\b(input|output|inout)\b([^;)]*);", body):
            items = split_top_level(m.group(2))
            first = re.match(rf"^(.*?)(\w+)({DIMS})\s*$", items[0], flags=re.S) if items else None
            if not first:
                continue
            width, typ = type_width(first.group(1), scope)
            for item in [first.group(2) + first.group(3)] + items[1:]:
                nm = re.match(rf"^\s*(\w+)({DIMS})", item)
                if nm:
                    declared[nm.group(1)] = make_port(nm.group(1), DIR_MAP[m.group(1)], width, typ, nm.group(2),
                                                      scope, warnings, owner)
        for name in (x.strip() for x in split_top_level(port_header)):
            if name in declared:
                ports.append(declared[name])
            elif name:
                warnings.append(f"{owner}: port '{name}' in header has no direction declaration")

    edge_clks = set(re.findall(r"\b(?:posedge|negedge)\s+(\w+)", body))
    for p in ports:
        low = p["name"].lower()
        if p["dir"] == "in" and not re.search(r"rst|reset", low) and (
                p["name"] in edge_clks or low in CLOCK_NAMES or low.endswith(("_clk", "clk_i"))):
            p["clock"] = True
    return ports


def parse_assigns(body, known_nets):
    """Extract combinational `assign dst = rhs;` links between known nets/ports."""
    assigns, seen = [], set()
    for m in re.finditer(rf"\bassign\s+(\w+){DIMS}\s*=\s*([^;]+);", body):
        dst, rhs = m.groups()
        if dst not in known_nets:
            continue
        qcount = rhs.count("?")
        # Selectors are not data sources
        data = re.sub(r"[^?:]*\?", " ", re.sub(DIM, "", rhs)) if qcount else rhs
        srcs = []
        for tok in re.findall(r"(?<![\w.'$])([A-Za-z_]\w*)\b", data):
            if tok != dst and tok in known_nets and tok not in srcs:
                srcs.append(tok)
        key = (dst, tuple(srcs))
        if srcs and key not in seen:
            seen.add(key)
            assigns.append({"dst": dst, "srcs": srcs, "plain": bool(NET_REF_RE.match(rhs.strip())), "mux": qcount > 0, "mux_n": qcount + 1 if qcount else 0,
                            "sel": rhs.split("?", 1)[0].strip() if qcount else None})
    return assigns


def parse_signals(body, scope, port_names):
    signals, seen = [], set(port_names)
    decl = re.compile(rf"(?:^|(?<=[;{{}}])|\bbegin(?:\s*:\s*\w+)?)\s*((?:\w+::)?\w+)((?:\s+(?:signed|unsigned|logic|reg|bit))*{DIMS})\s*"
                      rf"(?<![\w])(\w+{DIMS}\s*(?:=[^;]*|,[^;()]*)?);", flags=re.M)
    for m in decl.finditer(body):
        kind = m.group(1).split("::")[-1]
        if kind == "var":
            kind = "logic"
        if kind in KEYWORDS and kind not in BUILTIN_WIDTH:
            continue
        width, typ = type_width(m.group(1) + " " + m.group(2), scope)
        for item in split_top_level(m.group(3)):
            nm = re.match(rf"^\s*(\w+)({DIMS})", item)
            if nm and nm.group(1) not in seen and nm.group(1) not in KEYWORDS:
                seen.add(nm.group(1))
                signals.append({"name": nm.group(1), "kind": kind if kind in BUILTIN_WIDTH else "logic", "type": typ,
                                "width": width, "array": dims_size(nm.group(2), scope) if nm.group(2).strip() else None})
    return signals


def blank_procedural(body):
    """Blank function/task/class/covergroup bodies, which hold no instances."""
    for kw in ("function", "task", "class", "covergroup", "property", "sequence", "specify", "clocking"):
        end = "endgroup" if kw == "covergroup" else "end" + kw
        body = re.sub(rf"\b{kw}\b.*?\b{end}\b", lambda m: re.sub(r"[^\n]", " ", m.group()), body, flags=re.S)
    return body


def loop_spans(body):
    """Text ranges of `for (...) begin ... end` blocks (generate loops hold instances)."""
    spans = []
    for m in re.finditer(r"\bfor\s*\(", body):
        close = balanced(body, m.end() - 1, "(", ")")
        begin = re.compile(r"\s*begin\b").match(body, close + 1) if close != -1 else None
        if not begin:
            semi = body.find(";", close + 1)
            spans.append((m.start(), len(body) if semi == -1 else semi))
            continue
        depth = 1
        for tok in re.compile(r"\b(begin|end)\b").finditer(body, begin.end()):
            depth += 1 if tok.group() == "begin" else -1
            if depth == 0:
                spans.append((m.start(), tok.end()))
                break
    return spans


def find_instances(body):
    """Yield (type, name, array dims, connection text, position) for every instantiation statement."""
    head = re.compile(r"(?:^|(?<=[;)])|\bbegin\b(?:\s*:\s*\w+)?|\belse\b|\bend\b(?:\s*:\s*\w+)?|\bgenerate\b)\s*(\w+)\s*(?=#|\w|\()", flags=re.M)
    name_re = re.compile(rf"\s*(\w+)\s*({DIMS})\s*\(")
    pos = 0
    while True:
        m = head.search(body, pos)
        if not m:
            return
        pos = m.end(1)
        mtype = m.group(1)
        if mtype in GATES and re.compile(r"\s*(#\s*\S+\s*)?(\w+\s*)?\(").match(body, pos):
            yield mtype, None, "", "", m.start(1)
            continue
        if mtype in KEYWORDS or mtype[0].isdigit():
            continue
        cursor = m.end(1)
        param = re.compile(r"\s*#\s*\(").match(body, cursor)
        if param:
            close = balanced(body, param.end() - 1, "(", ")")
            if close == -1:
                continue
            cursor = close + 1
        while True:
            nm = name_re.match(body, cursor)
            if not nm or nm.group(1) in KEYWORDS:
                break
            close = balanced(body, nm.end() - 1, "(", ")")
            if close == -1:
                break
            after = re.compile(r"\s*([;,])").match(body, close + 1)
            if not after:
                break
            yield mtype, nm.group(1), nm.group(2), body[nm.end():close], m.start(1)
            pos = cursor = after.end() - (after.group(1) == ";")
            if after.group(1) == ";":
                break


def parse_connections(conn_text):
    """[(port name or position, expression or None)], plus whether .* was used."""
    named, wildcard = [], False
    for i, item in enumerate(split_top_level(conn_text)):
        s = re.sub(r"\(\*.*?\*\)", "", item, flags=re.S).strip()
        if s == ".*":
            wildcard = True
            continue
        nm = re.match(r"^\.\s*(\w+)\s*(?:\((.*)\))?$", s, flags=re.S)
        if nm:
            named.append((nm.group(1), nm.group(1) if nm.group(2) is None else " ".join(nm.group(2).split())))
        elif s:
            named.append((i, " ".join(s.split())))
    return named, wildcard


def blackbox_ports(raw_instances, nets, drives):
    """Guess the ports of a module without source from how its instances are connected."""
    ports = {}
    for owner, inst in raw_instances:
        for pname, expr in inst["conns"]:
            pname = f"port{pname}" if isinstance(pname, int) else pname
            ref = NET_REF_RE.match(expr or "")
            net = nets[owner].get(ref.group(1)) if ref else None
            whole = ref and not ref.group(2)
            if ref and ref.group(1) in drives[owner]:
                direction = "in"
            elif (net and net["dir"] == "out") or OUTPUT_NAME_RE.search(pname):
                direction = "out"
            else:
                direction = "in"
            width = net["width"] if net and whole else None
            port = ports.setdefault(pname, {"name": pname, "dir": direction, "kind": f"rtl_{direction}", "type": "unknown",
                                            "width": width, "array": None, "count": 1, "clock": False})
            if width != port["width"]:
                port["width"] = None  # instances use different widths
            port["clock"] = port["clock"] or (direction == "in" and bool(re.search(r"^(\w*_)?cl?ks?(_i)?$|clock", pname, re.I)))
    return list(ports.values())


def parse_sources(paths):
    files = collect_files(paths)
    raw_modules, warnings, defines = {}, [], {}
    outside = []
    for f in files:
        text = preprocess_verilog(strip_comments(f.read_text(encoding="utf-8", errors="replace")), defines)
        found, rest = extract_modules(text, str(f))
        for name in found:
            if name in raw_modules:
                warnings.append(f"{name}: defined in both {raw_modules[name]['file']} and {f}, using the latter")
        raw_modules.update(found)
        outside.append(rest)
    shared_text = "\n".join(outside)
    interfaces = set(re.findall(r"\binterface\s+(?:automatic\s+|static\s+)?(\w+)", shared_text))
    package_text = re.sub(r"\binterface\b.*?\bendinterface\b", "", shared_text, flags=re.S)
    shared = Scope()
    for _ in range(3):  # packages may use names from packages read later
        parse_params(package_text, shared)
        parse_typedefs(package_text, shared)

    modules, bodies = {}, {}
    for name, info in raw_modules.items():
        scope = Scope(shared.constants, shared.types)
        parse_param_list(info["param_text"], scope)
        parse_typedefs(info["body"], scope)
        parse_params(info["body"], scope)
        parse_typedefs(info["body"], scope)
        ports = parse_ports(info["port_header"], info["body"], scope, warnings, name, interfaces)
        signals = parse_signals(info["body"], scope, {p["name"] for p in ports})
        modules[name] = {"file": info["file"], "ports": ports, "signals": signals, "instances": [], "bindings": []}
        bodies[name] = blank_procedural(info["body"])

    raw_instances = {name: [] for name in raw_modules}
    nets = {name: {p["name"]: {"dir": p["dir"], "width": p["width"]} for p in m["ports"]} for name, m in modules.items()}
    for name, module in modules.items():
        for s in module["signals"]:
            nets[name][s["name"]] = {"dir": None, "width": s["width"]}
        spans = loop_spans(bodies[name])
        seen, gates = set(), 0
        for mtype, iname, dims, conn_text, at in find_instances(bodies[name]):
            if iname is None:
                gates += 1
                continue
            if mtype in interfaces:
                nets[name][iname] = {"dir": None, "width": 1}
                module["signals"].append({"name": iname, "kind": "interface", "type": mtype, "width": 1, "array": None})
                continue
            if iname in seen:
                warnings.append(f"{name}: instance {iname} appears more than once (generate branches), only the first is drawn")
                continue
            seen.add(iname)
            if dims.strip():
                warnings.append(f"{name}: instance array {iname}{dims.strip()} is drawn as one block")
            elif any(lo <= at < hi for lo, hi in spans):
                warnings.append(f"{name}: {iname} ({mtype}) is inside a generate loop and is drawn as one block")
            conns, wildcard = parse_connections(conn_text)
            raw_instances[name].append({"name": iname, "type": mtype, "conns": conns, "wildcard": wildcard})
        if gates:
            warnings.append(f"{name}: {gates} gate primitive(s) not drawn")

    # Nets with a known driver decide the direction of pins on modules without source
    drives = {name: {p["name"] for p in m["ports"] if p["dir"] == "in"} for name, m in modules.items()}
    missing = {}
    for name, insts in raw_instances.items():
        drives[name] |= set(re.findall(rf"\bassign\s+(\w+)", bodies[name])) | set(re.findall(rf"(\w+){DIMS}\s*<=", bodies[name]))
        for inst in insts:
            if inst["type"] not in modules:
                missing.setdefault(inst["type"], []).append((name, inst))
                continue
            outs = {p["name"] for p in modules[inst["type"]]["ports"] if p["dir"] == "out"}
            order = [p["name"] for p in modules[inst["type"]]["ports"]]
            for pname, expr in inst["conns"]:
                pname = order[pname] if isinstance(pname, int) and pname < len(order) else pname
                ref = NET_REF_RE.match(expr or "")
                if pname in outs and ref:
                    drives[name].add(ref.group(1))
    for mtype, users in missing.items():
        modules[mtype] = {"file": None, "ports": blackbox_ports(users, nets, drives), "signals": [], "instances": [],
                          "bindings": [], "assigns": [], "blackbox": True}
        warnings.append(f"{mtype}: no source found, ports taken from its connections and directions guessed")

    for name, insts in raw_instances.items():
        module = modules[name]
        for inst in insts:
            iname, mtype = inst["name"], inst["type"]
            module["instances"].append({"name": iname, "type": mtype})
            order = [p["name"] for p in modules[mtype]["ports"]]
            bound = set()
            for pname, expr in inst["conns"]:
                if isinstance(pname, int):
                    if modules[mtype].get("blackbox"):
                        pname = f"port{pname}"
                    elif pname >= len(order):
                        warnings.append(f"{name}: extra positional arg '{expr}' on {iname} ({mtype})")
                        continue
                    else:
                        pname = order[pname]
                elif pname not in order:
                    warnings.append(f"{name}: {iname}.{pname} is not a port of {mtype}")
                    continue
                bound.add(pname)
                if not expr:
                    continue  # explicitly unconnected
                binding = {"inst": iname, "port": pname, "net": expr}
                ref = NET_REF_RE.match(expr)
                if CONST_RE.match(expr) or not ref:
                    binding["expr"] = True  # shown verbatim at the pin
                else:
                    binding["net"] = ref.group(1)
                    if ref.group(1) not in nets[name]:
                        warnings.append(f"{name}: {iname}.{pname} bound to unknown net '{ref.group(1)}'")
                module["bindings"].append(binding)
            if inst["wildcard"]:
                if modules[mtype].get("blackbox"):
                    warnings.append(f"{name}: {iname} uses .* on {mtype}, which has no source; its implicit pins are missing")
                for pname in order:
                    if pname not in bound and pname in nets[name]:
                        module["bindings"].append({"inst": iname, "port": pname, "net": pname})
        module["assigns"] = parse_assigns(bodies[name], set(nets[name]))

    instantiated = {i["type"] for m in modules.values() for i in m["instances"]}
    return {"modules": modules, "roots": sorted(set(modules) - instantiated), "warnings": warnings}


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
