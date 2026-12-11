#!/usr/bin/env python3
"""Convert a Markdown report to Confluence Storage Format XHTML with md2conf, then validate it."""

import argparse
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

    result = subprocess.run(
        [*md2conf_command(), *MD2CONF_ARGS, str(md_path)],
        cwd=md_path.parent, capture_output=True, text=True,
    )
    csf_path = md_path.with_suffix(".csf")
    if result.returncode != 0 or not csf_path.is_file():
        print(f"FAIL: md2conf could not convert {md_path}\n{result.stderr.strip()}", file=sys.stderr)
        return 1
    csf_path.replace(out_path)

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
