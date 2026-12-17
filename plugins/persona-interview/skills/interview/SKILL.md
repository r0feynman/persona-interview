---
name: interview
description: 한국인 합성 페르소나 100만 명(NVIDIA Nemotron-Personas-Korea)에서 대상층에 맞는 사람을 뽑아 서비스 아이디어를 가상 고객 인터뷰하고, 판정과 근거, 인터뷰 원문을 담은 보고서(HTML, 마크다운)를 만듭니다. 사용자가 서비스나 사업 아이디어를 가상 인터뷰, 페르소나 인터뷰, 가상 고객 검증, Mom Test 인터뷰로 점검하고 싶다고 할 때 씁니다.
argument-hint: "[서비스 설명과 대상층]"
allowed-tools: Bash(python3:*), Read, Write, Edit
---

# 페르소나 가상 인터뷰

사용자가 적은 서비스와 대상층으로 합성 페르소나를 뽑고, 한 사람씩 가상 인터뷰를 한 뒤 보고서를 만듭니다. 사용자에게는 한국어 합니다체로 짧게 알립니다.

사용자가 넘긴 내용: $ARGUMENTS

## 준비

- 이 스킬을 불러올 때 표시되는 기본 디렉터리(Base directory for this skill)를 `SKILL_DIR`로 부릅니다. 스크립트는 `python3 SKILL_DIR/scripts/...`로 실행합니다.
- `python3 --version`으로 Python 3.8 이상이 있는지 확인합니다. 없으면 설치하라고 안내하고 멈춥니다.
- 파일 형식은 `SKILL_DIR/references/schema.md`에 있습니다. 시작할 때 한 번 읽습니다.
- 실행 폴더 `RUN_DIR`은 현재 작업 폴더 아래 `persona-interviews/<YYYYMMDD-HHMM>-<영문 소문자 슬러그>`로 정하고, 절대 경로로 씁니다.

## 1. 입력 받기

다음 네 가지가 필요합니다.

1. 서비스 설명: 누구의 어떤 문제를 어떻게 푸는지
2. 대상층: 지역, 나이, 성별, 직업, 생활 형편 등. 말로 적어도 됩니다.
3. 인원: 기본 5명, 최대 10명
4. 더 묻고 싶은 질문(선택)

`$ARGUMENTS`에 서비스 설명이나 대상층이 빠져 있으면, 빠진 것을 한 번에 묻고 답을 기다립니다. 인원과 추가 질문은 사용자가 말하지 않으면 기본값(5명, 없음)으로 정합니다.

## 2. 대상층을 조건으로 바꾸기

1. `python3 SKILL_DIR/scripts/personas.py values`로 쓸 수 있는 칸과 값을 봅니다. 시군구 목록이 필요하면 `--column district --province 전남`처럼 봅니다.
2. 대상층을 `RUN_DIR/spec.json`으로 씁니다. 형식은 `personas.py`의 설명에 있습니다.
   - 직업은 `occupation_any`에 낱말로 넣습니다. 직업 칸에 "무직"이 많으므로, 일하는 사람이 대상이면 `"exclude_occupation": ["무직"]`을 넣습니다.
   - 생활 맥락(반려견, 육아, 캠핑, 농사 등)은 `text_any`에 넣습니다. 낱말을 너무 많이 넣으면 조회가 느려지므로 3개 이하로 씁니다.
   - 데이터에는 19세 이상 한국인만 있습니다. 19세 미만, 외국인, 기업이나 기관, 소득 조건처럼 데이터에 없는 대상은 가장 가까운 집단으로 바꾸고, 그 사실을 `input.json`의 `target_note`에 적습니다.
3. `python3 SKILL_DIR/scripts/personas.py count --spec RUN_DIR/spec.json`으로 해당 인원을 셉니다.
   - 0명이거나 요청 인원보다 적으면 조건을 넓혀 다시 셉니다(키워드 줄이기, 나이 범위 넓히기, 지역 넓히기).
   - 오류가 나면 메시지를 읽고 조건을 고칩니다. Hugging Face가 응답하지 않으면 잠시 뒤 한 번 더 시도하고, 그래도 안 되면 사용자에게 알리고 멈춥니다.
4. 사용자에게 바꾼 조건을 한두 줄로 보여 주고(예: "서울, 25~39세, 반려견·반려묘 언급, 무직 제외: 1,178명"), AskUserQuestion으로 진행 여부를 묻습니다. 선택지는 "이대로 진행 (추천)"과 "조건 고치기"입니다.

## 3. 페르소나 뽑기

```bash
python3 SKILL_DIR/scripts/personas.py sample --spec RUN_DIR/spec.json --n <인원> --out RUN_DIR
```

나이대와 성별이 고르게 섞이도록 뽑습니다. 출력된 목록(이름, 성별, 나이, 지역, 직업)을 사용자에게 보여 줍니다.

## 4. 질문지와 입력 파일 쓰기

- `SKILL_DIR/references/interview-guide.md`의 틀을 바탕으로 `RUN_DIR/guide.md`를 씁니다. 질문은 대상층이 알아듣는 말로 고치고, 사용자가 더한 질문을 넣습니다.
- `RUN_DIR/input.json`을 schema.md 형식으로 씁니다.

## 5. 인터뷰하기

- 한 메시지 안에서 Agent 도구를 페르소나 수만큼 **동시에** 부릅니다. 에이전트 종류는 이 플러그인의 `persona-interviewer`입니다. 목록에는 `persona-interview:persona-interviewer`처럼 플러그인 이름이 붙어 보일 수 있습니다.
- 각 에이전트에게 주는 프롬프트: `RUN_DIR=<절대 경로>, id=<페르소나 id>. 지침대로 이 페르소나를 인터뷰하고 RUN_DIR/interviews/<id>.json에 저장하세요.`
- 이 에이전트 종류를 찾을 수 없으면, general-purpose 에이전트에 `SKILL_DIR/../../agents/persona-interviewer.md`의 본문(앞부분 설정 아래)을 그대로 붙이고 위 프롬프트를 이어 붙입니다. 모델은 sonnet으로 지정합니다.
- 모두 끝나면 확인합니다.

```bash
python3 SKILL_DIR/scripts/report.py check RUN_DIR
```

- 파일이 없거나 JSON이 깨진 사람은 그 사람만 한 번 더 인터뷰합니다. 두 번째도 실패하면 빼고 진행하고, 보고서에 빠진 사람으로 남깁니다.
- `key_quote`가 대화록에 없다고 나오면, check가 보여 주는 후보 문장 중 하나로 `key_quote`를 Edit으로 고칩니다. 다른 내용은 고치지 않습니다.

## 6. 종합 판단 쓰기

```bash
python3 SKILL_DIR/scripts/report.py digest RUN_DIR
```

요약을 읽고 `RUN_DIR/synthesis.json`을 schema.md 형식과 판정 기준대로 씁니다.

- 판정은 인터뷰 내용에 정직하게 맞춥니다. 반응이 나쁘면 `재설계`나 `보류`를 씁니다.
- 근거에는 사람 이름을 들고, 대화록에 없는 말을 지어내지 않습니다.
- 비율("5명 중 60%")이나 "검증 완료" 같은 표현을 쓰지 않습니다.
- `field_questions`에는 실제 고객을 만나 확인할 질문을 3~5개 씁니다.

## 7. 보고서 만들기

```bash
python3 SKILL_DIR/scripts/report.py build RUN_DIR
```

`report.html`, `report.md`, `transcripts/`가 생깁니다.

## 8. 공유

- 이 세션에 Claude 아티팩트 게시 도구(이름에 `claude-artifacts`가 들어간 도구, 예: `publish_files`)가 있으면, 그 서버의 안내를 따라 `RUN_DIR/report.html`을 새 아티팩트로 게시합니다. 제목은 `가상 인터뷰: <title>`입니다. 아티팩트는 처음에 본인만 볼 수 있고, 팀에 공유하려면 claude.ai의 아티팩트 화면에서 공유 설정을 바꿔야 한다고 알립니다.
- 그런 도구가 없으면 `report.html` 경로를 알려 주고, 브라우저로 열거나 파일을 팀에 나눠 주라고 안내합니다.

## 9. 마무리 메시지

다음 순서로 짧게 씁니다.

1. 판정과 결론 한 문장
2. 인터뷰에서 확인한 것 두세 가지
3. 보고서 위치(아티팩트 링크 또는 파일 경로)
4. "합성 페르소나를 AI가 연기한 가상 인터뷰이므로, 실제 고객 확인 전에는 근거로 쓰지 마세요"라는 한계
