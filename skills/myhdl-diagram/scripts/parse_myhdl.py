#!/usr/bin/env python3
"""Parse MyHDL Python sources into modules, ports, signals, instances and port bindings.

Usage: parse_myhdl.py <file-or-dir> [...] [-o model.json]

Uses Python's ast module to inspect @block functions (and functions returning instances()),
local Signal/ResetSignal/TristateSignal declarations, child @block instantiations
(positional and keyword bindings), and .next assignments to infer port directions.
Outputs the same JSON schema as parse_systemc.py.
"""

import argparse
import ast
import json
import sys
from pathlib import Path

SOURCE_SUFFIXES = {".py"}
CLOCK_NAMES = {"clk", "clock", "aclk", "hclk", "pclk", "sclk"}


def collect_files(paths):
    files = []
    for raw in paths:
        p = Path(raw)
        if p.is_dir():
            files += sorted(
                f for f in p.rglob("*")
                if f.suffix in SOURCE_SUFFIXES and f.is_file() and f.name != "__init__.py"
            )
        elif p.is_file():
            files.append(p)
        else:
            raise SystemExit(f"Not found: {raw}")
    return files


def eval_int(node, constants):
    """Evaluate a simple integer constant expression from AST, or return None."""
    if node is None:
        return None
    if isinstance(node, ast.Constant) and isinstance(node.value, int) and not isinstance(node.value, bool):
        return node.value
    if isinstance(node, ast.Name):
        return constants.get(node.id)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        v = eval_int(node.operand, constants)
        return -v if v is not None else None
    if isinstance(node, ast.BinOp):
        l = eval_int(node.left, constants)
        r = eval_int(node.right, constants)
        if l is None or r is None:
            return None
        if isinstance(node.op, ast.Add):
            return l + r
        if isinstance(node.op, ast.Sub):
            return l - r
        if isinstance(node.op, ast.Mult):
            return l * r
        if isinstance(node.op, ast.FloorDiv) and r != 0:
            return l // r
        if isinstance(node.op, ast.LShift):
            return l << r
        if isinstance(node.op, ast.Pow):
            return l ** r
    return None


def call_name(node):
    """Return the bare function/class name of an ast.Call, or None."""
    if not isinstance(node, ast.Call):
        return None
    func = node.func
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return func.attr
    return None


def decorator_names(func_def):
    names = set()
    for dec in func_def.decorator_list:
        if isinstance(dec, ast.Name):
            names.add(dec.id)
        elif isinstance(dec, ast.Attribute):
            names.add(dec.attr)
        elif isinstance(dec, ast.Call):
            n = call_name(dec)
            if n:
                names.add(n)
    return names


def is_block_func(func_def):
    decs = decorator_names(func_def)
    if "block" in decs:
        return True
    for node in ast.walk(func_def):
        if isinstance(node, ast.FunctionDef) and node is not func_def:
            sub_decs = decorator_names(node)
            if sub_decs & {"always", "always_seq", "always_comb", "instance"}:
                return True
        if isinstance(node, ast.Call) and call_name(node) == "instances":
            return True
    return False


def parse_signal_type(node, constants):
    """Inspect Signal(...) / ResetSignal(...) / TristateSignal(...) call -> (kind, type_str, width, is_tristate)."""
    cname = call_name(node)
    if cname == "ResetSignal":
        return "ResetSignal", "bool", 1, False
    if cname not in ("Signal", "TristateSignal"):
        return None
    tristate = cname == "TristateSignal"
    if not node.args:
        return cname, None, None, tristate
    arg = node.args[0]

    # Signal(bool(0)) or Signal(False) / Signal(True)
    if isinstance(arg, ast.Constant) and isinstance(arg.value, bool):
        return cname, "bool", 1, tristate
    if isinstance(arg, ast.Call) and call_name(arg) == "bool":
        return cname, "bool", 1, tristate

    # Signal(intbv(0)[8:]) or Signal(modbv(0)[DATA_W:])
    if isinstance(arg, ast.Subscript):
        base = call_name(arg.value)
        if base in ("intbv", "modbv"):
            sl = arg.slice
            if isinstance(sl, ast.Slice):
                hi = eval_int(sl.lower, constants)
                lo = eval_int(sl.upper, constants) if sl.upper is not None else 0
                if hi is not None and lo is not None and hi > lo:
                    w = hi - lo
                    return cname, f"{base}[{w}:0]", w, tristate
            return cname, base, None, tristate

    # Signal(intbv(0, min=0, max=256))
    if isinstance(arg, ast.Call) and call_name(arg) in ("intbv", "modbv"):
        base = call_name(arg)
        kw = {k.arg: k.value for k in arg.keywords if k.arg}
        lo = eval_int(kw.get("min"), constants)
        hi = eval_int(kw.get("max"), constants)
        if hi is not None:
            if lo is not None and lo < 0:
                span = max(abs(lo), hi)
                w = max(1, (span - 1).bit_length() + 1)
            else:
                w = max(1, (hi - 1).bit_length()) if hi > 1 else 1
            return cname, f"{base}[{w}:0]", w, tristate
        return cname, base, None, tristate

    if isinstance(arg, ast.Constant) and isinstance(arg.value, int):
        return cname, "int", 32, tristate

    return cname, None, None, tristate


def parse_signal_expr(node, constants):
    """Return (kind, type_str, width, array_count, tristate) for a signal or list-comprehension of signals."""
    sig = parse_signal_type(node, constants)
    if sig is not None:
        kind, typ, width, tristate = sig
        return kind, typ, width, None, tristate
    # [Signal(...) for _ in range(N)]
    if isinstance(node, ast.ListComp) and len(node.generators) == 1:
        sig = parse_signal_type(node.elt, constants)
        if sig is not None:
            gen = node.generators[0]
            arr = None
            if isinstance(gen.iter, ast.Call) and call_name(gen.iter) == "range" and gen.iter.args:
                arr = eval_int(gen.iter.args[0], constants)
            kind, typ, width, tristate = sig
            return kind, typ, width, arr, tristate
    return None


def unpack_signals(body):
    """Split `a, b = [Signal(...) for _ in range(2)]` and `a, b = Signal(...), Signal(...)` into one assignment per name."""
    for stmt in body:
        names = stmt.targets[0] if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 else None
        if isinstance(names, ast.Tuple) and all(isinstance(n, ast.Name) for n in names.elts):
            value = stmt.value
            values = value.elts if isinstance(value, (ast.Tuple, ast.List)) else [getattr(value, "elt", None)] * len(names.elts)
            if len(values) == len(names.elts) and all(call_name(v) in ("Signal", "ResetSignal", "TristateSignal") for v in values):
                for name, one in zip(names.elts, values):
                    yield ast.Assign(targets=[name], value=one)
                continue
        yield stmt


def root_name(node):
    """Extract the base variable name from x, x.next, x[i], x[i].next, x.val."""
    cur = node
    while isinstance(cur, (ast.Attribute, ast.Subscript)):
        cur = cur.value
    return cur.id if isinstance(cur, ast.Name) else None


def is_next_target(node):
    """True if assignment target writes .next (e.g. a.next = ... or a[i].next = ...)."""
    if isinstance(node, ast.Attribute) and node.attr == "next":
        return True
    if isinstance(node, ast.Subscript):
        return is_next_target(node.value)
    return False


def analyze_block_body(func_def, block_names, constants):
    """Extract local signals, child instances, bindings, driven/read/clock/tristate port sets."""
    params = [a.arg for a in func_def.args.args]
    param_set = set(params)
    # Parameter defaults: skip non-signal config parameters (int/str/bool defaults that aren't signals)
    defaults_map = {}
    if func_def.args.defaults:
        offset = len(params) - len(func_def.args.defaults)
        for idx, d in enumerate(func_def.args.defaults):
            defaults_map[params[offset + idx]] = d

    signals = []
    signal_info = {}
    instances = []
    bindings = []
    driven_local = set()
    read_local = set()
    clock_names = set()
    tristate_names = set()

    # Track local constants inside block
    local_consts = dict(constants)

    # Walk top-level statements for signals, local constants, and child instances
    inst_counter = {}

    def record_inst(inst_name, mod_type, call_node):
        instances.append({"name": inst_name, "type": mod_type, "_call": call_node})

    for stmt in unpack_signals(func_def.body):
        if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
            target = stmt.targets[0].id
            val = stmt.value
            cval = eval_int(val, local_consts)
            if cval is not None:
                local_consts[target] = cval
                continue
            sig = parse_signal_expr(val, local_consts)
            if sig is not None:
                kind, typ, width, arr, tristate = sig
                info = {
                    "name": target, "kind": kind, "type": typ,
                    "width": width, "array": arr, "_tristate": tristate,
                }
                signals.append(info)
                signal_info[target] = info
                if tristate:
                    tristate_names.add(target)
                continue
            # driver = dbg.driver() -> tristate inout
            if isinstance(val, ast.Call) and call_name(val) == "driver":
                base = root_name(val.func)
                if base:
                    tristate_names.add(base)
                continue
            cname = call_name(val)
            if cname in block_names and cname != func_def.name:
                record_inst(target, cname, val)
                continue
        # Handle bare list of instances in return [Counter(...), ...] or insts.append(Counter(...))
        if isinstance(stmt, ast.Return) and isinstance(stmt.value, (ast.List, ast.Tuple)):
            for elt in stmt.value.elts:
                cname = call_name(elt)
                if cname in block_names and cname != func_def.name:
                    idx = inst_counter.get(cname, 0)
                    inst_counter[cname] = idx + 1
                    record_inst(f"u_{cname.lower()}_{idx}", cname, elt)

    # Walk nested generator functions (@always, @always_seq, @always_comb, @instance)
    for node in func_def.body:
        if not isinstance(node, ast.FunctionDef):
            continue
        for dec in node.decorator_list:
            if isinstance(dec, ast.Call):
                dname = call_name(dec)
                if dname in ("always", "always_seq"):
                    if dec.args:
                        first = dec.args[0]
                        if isinstance(first, ast.Attribute) and first.attr in ("posedge", "negedge"):
                            r = root_name(first)
                            if r:
                                clock_names.add(r)
                                read_local.add(r)
                    for kw in dec.keywords:
                        if kw.arg == "reset":
                            r = root_name(kw.value)
                            if r:
                                read_local.add(r)
        for sub in ast.walk(node):
            if isinstance(sub, ast.Assign):
                for t in sub.targets:
                    if is_next_target(t):
                        r = root_name(t)
                        if r:
                            driven_local.add(r)
                    elif isinstance(t, ast.Attribute) and t.attr == "val":
                        r = root_name(t)
                        if r:
                            driven_local.add(r)
                for n in ast.walk(sub.value):
                    if isinstance(n, ast.Name) and n.id in param_set:
                        read_local.add(n.id)
            elif isinstance(sub, ast.AugAssign):
                if is_next_target(sub.target):
                    r = root_name(sub.target)
                    if r:
                        driven_local.add(r)
                        read_local.add(r)
            elif isinstance(sub, ast.Call) and call_name(sub) == "driver":
                r = root_name(sub.func)
                if r:
                    tristate_names.add(r)

    # Also detect .driver() assigned to a local and then driven via local.next
    driver_alias = {}
    for node in ast.walk(func_def):
        if (
            isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
            and isinstance(node.value, ast.Call)
            and call_name(node.value) == "driver"
        ):
            base = root_name(node.value.func)
            if base:
                driver_alias[node.targets[0].id] = base
                tristate_names.add(base)

    for alias, base in driver_alias.items():
        if alias in driven_local:
            driven_local.add(base)

    # Heuristic: parameters with default primitive constants that are never used as signals or passed to child blocks
    # are treated as config params, not hardware ports.
    port_params = []
    for p in params:
        if p in defaults_map and isinstance(defaults_map[p], ast.Constant) and not isinstance(defaults_map[p].value, bool):
            if p not in driven_local and p not in clock_names and p not in tristate_names:
                continue
        port_params.append(p)

    return {
        "params": port_params,
        "signals": signals,
        "signal_info": signal_info,
        "instances": instances,
        "driven_local": driven_local,
        "read_local": read_local,
        "clock_names": clock_names,
        "tristate_names": tristate_names,
        "local_consts": local_consts,
    }


def parse_sources(paths):
    files = collect_files(paths)
    trees = {}
    constants = {}
    raw_blocks = {}
    tb_signals = {}
    tb_calls = []

    for f in files:
        src = f.read_text(encoding="utf-8", errors="replace")
        tree = ast.parse(src, filename=str(f))
        trees[str(f)] = tree
        for node in tree.body:
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                v = eval_int(node.value, constants)
                if v is not None:
                    constants[node.targets[0].id] = v
            elif isinstance(node, ast.FunctionDef) and is_block_func(node):
                raw_blocks[node.name] = {"file": str(f), "node": node}

    block_names = set(raw_blocks.keys())
    warnings = []
    analyzed = {}
    for name, info in raw_blocks.items():
        analyzed[name] = analyze_block_body(info["node"], block_names, constants)

    # Scan non-block top-level functions (e.g., testbench) to pick up Signal widths for top ports
    for tree in trees.values():
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and node.name not in raw_blocks:
                local_sigs = {}
                for stmt in unpack_signals(node.body):
                    if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
                        sig = parse_signal_expr(stmt.value, constants)
                        if sig is not None:
                            local_sigs[stmt.targets[0].id] = sig
                        cname = call_name(stmt.value)
                        if cname in block_names:
                            tb_calls.append((cname, stmt.value, local_sigs))
                    elif isinstance(stmt, (ast.Expr, ast.Return)):
                        cname = call_name(stmt.value)
                        if cname in block_names:
                            tb_calls.append((cname, stmt.value, local_sigs))

    # Resolve bindings for every block's child instances
    bindings_by_mod = {name: [] for name in raw_blocks}
    for name, data in analyzed.items():
        for inst in data["instances"]:
            call = inst["_call"]
            child_params = analyzed[inst["type"]]["params"]
            # Positional arguments
            for i, arg in enumerate(call.args):
                if i >= len(child_params):
                    warnings.append(f"{name}: extra positional argument #{i + 1} on {inst['name']} ({inst['type']})")
                    continue
                net = root_name(arg)
                if net is None:
                    warnings.append(f"{name}: complex expression bound to {inst['name']}.{child_params[i]}")
                    continue
                bindings_by_mod[name].append({"inst": inst["name"], "port": child_params[i], "net": net})
            # Keyword arguments
            for kw in call.keywords:
                if kw.arg is None:
                    warnings.append(f"{name}: **kwargs binding on {inst['name']} cannot be statically resolved")
                    continue
                if kw.arg not in child_params:
                    warnings.append(f"{name}: {inst['name']}.{kw.arg} is not a port of {inst['type']}")
                    continue
                net = root_name(kw.value)
                if net is None:
                    warnings.append(f"{name}: complex expression bound to {inst['name']}.{kw.arg}")
                    continue
                bindings_by_mod[name].append({"inst": inst["name"], "port": kw.arg, "net": net})

    # Infer port directions & clocks iteratively (bottom-up through hierarchy)
    port_dir = {name: {} for name in raw_blocks}
    port_clock = {name: {} for name in raw_blocks}
    for name, data in analyzed.items():
        for p in data["params"]:
            is_clk = p in data["clock_names"] or p.lower() in CLOCK_NAMES or p.lower().endswith("_clk")
            port_clock[name][p] = is_clk
            if p in data["tristate_names"]:
                port_dir[name][p] = "inout"
            elif p in data["driven_local"]:
                port_dir[name][p] = "out"
            else:
                port_dir[name][p] = "in"

    for _ in range(len(raw_blocks) + 2):
        changed = False
        for name, data in analyzed.items():
            inst_types = {i["name"]: i["type"] for i in data["instances"]}
            param_set = set(data["params"])
            for b in bindings_by_mod[name]:
                net = b["net"]
                if net not in param_set:
                    continue
                c_mod = inst_types[b["inst"]]
                c_dir = port_dir[c_mod].get(b["port"], "in")
                c_clk = port_clock[c_mod].get(b["port"], False)
                if c_clk and not port_clock[name][net]:
                    port_clock[name][net] = True
                    changed = True
                cur = port_dir[name][net]
                if c_dir == "inout" and cur != "inout":
                    port_dir[name][net] = "inout"
                    changed = True
                elif c_dir == "out" and cur == "in":
                    port_dir[name][net] = "out"
                    changed = True
        if not changed:
            break

    # Propagate signal widths & array sizes into connected ports (from parent signals and testbench calls)
    port_meta = {name: {p: {"type": None, "width": None, "array": None} for p in analyzed[name]["params"]} for name in raw_blocks}

    # Seed from clock/tristate/testbench
    for name, data in analyzed.items():
        for p in data["params"]:
            if port_clock[name][p]:
                port_meta[name][p]["type"] = "bool"
                port_meta[name][p]["width"] = 1

    for cname, call, local_sigs in tb_calls:
        cparams = analyzed[cname]["params"]
        pairs = []
        for i, arg in enumerate(call.args):
            if i < len(cparams):
                pairs.append((cparams[i], root_name(arg)))
        for kw in call.keywords:
            if kw.arg in cparams:
                pairs.append((kw.arg, root_name(kw.value)))
        for pname, sname in pairs:
            if sname in local_sigs:
                kind, typ, width, arr, tristate = local_sigs[sname]
                meta = port_meta[cname][pname]
                if meta["width"] is None and width is not None:
                    meta["width"] = width
                    meta["type"] = typ
                if meta["array"] is None and arr is not None:
                    meta["array"] = arr
                if tristate:
                    port_dir[cname][pname] = "inout"

    # Propagate widths top-down and across shared nets
    for _ in range(len(raw_blocks) + 2):
        changed = False
        for name, data in analyzed.items():
            inst_types = {i["name"]: i["type"] for i in data["instances"]}
            for b in bindings_by_mod[name]:
                net = b["net"]
                c_mod = inst_types[b["inst"]]
                c_meta = port_meta[c_mod][b["port"]]
                # From parent internal signal
                if net in data["signal_info"]:
                    sinfo = data["signal_info"][net]
                    if c_meta["width"] is None and sinfo["width"] is not None:
                        c_meta["width"] = sinfo["width"]
                        c_meta["type"] = sinfo["type"]
                        changed = True
                    if c_meta["array"] is None and sinfo["array"] is not None:
                        c_meta["array"] = sinfo["array"]
                        changed = True
                    if sinfo["_tristate"] and port_dir[c_mod][b["port"]] != "inout":
                        port_dir[c_mod][b["port"]] = "inout"
                        changed = True
                # From parent port <-> child port
                elif net in port_meta[name]:
                    p_meta = port_meta[name][net]
                    if c_meta["width"] is None and p_meta["width"] is not None:
                        c_meta["width"] = p_meta["width"]
                        c_meta["type"] = p_meta["type"]
                        changed = True
                    elif p_meta["width"] is None and c_meta["width"] is not None:
                        p_meta["width"] = c_meta["width"]
                        p_meta["type"] = c_meta["type"]
                        changed = True
                    if c_meta["array"] is None and p_meta["array"] is not None:
                        c_meta["array"] = p_meta["array"]
                        changed = True
                    elif p_meta["array"] is None and c_meta["array"] is not None:
                        p_meta["array"] = c_meta["array"]
                        changed = True
        if not changed:
            break

    # Build final model matching parse_systemc.py schema
    modules = {}
    for name, info in raw_blocks.items():
        data = analyzed[name]
        ports = []
        for p in data["params"]:
            d = port_dir[name][p]
            meta = port_meta[name][p]
            arr = meta["array"]
            count = arr if arr else 1
            ports.append({
                "name": p,
                "dir": d,
                "kind": f"myhdl_{d}",
                "type": meta["type"],
                "width": meta["width"],
                "array": arr,
                "count": count,
                "clock": port_clock[name][p],
            })
        clean_signals = [
            {k: v for k, v in s.items() if not k.startswith("_")}
            for s in data["signals"]
        ]
        clean_insts = [
            {"name": i["name"], "type": i["type"]}
            for i in data["instances"]
        ]
        modules[name] = {
            "file": info["file"],
            "ports": ports,
            "signals": clean_signals,
            "instances": clean_insts,
            "bindings": bindings_by_mod[name],
        }

    # Validate bindings
    for name, module in modules.items():
        nets = {p["name"] for p in module["ports"]} | {s["name"] for s in module["signals"]}
        for b in module["bindings"]:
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
