---
name: confluence-report
description: >-
  Generate clean, plain Confluence Storage Format XHTML (.xhtml) reports with
  zero AI tone, ready to paste into Confluence Source Editor (<>) or upload via
  REST API. Supports weekly reports (including carry-over from prior week's file
  or chat context), experiment reports, task result reports, contextual image
  placement, data tables with Confluence built-in Chart macro graphs, and local
  browser preview. Use whenever the user asks for a Confluence report, XHTML
  report, weekly report, experiment report, or result report, or says
  컨플루언스 보고서, 위클리, 주간 보고, 지난주 이어서, 실험 보고서, 결과 보고서,
  or wants work notes/metrics written up as a Confluence page, even if they do
  not say "XHTML".
---

# Confluence Report (Storage Format XHTML)

Write clean, plain **Confluence Storage Format XHTML** reports saved as `.xhtml` files for direct paste into Confluence Source Editor (`<>`).

## Priority #1: Concise, plain facts (간결하고 담백한 팩트 전달)

The report exists to hand teammates facts: what was done, what the numbers are, what is left. Write like a senior engineer leaving short notes, never like an LLM producing a summary.

- One fact per bullet: what changed, with the number, unit, and date when there is one. Cut anything that carries no fact.
- Add no evaluation, motivation, or filler the source does not state. Explain a cause only if it was measured or read in a commit; otherwise write `원인 미확인`.
- Keep sections short. A section with nothing to say gets one line (`없음`, `남은 작업 없음`), not padding.
- Banned filler and hype patterns (Korean and English) are in [references/ai-tone.md](./references/ai-tone.md). Read it before writing.
- **Write plain facts instead**:
  - Bad: `캐싱 아키텍처를 체계적으로 도입하여 전반적인 응답 성능을 획기적으로 개선하였습니다.`
  - Good: `Redis 캐시 적용으로 P95 응답시간 420ms → 140ms (-66.7%) 단축.`
  - Bad: `향후 지속적인 모니터링을 통해 안정성을 확보할 예정입니다.`
  - Good: `다음 주 배포 후 24시간 에러율 0.1% 미만 여부 확인.`
- Write Korean in polite form (존댓말: `~했습니다`, `~입니다`, `~합니다`) with short declarative sentences. Table cells and metrics may stay as bare nouns or numbers. State uncertainty plainly (`원인을 확인하지 못했습니다`, `[TBD]`).
- If `unslop` is installed, run it on the prose only; leave numbers and XHTML as written.

## Plain Formatting Principle

- Stick to standard XHTML: `<h1>`, `<h2>`, `<h3>`, `<p>`, `<ul>`, `<table>`, `<strong>`, `<code>`.
- **No decorative macro clutter**: Do not add `toc`, colored callout panels (`info`/`note`/`warning`), `status` badges, or `expand` boxes unless explicitly requested.
- Use `<ac:structured-macro ac:name="code">` only for multi-line code or commands.

## Workflow

1. **Identify report type** (ask only if ambiguous):
   - **Weekly Report (`weekly`)**: 워킹 아이템별 `<h2>` 섹션을 만들고, 각 섹션에 `요약`(불릿), `완료`(불릿), `진행 상황`(체크포인트 투두리스트 `ac:task-list`, 남은 일이 없으면 불릿 한 줄)을 `<h3>`으로 씁니다. 끝에 `이슈 / 공유 사항`을 둡니다. 수치 비교, 추세, 스크린샷이 있으면 해당 아이템 아래에 표, 그래프, 이미지를 넣습니다. 워킹 아이템 이름은 사용자 표현을 따르고, 불분명하면 커밋·노트에서 묶어 제안한 뒤 확인받습니다.
   - **Experiment Report (`experiment`)**: 문제 상황·목적('가설'이라는 표현은 쓰지 않습니다), 실험 조건, 결과(불릿), 분석, 결론·후속 조치. 독자가 결론만 읽어도 되는 보고서이거나 사용자가 요청하면 `결론`을 `문제 상황·목적` 바로 뒤로 올립니다(기본 순서는 끝).
   - **Project/Task Result Report (`result`)**: 개요, 주요 변경사항, 검증 결과, 이슈·후속 조치
2. **Weekly carry-over mode (이어쓰기)**:
   - Works with **either** a previous `.xhtml` file **or** pasted text / notes / chat context from last week.
   - Keep the same working-item sections. Move finished checkpoints into `완료`, keep unfinished ones in `진행 상황`, add new items under the matching section, drop items completed in earlier weeks, and advance the date range.
3. **Gather real facts & inspect visuals**:
   - Inspect relevant commits, logs, CSV/JSON data, or files before writing. Never fabricate metrics or dates; mark missing values `[TBD]`.
   - When the source is git history (the user shows a repo or asks to summarize commits), use `what-did-i-get-done` for each repo and period if it is installed. It lists the user's own commits without merges or cosmetic changes, and does not guess intent. Then fill in what it leaves out by reading tags, benchmark files, and commit bodies directly. Skip it when the user gives notes or items directly.
   - For user-provided screenshots or graphs, view each image first and place it directly under the section it supports (`결과`, `주요 변경사항`, `분석`, `이슈`).
4. **Experiment number sanity check** (mandatory for `experiment` reports):
   - Verify every Delta (`(experiment - baseline) / baseline * 100`) matches the table values.
   - Include units (`ms`, `%`, `GB`, `QPS`) and sample size (`N=`) or run count.
   - Confirm table numbers, chart labels, and conclusion text do not contradict each other.
5. **Read the template**: Open [references/templates.md](./references/templates.md) and use the matching plain skeleton.
6. **Write the `.xhtml` file**:
   - Default output path: `./<YYYY-MM-DD>-<type>-report.xhtml` (unless the user specifies another path).
   - Output **body fragment only** (no `<!DOCTYPE>`, `<html>`, `<head>`, or `<body>`).
7. **Validate (required)** and **preview (optional)**:
   ```bash
   python3 "<skill_dir>/scripts/validate_xhtml.py" "<output.xhtml>"
   ```
   Fix all `FAIL` errors (and review any `WARN` about local paths) until it prints `OK`.
   Entities such as `&nbsp;` are not valid XML: use `&amp;` or numeric references (`&#160;`).
   When helpful or requested, open a local browser preview (leaves `.xhtml` untouched).
   Images show in the preview only if the attachment file sits next to the `.xhtml`; otherwise it prints `[Missing local attachment]`, which is expected:
   ```bash
   python3 "<skill_dir>/scripts/preview.py" "<output.xhtml>"
   ```

## Tables & Charts (when they help)

Default is bullets and todo lists. Add a table, chart, or image where it carries something bullets cannot: several numbers to compare, a trend, a screenshot. Skip it when an item is plain text.

- **Tables**: Turn raw CSV/JSON/log metrics into clean `<table>` blocks with `<thead>`/`<tbody>`, explicit units, and Delta column when comparing Baseline vs Experiment.
- **Charts**: Use Confluence's built-in **Chart macro** (`<ac:structured-macro ac:name="chart">`) with the data table inside it. Confluence draws the chart, so no image files, Python, or fonts are needed. See the snippet in [references/templates.md](./references/templates.md).
  - Only `bar` or `line` by default. No pie, 3D, or area charts unless asked.
  - Keep the muted `colors` value from the template. Do not pick bright colors.
  - Add a chart only when a trend or multi-series comparison is hard to read from the table alone. A small table on its own is usually enough.
  - The built-in macro always wins. If the Chart macro does not render (not installed, local preview, unsupported data), leave it as is: the table inside still shows the data. Never fall back to matplotlib/PNG/SVG or other generated chart images.
- Any other visual (architecture diagram, UI capture, external dashboard graph) comes from the user as a screenshot and goes in with `<ac:image>`.

## Images, Screenshots & Strict XHTML Rules

- Never use local `<img src="/Users/...">`; always use `<ac:image ac:width="720" ac:alt="설명"><ri:attachment ri:filename="basename.png"/></ac:image>` (basename only) or `<ri:url ri:value="https://..."/>`.
- Self-close void tags: `<br/>`, `<hr/>`, `<col/>`.
- Escape XML entities in text/attributes: `&amp;`, `&lt;`, `&gt;`, `&quot;`.
- Wrap code macro bodies in `<![CDATA[...]]>` (split `]]>` as `]]]]><![CDATA[>`).
- No `<script>`, `<style>`, inline JS, or leaked secrets/tokens.
- Default language is Korean unless the user asks for English.

## Output

After validation passes, reply concisely with:
1. Saved `.xhtml` file path.
2. Any `[TBD]` fields needing user input.
3. Exact attachment filenames to drag-and-drop onto the Confluence page (if `<ri:attachment>` was used).
4. Reminder: paste via **편집 → `<>` (Source Editor)**.
