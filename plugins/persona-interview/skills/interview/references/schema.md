# 실행 폴더와 파일 형식

한 번 실행할 때마다 `RUN_DIR` 하나를 씁니다. 모든 JSON은 UTF-8이고, 한국어 문장으로 채웁니다.

```
RUN_DIR/
  input.json          스킬이 씀: 아이디어와 대상층 입력
  spec.json           스킬이 씀: 대상층 조건 (personas.py 형식)
  sample.json         personas.py가 씀: 조회 조건, 해당 인원, 뽑힌 사람
  personas.csv        personas.py가 씀
  personas/<id>.json  personas.py가 씀: 페르소나 한 명의 전체 서술
  guide.md            스킬이 씀: 인터뷰 질문지
  interviews/<id>.json  인터뷰 에이전트가 씀
  synthesis.json      스킬이 씀: 종합 판단
  report.html, report.md, transcripts/<id>.md   report.py가 씀
```

## input.json

```json
{
  "title": "서비스 이름 또는 짧은 제목",
  "service": "사용자가 적은 서비스 설명 원문",
  "problem_hypothesis": "누가 어떤 상황에서 무엇 때문에 곤란한지, 한두 문장",
  "target_text": "사용자가 말한 대상층 원문",
  "target_note": "데이터에 없는 대상을 가까운 집단으로 바꿨다면 그 설명. 없으면 빈 문자열",
  "extra_questions": ["사용자가 더한 질문"],
  "n": 5,
  "created_at": "2026-12-17 10:30"
}
```

## interviews/<id>.json (인터뷰 에이전트가 씀)

```json
{
  "id": "1d84ad0c",
  "name": "최희정",
  "profile_line": "여 28세 · 그 외 일반 영업원 · 서울 중랑구",
  "summary": "이 사람의 입장을 한두 문장으로 요약",
  "transcript": [
    {"phase": "경험", "q": "인터뷰어 질문", "a": "페르소나의 답"},
    {"phase": "반응", "q": "...", "a": "..."}
  ],
  "scores": {"problem": 3, "intent": 2, "self_serve": 4},
  "score_reasons": {
    "problem": "점수의 근거. 대화록의 어떤 답에서 나왔는지",
    "intent": "...",
    "self_serve": "..."
  },
  "current_alternative": "지금 이 문제를 어떻게 해결하고 있는지",
  "barriers": ["쓰지 않을 이유나 걸림돌"],
  "must_have": "꼭 있어야 한다고 한 것",
  "willingness_to_pay": "돈을 낼지, 낸다면 누가 얼마를, 어떤 조건에서",
  "key_quote": "대화록의 답에서 그대로 옮긴 한 문장",
  "suggested_change": "이 사람이 쓰려면 바뀌어야 할 점",
  "guesses": ["프로필에 없어 추측한 내용"]
}
```

- `phase`는 `경험`(서비스 설명 전 과거 행동 질문)과 `반응`(서비스 설명 후 질문) 중 하나입니다.
- 점수는 1~5의 정수입니다. `problem`은 문제 심각도, `intent`는 사용 의향, `self_serve`는 혼자 쓸 수 있는 정도입니다.
- `key_quote`는 `transcript`의 어느 `a`에 글자 그대로 들어 있어야 합니다.

## synthesis.json (스킬이 씀)

```json
{
  "verdict": "추천 | 조건부 추천 | 재설계 | 보류",
  "headline": "보고서 첫 줄에 들어갈 결론 한 문장",
  "verdict_reason": "판정 이유 두세 문장. 사람 이름을 들어 근거를 밝힘",
  "findings": ["인터뷰에서 확인한 것. 서너 개"],
  "common_barriers": [{"text": "여러 사람이 말한 걸림돌", "who": ["이름", "이름"]}],
  "redesign": ["인터뷰 뒤 바꿀 방향"],
  "mvp": "하루 안에 시연할 만한 가장 작은 범위",
  "field_questions": ["실제 고객에게 확인할 질문"],
  "limits": ["이번 가상 인터뷰의 한계"]
}
```

판정 기준:
- `추천`: 문제와 지금의 행동이 확인됐고, 쓰겠다는 사람이 여럿이며, 큰 걸림돌이 없음
- `조건부 추천`: 문제는 확인됐지만, 쓰려면 고쳐야 할 조건이 분명함
- `재설계`: 문제는 있지만, 지금 해법으로는 쓰지 않겠다는 반응이 많음
- `보류`: 문제 자체가 약하거나, 대상층이 데이터에 없어 판단할 수 없음

쓰지 않을 표현: "75%가 구매 의향"처럼 비율로 적은 문장, "검증 완료", "고객이 말했다". 가상 인터뷰라는 사실을 흐리는 표현은 모두 피합니다.
