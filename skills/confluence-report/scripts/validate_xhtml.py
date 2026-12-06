#!/usr/bin/env python3
"""Validate Confluence Storage Format XHTML fragments."""

import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

AC_NS = "http://atlassian.com/content"
RI_NS = "http://atlassian.com/resource/identifier"
DISCOURAGED_MACROS = {"toc", "info", "note", "warning", "tip", "status", "expand"}
FORBIDDEN_TAGS = {"html", "head", "body", "script", "style"}

SECRET_PATTERNS = [
    ("GitHub token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b")),
    ("GitHub PAT", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b")),
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Slack token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("OpenAI/Anthropic key", re.compile(r"\bsk-(?:proj-|ant-)?[A-Za-z0-9_-]{20,}\b")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("Private key block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
]

LOCAL_PATH_PATTERN = re.compile(r"(?:/Users/[A-Za-z0-9._-]+/|/home/[A-Za-z0-9._-]+/|[A-Za-z]:\\Users\\[A-Za-z0-9._-]+\\)")


def validate(path: Path) -> tuple[list[str], list[str]]:
    text = path.read_text(encoding="utf-8")
    errors: list[str] = []
    warnings: list[str] = []

    if re.search(r"<!DOCTYPE\b", text, re.IGNORECASE):
        errors.append("Remove <!DOCTYPE> — Confluence Source Editor expects a body fragment only.")

    for label, pattern in SECRET_PATTERNS:
        if pattern.search(text):
            errors.append(f"Possible leaked secret detected ({label}). Redact before pasting to Confluence.")

    for match in LOCAL_PATH_PATTERN.finditer(text):
        warnings.append(f"Local user path found in text: '{match.group(0)}' — verify it is intentional.")
        break

    wrapped = f'<root xmlns:ac="{AC_NS}" xmlns:ri="{RI_NS}">\n{text}\n</root>'
    try:
        root = ET.fromstring(wrapped)
    except ET.ParseError as exc:
        line, col = exc.position
        hint = " (use &amp; or numeric references like &#160;, not HTML entities such as &nbsp;)" if "entity" in exc.msg else ""
        errors.append(f"XML parse error at line {max(1, line - 1)}, column {col}: {exc.msg}{hint}")
        return errors, warnings

    for elem in root.iter():
        local_tag = elem.tag.rsplit("}", 1)[-1].lower()
        if local_tag in FORBIDDEN_TAGS:
            errors.append(f"Forbidden tag <{local_tag}> in Confluence Storage Format fragment.")

        if elem.tag == f"{{{AC_NS}}}structured-macro":
            macro = elem.attrib.get(f"{{{AC_NS}}}name", "")
            if macro in DISCOURAGED_MACROS:
                warnings.append(f"Decorative macro '{macro}' used; keep it only if the user asked for it.")

        if local_tag == "img":
            src = (elem.attrib.get("src") or "").strip()
            if src and not re.match(r"^https?://", src, re.IGNORECASE):
                errors.append(
                    f'Local <img src="{src}"> will break in Confluence; use <ac:image><ri:attachment ri:filename="..."/></ac:image>.'
                )

        if elem.tag == f"{{{AC_NS}}}image":
            att = elem.find(f"{{{RI_NS}}}attachment")
            url = elem.find(f"{{{RI_NS}}}url")
            if att is None and url is None:
                errors.append("<ac:image> must contain <ri:attachment> or <ri:url>.")
            elif att is not None:
                fname = (att.attrib.get(f"{{{RI_NS}}}filename") or "").strip()
                if not fname:
                    errors.append("<ri:attachment> is missing non-empty ri:filename.")
                elif "/" in fname or "\\" in fname:
                    errors.append(
                        f'<ri:attachment ri:filename="{fname}"> must be a basename only, not a directory path.'
                    )

    return errors, warnings


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("Usage: validate_xhtml.py <file.xhtml> [...]", file=sys.stderr)
        return 2

    failed = False
    for raw in argv[1:]:
        path = Path(raw)
        if not path.is_file():
            print(f"FAIL: {path} (file not found)", file=sys.stderr)
            failed = True
            continue
        errors, warnings = validate(path)
        for warn in warnings:
            print(f"WARN: {path}: {warn}", file=sys.stderr)
        if errors:
            failed = True
            print(f"FAIL: {path}", file=sys.stderr)
            for err in errors:
                print(f"  - {err}", file=sys.stderr)
        else:
            print(f"OK: {path}")

    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
