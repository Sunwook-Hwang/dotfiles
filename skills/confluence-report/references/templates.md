# Confluence Storage Format XHTML Templates (Plain)

All templates are **body fragments** (no `<html>`/`<body>` wrapper) using standard XHTML only. Avoid decorative macros (`toc`, `info`, `warning`, `status`, `expand`) unless explicitly requested.

---

## 1. Weekly Report (`weekly`)

```xml
<h1>[YYYY-MM-DD ~ YYYY-MM-DD] 위클리 리포트</h1>
<p><strong>작성자:</strong> [TBD] / <strong>기간:</strong> YYYY-MM-DD ~ YYYY-MM-DD</p>

<h2>요약</h2>
<ul>
  <li>핵심 내용 1</li>
  <li>핵심 내용 2</li>
</ul>

<h2>1. 완료</h2>
<table>
  <thead>
    <tr>
      <th>구분</th>
      <th>내용</th>
      <th>결과 / 비고</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td>[영역]</td>
      <td>[작업 내용]</td>
      <td>[PR / 문서 / 지표]</td>
    </tr>
  </tbody>
</table>

<h2>2. 진행 중</h2>
<table>
  <thead>
    <tr>
      <th>구분</th>
      <th>내용</th>
      <th>진척</th>
      <th>예정일</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td>[영역]</td>
      <td>[진행 내용]</td>
      <td>60%</td>
      <td>YYYY-MM-DD</td>
    </tr>
  </tbody>
</table>

<h2>3. 다음 주 계획</h2>
<ul>
  <li>[계획 1]</li>
  <li>[계획 2]</li>
</ul>

<h2>4. 이슈 / 공유 사항</h2>
<ul>
  <li>없음 (또는 이슈 및 확인 필요 사항 기재)</li>
</ul>
```

---

## 2. Experiment Report (`experiment`)

```xml
<h1>[실험명] 실험 보고서</h1>
<p><strong>작성자:</strong> [TBD] / <strong>일자:</strong> YYYY-MM-DD / <strong>결론:</strong> [채택 / 보류 / 기각]</p>

<h2>1. 목적 및 가설</h2>
<ul>
  <li><strong>목적:</strong> [실험 배경 및 목표]</li>
  <li><strong>가설:</strong> [변경 사항] 적용 시 [핵심 지표] 개선 여부 확인</li>
  <li><strong>성공 기준:</strong> [정량 기준]</li>
</ul>

<h2>2. 실험 조건</h2>
<table>
  <thead>
    <tr>
      <th>항목</th>
      <th>Baseline</th>
      <th>Experiment</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td>데이터셋</td>
      <td>[TBD]</td>
      <td>[TBD]</td>
    </tr>
    <tr>
      <td>주요 설정</td>
      <td><code>[baseline]</code></td>
      <td><code>[experiment]</code></td>
    </tr>
    <tr>
      <td>환경</td>
      <td colspan="2">[하드웨어 / 런타임 버전]</td>
    </tr>
  </tbody>
</table>

<h2>3. 결과</h2>
<table>
  <thead>
    <tr>
      <th>지표</th>
      <th>Baseline</th>
      <th>Experiment</th>
      <th>변화량</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td>[핵심 지표]</td>
      <td>0.00</td>
      <td>0.00</td>
      <td>+0.0%</td>
    </tr>
    <tr>
      <td>[보조 지표]</td>
      <td>0.00</td>
      <td>0.00</td>
      <td>0.0%</td>
    </tr>
  </tbody>
</table>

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
<table>
  <thead>
    <tr>
      <th>대상</th>
      <th>변경 전</th>
      <th>변경 후</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td><code>[대상]</code></td>
      <td>[이전 동작]</td>
      <td>[변경된 동작]</td>
    </tr>
  </tbody>
</table>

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

## Optional: Chart (Confluence built-in Chart macro)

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
