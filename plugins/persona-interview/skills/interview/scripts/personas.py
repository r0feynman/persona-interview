#!/usr/bin/env python3
"""Nemotron-Personas-Korea에서 조건에 맞는 페르소나를 조회하고 뽑습니다.

사용법:
  personas.py values [--column 칸이름]        조건에 쓸 수 있는 값 보기
  personas.py count  --spec SPEC.json         조건에 맞는 인원 세기
  personas.py sample --spec SPEC.json --n 5 --out RUN_DIR [--seed 7]

SPEC.json 예시:
  {"provinces": ["서울"], "districts": [], "age_min": 25, "age_max": 39,
   "sex": null, "occupation_any": ["개발", "디자이너"], "text_any": ["반려"],
   "education_level": [], "family_type": [], "housing_type": [],
   "marital_status": [], "exclude_occupation": ["무직"]}

표준 라이브러리만 씁니다. 데이터는 Hugging Face datasets-server에서 그때그때 읽습니다.
데이터: nvidia/Nemotron-Personas-Korea (CC BY 4.0)
"""
import argparse
import csv
import json
import os
import random
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

DATASET = "nvidia/Nemotron-Personas-Korea"
API = "https://datasets-server.huggingface.co/filter"
HERE = os.path.dirname(os.path.abspath(__file__))
VALUES = json.load(open(os.path.join(HERE, "..", "data", "values.json"), encoding="utf-8"))

PROVINCE_ALIAS = {
    "서울": ["서울", "서울시", "서울특별시"],
    "부산": ["부산", "부산시", "부산광역시"],
    "대구": ["대구", "대구시", "대구광역시"],
    "인천": ["인천", "인천시", "인천광역시"],
    "광주": ["광주", "광주시", "광주광역시"],
    "대전": ["대전", "대전시", "대전광역시"],
    "울산": ["울산", "울산시", "울산광역시"],
    "세종": ["세종", "세종시", "세종특별자치시"],
    "경기": ["경기", "경기도"],
    "강원": ["강원", "강원도", "강원특별자치도"],
    "충청북": ["충북", "충청북", "충청북도"],
    "충청남": ["충남", "충청남", "충청남도"],
    "전북": ["전북", "전라북", "전라북도", "전북특별자치도"],
    "전라남": ["전남", "전라남", "전라남도"],
    "경상북": ["경북", "경상북", "경상북도"],
    "경상남": ["경남", "경상남", "경상남도"],
    "제주": ["제주", "제주도", "제주특별자치도"],
}
LIST_COLUMNS = ["education_level", "family_type", "housing_type", "marital_status"]
TEXT_COLUMNS = ["persona", "professional_persona", "family_persona", "skills_and_expertise",
                "hobbies_and_interests", "career_goals_and_ambitions", "cultural_background"]
KEEP = ["uuid", "sex", "age", "province", "district", "occupation", "education_level",
        "bachelors_field", "marital_status", "family_type", "housing_type", "military_status",
        "persona", "professional_persona", "family_persona", "culinary_persona", "sports_persona",
        "arts_persona", "travel_persona", "cultural_background", "skills_and_expertise",
        "hobbies_and_interests", "career_goals_and_ambitions"]


class SpecError(Exception):
    pass


def die(msg, code=2):
    print(f"오류: {msg}", file=sys.stderr)
    sys.exit(code)


def norm_province(name):
    n = name.strip().replace(" ", "")
    for key, aliases in PROVINCE_ALIAS.items():
        if n in aliases or n == key:
            return key
    raise SpecError(f"'{name}'은(는) 시도 이름으로 알 수 없습니다. 쓸 수 있는 값: {', '.join(PROVINCE_ALIAS)}")


def norm_district(name, provinces):
    n = name.strip()
    all_d = list(VALUES["district"])
    if n in all_d:
        return [n]
    prov = None
    part = n
    if "-" in n:
        p, part = n.split("-", 1)
        prov = norm_province(p)
    else:
        bits = n.split()
        if len(bits) > 1:
            try:
                prov = norm_province(bits[0])
                part = " ".join(bits[1:])
            except SpecError:
                prov = None
    part = part.strip()
    hits = []
    for d in all_d:
        dp, dn = d.split("-", 1)
        if prov and dp != prov:
            continue
        if not prov and provinces and dp not in provinces:
            continue
        if dn == part or dn.startswith(part + " ") or dn.startswith(part):
            hits.append(d)
    if not hits:
        raise SpecError(f"'{name}'에 맞는 시군구를 찾지 못했습니다. `personas.py values --column district`로 값을 확인하세요.")
    provs = {h.split("-", 1)[0] for h in hits}
    if len(provs) > 1 and not prov and not provinces:
        raise SpecError(f"'{name}'은(는) 여러 시도에 있습니다({', '.join(sorted(provs))}). 시도를 함께 적어 주세요.")
    return hits


def clean_kw(word):
    w = re.sub(r"[%_'\"\\;]", "", str(word)).strip()
    if not w:
        raise SpecError(f"키워드 '{word}'가 비어 있거나 쓸 수 없는 문자만 있습니다.")
    if len(w) > 30:
        raise SpecError(f"키워드 '{word}'가 너무 깁니다(30자 이하).")
    return w


def q(v):
    return "'" + str(v).replace("'", "''") + "'"


def any_of(col, vals):
    """datasets-server는 IN을 받지 않아 OR로 잇습니다."""
    return "(" + " OR ".join(f"\"{col}\" = {q(v)}" for v in vals) + ")"


def build_where(spec):
    """spec을 검사해 정리하고, datasets-server의 WHERE 절을 만듭니다."""
    resolved = {}
    parts = []
    provinces = [norm_province(p) for p in spec.get("provinces") or []]
    districts = []
    for d in spec.get("districts") or []:
        districts += norm_district(d, provinces)
    districts = sorted(set(districts))
    if districts:
        parts.append(any_of("district", districts))
        resolved["districts"] = districts
    elif provinces:
        parts.append(any_of("province", sorted(set(provinces))))
        resolved["provinces"] = sorted(set(provinces))
    a_min, a_max = spec.get("age_min"), spec.get("age_max")
    if a_min is not None:
        a_min = int(a_min)
        if a_min < 19:
            raise SpecError("데이터에는 19세 이상만 있습니다. age_min을 19 이상으로 바꾸세요.")
        parts.append(f"\"age\" >= {a_min}")
        resolved["age_min"] = a_min
    if a_max is not None:
        a_max = int(a_max)
        parts.append(f"\"age\" <= {a_max}")
        resolved["age_max"] = a_max
    if a_min is not None and a_max is not None and a_min > a_max:
        raise SpecError("age_min이 age_max보다 큽니다.")
    sex = spec.get("sex")
    if sex:
        sex = {"남": "남자", "남성": "남자", "여": "여자", "여성": "여자"}.get(sex, sex)
        if sex not in VALUES["sex"]:
            raise SpecError("sex는 '남자' 또는 '여자'만 쓸 수 있습니다.")
        parts.append(f"\"sex\" = {q(sex)}")
        resolved["sex"] = sex
    for col in LIST_COLUMNS:
        vals = spec.get(col) or []
        bad = [v for v in vals if v not in VALUES[col]]
        if bad:
            raise SpecError(f"{col}에 없는 값입니다: {bad}. 쓸 수 있는 값: {list(VALUES[col])}")
        if vals:
            parts.append(any_of(col, vals))
            resolved[col] = vals
    occ = [clean_kw(w) for w in spec.get("occupation_any") or []]
    if occ:
        parts.append("(" + " OR ".join(f"\"occupation\" LIKE {q('%' + w + '%')}" for w in occ) + ")")
        resolved["occupation_any"] = occ
    ex = [clean_kw(w) for w in spec.get("exclude_occupation") or []]
    for w in ex:  # datasets-server는 NOT LIKE를 받지 않아, 직업 칸 전체가 같은 값만 뺍니다.
        parts.append(f"\"occupation\" <> {q(w)}")
    if ex:
        resolved["exclude_occupation"] = ex
    txt = [clean_kw(w) for w in spec.get("text_any") or []]
    if txt:
        ors = [f"\"{c}\" LIKE {q('%' + w + '%')}" for w in txt for c in TEXT_COLUMNS]
        parts.append("(" + " OR ".join(ors) + ")")
        resolved["text_any"] = txt
    return " AND ".join(parts), resolved


def fetch(where, offset=0, length=1, tries=5):
    params = {"dataset": DATASET, "config": "default", "split": "train",
              "offset": int(offset), "length": int(length)}
    if where:
        params["where"] = where
    url = API + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "persona-interview-plugin/1.0"})
    last = None
    for i in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")[:300]
            last = f"HTTP {e.code}: {body}"
            if e.code in (400, 404, 422):
                break
        except Exception as e:  # 시간 초과, 연결 끊김
            last = str(e)
        time.sleep(2 ** (i + 1))
    raise RuntimeError(f"Hugging Face 조회에 실패했습니다. {last}")


def count(where):
    d = fetch(where, 0, 1)
    return int(d.get("num_rows_total") or 0)


def name_of(row):
    for col in ("persona", "professional_persona", "family_persona"):
        m = re.match(r"\s*([가-힣]{2,4})\s*씨", row.get(col) or "")
        if m:
            return m.group(1)
    return "이름 없음"


def age_band(age):
    a = int(age)
    if a < 30:
        return "20대 이하"
    if a >= 70:
        return "70대 이상"
    return f"{a // 10 * 10}대"


def pick_diverse(pool, n, rnd):
    """나이대와 성별이 고르게 섞이도록 n명을 고릅니다. 직업과 시군구가 겹치지 않는 쪽을 먼저 고릅니다."""
    rnd.shuffle(pool)
    buckets = {}
    for r in pool:
        buckets.setdefault((age_band(r["age"]), r["sex"]), []).append(r)
    keys = list(buckets)
    rnd.shuffle(keys)
    chosen, seen_occ, seen_dist = [], set(), set()
    while len(chosen) < n and any(buckets.values()):
        for k in keys:
            if len(chosen) >= n:
                break
            cands = buckets[k]
            if not cands:
                continue
            cands.sort(key=lambda r: ((r["occupation"] in seen_occ) + (r["district"] in seen_dist)))
            r = cands.pop(0)
            chosen.append(r)
            seen_occ.add(r["occupation"])
            seen_dist.add(r["district"])
    return chosen


def load_spec(path):
    try:
        return json.load(open(path, encoding="utf-8"))
    except Exception as e:
        die(f"조건 파일을 읽지 못했습니다: {e}")


def cmd_values(args):
    if args.column:
        if args.column not in VALUES:
            die(f"알 수 없는 칸입니다. 쓸 수 있는 칸: {[k for k in VALUES if not k.startswith('_')]}")
        v = VALUES[args.column]
        if args.column == "district" and args.province:
            p = norm_province(args.province)
            v = {k: c for k, c in v.items() if k.startswith(p + "-")}
        print(json.dumps(v, ensure_ascii=False, indent=1))
        return
    print("조건으로 쓸 수 있는 칸과 값(괄호 안은 100만 명 중 인원)")
    print("- provinces(시도):", ", ".join(f"{k}({c:,})" for k, c in VALUES["province"].items()))
    print("- districts(시군구): 252개. '해남군', '전남 해남군', '전라남-해남군'처럼 적을 수 있습니다. 전체 목록은 --column district")
    print(f"- age_min, age_max: {VALUES['age']['min']}~{VALUES['age']['max']}세 (19세 미만은 데이터에 없습니다)")
    print("- sex: 남자, 여자")
    for col in LIST_COLUMNS:
        print(f"- {col}:", ", ".join(VALUES[col]))
    print("- occupation_any: 직업 칸에 들어 있는 낱말(예: 개발, 간호, 농업, 조리). 하나라도 맞으면 포함합니다.")
    print("- exclude_occupation: 뺄 직업 값. 직업 칸 전체가 같은 값만 뺍니다(예: 무직)")
    print("- text_any: 서술 칸(persona, 직업·가족 서술, 기술, 취미, 목표, 문화 배경)에 들어 있는 낱말(예: 반려견, 캠핑, 육아)")


def cmd_count(args):
    spec = load_spec(args.spec)
    try:
        where, resolved = build_where(spec)
        total = count(where)
    except (SpecError, RuntimeError) as e:
        die(str(e))
    print(json.dumps({"total": total, "resolved": resolved, "where": where}, ensure_ascii=False, indent=1))


def cmd_sample(args):
    spec = load_spec(args.spec)
    n = max(1, min(int(args.n), 20))
    try:
        where, resolved = build_where(spec)
        total = count(where)
    except (SpecError, RuntimeError) as e:
        die(str(e))
    if total == 0:
        die("조건에 맞는 페르소나가 0명입니다. 조건을 넓혀 주세요.", 3)
    seed = args.seed if args.seed is not None else random.randrange(1, 10 ** 6)
    rnd = random.Random(seed)
    pool_size = min(total, max(n * 6, 30))
    win = 20
    windows = max(1, -(-pool_size // win))
    pool, seen = [], set()
    span = max(1, total - win)
    for i in range(windows):
        lo = int(span * i / windows)
        hi = max(lo, int(span * (i + 1) / windows) - 1)
        off = rnd.randint(lo, hi) if total > win else 0
        try:
            d = fetch(where, off, win)
        except RuntimeError as e:
            if pool:
                print(f"경고: 일부 조회가 실패해 모은 인원으로 진행합니다. {e}", file=sys.stderr)
                break
            die(str(e))
        for item in d.get("rows", []):
            r = item["row"]
            if r["uuid"] not in seen:
                seen.add(r["uuid"])
                pool.append(r)
    chosen = pick_diverse(pool, n, rnd)
    out = os.path.abspath(args.out)
    os.makedirs(os.path.join(out, "personas"), exist_ok=True)
    listing = []
    for r in chosen:
        pid = r["uuid"].replace("-", "")[:8]
        rec = {"id": pid, "name": name_of(r)}
        rec.update({k: r.get(k) for k in KEEP})
        with open(os.path.join(out, "personas", pid + ".json"), "w", encoding="utf-8") as f:
            json.dump(rec, f, ensure_ascii=False, indent=1)
        listing.append(rec)
    with open(os.path.join(out, "personas.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "name"] + KEEP)
        for rec in listing:
            w.writerow([rec["id"], rec["name"]] + [rec.get(k, "") for k in KEEP])
    meta = {"dataset": DATASET, "license": "CC BY 4.0", "spec": spec, "resolved": resolved,
            "where": where, "total_matched": total, "pool": len(pool), "n": len(listing),
            "seed": seed, "fetched_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "personas": [{"id": r["id"], "name": r["name"], "sex": r["sex"], "age": r["age"],
                          "district": r["district"], "occupation": r["occupation"]} for r in listing]}
    with open(os.path.join(out, "sample.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    print(f"조건에 맞는 {total:,}명 중 {len(pool)}명을 모아 {len(listing)}명을 뽑았습니다. (seed {seed})")
    for r in listing:
        print(f"- {r['id']} | {r['name']} | {r['sex']} {r['age']}세 | {r['district']} | {r['occupation']}")
    if len(listing) < n:
        print(f"경고: 요청한 {n}명보다 적은 {len(listing)}명만 뽑았습니다.", file=sys.stderr)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("values")
    v.add_argument("--column")
    v.add_argument("--province")
    c = sub.add_parser("count")
    c.add_argument("--spec", required=True)
    s = sub.add_parser("sample")
    s.add_argument("--spec", required=True)
    s.add_argument("--n", type=int, default=5)
    s.add_argument("--out", required=True)
    s.add_argument("--seed", type=int)
    args = ap.parse_args()
    {"values": cmd_values, "count": cmd_count, "sample": cmd_sample}[args.cmd](args)


if __name__ == "__main__":
    main()
