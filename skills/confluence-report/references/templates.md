# Confluence Storage Format XHTML Templates (Plain)

These show the **XHTML that `scripts/md_to_xhtml.py` should produce**; write the report in Markdown with the same headings and sections. All templates are **body fragments** (no `<html>`/`<body>` wrapper) using standard XHTML only. Avoid decorative macros (`toc`, `info`, `warning`, `status`, `expand`) and use tables and plots only where they help (see Optional sections).

---

## 1. Weekly Report (`weekly`)

```xml
<h1>[YYYY-MM-DD ~ YYYY-MM-DD] 위클리 리포트</h1>
<p><strong>작성자:</strong> [TBD] / <strong>기간:</strong> YYYY-MM-DD ~ YYYY-MM-DD</p>

<h2>[워킹 아이템 A]</h2>
<h3>요약</h3>
<ul>
  <li>[이번 주 핵심 1~2줄]</li>
</ul>
<h3>완료</h3>
<ul>
  <li>[끝낸 일 / PR / 지표]</li>
</ul>
<h3>진행 상황</h3>
<ac:task-list>
  <ac:task><ac:task-id>1</ac:task-id><ac:task-status>complete</ac:task-status><ac:task-body>[끝낸 체크포인트]</ac:task-body></ac:task>
  <ac:task><ac:task-id>2</ac:task-id><ac:task-status>incomplete</ac:task-status><ac:task-body>[남은 체크포인트] (예정일 YYYY-MM-DD)</ac:task-body></ac:task>
</ac:task-list>
<!-- 필요할 때만 이 아이템 아래에 표, 그래프, 이미지를 넣는다 (아래 Optional 섹션 참고) -->

<h2>[워킹 아이템 B]</h2>
<h3>요약</h3>
<ul>
  <li>[이번 주 핵심]</li>
</ul>
<h3>완료</h3>
<ul>
  <li>[끝낸 일]</li>
</ul>
<h3>진행 상황</h3>
<ul>
  <li>남은 작업 없음</li>
</ul>

<h2>이슈 / 공유 사항</h2>
<ul>
  <li>없음 (또는 이슈 및 확인 필요 사항 기재)</li>
</ul>
```

---

## 2. Experiment Report (`experiment`)

```xml
<h1>[실험명] 실험 보고서</h1>
<p><strong>작성자:</strong> [TBD] / <strong>일자:</strong> YYYY-MM-DD / <strong>결론:</strong> [채택 / 보류 / 기각]</p>

<h2>1. 문제 상황 및 목적</h2>
<ul>
  <li><strong>문제 상황:</strong> [현재 상태와 수치]</li>
  <li><strong>목적:</strong> [적용한 변경과 확인할 지표]</li>
  <li><strong>성공 기준:</strong> [정량 기준]</li>
</ul>

<h2>2. 실험 조건</h2>
<ul>
  <li><strong>데이터셋:</strong> [TBD]</li>
  <li><strong>Baseline:</strong> <code>[baseline 설정]</code></li>
  <li><strong>Experiment:</strong> <code>[experiment 설정]</code></li>
  <li><strong>환경:</strong> [하드웨어 / 런타임 버전]</li>
</ul>

<h2>3. 결과</h2>
<ul>
  <li>[핵심 지표]: Baseline 0.00 → Experiment 0.00 (+0.0%, N=[TBD])</li>
  <li>[보조 지표]: Baseline 0.00 → Experiment 0.00 (0.0%)</li>
</ul>

<h2>4. 분석</h2>
<ul>
  <li>[수치 변화 원인 및 관찰 내용]</li>
  <li>[특이사항 또는 한계점]</li>
</ul>

<h2>5. 결론 및 후속 조치</h2>
<ul>
  <li><strong>결론:</strong> [판정 및 근거 한 줄]</li>
  <li><strong>후속 조치:</strong> [다음 실험 또는 적용 계획]</li>
</ul>
```

---

## 3. Project / Task Result Report (`result`)

```xml
<h1>[작업명] 결과 보고서</h1>
<p><strong>작성자:</strong> [TBD] / <strong>일자:</strong> YYYY-MM-DD / <strong>관련 티켓:</strong> <code>[TBD]</code></p>

<h2>1. 개요</h2>
<p>[무엇을 왜 변경했고 결과가 어떤지 2~3줄로 정리]</p>

<h2>2. 주요 변경사항</h2>
<ul>
  <li><code>[대상]</code>: [이전 동작] → [변경된 동작]</li>
</ul>

<h2>3. 검증 결과</h2>
<ul>
  <li>[테스트 / 확인 항목 및 결과]</li>
</ul>

<h2>4. 이슈 및 후속 조치</h2>
<ul>
  <li>[남은 리스크 또는 후속 작업]</li>
</ul>
```

---

## Optional: Table (only when the user asks)

Reports use bullets by default. Add a table when several numbers need side-by-side comparison, or when the user asks.

```xml
<table>
  <thead>
    <tr><th>지표</th><th>Baseline</th><th>Experiment</th><th>변화량</th></tr>
  </thead>
  <tbody>
    <tr><td>[지표]</td><td>0.00</td><td>0.00</td><td>+0.0%</td></tr>
  </tbody>
</table>
```

---

## Plot (matplotlib; recommended whenever a section reports measured numbers)

Academic paper-figure style; keep the script next to the PNG so later edits re-run it. For Korean labels set a Korean font instead of serif (e.g. `"font.family": "AppleGothic"` on macOS).

```python
import matplotlib.pyplot as plt

plt.rcParams.update({
    "font.family": "serif", "font.size": 10,
    "axes.spines.top": False, "axes.spines.right": False,
    "xtick.direction": "in", "ytick.direction": "in",
})

sizes = ["Small", "Medium", "Large"]
base, base_sd = [120, 240, 420], [8, 15, 22]
exp, exp_sd = [90, 150, 140], [6, 10, 9]
x = range(len(sizes))

fig, ax = plt.subplots(figsize=(4.5, 3))
ax.bar([i - 0.2 for i in x], base, 0.4, yerr=base_sd, capsize=3,
       color="0.35", edgecolor="black", label="Baseline")
ax.bar([i + 0.2 for i in x], exp, 0.4, yerr=exp_sd, capsize=3,
       color="white", edgecolor="black", hatch="//", label="Experiment")
ax.set_xticks(list(x), sizes)
ax.set_xlabel("Input size")
ax.set_ylabel("P95 latency (ms)")
ax.legend(frameon=False)
fig.tight_layout()
fig.savefig("latency-comparison.png", dpi=200)
```

Reference it in the Markdown as `![그림 1. 입력 크기별 P95 Latency (평균 ± 표준편차, N=5)](latency-comparison.png)`; the alt text becomes the caption. For a trend, use `ax.plot(x, y, marker="o", color="black")` with a second series as `marker="s", linestyle="--"`.


---

## Optional: Chart (Confluence built-in Chart macro, only when the user asks for it)

Confluence renders the chart from the table inside the macro. First header row = categories (x-axis); each following row = one series. Keep `colors` muted.

```xml
<ac:structured-macro ac:name="chart">
  <ac:parameter ac:name="type">bar</ac:parameter>
  <ac:parameter ac:name="title">P95 Latency 비교</ac:parameter>
  <ac:parameter ac:name="yLabel">Latency (ms)</ac:parameter>
  <ac:parameter ac:name="width">600</ac:parameter>
  <ac:parameter ac:name="height">320</ac:parameter>
  <ac:parameter ac:name="legend">true</ac:parameter>
  <ac:parameter ac:name="colors">#4A6785,#9AA5B1</ac:parameter>
  <ac:rich-text-body>
    <table>
      <thead>
        <tr>
          <th>구분</th>
          <th>Small</th>
          <th>Medium</th>
          <th>Large</th>
        </tr>
      </thead>
      <tbody>
        <tr>
          <th>Baseline</th>
          <td>120</td>
          <td>240</td>
          <td>420</td>
        </tr>
        <tr>
          <th>Experiment</th>
          <td>90</td>
          <td>150</td>
          <td>140</td>
        </tr>
      </tbody>
    </table>
  </ac:rich-text-body>
</ac:structured-macro>
<p><em>그림 1. P95 Latency 비교</em></p>
```

For a trend over time, change `type` to `line`.

---

## Optional: Image / Screenshot

### Attached Image (Local screenshot or graph uploaded to the Confluence page)

Markdown (image file in the same folder as the `.md`):

```markdown
![그림 1. Baseline 대비 Latency 비교](latency-comparison.png)
```

Generated XHTML (wide images are capped at 720 px; the alt text becomes the caption):

```xml
<ac:image ac:align="center" ac:layout="center" ac:original-width="900" ac:original-height="600" ac:custom-width="true" ac:width="720" ac:alt="그림 1. Baseline 대비 Latency 비교"><ri:attachment ri:filename="latency-comparison.png"/><ac:caption>그림 1. Baseline 대비 Latency 비교</ac:caption></ac:image>
```

### External Image URL

```markdown
![그림 1. 아키텍처 다이어그램](https://example.com/diagram.png)
```

---

## Optional: Code Block (Only when needed)

```xml
<ac:structured-macro ac:name="code">
  <ac:parameter ac:name="language">bash</ac:parameter>
  <ac:plain-text-body><![CDATA[python3 run_eval.py --seed 42]]></ac:plain-text-body>
</ac:structured-macro>
```
