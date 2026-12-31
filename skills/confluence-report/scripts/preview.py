#!/usr/bin/env python3
"""Render a Confluence Storage Format .xhtml fragment as a temporary local HTML preview."""

import argparse
import base64
import hashlib
import html
import mimetypes
import os
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

AC_NS = "http://atlassian.com/content"
RI_NS = "http://atlassian.com/resource/identifier"

PREVIEW_CSS = """
body {
  font-family: "Malgun Gothic", "Noto Sans CJK KR", "Noto Sans KR", "NanumGothic", Arial, sans-serif;
  max-width: 860px; margin: 32px auto; padding: 0 24px;
  color: #172B4D; line-height: 1.6; font-size: 14px;
}
h1 { font-size: 24px; border-bottom: 1px solid #DFE1E6; padding-bottom: 8px; }
h2 { font-size: 18px; margin-top: 28px; }
h3 { font-size: 15px; margin-top: 20px; }
table { border-collapse: collapse; width: 100%; margin: 12px 0; }
th, td { border: 1px solid #C1C7D0; padding: 7px 10px; text-align: left; vertical-align: top; }
th { background: #F4F5F7; font-weight: 600; }
code { background: #F4F5F7; padding: 2px 5px; border-radius: 3px; font-size: 13px; }
pre { background: #F4F5F7; padding: 12px 14px; border-radius: 4px; overflow-x: auto; }
pre code { background: none; padding: 0; }
img { max-width: 100%; height: auto; border: 1px solid #EBECF0; border-radius: 3px; }
.missing-img { display: inline-block; padding: 8px 12px; border: 1px dashed #DE350B; color: #DE350B; background: #FFEBE6; }
ul.todo { list-style: none; padding-left: 4px; }
ul.todo li { margin: 6px 0; }
.chart-note { color: #6B778C; font-size: 12px; margin: 12px 0 0; }
"""


def convert_fragment(xhtml_path: Path) -> str:
    text = xhtml_path.read_text(encoding="utf-8")
    wrapped = f'<root xmlns:ac="{AC_NS}" xmlns:ri="{RI_NS}">\n{text}\n</root>'
    root = ET.fromstring(wrapped)
    base_dir = xhtml_path.resolve().parent

    def render_node(elem: ET.Element) -> str:
        tag = elem.tag
        if tag == f"{{{AC_NS}}}image":
            width = elem.attrib.get(f"{{{AC_NS}}}width")
            alt = elem.attrib.get(f"{{{AC_NS}}}alt", "")
            att = elem.find(f"{{{RI_NS}}}attachment")
            url = elem.find(f"{{{RI_NS}}}url")
            if att is not None:
                fname = att.attrib.get(f"{{{RI_NS}}}filename", "")
                local = base_dir / fname
                if local.is_file():
                    w_attr = f' width="{html.escape(width)}"' if width else ""
                    # Inline the bytes: editor webviews (VS Code) block file:// images.
                    mime = mimetypes.guess_type(local.name)[0] or "application/octet-stream"
                    data = base64.b64encode(local.read_bytes()).decode("ascii")
                    return f'<img src="data:{mime};base64,{data}" alt="{html.escape(alt)}"{w_attr}/>'
                return f'<span class="missing-img">[Missing local attachment: {html.escape(fname)}]</span>'
            if url is not None:
                src = url.attrib.get(f"{{{RI_NS}}}value", "")
                w_attr = f' width="{html.escape(width)}"' if width else ""
                return f'<img src="{html.escape(src)}" alt="{html.escape(alt)}"{w_attr}/>'
            return '<span class="missing-img">[Empty ac:image]</span>'

        if tag == f"{{{AC_NS}}}task-list":
            items = "".join(render_node(c) for c in elem)
            return f'<ul class="todo">{items}</ul>'

        if tag == f"{{{AC_NS}}}task":
            status = elem.findtext(f"{{{AC_NS}}}task-status", "").strip()
            body = elem.find(f"{{{AC_NS}}}task-body")
            inner = ""
            if body is not None:
                inner = html.escape(body.text or "") + "".join(
                    render_node(c) + html.escape(c.tail or "") for c in body
                )
            box = "&#9745;" if status == "complete" else "&#9744;"
            return f"<li>{box} {inner}</li>"

        if tag == f"{{{AC_NS}}}structured-macro":
            name = elem.attrib.get(f"{{{AC_NS}}}name", "")
            if name == "code":
                body = elem.find(f"{{{AC_NS}}}plain-text-body")
                code_text = body.text if body is not None and body.text else ""
                return f"<pre><code>{html.escape(code_text)}</code></pre>"
            rich = elem.find(f"{{{AC_NS}}}rich-text-body")
            if rich is not None:
                inner = "".join(render_node(c) for c in rich)
                if name == "chart":
                    note = '<p class="chart-note">[Chart macro: Confluence draws this table as a chart]</p>'
                    return f"{note}<div>{inner}</div>"
                return f"<div>{inner}</div>"
            return ""

        local_tag = tag.rsplit("}", 1)[-1]
        if local_tag == "root":
            return (elem.text or "") + "".join(render_node(c) + (c.tail or "") for c in elem)

        attrs = "".join(
            f' {k.rsplit("}", 1)[-1]}="{html.escape(v)}"' for k, v in elem.attrib.items()
        )
        if local_tag in ("br", "hr", "col"):
            return f"<{local_tag}{attrs}/>"
        inner = html.escape(elem.text or "") + "".join(
            render_node(c) + html.escape(c.tail or "") for c in elem
        )
        return f"<{local_tag}{attrs}>{inner}</{local_tag}>"

    return render_node(root)


def main() -> int:
    parser = argparse.ArgumentParser(description="Preview a Confluence .xhtml file in the browser.")
    parser.add_argument("file", help="Path to the .xhtml report file")
    parser.add_argument("--out", help="Write preview HTML to this path instead of the report's own temp file")
    parser.add_argument("--no-open", action="store_true", help="Generate HTML without opening browser")
    args = parser.parse_args()

    xhtml_path = Path(args.file)
    if not xhtml_path.is_file():
        print(f"FAIL: {xhtml_path} (file not found)", file=sys.stderr)
        return 1

    body = convert_fragment(xhtml_path)
    doc = (
        "<!DOCTYPE html>\n<html lang=\"ko\">\n<head>\n<meta charset=\"utf-8\"/>\n"
        f"<title>Preview: {html.escape(xhtml_path.name)}</title>\n"
        f"<style>{PREVIEW_CSS}</style>\n</head>\n<body>\n{body}\n</body>\n</html>\n"
    )

    if args.out:
        out_path = Path(args.out)
        out_path.write_text(doc, encoding="utf-8")
    else:
        # One path per report, so a second run updates the tab that is already open.
        digest = hashlib.sha256(str(xhtml_path.resolve()).encode()).hexdigest()[:8]
        out_path = Path(tempfile.gettempdir()) / f"confluence-preview-{xhtml_path.stem}-{digest}.html"

        def open_private(name: str, flags: int) -> int:
            return os.open(name, flags | getattr(os, "O_NOFOLLOW", 0), 0o600)

        with open(out_path, "w", encoding="utf-8", opener=open_private) as out:
            out.write(doc)
    print(f"OK: {out_path}")

    if not args.no_open:
        if sys.platform == "win32":
            os.startfile(out_path)  # type: ignore[attr-defined]
        else:
            opener = "open" if sys.platform == "darwin" else "xdg-open"
            subprocess.run([opener, str(out_path)], check=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
