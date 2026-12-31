#!/usr/bin/env python3
"""Validate Confluence Storage Format XHTML fragments."""

import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from importlib.util import find_spec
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

# Korean text only: longer than this, a reader has to go back and read it again.
MAX_SENTENCE = 120
MAX_BLOCK = 200
TEXT_BLOCKS = {"li", "p", "td"}
NESTED_BLOCKS = TEXT_BLOCKS | {"ul", "ol", "table", f"{{{AC_NS}}}structured-macro"}

LOCAL_PATH_PATTERN = re.compile(r"(?:/Users/[A-Za-z0-9._-]+/|/home/[A-Za-z0-9._-]+/|[A-Za-z]:\\Users\\[A-Za-z0-9._-]+\\)")


def check_reading(root: ET.Element) -> list[str]:
    """Warn about overlong Korean text and about figure numbers that do not match the page."""
    warnings: list[str] = []
    captions: list[int] = []
    references: set[int] = set()
    for elem in root.iter():
        if elem.tag not in TEXT_BLOCKS or any(c.tag in NESTED_BLOCKS for c in elem.iter() if c is not elem):
            continue
        text = " ".join("".join(elem.itertext()).split())
        numbers = [int(n) for n in re.findall(r"그림 (\d+)", text)]
        caption = elem.tag == "p" and re.match(r"그림 \d+\.", text)
        if caption:
            captions.append(numbers.pop(0))
        references.update(numbers)
        if not re.search(r"[가-힣]", text):
            continue
        longest = max(re.split(r"(?<=[.!?])\s+", text), key=len)
        if len(longest) > MAX_SENTENCE:
            warnings.append(f"{len(longest)}-character long sentence, split it: '{longest[:40]}...'")
        elif len(text) > MAX_BLOCK and not caption:
            warnings.append(f"{len(text)}-character long paragraph or bullet, split it: '{text[:40]}...'")

    if captions != list(range(1, len(captions) + 1)):
        warnings.append(f"Figure captions are numbered {', '.join(map(str, captions))}; number them 1, 2, 3 in page order.")
    for number in sorted(references - set(captions)):
        warnings.append(f"The text mentions 그림 {number}, but no caption starts with '그림 {number}.'.")
    return warnings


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
                elif not (path.parent / fname).is_file():
                    warnings.append(f"Attachment '{fname}' is not beside the report.")
                elif fname.endswith(".png") and not (path.parent / fname).with_suffix(".py").is_file():
                    warnings.append(f"No '{Path(fname).stem}.py' beside '{fname}'; save the script that drew it (a screenshot has none).")

    warnings.extend(check_reading(root))
    return errors, warnings


def check_figures(path: Path) -> list[str]:
    """Run check_figure.py on the script beside each attached PNG and collect what it says."""
    names = dict.fromkeys(re.findall(r'ri:filename="([^"/\\]+)\.png"', path.read_text(encoding="utf-8")))
    scripts = [s for s in (path.parent / f"{name}.py" for name in names) if s.is_file()]
    if not scripts:
        return []
    if find_spec("matplotlib"):
        python = [sys.executable]
    elif shutil.which("uv"):
        python = ["uv", "run", "--no-project", "--with", "matplotlib", "python"]
    else:
        return ["Figures were not checked: matplotlib is not installed."]

    def run(script: Path) -> list[str]:
        command = [*python, str(Path(__file__).with_name("check_figure.py")), str(script)]
        try:
            done = subprocess.run(command, capture_output=True, text=True, timeout=60)
        except subprocess.TimeoutExpired:
            return [f"{script.name}: not checked, it ran longer than 60 seconds."]
        if done.returncode:
            return [f"{script.name}: not checked, {(done.stderr.strip().splitlines() or ['it failed'])[-1]}"]
        return [line.removeprefix("WARN: ") for line in done.stdout.splitlines() if line.startswith("WARN: ")]

    with ThreadPoolExecutor(4) as pool:
        return [warning for found in pool.map(run, scripts) for warning in found]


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
        warnings += check_figures(path)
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
