---
name: confluence-report
description: >-
  Use when the user asks to write or update a Confluence report, XHTML report,
  weekly report, carry-over report, experiment report, or task result report —
  including Korean requests like 컨플루언스 보고서, 위클리, 주간 보고, 지난주
  이어서, 실험 보고서, 결과 보고서, or turning work notes and metrics into a
  Confluence page.
---

# Confluence Report (Markdown source → Storage Format XHTML)

Write the report as **Markdown** (`.md`, the source the user keeps in their repo and edits directly), then generate **Confluence Storage Format XHTML** (`.xhtml`) from it for direct paste into Confluence Source Editor (`<>`).

## Core Rules (Facts, Tone, Markdown Source)

- **Plain facts only**: one fact per bullet (change + number, unit, date). No hype, speculation, or unmeasured causes (if unverified, write `원인을 확인하지 못했습니다` or `[TBD]`). Read [references/ai-tone.md](./references/ai-tone.md) before writing.
  - Bad: `캐싱 아키텍처를 체계적으로 도입하여 전반적인 응답 성능을 획기적으로 개선하였습니다.`
  - Good: `Redis 캐시 적용으로 P95 응답시간 420ms → 140ms (-66.7%) 단축했습니다.`
- **Language & tone**: default Korean in polite declarative form (`~했습니다`, `~입니다`, `~합니다`); table cells and metrics may stay as bare nouns/numbers. Empty sections get one line (`없음`).
- **Markdown source, generated XHTML**: the `.md` is the only file to write or edit; the `.xhtml` is always regenerated from it by `scripts/md_to_xhtml.py` ([md2conf](https://github.com/hunyadi/md2conf) `--local`) and never hand-edited. Use plain Markdown: `#`–`###` headings, `-` bullets (nest with 2–4 spaces; the converter normalizes it), `1.` lists, `- [ ]` / `- [x]` tasks, pipe tables, fenced code with a language, `**bold**`, `` `code` ``, and images `![그림 N. 설명](basename.png)` (the alt text becomes the Confluence caption).
- **No decorative macros** (`toc`, `info`, `note`, `warning`, `status`, `expand`) unless explicitly requested or already used in a user-provided template; then put the macro's storage XML in a ```` ```csf ```` code block (single XML node, strict XML). Never leak secrets or local paths.

## Workflow

1. **Choose the structural skeleton (User template > built-in template)**:
   - **If the user provides a prior report or template** (`.xhtml`, `.html`, `.md`, pasted Confluence text/markup, or screenshot): treat it as the canonical skeleton — **preserve its headings, section names, table columns, metadata blocks, and macros** instead of forcing `references/templates.md`. Update dates, facts, metrics, and carry-over items in place, and add/adjust subsections flexibly when new facts require them. If it is the user's prior `.md`, edit that file in place. Still enforce plain facts and polite tone.
   - **If no template is provided**: select the report type (ask only if ambiguous) and open [references/templates.md](./references/templates.md); its XHTML shows the target output, so write the same sections in Markdown:
     - **`weekly`**: one `<h2>` per working item with `<h3>` `요약` (bullets), `완료` (bullets), `진행 상황` (`ac:task-list`, or one bullet if none), plus trailing `이슈 / 공유 사항`. For **carry-over**, move finished checkpoints to `완료`, keep open ones in `진행 상황`, drop prior-week completed items, and advance dates.
     - **`experiment`**: `문제 상황·목적` (never use the word `가설`), `실험 조건`, `결과`, `분석`, `결론·후속 조치` (move `결론` right after `문제 상황·목적` when conclusion-first fits or is requested). Verify every Delta `(exp - base) / base * 100`, units, and `N=` sample size.
     - **`result`**: `개요`, `주요 변경사항`, `검증 결과`, `이슈·후속 조치`.
2. **Gather facts & visuals**: inspect commits, logs, CSV/JSON, and view any user-provided screenshots before writing; copy each image next to the `.md` and place `![그림 N. 설명](basename.png)` under the section it supports (same folder, basename only, never an absolute path).
3. **Tables & Plots (back numbers with a plot)**:
   - **Prefer a plot as evidence**: when a section reports measured numbers (comparisons, before/after, trends, distributions), add a plot of the underlying data under that section rather than stating the numbers in prose alone; keep the bullet with the key number and let the plot show it. Skip only for a single isolated value or when the user says no plots.
   - **Plots**: draw **academic (paper-figure) style with matplotlib (`pyplot`)**: line/bar/scatter only; serif font, no top/right spines, inward ticks; grayscale or colorblind-safe colors plus distinct markers/hatches so it reads in black and white; axis labels with units, bars start at 0; error bars (std or 95% CI) when runs repeat; no in-figure title — the caption `그림 N. ...` (the image's alt text) carries it, with conditions and `N=`. No seaborn themes, gradients, shadows, 3D, or dashboard styling. Save `<name>.png` (dpi 150) and the script `<name>.py` beside the report, run it (`uv run --with matplotlib python <name>.py` if matplotlib is missing), then reference it as `![그림 N. ...](<name>.png)` (see [references/templates.md](./references/templates.md)).
   - **User's choices win**: follow any requested chart type, size, colors, labels, axis range, or style exactly, and apply later requests by editing `<name>.py` and re-running it rather than redrawing from scratch.
   - Use the Confluence **Chart macro** only when the user asks for it.
4. **Humanize Korean prose (required)**: before generating XHTML, run the `humanize-korean` skill (Claude Code: `humanize-korean:humanize-korean`; Codex/Antigravity: `humanize-korean`) on the drafted Korean prose — headings, bullets, and sentence-form table cells as plain text. It must not change numbers, units, dates, code, identifiers, file names, `[TBD]`, Markdown syntax, or the polite `~했습니다` form; revert any edit that does. Skip only if the report has no Korean prose or the skill is not installed (say so in the reply).
5. **Write** `./<YYYY-MM-DD>-<type>-report.md` (unless another path is specified), with its PNGs and plot scripts in the same folder.
6. **Generate & validate (required)**, **preview (optional)**:
   ```bash
   python3 "<skill_dir>/scripts/md_to_xhtml.py" "<report>.md"   # writes <report>.xhtml beside it, then validates
   python3 "<skill_dir>/scripts/preview.py" "<report>.xhtml"
   ```
   It runs `md2conf` from PATH or through `uvx --from markdown-to-confluence`. Fix every `FAIL` (and check any `WARN`) **in the `.md`** and re-run until it prints `OK`. After any later edit to the `.md` (by the user or by you), re-run it.

## Companion Skills (Optional)

- **OPTIONAL COMPANION (`what-did-i-get-done`):** If installed AND the source is git history (user points to a repo or asks to summarize commits), run `what-did-i-get-done` per repo/period first, then supplement from tags, benchmarks, and commit bodies. Skip when the user provides notes directly.
- **OPTIONAL COMPANION (`unslop`):** If installed, run it on prose only; keep numbers and XHTML untouched.

## Output

Reply concisely with:
1. Saved `.md` (source to keep and edit) and generated `.xhtml` paths.
2. Any `[TBD]` fields needing user input.
3. Exact attachment filenames to drag-and-drop into Confluence (every image in the `.md`).
4. Reminder: paste via **편집 → `<>` (Source Editor)**.

## Check

`python3 <skill_dir>/../../test/skills/confluence-report/run_tests.py` verifies `validate_xhtml.py`, `preview.py`, and the Markdown → XHTML conversion (needs `md2conf` or `uvx`).
