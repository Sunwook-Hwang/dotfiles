#!/usr/bin/env python3
"""Verify confluence-report validate_xhtml.py and preview.py behavior."""

import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[2]
SCRIPTS = REPO_ROOT / "skills" / "confluence-report" / "scripts"
sys.path.insert(0, str(SCRIPTS))

from preview import convert_fragment  # noqa: E402
from validate_xhtml import validate  # noqa: E402

failures: list[str] = []


def check(label: str, cond: bool, detail: str = "") -> None:
    if not cond:
        failures.append(f"{label}{': ' + detail if detail else ''}")


with tempfile.TemporaryDirectory() as tmp:
    tdir = Path(tmp)

    def warnings_for(name: str, body: str) -> list[str]:
        path = tdir / name
        path.write_text(body, encoding="utf-8")
        errs, warns = validate(path)
        check(f"{name} has no errors", errs == [], str(errs))
        return warns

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
    check("absent attachment is the only warning", len(warns) == 1 and "bench.png" in warns[0], str(warns))

    preview_html = convert_fragment(valid_weekly)
    check("preview renders completed task ☑", "&#9745;" in preview_html and "벤치마크 완료" in preview_html)
    check("preview renders open task ☐", "&#9744;" in preview_html and "배포 확인" in preview_html)
    check("preview flags missing attachment", "[Missing local attachment: bench.png]" in preview_html)

    # 1b. Present attachment is embedded inline so editor webviews (VS Code) that block file:// still show it
    (tdir / "bench.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    preview_html = convert_fragment(valid_weekly)
    check("preview embeds attachment as data URI", 'src="data:image/png;base64,iVBORw0KGgo=' in preview_html, preview_html[-300:])
    check("preview has no file:// image", "file://" not in preview_html)
    _, warns = validate(valid_weekly)
    check("figure without its script warns", len(warns) == 1 and "bench.py" in warns[0], str(warns))
    (tdir / "bench.py").write_text("", encoding="utf-8")
    _, warns = validate(valid_weekly)
    check("figure with its script has no warnings", warns == [], str(warns))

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

    # 6. Korean sentences and blocks that are too long to read warn; code, English and short text do not
    long_sentence = "캐시 " * 45 + "정리했습니다."
    warns = warnings_for("long_sentence.xhtml", f"<ul><li>짧은 문장입니다.</li><li>{long_sentence}</li></ul>")
    check("long sentence warns once", len(warns) == 1 and "long sentence" in warns[0] and "캐시 캐시" in warns[0], str(warns))
    warns = warnings_for("long_block.xhtml", "<p>" + "캐시를 비우고 다시 채웠습니다. " * 14 + "</p>")
    check("long paragraph warns once", len(warns) == 1 and "long paragraph" in warns[0], str(warns))
    warns = warnings_for("long_cell.xhtml", f"<table><tbody><tr><td>{long_sentence}</td></tr></tbody></table>")
    check("long table cell warns", len(warns) == 1 and "long sentence" in warns[0], str(warns))
    warns = warnings_for("outer.xhtml", "<ul><li>묶음입니다.<ul>" + "<li>짧은 항목입니다.</li>" * 30 + "</ul></li></ul>")
    check("outer list item is not measured with its children", warns == [], str(warns))
    warns = warnings_for(
        "fine.xhtml",
        "<p>" + "The cache was cleared and then filled again " * 6 + "</p>"
        '<ac:structured-macro ac:name="code"><ac:plain-text-body><![CDATA[' + long_sentence + "]]></ac:plain-text-body></ac:structured-macro>",
    )
    check("English prose and code blocks are not measured", warns == [], str(warns))

    # 7. Figure numbers follow the page order, and every 그림 N in the text has a caption
    fig = "<p><em>그림 {}. 설명입니다.</em></p>"
    warns = warnings_for("figs_ok.xhtml", "<p>그림 2를 보면 됩니다.</p>" + fig.format(1) + fig.format(2))
    check("ordered figures have no warnings", warns == [], str(warns))
    warns = warnings_for("figs_order.xhtml", fig.format(2) + fig.format(1))
    check("unordered figures warn", len(warns) == 1 and "2, 1" in warns[0], str(warns))
    warns = warnings_for("figs_ref.xhtml", "<p>그림 3을 보면 됩니다.</p>" + fig.format(1))
    check("reference without a caption warns", len(warns) == 1 and "그림 3" in warns[0], str(warns))

    # 8. A second preview replaces the first, so the open browser tab only needs a reload
    def preview_path(report: Path) -> Path:
        run = subprocess.run(
            [sys.executable, str(SCRIPTS / "preview.py"), str(report), "--no-open"], capture_output=True, text=True, check=True
        )
        return Path(run.stdout.strip().removeprefix("OK: "))

    first_report, second_report = tdir / "a" / "r.xhtml", tdir / "b" / "r.xhtml"
    for report in (first_report, second_report):
        report.parent.mkdir()
        report.write_text("<p>처음</p>", encoding="utf-8")
    first = preview_path(first_report)
    first_report.write_text("<p>고침</p>", encoding="utf-8")
    again, other = preview_path(first_report), preview_path(second_report)
    check("preview path is stable", first == again, f"{first} {again}")
    check("preview shows the new text", "고침" in again.read_text(encoding="utf-8"))
    check("same-named reports get separate previews", other != again, str(other))
    if sys.platform != "win32":
        check("preview is private", again.stat().st_mode & 0o077 == 0, oct(again.stat().st_mode))
    for path in {first, again, other}:
        path.unlink(missing_ok=True)

if failures:
    print("FAIL:\n  " + "\n  ".join(failures), file=sys.stderr)
    sys.exit(1)
print("OK: confluence-report validator + preview tests (9 cases)")
