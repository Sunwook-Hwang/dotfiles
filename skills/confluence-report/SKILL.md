---
name: confluence-report
description: >-
  Use when the user asks to write or update a Confluence report, XHTML report,
  weekly report, carry-over report, experiment report, task result
  report, or design report explaining how a tool or model computes its results —
  including Korean requests like 컨플루언스 보고서, 위클리, 주간 보고, 지난주
  이어서, 실험 보고서, 결과 보고서, 설계 보고서, or turning work notes and metrics into a
  Confluence page.
---

# Confluence Report (Storage Format XHTML)

Write plain **Confluence Storage Format XHTML** body fragments saved as `.xhtml` for direct paste into Confluence Source Editor (`<>`).

## Core Rules (Facts, Tone, Plain XHTML)

- **Plain facts only**: one fact per bullet (change + number, unit, date). No hype, speculation, or unmeasured causes (if unverified, write `원인을 확인하지 못했습니다` or `[TBD]`). Read [references/ai-tone.md](./references/ai-tone.md) before writing.
  - Bad: `캐싱 아키텍처를 체계적으로 도입하여 전반적인 응답 성능을 획기적으로 개선하였습니다.`
  - Good: `Redis 캐시 적용으로 P95 응답시간 420ms → 140ms (-66.7%) 단축했습니다.`
- **Source of every number**: report generated, simulated or hand-made data apart from measured data. Each gets its own count and average, the conclusion rests on the measured ones, and every bullet, table row, caption and figure label with made-up data says so.
- **Terms explained**: say in plain words what an abbreviation or technical term is when it first appears, if a colleague from another team would not know it. Figure labels use the same words as the body.
- **Short sentences**: a Korean sentence stays within 120 characters and a bullet or paragraph within 200. Split a longer one into separate bullets, or move conditions and side facts to their own line.
- **Language & tone**: default Korean in polite declarative form (`~했습니다`, `~입니다`, `~합니다`); table cells and metrics may stay as bare nouns/numbers. Empty sections get one line (`없음`).
- **Plain XHTML only**: use `<h1>`, `<h2>`, `<h3>`, `<p>`, `<ul>`, `<table>`, `<strong>`, `<code>`, and `<ac:structured-macro ac:name="code">` (multi-line code wrapped in `<![CDATA[...]]>`). Omit decorative macros (`toc`, `info`, `note`, `warning`, `status`, `expand`) unless explicitly requested or already used in a user-provided template.
- **Strict XML**: body fragment only (no `<!DOCTYPE>`, `<html>`, `<head>`, `<body>`); self-close `<br/>`, `<hr/>`, `<col/>`; escape `&amp;`, `&lt;`, `&gt;`, `&quot;`; never use `&nbsp;` (use `&#160;`); never leak secrets or local paths.

## Workflow

1. **Choose the structural skeleton (User template > built-in template)**:
   - **If the user provides a prior report or template** (`.xhtml`, `.html`, `.md`, pasted Confluence text/markup, or screenshot): treat it as the canonical skeleton — **preserve its headings, section names, table columns, metadata blocks, and macros** instead of forcing `references/templates.md`. Update dates, facts, metrics, and carry-over items in place, and add/adjust subsections flexibly when new facts require them. Still enforce plain facts, polite tone, and strict XML validity.
   - **If no template is provided**: select the report type (ask only if ambiguous) and open [references/templates.md](./references/templates.md):
     - **`weekly`**: one `<h2>` per working item with `<h3>` `요약` (bullets), `완료` (bullets), `진행 상황` (`ac:task-list`, or one bullet if none), plus trailing `이슈 / 공유 사항`. For **carry-over**, move finished checkpoints to `완료`, keep open ones in `진행 상황`, drop prior-week completed items, and advance dates.
     - **`experiment`**: `문제 상황·목적` (never use the word `가설`), `실험 조건`, `결과`, `분석`, `결론·후속 조치` (move `결론` right after `문제 상황·목적` when conclusion-first fits or is requested). Verify every Delta, units, and `N=` sample size. Delta is `(exp - base) / base * 100` in `%`; for a metric that is itself a percentage (hit rate, accuracy, usage) it is `exp - base` in `%p`. Calculate from the raw values, not the rounded ones.
     - **`result`**: `개요`, `주요 변경사항`, `검증 결과`, `이슈·후속 조치`.
     - **`design`** (how a tool, model, or algorithm computes its answer): `요약`, `계산 흐름`, `계산 방법`, `결과를 읽을 때 주의할 점`, `실행과 검증`, `부록`. The body answers "how is this computed?" for a reader who has not seen the code; the appendix holds what that reader looks up later.
2. **Gather facts & visuals**: inspect commits, logs, CSV/JSON, and view any user-provided screenshots before writing; place `<ac:image ac:width="720" ac:alt="설명"><ri:attachment ri:filename="basename.png"/></ac:image>` (basename only, never local `<img src="...">`) under the section it supports. **작성자** is the name the user gave, else `git config user.name`; write `[TBD]` when both are empty. Open any earlier report the source names or that lies beside it: where it states the same quantity with a different value, give both values and the reason, or `원인을 확인하지 못했습니다`.
3. **Plots as evidence (recommended)**:
   - **A figure per piece of evidence**: when a claim rests on measured data (comparison, before/after, trend, distribution, breakdown), prefer adding a figure drawn from the raw data right under the bullet it supports, rather than numbers in prose alone. Keep the key number in the bullet, matching the plotted data. Use judgment: skip it when a figure adds nothing (a single value, a tiny table) or the user prefers fewer plots.
   - **Plots (default style)**: draw **academic (paper-figure) style with matplotlib (`pyplot`)**: line/bar/scatter only; serif font, no top/right spines, inward ticks; grayscale or colorblind-safe colors plus distinct markers/hatches so it reads in black and white; axis labels with units, bars start at 0; error bars (std or 95% CI) when runs repeat; no in-figure title — the caption `그림 N. ...` below carries it (what is shown, conditions, `N=`, what the error bars mean, data source). No seaborn themes, gradients, shadows, 3D, or dashboard styling.
   - **Concept figures (recommended, not required)**: a figure that explains how something works (memory layout, execution order, search loop) also draws well with matplotlib: boxes, arrows, and labels placed in code, saved as the same `<name>.png` + `<name>.py` pair. Such a figure reads best when it writes on itself what across and down mean, shows one idea with a small made-up example, and has a caption saying it is drawn for explanation, not measured. Use real results where they would help the explanation.
   - **Consistent across the report**: figures share the same `rcParams` block and size from [references/templates.md](./references/templates.md), and figures are numbered in order (`그림 1`, `그림 2`, ...). Save `<name>.png` (dpi 200) and the script `<name>.py` beside the report, run it (`uv run --with matplotlib python <name>.py` if matplotlib is missing), then attach via `<ri:attachment>` (see [references/templates.md](./references/templates.md)).
   - **User's choices win**: follow any requested chart type, size, colors, labels, axis range, or style exactly, and apply later requests by editing `<name>.py` and re-running it rather than redrawing from scratch.
   - Use the Confluence **Chart macro** only when the user asks for it.
4. **Humanize Korean prose (required)**: once facts and figures are final and before writing XHTML, run the `humanize-korean` skill (Claude Code: `humanize-korean:humanize-korean`; Codex/Antigravity: `humanize-korean`) **through its own workflow** — not a quick rewrite of your own — on **all** the Korean prose in one pass: headings, bullets, figure captions, and sentence-form table cells as plain text, not XHTML.
   - **Check the result line by line against the draft**: numbers, units, dates, code, identifiers, file names, figure references (`그림 N`), `[TBD]`, and the polite `~했습니다` form must be unchanged; revert any edit that changes them.
   - Skip only if the report has no Korean prose or the skill is not installed, and say so in the reply.
5. **Write** `./<YYYY-MM-DD>-<type>-report.xhtml` (unless another path is specified).
6. **Validate, preview and look (required, again after every later edit)**:
   ```bash
   python3 "<skill_dir>/scripts/validate_xhtml.py" "<output.xhtml>"
   python3 "<skill_dir>/scripts/preview.py" "<output.xhtml>"
   ```
   - Fix every `FAIL` and every `WARN` until `validate_xhtml.py` prints only `OK`. It also runs each figure's `<name>.py` and names every text that is crossed, cut off, too small or too faint. A `WARN` stays only when it is wrong, or describes something the user asked for or a screenshot without a script; name it in the reply.
   - `preview.py` opens the page in the browser (`--no-open` where there is none). The path stays the same for a report, so after an edit the user only reloads the tab.
   - Open every PNG and look at what the script cannot judge: arrows start and end at the right things, the order is easy to follow, and the picture says what its caption says.

## Companion Skills (Optional)

- **OPTIONAL COMPANION (`what-did-i-get-done`):** If installed AND the source is git history (user points to a repo or asks to summarize commits), run `what-did-i-get-done` per repo/period first, then supplement from tags, benchmarks, and commit bodies. Skip when the user provides notes directly.
- **OPTIONAL COMPANION (`unslop`):** If installed, run it on non-Korean prose only (Korean prose goes through `humanize-korean`); keep numbers and XHTML untouched.

## Output

Reply concisely with:
1. Saved `.xhtml` path, and the full path that `preview.py` printed.
2. Figures: `그림 N` → `<name>.png` / `<name>.py`, and whether `humanize-korean` ran (or why it was skipped).
3. Any `[TBD]` fields needing user input.
4. Exact attachment filenames to drag-and-drop into Confluence (if `<ri:attachment>` was used).
5. Reminder: paste via **편집 → `<>` (Source Editor)**.

## Check

`python3 <skill_dir>/../../test/skills/confluence-report/run_tests.py` verifies `validate_xhtml.py` and `preview.py` against valid and invalid XHTML fragments. `run_figure_tests.py` beside it verifies `check_figure.py` and needs matplotlib.
