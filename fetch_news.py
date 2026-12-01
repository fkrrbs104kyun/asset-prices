"""세이브티커 '오늘 주요 뉴스'(공개 목록) → news.json. 제목·요약·출처·시각만 저장. 실패하면 이전 파일 유지."""
import json, datetime as dt, urllib.request, sys
KST = dt.timezone(dt.timedelta(hours=9))
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36",
      "Accept": "application/json", "Referer": "https://saveticker.com/news"}
def kst(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(KST).isoformat(timespec="minutes")
try:
    req = urllib.request.Request("https://saveticker.com/api/news/top-stories", headers=UA)
    d = json.loads(urllib.request.urlopen(req, timeout=20).read().decode())
    items = [{"id": x["id"], "title": x["title"], "summary": (x.get("content") or "")[:300], "source": x.get("source"),
              "at": kst(x["created_at"]), "tickers": [t["symbol"] for t in x.get("tickers", []) if not t["symbol"].endswith(".KR")],
              "label": (x.get("content_labels") or [{}])[0].get("name")} for x in d.get("news_list", [])]
    out = {"fetchedAt": dt.datetime.now(KST).isoformat(timespec="seconds"), "src": "saveticker.com/api/news/top-stories", "items": items}
    json.dump(out, open("news.json", "w"), ensure_ascii=False, indent=1)
    print("ok", len(items))
except Exception as e:
    json.dump({"error": str(e)[:200], "fetchedAt": dt.datetime.now(KST).isoformat(timespec="seconds"), "items": []}, open("news_error.json", "w"), ensure_ascii=False)
    print("fail", e); sys.exit(0)
