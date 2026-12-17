한국인 합성 페르소나 100만 명으로 서비스 아이디어를 가상 고객 인터뷰하고 보고서를 만드는 Claude Code 플러그인입니다.

# persona-interview

서비스 아이디어와 대상층을 적으면, NVIDIA Nemotron-Personas-Korea의 합성 페르소나 100만 명 중 조건에 맞는 사람을 뽑아 한 사람씩 가상 인터뷰를 합니다. 결과로 판정(추천, 조건부 추천, 재설계, 보류)과 근거, 사람별 점수와 대화록, 실제 고객에게 확인할 질문을 담은 보고서가 나옵니다.

> 합성 페르소나를 AI가 연기한 가상 인터뷰입니다. 실제 고객의 발언이 아니므로, 질문을 다듬고 가설을 좁히는 연습용으로 쓰세요. 실제 고객을 만나 확인하기 전에는 근거로 쓰면 안 됩니다.

예시 보고서: [examples/20261217-banchan-share/report.html](examples/20261217-banchan-share/report.html) (서울 25~39세 1인 가구 직장인, 저녁 반찬 소분 공동구매)

## 준비물

- Claude Code (데스크톱 앱의 Code 탭이나 터미널). 인터뷰는 각자의 Claude 요금제 사용량으로 돌아가며, API 키는 필요 없습니다.
- Python 3.8 이상. 추가 패키지는 필요 없습니다.
- 인터넷 연결. 페르소나는 Hugging Face에서 실행할 때마다 조회합니다.

## 설치

Claude Code에서 다음 두 줄을 차례로 입력합니다.

```
/plugin marketplace add r0feynman/persona-interview
```

```
/plugin install persona-interview@persona-interview
```

저장소가 비공개라서, 저장소에 초대받고 초대를 수락한 팀원만 설치할 수 있습니다. 설치하는 컴퓨터의 git이 GitHub에 로그인되어 있어야 합니다(`gh auth login`이나 GitHub Desktop 로그인). 내려받은 폴더에서 바로 설치하려면 첫 줄 대신 `/plugin marketplace add /폴더/경로/persona-interview`를 씁니다. 설치한 뒤에는 Claude Code를 다시 시작합니다.

## 쓰는 법

```
/persona-interview:interview 동네 1인 가구 직장인이 반찬가게 대용량 반찬을 함께 주문하고 퇴근길 무인 보관함에서 1인분씩 받는 서비스. 대상은 서울 25~39세 1인 가구 직장인, 5명
```

1. 서비스 설명과 대상층을 적습니다. 빠진 것이 있으면 Claude가 묻습니다. 인원은 기본 5명, 최대 10명입니다.
2. Claude가 대상층을 데이터 조건으로 바꾸고, 해당 인원을 보여 준 뒤 진행할지 묻습니다.
3. 나이대와 성별이 고르게 섞이도록 페르소나를 뽑고, 한 사람씩 동시에 인터뷰합니다. 5명 기준으로 몇 분이 걸립니다.
4. 보고서가 현재 폴더 아래 `persona-interviews/<날짜-제목>/`에 생깁니다.

인터뷰 에이전트가 결과 파일을 쓸 때 파일 쓰기를 허용할지 묻는 창이 뜨면, 이번 세션 동안 허용하면 됩니다.

### 대상층으로 쓸 수 있는 조건

| 조건 | 예 |
|---|---|
| 시도, 시군구 | 서울, 전남 해남군, 경기 수원시 |
| 나이 | 19~99세 (19세 미만은 데이터에 없음) |
| 성별 | 남자, 여자 |
| 학력, 혼인, 가구 형태, 주거 형태 | 4년제 대학교, 미혼, 혼자 거주, 아파트 |
| 직업에 들어간 낱말 | 개발, 간호, 농업, 조리 |
| 서술에 들어간 낱말 | 반려견, 육아, 캠핑, 농사 |

외국인, 기업이나 기관, 소득 조건은 데이터에 없습니다. 이런 대상을 적으면 Claude가 가장 가까운 집단으로 바꾸고 보고서에 그 사실을 적습니다.

## 결과물

```
persona-interviews/20261217-0920-banchan-share/
  report.html       보고서 (브라우저로 열기, 인쇄하면 PDF)
  report.md         같은 내용의 마크다운
  transcripts/      사람별 대화록
  interviews/       사람별 인터뷰 결과(JSON)
  personas.csv      뽑힌 페르소나 원본
  sample.json       조건, 해당 인원, 뽑은 방법
```

Claude 데스크톱 앱처럼 아티팩트 게시 도구가 있는 환경에서는 보고서를 비공개 아티팩트로 올려 링크를 줍니다. 팀에 보여 주려면 claude.ai의 아티팩트 화면에서 공유 설정을 바꿉니다. 터미널에서는 `report.html` 파일을 나눠 주면 됩니다.

## 한계

- 페르소나는 공식 통계로 만든 합성 데이터이고, 답은 AI 모델이 연기한 것입니다. 실제 사람의 의견을 대신하지 못합니다.
- 인원이 적어서 지불 의향이나 사용률의 근거가 될 수 없습니다. 그래서 보고서는 비율을 쓰지 않습니다.
- 합성 페르소나는 틀에 박힌 묘사가 섞일 수 있습니다.

## 구성

```
.claude-plugin/marketplace.json
plugins/persona-interview/
  .claude-plugin/plugin.json
  agents/persona-interviewer.md        한 사람을 인터뷰하는 에이전트 (Sonnet)
  skills/interview/SKILL.md            전체 진행 순서
  skills/interview/scripts/personas.py 조건 검사, 인원 세기, 페르소나 뽑기
  skills/interview/scripts/report.py   결과 점검, 요약, 보고서 만들기
  skills/interview/references/         파일 형식, 질문지 틀
  skills/interview/data/values.json    조건에 쓸 수 있는 값
```

## 출처와 라이선스

- 데이터: [NVIDIA Nemotron-Personas-Korea](https://huggingface.co/datasets/nvidia/Nemotron-Personas-Korea), CC BY 4.0. 보고서를 나누거나 발표에 쓸 때 출처를 표시해야 합니다.
- 플러그인 코드: MIT 라이선스
