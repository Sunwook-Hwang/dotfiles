# Confluence Storage Format XHTML Templates (Plain)

All templates are **body fragments** (no `<html>`/`<body>` wrapper) using standard XHTML only. Avoid decorative macros (`toc`, `info`, `warning`, `status`, `expand`) and use tables and plots only where they help (see Optional sections). `[이름]` is the name the user gave, else `git config user.name`, else `[TBD]`.

---

## 1. Weekly Report (`weekly`)

```xml
<h1>[YYYY-MM-DD ~ YYYY-MM-DD] 위클리 리포트</h1>
<p><strong>작성자:</strong> [이름] / <strong>기간:</strong> YYYY-MM-DD ~ YYYY-MM-DD</p>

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
<p><strong>작성자:</strong> [이름] / <strong>일자:</strong> YYYY-MM-DD / <strong>결론:</strong> [채택 / 보류 / 기각]</p>

<h2>1. 문제 상황 및 목적</h2>
<ul>
  <li><strong>문제 상황:</strong> [현재 상태와 수치]</li>
  <li><strong>목적:</strong> [적용한 변경과 확인할 지표]</li>
  <li><strong>성공 기준:</strong> [실험 전에 정해 둔 기준을 자료에 적힌 그대로. 자료에 없으면 [TBD]]</li>
</ul>

<h2>2. 실험 조건</h2>
<ul>
  <li><strong>데이터셋:</strong> [TBD]</li>
  <li><strong>Baseline:</strong> <code>[baseline 설정]</code></li>
  <li><strong>Experiment:</strong> <code>[experiment 설정]</code></li>
  <li><strong>환경:</strong> [하드웨어 / 런타임 버전]</li>
  <li><strong>용어:</strong> [다른 팀 동료가 모를 약자와 전문 용어만, 한 항목에 하나씩 쉬운 말로 한 줄]</li>
</ul>

<h2>3. 결과</h2>
<ul>
  <li>[핵심 지표], 실측 [n]개 평균: Baseline 0.00 → Experiment 0.00 (+0.0%, N=[TBD])</li>
  <li>[핵심 지표], 만든 데이터 [n]개 평균: Baseline 0.00 → Experiment 0.00 (+0.0%, N=[TBD]) [만든 데이터가 있을 때만 쓰는 줄]</li>
  <li>[보조 지표]: Baseline 0.00 → Experiment 0.00 (0.0%)</li>
  <li>[비율로 나오는 지표]: Baseline 00.0% → Experiment 00.0% (+0.0%p)</li>
</ul>

<h2>4. 분석</h2>
<ul>
  <li>[수치 변화 원인 및 관찰 내용]</li>
  <li>[특이사항 또는 한계점]</li>
  <li><strong>지난 보고서와 비교:</strong> [같은 항목의 지난 값과 이번 값, 다르면 그 이유. 지난 보고서가 없으면 없음]</li>
</ul>

<h2>5. 결론 및 후속 조치</h2>
<ul>
  <li><strong>결론:</strong> [판정과 근거 한 줄. 근거는 실측 결과]</li>
  <li><strong>후속 조치:</strong> [다음 실험 또는 적용 계획]</li>
</ul>
```

---

## 3. Project / Task Result Report (`result`)

```xml
<h1>[작업명] 결과 보고서</h1>
<p><strong>작성자:</strong> [이름] / <strong>일자:</strong> YYYY-MM-DD / <strong>관련 티켓:</strong> <code>[TBD]</code></p>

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

## 4. Design / Modeling Report (`design`)

Each `계산 방법` subsection has four parts in this order: the question as its heading, a plain explanation, the core formula, and one worked example with real numbers substituted in. The formula block holds the case that normally runs. Special-case branches, derivations, code line numbers, and full citations go in the appendix. The example uses the same input in every subsection, so a reader can follow one case from start to end. The first figure of `계산 방법` draws that input itself on top (a trace, a log, a signal) and the results computed from it below, on the same axis.

```xml
<h1>[도구명] 설계 보고서</h1>
<p><strong>작성자:</strong> [이름] / <strong>일자:</strong> YYYY-MM-DD / <strong>대상:</strong> <code>[모듈]</code></p>

<h2>1. 요약</h2>
<ul>
  <li>[무엇을 읽어 무엇을 계산하는지]</li>
  <li>[누가 어떤 판단에 쓰는지]</li>
  <li>[지금 결과를 어디까지 믿을 수 있는지]</li>
</ul>

<h2>2. 계산 흐름</h2>
<p>[앞 단계의 결과가 다음 단계에 어떻게 쓰이는지 2~3문장]</p>
<table>
  <thead><tr><th>단계</th><th>답하는 질문</th><th>입력</th><th>결과</th></tr></thead>
  <tbody><tr><td>[R1]</td><td>[질문]</td><td>[입력]</td><td>[결과]</td></tr></tbody>
</table>
<p>이 보고서에 나오는 용어입니다.</p>
<table>
  <thead><tr><th>용어</th><th>뜻</th></tr></thead>
  <tbody><tr><td>[본문·표·그림에 쓴 약자와 전문 용어마다 한 줄]</td><td>[무엇인지, 지표라면 높을수록/낮을수록 어떤 뜻인지]</td></tr></tbody>
</table>

<h2>3. 계산 방법</h2>
<p>[아래 예시에 쓰는 입력과 그 출처: 실측 / 직접 만든 가상 데이터]</p>
<p><ac:image ac:width="720" ac:alt="[설명]"><ri:attachment ri:filename="[basename].png"/></ac:image></p>
<p><em>그림 1. [보이는 것과 조건]. [직접 그림: 사용한 데이터 / 논문 그림 인용: 논문과 그림 번호]. [계산 방법을 참고한 논문]</em></p>

<h3>3.1 [R1. 이 단계가 답하는 질문?]</h3>
<p>[기호 없이 쓴 설명. 왜 이렇게 계산하는지]</p>
<ac:structured-macro ac:name="code">
  <ac:parameter ac:name="language">text</ac:parameter>
  <ac:plain-text-body><![CDATA[핵심 식 (낯선 기호는 바로 아래에서 풀이)]]></ac:plain-text-body>
</ac:structured-macro>
<ul>
  <li><strong>예:</strong> [입력값] → [식에 넣은 계산] → [결과와 단위]</li>
  <li>[이 식을 읽는 데 필요한 사실 하나]</li>
</ul>

<h3>3.[마지막] 최종 결과는 얼마인가?</h3>
<table>
  <thead><tr><th>[예시 입력]의 최종 결과</th><th>값</th></tr></thead>
  <tbody><tr><td>[합계 (어떻게 합쳤는지)]</td><td>[값과 단위]</td></tr><tr><td>[도구가 내는 나머지 결과마다 한 줄]</td><td>[값과 단위]</td></tr></tbody>
</table>

<h2>4. 결과를 읽을 때 주의할 점</h2>
<ul>
  <li><strong>[가정 또는 한계]:</strong> [결과가 어느 쪽으로 달라지는지]</li>
</ul>

<h2>5. 실행과 검증</h2>
<ul>
  <li>[실행 명령, 테스트로 확인한 것, 아직 확인하지 않은 것]</li>
</ul>

<h2>부록 A. 상수와 근거</h2>
<table>
  <thead><tr><th>이름</th><th>값</th><th>근거 상태</th><th>설명과 출처</th></tr></thead>
  <tbody><tr><td><code>[상수]</code></td><td>[값과 단위]</td><td>[확인 / 환산 / 가정 / 확인 필요]</td><td>[출처에서 찾은 수치와 위치, 환산식]</td></tr></tbody>
</table>

<h2>부록 B. 예외 경우와 유도</h2>
<p>[특수 분기, 전체 해, 증명]</p>

<h2>부록 C. 참고 문헌과 코드 위치</h2>
<p>줄 번호는 커밋 <code>[git rev-parse --short HEAD]</code> 기준입니다.</p>
<table>
  <thead><tr><th>단계</th><th>참고 문헌</th><th>가져온 것</th><th>코드</th></tr></thead>
  <tbody><tr><td>[R1]</td><td>[링크]</td><td>[식 / 규칙 / 상수]</td><td><code>[파일::함수]</code> [줄번호]</td></tr></tbody>
</table>
```

`근거 상태`: `확인` = the source states this number and you saw it there; `환산` = calculated from such a number, formula shown; `가정` = no source; `확인 필요` = a source is cited but the number was not located in it. Recompute every worked example from the formula before writing it.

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

Academic paper-figure style; keep the script next to the PNG so later edits re-run it. For Korean labels replace `"serif"` with a Korean font followed by `DejaVu Sans`, such as `["Apple SD Gothic Neo", "DejaVu Sans"]` on macOS (`Malgun Gothic` on Windows, `NanumGothic` on Linux). The second font supplies `µ` and `−`, which the Korean fonts lack.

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

fig, ax = plt.subplots(figsize=(4.5, 3))  # at most 7.2 wide: the page shows it 720 px wide, and wider makes the text too small
ax.bar([i - 0.2 for i in x], base, 0.4, yerr=base_sd, capsize=3,
       color="0.35", edgecolor="black", label="Baseline")
ax.bar([i + 0.2 for i in x], exp, 0.4, yerr=exp_sd, capsize=3,
       color="white", edgecolor="black", hatch="//", label="Experiment")
ax.set_xticks(list(x), sizes)
ax.set_xlabel("Input size")
ax.set_ylabel("P95 latency (ms)")
ax.legend(frameon=False, ncol=2, loc="lower center", bbox_to_anchor=(0.5, 1))  # above the axes, clear of the data
fig.tight_layout()
fig.savefig("latency-comparison.png", dpi=200)
```

Caption below the image: `그림 1. 입력 크기별 P95 Latency (평균 ± 표준편차, N=5)`. For a trend, use `ax.plot(x, y, marker="o", color="black")` with a second series as `marker="s", linestyle="--"`.

Attach it with the **Attached Image** snippet below.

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

```xml
<p><ac:image ac:width="720" ac:alt="Baseline 대비 Latency 비교 그래프"><ri:attachment ri:filename="latency-comparison.png"/></ac:image></p>
<p><em>그림 1. Baseline 대비 Latency 비교</em></p>
```

### External Image URL

```xml
<p><ac:image ac:width="720" ac:alt="아키텍처 다이어그램"><ri:url ri:value="https://example.com/diagram.png"/></ac:image></p>
<p><em>그림 1. 아키텍처 다이어그램</em></p>
```

---

## Optional: Code Block (Only when needed)

```xml
<ac:structured-macro ac:name="code">
  <ac:parameter ac:name="language">bash</ac:parameter>
  <ac:plain-text-body><![CDATA[python3 run_eval.py --seed 42]]></ac:plain-text-body>
</ac:structured-macro>
```
