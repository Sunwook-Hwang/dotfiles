#!/usr/bin/env python3
"""Verify confluence-report validate_xhtml.py and preview.py behavior."""

import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[2]
sys.path.insert(0, str(REPO_ROOT / "skills" / "confluence-report" / "scripts"))

from preview import convert_fragment  # noqa: E402
from validate_xhtml import validate  # noqa: E402

failures: list[str] = []


def check(label: str, cond: bool, detail: str = "") -> None:
    if not cond:
        failures.append(f"{label}{': ' + detail if detail else ''}")


with tempfile.TemporaryDirectory() as tmp:
    tdir = Path(tmp)

    # 1. Valid weekly report with ac:task-list and attachment image
    valid_weekly = tdir / "weekly.xhtml"
    valid_weekly.write_text(
        '<h1>주간 보고</h1>\n'
        '<h2>항목 A</h2>\n'
        '<h3>요약</h3><ul><li>P95 420ms → 140ms (-66.7%) 단축했습니다.</li></ul>\n'
        '<h3>진행 상황</h3>\n'
        '<ac:task-list>\n'
        '  <ac:task><ac:task-id>1</ac:task-id><ac:task-status>complete</ac:task-status><ac:task-body>벤치마크 완료</ac:task-body></ac:task>\n'
        '  <ac:task><ac:task-id>2</ac:task-id><ac:task-status>incomplete</ac:task-status><ac:task-body>배포 확인</ac:task-body></ac:task>\n'
        '</ac:task-list>\n'
        '<ac:image ac:width="720" ac:alt="chart"><ri:attachment ri:filename="bench.png"/></ac:image>\n',
        encoding="utf-8",
    )
    errs, warns = validate(valid_weekly)
    check("valid weekly has no errors", errs == [], str(errs))
    check("valid weekly has no warnings", warns == [], str(warns))

    preview_html = convert_fragment(valid_weekly)
    check("preview renders completed task ☑", "&#9745;" in preview_html and "벤치마크 완료" in preview_html)
    check("preview renders open task ☐", "&#9744;" in preview_html and "배포 확인" in preview_html)
    check("preview flags missing attachment", "[Missing local attachment: bench.png]" in preview_html)

    # 1b. Present attachment is embedded inline so editor webviews (VS Code) that block file:// still show it
    (tdir / "bench.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    preview_html = convert_fragment(valid_weekly)
    check("preview embeds attachment as data URI", 'src="data:image/png;base64,iVBORw0KGgo=' in preview_html, preview_html[-300:])
    check("preview has no file:// image", "file://" not in preview_html)

    # 2. &nbsp; must fail with XML entity hint
    nbsp_file = tdir / "nbsp.xhtml"
    nbsp_file.write_text("<p>hello&nbsp;world</p>", encoding="utf-8")
    errs, _ = validate(nbsp_file)
    check("nbsp fails with XML hint", any("&#160;" in e for e in errs), str(errs))

    # 3. Local <img src="/Users/..."> must fail
    local_img = tdir / "local_img.xhtml"
    local_img.write_text('<p><img src="/Users/alice/foo.png"/></p>', encoding="utf-8")
    errs, _ = validate(local_img)
    check("local img fails", any("Local <img" in e for e in errs), str(errs))

    # 4. Decorative macro warns without failing
    deco = tdir / "deco.xhtml"
    deco.write_text('<ac:structured-macro ac:name="info"><ac:rich-text-body><p>hi</p></ac:rich-text-body></ac:structured-macro>', encoding="utf-8")
    errs, warns = validate(deco)
    check("decorative macro has no error", errs == [], str(errs))
    check("decorative macro warns", any("Decorative macro 'info'" in w for w in warns), str(warns))

    # 5. Leaked secret token must fail
    secret = tdir / "secret.xhtml"
    secret.write_text("<p>token=ghp_1234567890abcdefghij123456</p>", encoding="utf-8")
    errs, _ = validate(secret)
    check("leaked secret fails", any("GitHub token" in e for e in errs), str(errs))

if failures:
    print("FAIL:\n  " + "\n  ".join(failures), file=sys.stderr)
    sys.exit(1)
print("OK: confluence-report validator + preview tests (6 cases)")
