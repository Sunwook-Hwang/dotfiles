#!/usr/bin/env python3
"""Convert a Markdown report to Confluence Storage Format XHTML with md2conf, then validate it."""

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

from validate_xhtml import validate

# md2conf's --local mode never contacts Confluence but still requires a domain and space.
MD2CONF_ARGS = [
    "--local",
    "--domain", "local.invalid",
    "--space", "LOCAL",
    "--no-generated-by",
    "--no-heading-anchors",
    "--layout-image-max-width", "720",
]


LIST_ITEM = re.compile(r"^( *)([-*+]|\d+[.)])(\s+)")
FENCE = re.compile(r"^\s*(```|~~~)")


def normalize_list_indent(text: str) -> str:
    """Re-indent nested list items to 4 spaces per level.

    md2conf (Python-Markdown) nests only at 4 spaces, while CommonMark and WYSIWYG editors
    save 2- or 3-space nesting, which md2conf would flatten.
    """
    out: list[str] = []
    levels: list[int] = []  # source indent of each open list level
    in_fence = False
    for line in text.splitlines(keepends=True):
        if FENCE.match(line):
            in_fence = not in_fence
        if in_fence or FENCE.match(line):
            out.append(line)
            continue
        item = LIST_ITEM.match(line)
        if item:
            indent = len(item.group(1))
            while levels and levels[-1] > indent:
                levels.pop()
            if not levels or levels[-1] < indent:
                levels.append(indent)
            out.append(" " * (4 * (len(levels) - 1)) + line.lstrip(" "))
            continue
        if line.strip() and not line.startswith(" "):
            levels = []
        out.append(line)
    return "".join(out)


def md2conf_command() -> list[str]:
    if shutil.which("md2conf"):
        return ["md2conf"]
    return ["uvx", "--quiet", "--from", "markdown-to-confluence", "md2conf"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", help="Markdown report (.md)")
    parser.add_argument("--out", help="Output path (default: <file> with .xhtml suffix)")
    args = parser.parse_args(argv)

    md_path = Path(args.file).resolve()
    if not md_path.is_file():
        print(f"FAIL: {md_path} (file not found)", file=sys.stderr)
        return 1
    out_path = Path(args.out).resolve() if args.out else md_path.with_suffix(".xhtml")

    # Convert a normalized copy beside the source so relative image paths still resolve.
    work_md = md_path.with_name(f".{md_path.stem}.md2conf.md")
    work_csf = work_md.with_suffix(".csf")
    try:
        work_md.write_text(normalize_list_indent(md_path.read_text(encoding="utf-8")), encoding="utf-8")
        result = subprocess.run(
            [*md2conf_command(), *MD2CONF_ARGS, str(work_md)],
            cwd=md_path.parent, capture_output=True, text=True,
        )
        if result.returncode != 0 or not work_csf.is_file():
            print(f"FAIL: md2conf could not convert {md_path}\n{result.stderr.strip()}", file=sys.stderr)
            return 1
        work_csf.replace(out_path)
    finally:
        work_md.unlink(missing_ok=True)
        work_csf.unlink(missing_ok=True)

    errors, warnings = validate(out_path)
    for msg in warnings:
        print(f"WARN: {msg}")
    for msg in errors:
        print(f"FAIL: {msg}", file=sys.stderr)
    if errors:
        return 1
    print(f"OK: {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
