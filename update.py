import json, os, time, urllib.request, urllib.parse, xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime

KST = timezone(timedelta(hours=9))
MODEL = "gemini-3.5-flash-lite"   # 무료 등급 모델
QUERIES = ["사건 사고", "화재 OR 교통사고 OR 구조", "우주 과학 발견", "스포츠 우승 신기록", "훈훈한 미담"]

try:
    data = json.load(open("news.json", encoding="utf-8"))
except FileNotFoundError:
    data = []
if isinstance(data, list):   # 예전 형식
    data = {"items": data}
old = data["items"]
seen = {x["u"] for x in old}

items = []
for q in QUERIES:
    url = "https://news.google.com/rss/search?" + urllib.parse.urlencode(
        {"q": q + " when:1d", "hl": "ko", "gl": "KR", "ceid": "KR:ko"})
    root = ET.fromstring(urllib.request.urlopen(url, timeout=30).read())
    for it in root.findall(".//item")[:15]:
        u = it.findtext("link")
        if u in seen:
            continue
        seen.add(u)
        d = parsedate_to_datetime(it.findtext("pubDate")).astimezone(KST)
        items.append({"t": it.findtext("title"), "u": u, "d": d.strftime("%Y-%m-%d")})

if items:
    prompt = (
        "아래 뉴스 제목에서 특별한 소식을 최대 6개 골라줘. 정치, 정당, 선거, 정부 갈등, 광고, 운세, 기관·지자체 홍보, 칼럼, 전망·분석 기사는 제외. 실제로 일어난 특별한 일만. "
        "이미 실린 소식과 같은 사건, 서로 같은 사건은 제외. 제목에 없는 내용은 지어내지 마. 며칠 지난 사건의 후속 보도는 제외. "
        "sum에는 오늘 제목들 중 정치가 아닌 가장 큰 일 세 가지를 한 줄씩 써줘. 제목에 있는 내용만.\n"
        '형식: {"picks":[{"d":"사건이 일어난 날 YYYY-MM-DD. 제목에 25일, 성탄절처럼 단서가 있으면 그 날, 없으면 보도일","k":"고른 후보 제목의 처음 15글자를 그대로 복사","c":"사건사고|과학|스포츠|미담","s":"제목만 근거로 한 한 줄 요약"}],"sum":["","",""]}\n'
        "이미 실림:\n" + "\n".join(x["t"] for x in old[:40]) +
        "\n후보:\n" + "\n".join(f"{i}. (보도일 {x['d']}) {x['t']}" for i, x in enumerate(items)))
    body = {"contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json"}}
    def ask():
        for wait in (0, 20, 60):   # 바쁘면 기다렸다가 다시
            time.sleep(wait)
            for model in (MODEL, "gemini-3.1-flash-lite", "gemini-flash-lite-latest"):
                req = urllib.request.Request(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                    json.dumps(body).encode(),
                    {"Content-Type": "application/json", "x-goog-api-key": os.environ["GEMINI_API_KEY"]})
                try:
                    res = json.load(urllib.request.urlopen(req, timeout=90))
                    return json.loads(res["candidates"][0]["content"]["parts"][0]["text"])
                except Exception as e:
                    print(model, "실패:", e)
    out = ask()
    if out is None:
        print("::warning::AI가 모두 실패해서 이번에는 새 소식을 건너뜁니다")
        out = {"picks": [], "sum": data.get("sum", [])}
    picks = out.get("picks", [])
    data["sum"] = out.get("sum", [])[:3]
    new = []
    for p in picks[:6]:   # 번호 대신 제목으로 짝을 확인
        found = [x for x in items if len(p.get("k", "")) >= 8 and x["t"].startswith(p["k"])]
        if found and found[0]["u"] not in [n["u"] for n in new]:
            x = found[0]
            pub = datetime.strptime(x["d"], "%Y-%m-%d")
            try:
                ok = 0 <= (pub - datetime.strptime(p["d"], "%Y-%m-%d")).days <= 7
            except (KeyError, ValueError):
                ok = False
            new.append({**x, "d": p["d"] if ok else x["d"], "c": p.get("c", "사건사고"), "s": p.get("s", "")})
    old = sorted(new + old, key=lambda x: x["d"], reverse=True)[:300]

data["items"] = old
json.dump(data, open("news.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
