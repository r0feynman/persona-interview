#!/usr/bin/env python3
"""가상 인터뷰 결과를 점검하고, 요약하고, 보고서로 만듭니다.

사용법:
  report.py check  RUN_DIR   인터뷰 파일이 모두 있고 형식이 맞는지, 인용이 대화록에 있는지 확인
  report.py digest RUN_DIR   종합 판단을 쓰기 위한 요약 출력
  report.py build  RUN_DIR   report.html, report.md, transcripts/*.md 만들기

표준 라이브러리만 씁니다.
"""
import html
import json
import os
import re
import statistics
import sys
import time

DIMS = [("problem", "문제 심각도"), ("intent", "사용 의향"), ("self_serve", "혼자 쓸 수 있음")]
VERDICTS = ["추천", "조건부 추천", "재설계", "보류"]
REQUIRED = ["id", "name", "summary", "transcript", "scores", "key_quote"]
DATASET_URL = "https://huggingface.co/datasets/nvidia/Nemotron-Personas-Korea"


def die(msg, code=2):
    print(f"오류: {msg}", file=sys.stderr)
    sys.exit(code)


def load(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default
    except json.JSONDecodeError as e:
        raise ValueError(f"JSON 형식 오류({e.msg}, {e.lineno}행 {e.colno}열)")


def squash(s):
    return re.sub(r"\s+", " ", str(s or "")).strip()


def quote_ok(itv):
    q = squash(itv.get("key_quote"))
    if not q:
        return False
    answers = " ".join(squash(t.get("a")) for t in itv.get("transcript") or [])
    return q in answers or q.rstrip(".!?…") in answers


def sentences(itv, limit=4):
    out = []
    for t in itv.get("transcript") or []:
        for s in re.split(r"(?<=[.!?…])\s+", squash(t.get("a"))):
            if 12 <= len(s) <= 90:
                out.append(s)
    out.sort(key=len, reverse=True)
    return out[:limit]


def problems_of(itv, pid):
    errs = [f"{k} 없음" for k in REQUIRED if not itv.get(k)]
    if itv.get("id") and itv["id"] != pid:
        errs.append(f"id가 파일 이름과 다름({itv['id']})")
    sc = itv.get("scores") or {}
    for k, label in DIMS:
        v = sc.get(k)
        if not isinstance(v, int) or not 1 <= v <= 5:
            errs.append(f"{label} 점수가 1~5 정수가 아님({v!r})")
    tr = itv.get("transcript") or []
    if tr and not all(isinstance(t, dict) and t.get("q") and t.get("a") for t in tr):
        errs.append("transcript 항목에 q나 a가 빠짐")
    if len(tr) < 5:
        errs.append(f"대화가 너무 짧음({len(tr)}쌍)")
    return errs


def gather(run):
    sample = load(os.path.join(run, "sample.json"))
    if not sample:
        die(f"{run}/sample.json이 없습니다. personas.py sample을 먼저 실행하세요.")
    ok, bad = [], []
    for p in sample["personas"]:
        path = os.path.join(run, "interviews", p["id"] + ".json")
        try:
            itv = load(path)
        except ValueError as e:
            bad.append((p, [str(e)]))
            continue
        if itv is None:
            bad.append((p, ["파일 없음"]))
            continue
        errs = problems_of(itv, p["id"])
        if errs:
            bad.append((p, errs))
        else:
            itv["_quote_ok"] = quote_ok(itv)
            itv["_persona"] = p
            # 프로필 줄은 에이전트가 쓴 값 대신 데이터에서 만듭니다. 서술과 직업 칸이 다를 때가 있기 때문입니다.
            itv["profile_line"] = f"{p['sex'][:1]} {p['age']}세 · {p['occupation']} · {p['district'].replace('-', ' ')}"
            ok.append(itv)
    return sample, ok, bad


def cmd_check(run):
    sample, ok, bad = gather(run)
    print(f"인터뷰 {len(sample['personas'])}명 중 형식이 맞는 {len(ok)}명, 문제가 있는 {len(bad)}명")
    for itv in ok:
        s = itv["scores"]
        mark = "" if itv["_quote_ok"] else "  ← key_quote가 대화록에 없음"
        print(f"- OK {itv['id']} {itv['name']}: 문제 {s['problem']} 의향 {s['intent']} 혼자 {s['self_serve']}{mark}")
        if not itv["_quote_ok"]:
            for c in sentences(itv):
                print(f"    후보: {c}")
    for p, errs in bad:
        print(f"- 다시 필요 {p['id']} {p['name']}: {'; '.join(errs)}")
    sys.exit(0 if not bad and all(i["_quote_ok"] for i in ok) else 1)


def median(vals):
    m = statistics.median(vals)
    return int(m) if float(m).is_integer() else round(m, 1)


def cmd_digest(run):
    inp = load(os.path.join(run, "input.json"), {}) or {}
    sample, ok, bad = gather(run)
    print(f"# 서비스: {inp.get('title', '')}")
    print(f"설명: {squash(inp.get('service'))}")
    print(f"문제 가설: {squash(inp.get('problem_hypothesis'))}")
    print(f"대상층: {squash(inp.get('target_text'))} / 조건에 맞는 인원 {sample.get('total_matched', 0):,}명 / 인터뷰 {len(ok)}명")
    if inp.get("target_note"):
        print(f"대상층 메모: {inp['target_note']}")
    if bad:
        print("빠진 사람: " + ", ".join(f"{p['name']}({'; '.join(e)})" for p, e in bad))
    if ok:
        for k, label in DIMS:
            vals = [i["scores"][k] for i in ok]
            print(f"{label}: 중앙값 {median(vals)}, 분포 {sorted(vals)}")
    for i in ok:
        s = i["scores"]
        print(f"\n## {i['name']} ({i.get('profile_line', '')})")
        print(f"점수: 문제 {s['problem']} / 의향 {s['intent']} / 혼자 {s['self_serve']}")
        for k, label in DIMS:
            r = (i.get("score_reasons") or {}).get(k)
            if r:
                print(f"- {label} 근거: {squash(r)}")
        print(f"요약: {squash(i.get('summary'))}")
        print(f"지금 쓰는 방법: {squash(i.get('current_alternative'))}")
        print(f"걸림돌: {' / '.join(squash(b) for b in i.get('barriers') or [])}")
        print(f"꼭 있어야 할 것: {squash(i.get('must_have'))}")
        print(f"지불 의향: {squash(i.get('willingness_to_pay'))}")
        print(f"바꾼다면: {squash(i.get('suggested_change'))}")
        print(f"핵심 발언: {squash(i.get('key_quote'))}{'' if i['_quote_ok'] else ' (대화록에서 확인되지 않음)'}")
        for t in i["transcript"]:
            if t.get("phase") == "반응":
                a = squash(t["a"])
                print(f"  Q. {squash(t['q'])}\n  A. {a[:220]}{'…' if len(a) > 220 else ''}")


# ---------- 보고서 ----------

def e(s):
    return html.escape(str(s if s is not None else ""), quote=True)


def age_band(a):
    a = int(a)
    if a < 30:
        return "20대 이하"
    if a >= 70:
        return "70대 이상"
    return f"{a // 10 * 10}대"


def describe_conditions(sample):
    r = sample.get("resolved") or {}
    out = []
    if r.get("districts"):
        out.append("시군구: " + ", ".join(d.replace("-", " ") for d in r["districts"]))
    if r.get("provinces"):
        out.append("시도: " + ", ".join(r["provinces"]))
    if r.get("age_min") is not None or r.get("age_max") is not None:
        out.append(f"나이: {r.get('age_min', 19)}~{r.get('age_max', 99)}세")
    if r.get("sex"):
        out.append(f"성별: {r['sex']}")
    names = {"education_level": "학력", "family_type": "가구 형태", "housing_type": "주거", "marital_status": "혼인"}
    for k, label in names.items():
        if r.get(k):
            out.append(f"{label}: " + ", ".join(r[k]))
    if r.get("occupation_any"):
        out.append("직업에 들어간 낱말: " + ", ".join(r["occupation_any"]))
    if r.get("exclude_occupation"):
        out.append("뺀 직업: " + ", ".join(r["exclude_occupation"]))
    if r.get("text_any"):
        out.append("서술에 들어간 낱말: " + ", ".join(r["text_any"]))
    return out or ["조건 없음(전국 100만 명 전체)"]


def build_md(inp, sample, ok, bad, syn, created):
    L = []
    title = inp.get("title") or "서비스 아이디어"
    L += [f"# 가상 인터뷰 보고서: {title}", "",
          "> 합성 페르소나를 AI가 연기한 가상 인터뷰입니다. 실제 고객의 발언이 아니므로, 실제 고객을 만나 확인하기 전에는 근거로 쓰지 마세요.", "",
          f"**판정(가상 인터뷰 기준): {syn.get('verdict', '')}**", "", syn.get("headline", ""), "",
          syn.get("verdict_reason", ""), "", "## 인터뷰에서 확인한 것", ""]
    L += [f"- {x}" for x in syn.get("findings") or []]
    if syn.get("common_barriers"):
        L += ["", "## 여러 사람이 말한 걸림돌", ""]
        L += [f"- {b.get('text', '')} ({', '.join(b.get('who') or [])})" for b in syn["common_barriers"]]
    if syn.get("redesign"):
        L += ["", "## 바꿀 방향", ""] + [f"- {x}" for x in syn["redesign"]]
    if syn.get("mvp"):
        L += ["", f"**하루 MVP:** {syn['mvp']}"]
    L += ["", "## 실제 고객에게 확인할 질문", ""]
    L += [f"{n}. {q}" for n, q in enumerate(syn.get("field_questions") or [], 1)]
    L += ["", "## 사람별 결과", ""]
    for i in ok:
        s = i["scores"]
        L += [f"### {i['name']} ({i.get('profile_line', '')})", "",
              f"- 점수: 문제 심각도 {s['problem']}, 사용 의향 {s['intent']}, 혼자 쓸 수 있음 {s['self_serve']}",
              f"- 요약: {i.get('summary', '')}",
              f"- 핵심 발언(가상): \"{i.get('key_quote', '')}\"" + ("" if i["_quote_ok"] else " (대화록에서 확인되지 않음)"),
              f"- 지금 쓰는 방법: {i.get('current_alternative', '')}",
              f"- 걸림돌: {' / '.join(i.get('barriers') or [])}",
              f"- 지불 의향: {i.get('willingness_to_pay', '')}",
              f"- 바꾼다면: {i.get('suggested_change', '')}",
              f"- 대화록: transcripts/{i['id']}.md", ""]
    if bad:
        L += ["빠진 사람: " + ", ".join(p["name"] for p, _ in bad), ""]
    L += ["## 대상층과 표본", "",
          f"- 입력한 대상층: {inp.get('target_text', '')}"]
    if inp.get("target_note"):
        L.append(f"- 대상층 메모: {inp['target_note']}")
    L += [f"- {c}" for c in describe_conditions(sample)]
    L += [f"- 조건에 맞는 인원: {sample.get('total_matched', 0):,}명 중 {len(ok)}명 인터뷰 (seed {sample.get('seed')})", ""]
    if syn.get("limits"):
        L += ["## 한계", ""] + [f"- {x}" for x in syn["limits"]] + [""]
    L += ["## 출처", "",
          f"- 데이터: NVIDIA Nemotron-Personas-Korea ({DATASET_URL}), CC BY 4.0",
          f"- 만든 날짜: {created}. persona-interview 플러그인으로 만들었습니다.", ""]
    return "\n".join(L)


def transcript_md(i):
    L = [f"# {i['name']} 가상 인터뷰", "", f"{i.get('profile_line', '')}", "",
         "> 합성 페르소나를 AI가 연기한 가상 인터뷰입니다.", ""]
    phase = None
    for t in i["transcript"]:
        if t.get("phase") != phase:
            phase = t.get("phase")
            L += [f"## {'서비스 설명 전: 경험' if phase == '경험' else '서비스 설명 후: 반응'}", ""]
        L += [f"**Q.** {t['q']}", "", f"**A.** {t['a']}", ""]
    if i.get("guesses"):
        L += ["## 프로필에 없어 추측한 내용", ""] + [f"- {g}" for g in i["guesses"]]
    return "\n".join(L)


CSS = """
:root{color-scheme:light dark;--bg:light-dark(#ffffff,#0b1726);--ink:light-dark(#10223a,#e8f0f8);--mut:light-dark(#4d6075,#9fb2c6);--pan:light-dark(#eef6fb,#12243a);--line:light-dark(#d5e3ee,#24405c);--sky:light-dark(#4fb3e8,#1f5f86);--skyink:light-dark(#10223a,#f2f8fd);--acc:#ff7a1a;--track:light-dark(#dbe9f3,#1c3550)}
:root[data-theme=light]{color-scheme:light}:root[data-theme=dark]{color-scheme:dark}
*{box-sizing:border-box;min-width:0}
html{scroll-padding-top:72px}
body{margin:0;background:var(--bg);color:var(--ink);font:16.5px/1.65 "Noto Sans KR","Inter",system-ui,-apple-system,sans-serif;overflow-x:clip;word-break:keep-all;overflow-wrap:break-word}
.band{padding-block:clamp(28px,4vw,60px);padding-inline:max(5vw,16px)}
.in{max-width:1240px;margin:0 auto}
h1,h2,h3{margin:0 0 .5em;line-height:1.15;font-weight:800}
h1{font-size:clamp(28px,4vw,48px);line-height:1.12}
h2{font-size:clamp(22px,2.6vw,32px)}
h3{font-size:19px;font-weight:700}
p{margin:0 0 1em;max-width:72ch}
ul,ol{margin:0 0 1em;padding-left:1.25em}li{margin:.3em 0}
a{color:inherit;text-underline-offset:3px}
.num{font-family:"Outfit","Noto Sans KR",sans-serif;font-weight:600}
.top{background:var(--sky);color:var(--skyink)}
.warn{display:inline-block;font-size:14px;font-weight:500;background:light-dark(rgba(255,255,255,.55),rgba(0,0,0,.25));padding:6px 12px;border-radius:8px;margin-bottom:18px}
.kicker{font-size:15px;font-weight:700;margin:0 0 8px}
.verdict{display:inline-flex;gap:10px;align-items:center;flex-wrap:wrap;margin:6px 0 22px}
.chip{background:var(--acc);color:#fff;font-weight:800;padding:6px 16px;border-radius:999px;font-size:18px}
.chip+span{font-size:14px;font-weight:500}
.figs{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:14px 24px}
.figs b{display:block;font-size:clamp(28px,3.4vw,42px);line-height:1.05}
.figs span{font-size:14px}
.dist{display:grid;gap:16px;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr));margin-top:clamp(22px,3vw,36px)}
.dcard{background:var(--bg);color:var(--ink);border-radius:14px;padding:16px 18px}
.dcard h3{font-size:16px;margin:0 0 10px}
.drow{display:grid;grid-template-columns:2em minmax(0,1fr);gap:8px;align-items:center;padding:4px 0;border-top:1px solid var(--line)}
.drow:first-of-type{border-top:0}
.drow .n{color:var(--mut);font-size:14px}
.ppl{display:flex;flex-wrap:wrap;gap:4px}
.p{font-size:13px;background:var(--pan);border-radius:999px;padding:2px 9px}
.hi .p{background:var(--acc);color:#fff}
nav.scroll{display:flex;gap:4px;padding:8px max(5vw,16px);border-bottom:1px solid var(--line);background:var(--bg);white-space:nowrap;overflow-x:auto}
nav a{flex:none;padding:10px 12px;border-radius:999px;text-decoration:none;font-size:15px;color:var(--mut)}
nav a:hover,nav a:focus-visible{background:var(--pan);color:var(--ink);outline:none}
@media(min-width:900px){nav.scroll{position:sticky;top:0;z-index:5}}
.alt{background:var(--pan)}
.two{display:grid;gap:clamp(20px,3vw,44px);grid-template-columns:repeat(auto-fit,minmax(min(100%,380px),1fr))}
.big{font-size:clamp(19px,2vw,23px);font-weight:600;line-height:1.5}
.k{font-size:14px;color:var(--mut);font-weight:700;margin:0 0 6px}
.card{background:var(--bg);border-radius:14px;padding:20px}
.band:not(.alt) .card{background:var(--pan)}
.bar{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:6px 12px;padding:12px 0;border-bottom:1px solid var(--line)}
.bar .who{grid-column:1/-1;display:flex;flex-wrap:wrap;gap:4px}
.mvp{background:var(--ink);color:var(--bg);border-radius:12px;padding:14px 18px;margin-top:14px}
.mvp b{color:var(--acc)}
.fq{counter-reset:q;list-style:none;padding:0;display:grid;gap:12px}
.fq li{counter-increment:q;background:var(--bg);border-radius:12px;padding:14px 16px 14px 56px;position:relative;font-size:17px;font-weight:500}
.fq li::before{content:counter(q);position:absolute;left:16px;top:12px;width:28px;height:28px;border-radius:50%;background:var(--acc);color:#fff;display:grid;place-items:center;font:600 15px "Outfit",sans-serif}
.grid{display:grid;gap:18px;grid-template-columns:repeat(auto-fit,minmax(min(100%,330px),1fr))}
.pc h3{margin:0}
.pc .m{font-size:14px;color:var(--mut);margin:2px 0 12px}
.mini{display:grid;grid-template-columns:7.5em minmax(0,1fr) 1.4em;gap:8px;align-items:center;font-size:14px;margin:4px 0}
.mini b{text-align:end}
.track{height:10px;background:var(--track);border-radius:5px;overflow:hidden}
.track i{display:block;height:100%;background:var(--sky);border-radius:5px}
blockquote{margin:14px 0;padding:0;font-size:17px;font-weight:600;line-height:1.5}
blockquote small{display:block;font-size:12.5px;font-weight:500;color:var(--mut);margin-top:4px}
.kv{font-size:15px;margin:6px 0}
.kv b{color:var(--mut);font-weight:700;margin-right:6px}
details{margin-top:12px}
summary{cursor:pointer;min-height:44px;display:flex;align-items:center;font-weight:700;color:var(--acc)}
summary:focus-visible{outline:2px solid var(--acc);outline-offset:2px;border-radius:6px}
.qa{list-style:none;padding:0;margin:4px 0 0;font-size:15px}
.qa li{margin:0 0 10px}
.qa .q{color:var(--mut)}
.qa .ph{font-size:13px;font-weight:700;color:var(--mut);margin:14px 0 6px;border-top:1px solid var(--line);padding-top:10px}
.comp{display:grid;grid-template-columns:7em minmax(0,1fr) 2.5em;gap:10px;align-items:center;padding:6px 0;font-size:15px}
.comp b{text-align:end}
.warnline{color:var(--acc);font-weight:700;font-size:14px}
button{font:inherit;font-weight:700;min-height:44px;padding:0 18px;border-radius:10px;border:0;background:var(--ink);color:var(--bg);cursor:pointer}
button:focus-visible{outline:3px solid var(--acc);outline-offset:2px}
.small{font-size:14px;color:var(--mut)}
@media print{nav.scroll,button{display:none}.band{padding-block:18px}.top{background:#fff;color:#000}.dcard,.card{border:1px solid #ccc}}
@media(prefers-reduced-motion:reduce){*{transition:none!important}}
"""


def mini_bars(scores):
    out = []
    for k, label in DIMS:
        v = int(scores.get(k, 0))
        out.append(f'<div class="mini"><span>{label}</span><div class="track"><i style="width:{v * 20}%"></i></div><b class="num">{v}</b></div>')
    return "".join(out)


def build_html(inp, sample, ok, bad, syn, md, created):
    title = inp.get("title") or "서비스 아이디어"
    verdict = syn.get("verdict", "")
    figs = [(f"{sample.get('total_matched', 0):,}명", "조건에 맞는 페르소나"), (f"{len(ok)}명", "가상 인터뷰")]
    for k, label in DIMS[:2]:
        if ok:
            figs.append((str(median([i["scores"][k] for i in ok])), f"{label} 중앙값 (1~5)"))
    fig_html = "".join(f'<div><b class="num">{e(a)}</b><span>{e(b)}</span></div>' for a, b in figs)

    dist = []
    for k, label in DIMS:
        rows = []
        for v in range(5, 0, -1):
            names = [i["name"] for i in ok if i["scores"][k] == v]
            chips = "".join(f'<span class="p">{e(n)}</span>' for n in names)
            rows.append(f'<div class="drow {"hi" if v >= 4 else ""}"><span class="n num">{v}점</span><div class="ppl">{chips}</div></div>')
        dist.append(f'<div class="dcard"><h3>{label}</h3>{"".join(rows)}</div>')

    findings = "".join(f"<li>{e(x)}</li>" for x in syn.get("findings") or [])
    barriers = "".join(
        f'<div class="bar"><span>{e(b.get("text", ""))}</span><span class="small num">{len(b.get("who") or [])}명</span>'
        f'<div class="who">{"".join(f"<span class=p>{e(w)}</span>" for w in b.get("who") or [])}</div></div>'
        for b in syn.get("common_barriers") or [])
    redesign = "".join(f"<li>{e(x)}</li>" for x in syn.get("redesign") or [])
    mvp = f'<div class="mvp"><b>하루 MVP</b> {e(syn["mvp"])}</div>' if syn.get("mvp") else ""
    fq = "".join(f"<li>{e(q)}</li>" for q in syn.get("field_questions") or [])

    cards = []
    for i in ok:
        qa, phase = [], None
        for t in i["transcript"]:
            if t.get("phase") != phase:
                phase = t.get("phase")
                qa.append(f'<li class="ph">{"서비스 설명 전: 경험" if phase == "경험" else "서비스 설명 후: 반응"}</li>')
            qa.append(f'<li><div class="q">Q. {e(t["q"])}</div><div>A. {e(t["a"])}</div></li>')
        quote = (f'<blockquote>“{e(i.get("key_quote"))}”<small>가상 발언입니다. 실제 인물의 말이 아닙니다.</small></blockquote>'
                 if i["_quote_ok"] else '<p class="warnline">핵심 발언이 대화록에서 확인되지 않아 싣지 않았습니다.</p>')
        guesses = ""
        if i.get("guesses"):
            guesses = '<p class="small">프로필에 없어 추측한 내용: ' + e(" / ".join(i["guesses"])) + "</p>"
        cards.append(
            f'<article class="card pc" id="p-{e(i["id"])}"><h3>{e(i["name"])}</h3><p class="m">{e(i.get("profile_line", ""))}</p>'
            f'{mini_bars(i["scores"])}{quote}<p>{e(i.get("summary", ""))}</p>'
            f'<p class="kv"><b>지금 쓰는 방법</b>{e(i.get("current_alternative", ""))}</p>'
            f'<p class="kv"><b>걸림돌</b>{e(" / ".join(i.get("barriers") or []))}</p>'
            f'<p class="kv"><b>꼭 있어야 할 것</b>{e(i.get("must_have", ""))}</p>'
            f'<p class="kv"><b>지불 의향</b>{e(i.get("willingness_to_pay", ""))}</p>'
            f'<p class="kv"><b>바꾼다면</b>{e(i.get("suggested_change", ""))}</p>{guesses}'
            f'<details><summary>대화록 보기</summary><ul class="qa">{"".join(qa)}</ul></details></article>')
    missing = ""
    if bad:
        missing = '<p class="warnline">인터뷰를 마치지 못해 빠진 사람: ' + e(", ".join(p["name"] for p, _ in bad)) + "</p>"

    bands = {}
    for i in ok:
        p = i["_persona"]
        bands[(age_band(p["age"]), p["sex"])] = bands.get((age_band(p["age"]), p["sex"]), 0) + 1
    comp = "".join(
        f'<div class="comp"><span>{e(a)} {e(s)}</span><div class="track"><i style="width:{c / max(len(ok), 1) * 100:.0f}%"></i></div><b class="num">{c}명</b></div>'
        for (a, s), c in sorted(bands.items()))
    occs = ", ".join(sorted({i["_persona"]["occupation"] for i in ok}))
    conds = "".join(f"<li>{e(c)}</li>" for c in describe_conditions(sample))
    note = f"<p><b>대상층 메모</b> {e(inp['target_note'])}</p>" if inp.get("target_note") else ""
    limits = "".join(f"<li>{e(x)}</li>" for x in syn.get("limits") or [])

    md_json = json.dumps(md, ensure_ascii=False).replace("<", "\\u003c")
    search = ("합성 페르소나와 진행한 가상 고객 인터뷰 보고서입니다. 서비스 아이디어에 대한 판정과 근거, 사람별 점수와 대화록, "
              "실제 고객에게 확인할 질문을 담고 있습니다. 하늘색 머리 띠에 결론과 핵심 수치가 있고, 아래에 점수 분포와 사람별 카드가 있습니다. "
              "고객 검증 보고서, 사용자 인터뷰 요약이라고도 부를 수 있습니다.")

    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>가상 인터뷰: {e(title)}</title>
<meta name="claude:search" content="{e(search)}">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Noto+Sans+KR:wght@400;500;700;800&family=Outfit:wght@600&display=swap" rel="stylesheet">
<style>{CSS}</style>
</head>
<body>
<header class="band top">
<div class="in">
<div class="warn">합성 페르소나를 AI가 연기한 가상 인터뷰입니다. 실제 고객의 발언이 아니므로, 실제 고객을 만나 확인하기 전에는 근거로 쓰지 마세요.</div>
<p class="kicker">가상 인터뷰 보고서 · {e(title)}</p>
<h1>{e(syn.get("headline", ""))}</h1>
<div class="verdict"><span class="chip">{e(verdict)}</span><span>판정은 가상 인터뷰 기준입니다</span></div>
<div class="figs">{fig_html}</div>
<div class="dist">{"".join(dist)}</div>
</div>
</header>
<nav class="scroll" aria-label="섹션"><a href="#why">판정 근거</a><a href="#barriers">걸림돌과 바꿀 방향</a><a href="#field">실제로 확인할 질문</a><a href="#people">사람별 결과</a><a href="#sample">대상층과 표본</a><a href="#method">방법과 한계</a></nav>
<main>
<section class="band" id="why"><div class="in two">
<div><p class="k">판정 근거</p><p class="big">{e(syn.get("verdict_reason", ""))}</p></div>
<div><p class="k">인터뷰에서 확인한 것</p><ul>{findings}</ul></div>
</div></section>
<section class="band alt" id="barriers"><div class="in two">
<div><h2>여러 사람이 같은 걸림돌을 말했습니다</h2>{barriers or '<p class="small">여러 사람이 함께 말한 걸림돌은 없었습니다.</p>'}</div>
<div><h2>바꿀 방향</h2><ul>{redesign}</ul>{mvp}</div>
</div></section>
<section class="band" id="field"><div class="in">
<h2>실제 고객을 만나 이 질문부터 확인하세요</h2>
<p class="small">가상 인터뷰는 질문을 다듬는 연습입니다. 아래 질문으로 실제 대상층을 만나 확인해야 결론을 쓸 수 있습니다.</p>
<ol class="fq">{fq}</ol>
</div></section>
<section class="band alt" id="people"><div class="in">
<h2>사람별 결과</h2>{missing}
<div class="grid">{"".join(cards)}</div>
</div></section>
<section class="band" id="sample"><div class="in two">
<div><h2>대상층과 표본</h2>
<p><b>입력한 대상층</b> {e(inp.get("target_text", ""))}</p>{note}
<ul>{conds}</ul>
<p>조건에 맞는 <b class="num">{sample.get("total_matched", 0):,}</b>명 중, 나이대와 성별이 고르게 섞이도록 {len(ok)}명을 뽑았습니다. (seed {e(sample.get("seed"))})</p>
<p class="small">직업: {e(occs)}</p></div>
<div><p class="k">인터뷰한 사람의 나이대와 성별</p>{comp}</div>
</div></section>
<section class="band alt" id="method"><div class="in two">
<div><h2>방법과 한계</h2>
<p>NVIDIA Nemotron-Personas-Korea의 합성 페르소나 100만 명 중 조건에 맞는 사람을 뽑았습니다. AI 에이전트가 한 사람씩 따로 인터뷰어와 페르소나를 연기했고, 서비스를 설명하기 전에는 과거 경험만 묻는 The Mom Test 방식을 따랐습니다. 점수는 각 페르소나가 1~5점으로 답했습니다.</p>
<ul>{limits}</ul></div>
<div><h2>출처</h2>
<p>데이터: <a href="{DATASET_URL}">NVIDIA Nemotron-Personas-Korea</a> (CC BY 4.0). 이 보고서를 나누거나 발표에 쓸 때 출처를 함께 표시하세요.</p>
<p class="small">만든 날짜 {e(created)} · persona-interview 플러그인</p>
<button type="button" id="copy">보고서를 마크다운으로 복사</button>
</div>
</div></section>
</main>
<script type="application/json" id="md">{md_json}</script>
<script>
{{
const b=document.getElementById("copy");
b.addEventListener("click",async()=>{{try{{await navigator.clipboard.writeText(JSON.parse(document.getElementById("md").textContent));b.textContent="복사했습니다"}}catch(err){{b.textContent="복사하지 못했습니다. report.md 파일을 쓰세요"}}setTimeout(()=>{{b.textContent="보고서를 마크다운으로 복사"}},2500)}});
addEventListener("beforeprint",()=>document.querySelectorAll("details").forEach(d=>d.open=true));
}}
</script>
</body>
</html>
"""


def cmd_build(run):
    inp = load(os.path.join(run, "input.json"), {}) or {}
    try:
        syn = load(os.path.join(run, "synthesis.json"))
    except ValueError as err:
        die(f"synthesis.json {err}")
    if not syn:
        die("synthesis.json이 없습니다. digest를 읽고 먼저 쓰세요.")
    if syn.get("verdict") not in VERDICTS:
        die(f"verdict는 {VERDICTS} 중 하나여야 합니다. 지금 값: {syn.get('verdict')!r}")
    sample, ok, bad = gather(run)
    if not ok:
        die("형식이 맞는 인터뷰가 하나도 없습니다. check를 먼저 실행하세요.")
    created = time.strftime("%Y-%m-%d %H:%M")
    os.makedirs(os.path.join(run, "transcripts"), exist_ok=True)
    for i in ok:
        with open(os.path.join(run, "transcripts", i["id"] + ".md"), "w", encoding="utf-8") as f:
            f.write(transcript_md(i))
    md = build_md(inp, sample, ok, bad, syn, created)
    with open(os.path.join(run, "report.md"), "w", encoding="utf-8") as f:
        f.write(md)
    with open(os.path.join(run, "report.html"), "w", encoding="utf-8") as f:
        f.write(build_html(inp, sample, ok, bad, syn, md, created))
    print(f"보고서를 만들었습니다: {os.path.join(os.path.abspath(run), 'report.html')}")
    print(f"마크다운: {os.path.join(os.path.abspath(run), 'report.md')} / 대화록 {len(ok)}개: transcripts/")
    if bad:
        print("빠진 사람: " + ", ".join(p["name"] for p, _ in bad))
    unq = [i["name"] for i in ok if not i["_quote_ok"]]
    if unq:
        print("핵심 발언이 대화록에 없어 싣지 않은 사람: " + ", ".join(unq))


def main():
    if len(sys.argv) != 3 or sys.argv[1] not in ("check", "digest", "build"):
        print(__doc__)
        sys.exit(2)
    run = sys.argv[2]
    if not os.path.isdir(run):
        die(f"실행 폴더가 없습니다: {run}")
    {"check": cmd_check, "digest": cmd_digest, "build": cmd_build}[sys.argv[1]](run)


if __name__ == "__main__":
    main()
