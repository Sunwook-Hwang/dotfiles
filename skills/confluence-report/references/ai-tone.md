# AI Tone Patterns to Avoid

Sources: Wikipedia "Signs of AI writing" (WikiProject AI Cleanup) and Korean write-ups on AI-sounding Korean.
One pattern alone is not proof of AI. A cluster of them in one paragraph is the tell. In a report, cut them on sight:
they add length without adding a fact.

## Korean (한국어)

| Pattern | AI-sounding | Plain version |
|---|---|---|
| 직역투 대조 (`단순히 A가 아니라 B`) | `이번 작업은 단순한 수정이 아니라, 성능 개선의 중요한 계기입니다.` | `Redis 캐시 적용으로 P95 420ms → 140ms.` |
| 번역투 전치사 (`~를 통해`, `~에 있어서`, `~에 의해`) | `분석을 통해 병목을 도출하였으며, 개선에 있어서 큰 도움이 되었습니다.` | `프로파일링으로 병목(DB 조회) 확인, 쿼리 수정.` |
| 3개씩 나열 | `효율성, 안정성, 확장성을 모두 확보했습니다.` | 실제로 바뀐 것 하나만 수치와 함께 적는다. |
| 교과서식 마무리 | `결론적으로 지속적인 개선이 중요합니다.` / `향후 지속적인 모니터링을 통해 안정성을 확보할 예정입니다.` | `다음 주 배포 후 24시간 에러율 0.1% 미만 확인.` |
| 과장·평가 어휘 | `획기적으로`, `극대화`, `견고한`, `원활한`, `혁신적인`, `유의미한 성과`, `체계적으로` | 수치나 사실로 대체. 없으면 삭제. |
| 완곡한 단정 회피 | `~라고 할 수 있습니다`, `~인 것으로 보입니다`, `~할 것으로 기대됩니다` | `~입니다` / `원인 미확인` / `[TBD]` |
| 습관적 `~하는 것이 중요합니다` | `로그를 꼼꼼히 확인하는 것이 중요합니다.` | `로그 확인: 타임아웃 3건.` |
| 목적문 오프너 | `본 문서는 ~을 목적으로 작성되었습니다.` | 바로 본문 시작. |
| 과한 공손·칭찬 | `핵심을 정확히 짚으셨네요`, `매우 통찰력 있는 접근입니다` | 보고서에는 쓰지 않는다. |
| 볼드 남발 | 문장마다 `**핵심어**` | 볼드는 `작성자:` 같은 라벨에만. |
| 같은 어미 반복 | `~하였습니다. ~하였습니다. ~하였습니다.` | 한 문장에 사실 하나만 두고 `~입니다`, `~합니다`, `~했습니다`를 섞는다. |

## English

| Pattern | Examples | Plain version |
|---|---|---|
| AI vocabulary | `delve`, `tapestry`, `landscape` (abstract), `interplay`, `intricacies`, `testament`, `underscore`, `highlight`, `showcase`, `foster`, `enhance`, `garner`, `align with`, `pivotal`, `crucial`, `vital`, `vibrant`, `robust`, `seamless`, `streamline`, `leverage`, `comprehensive` | State the fact: `cache hit rate 82%`. |
| Throat-clearing | `It's worth noting that...`, `It is important to note...`, `At its core...` | Delete the lead-in; keep the claim. |
| Redundant summaries | `In conclusion,` `In summary,` `Overall,` right after a section | Delete. |
| Negative parallelism | `Not just X, but Y`, `Not X, but Y` | Say Y. |
| Trailing participle | `..., ensuring seamless integration.` `..., highlighting the importance of X.` | End the sentence at the fact. |
| Inflated significance | `marks a pivotal milestone`, `a testament to` | `Deployed 2026-12-03.` |
| Vague attribution | `Industry reports suggest`, `Experts point out` | Name the source or drop it. |
| Rule of three | `fast, reliable, and scalable` | Pick the one that was measured. |
| Copula avoidance | `serves as`, `stands as`, `boasts`, `features` | `is`, `has`. |
| Template headings | `Challenges`, `Future Prospects` filled with generic text | Use the report template headings; write `없음` when empty. |
| Chatbot leftovers | `As an AI...`, `I hope this helps` | Never in a report. |

## Quick test

For each sentence ask: which number, name, or date would be lost if it were deleted? If none, delete it.
