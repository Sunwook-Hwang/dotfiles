#!/usr/bin/env python3
"""Verify confluence-report validate_xhtml.py and preview.py behavior."""

import struct
import sys
import tempfile
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[2]
sys.path.insert(0, str(REPO_ROOT / "skills" / "confluence-report" / "scripts"))

from md_to_xhtml import main as md_main  # noqa: E402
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

    # 6. Markdown source converts (through md2conf) to valid Confluence XHTML beside the .md
    md = tdir / "2026-12-11-experiment-report.md"
    md.write_text(
        "# 실험 보고서\n\n"
        "**작성자:** 홍길동 / **일자:** 2026-12-11\n\n"
        "## 결과\n\n"
        "- P95 `420ms` → `140ms` (-66.7%) 단축했습니다.\n"
        "    - Large 입력 기준, A & B 비교\n\n"
        "![그림 1. P95 비교 (N=5)](bench.png)\n\n"
        "| 구분 | Base | Exp |\n| --- | ---: | ---: |\n| P95 | 420 | 140 |\n\n"
        "### 진행 상황\n\n"
        "- [x] 벤치마크 완료\n- [ ] 배포 확인\n\n"
        "```bash\necho \"a < b\"\n```\n",
        encoding="utf-8",
    )
    def png_chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    (tdir / "bench.png").write_bytes(  # md2conf reads real PNG dimensions; 1000 px wide tests the 720 cap
        b"\x89PNG\r\n\x1a\n"
        + png_chunk(b"IHDR", struct.pack(">IIBBBBB", 1000, 1, 8, 0, 0, 0, 0))
        + png_chunk(b"IDAT", zlib.compress(b"\x00" * 1001))
        + png_chunk(b"IEND", b"")
    )
    md_source = md.read_text(encoding="utf-8")
    check("md converter exits 0", md_main([str(md)]) == 0)
    out = md.with_suffix(".xhtml")
    xhtml = out.read_text(encoding="utf-8") if out.is_file() else ""
    check("md converter writes .xhtml beside .md", out.is_file())
    check("md converter leaves no .csf", not md.with_suffix(".csf").exists())
    check("md source unchanged", md.read_text(encoding="utf-8") == md_source)
    for label, frag in [
        ("nested list", "<ul><li><p>Large 입력 기준, A &amp; B 비교</p></li></ul></li>"),
        ("attachment image", '<ri:attachment ri:filename="bench.png"/>'),
        ("wide image capped at 720", 'ac:width="720"'),
        ("alt text as caption", "<ac:caption>그림 1. P95 비교 (N=5)</ac:caption>"),
        ("table", "<th><p>구분</p></th>"),
        ("task list", "<ac:task-status>complete</ac:task-status>"),
        ("code macro", '<ac:parameter ac:name="language">bash</ac:parameter>'),
    ]:
        check(f"md converts {label}", frag in xhtml, xhtml)
    check("preview shows image caption", "그림 1. P95 비교 (N=5)</p>" in convert_fragment(out))

    # 7. 2-/3-space nesting (CommonMark, and what WYSIWYG editors save) still nests
    md2 = tdir / "nest.md"
    md2.write_text(
        "* 상위\n  * 하위\n    * 하위의 하위\n* 다음\n\n1. 첫째\n   1. 첫째의 하위\n\n```text\n  * 코드 안\n```\n",
        encoding="utf-8",
    )
    nest_source = md2.read_text(encoding="utf-8")
    check("nested md converter exits 0", md_main([str(md2)]) == 0)
    nest = md2.with_suffix(".xhtml").read_text(encoding="utf-8") if md2.with_suffix(".xhtml").is_file() else ""
    check("2-space nesting kept", "<p>상위</p><ul><li><p>하위</p><ul><li><p>하위의 하위</p></li></ul></li></ul></li>" in nest, nest)
    check("3-space ordered nesting kept", "<p>첫째</p><ol" in nest and "첫째의 하위" in nest.split("<p>첫째</p>")[-1], nest)
    check("code block indentation untouched", "  * 코드 안" in nest, nest)
    check("nested md source unchanged", md2.read_text(encoding="utf-8") == nest_source)
    check("no temp files left", sorted(p.name for p in tdir.glob("*nest*")) == ["nest.md", "nest.xhtml"], str(list(tdir.iterdir())))

if failures:
    print("FAIL:\n  " + "\n  ".join(failures), file=sys.stderr)
    sys.exit(1)
print("OK: confluence-report validator + preview tests (8 cases)")
