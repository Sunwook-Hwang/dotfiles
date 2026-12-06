#!/usr/bin/env python3
"""List or fetch brand DESIGN.md files from VoltAgent/awesome-design-md.

Usage:
  fetch_design_md.py --list [query]
  fetch_design_md.py --brand <name> [-o DESIGN.md]
"""

import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

API_URL = "https://api.github.com/repos/VoltAgent/awesome-design-md/contents/design-md"
RAW_URL = "https://raw.githubusercontent.com/VoltAgent/awesome-design-md/main/design-md/{brand}/DESIGN.md"
LOCAL_DIR = Path.home() / ".agents" / "awesome-design-md" / "design-md"


def http_get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "dotfiles-design-md-skill"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        raise SystemExit(f"HTTP {e.code} fetching {url}")
    except urllib.error.URLError as e:
        raise SystemExit(f"Network error fetching {url}: {e.reason}")


def list_brands(query=None):
    if LOCAL_DIR.is_dir():
        names = sorted(p.name for p in LOCAL_DIR.iterdir() if p.is_dir() and (p / "DESIGN.md").is_file())
        source = "local"
    else:
        items = json.loads(http_get(API_URL))
        names = sorted(i["name"] for i in items if i.get("type") == "dir")
        source = "github"
    if query:
        q = query.lower()
        names = [n for n in names if q in n.lower()]
    for n in names:
        print(n)
    print(f"({len(names)} brands, source={source})", file=sys.stderr)


def fetch_brand(brand, output):
    slug = brand.strip().lower()
    local_file = LOCAL_DIR / slug / "DESIGN.md"
    if local_file.is_file():
        content = local_file.read_text(encoding="utf-8")
        src = str(local_file)
    else:
        content = http_get(RAW_URL.format(brand=slug))
        src = f"VoltAgent/awesome-design-md/{slug}"
    out_path = Path(output)
    out_path.write_text(content, encoding="utf-8")
    print(f"OK: {out_path} ({len(content.splitlines())} lines from {src})")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--list", nargs="?", const="", metavar="QUERY", help="list available brands (optional substring filter)")
    ap.add_argument("--brand", help="brand folder name (e.g. linear, stripe, anthropic, apple, vercel)")
    ap.add_argument("-o", "--output", default="DESIGN.md", help="output path (default: ./DESIGN.md)")
    args = ap.parse_args()

    if args.list is not None:
        list_brands(args.list or None)
    elif args.brand:
        fetch_brand(args.brand, args.output)
    else:
        ap.print_help()
        sys.exit(2)


if __name__ == "__main__":
    main()
