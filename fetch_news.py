"""시장 뉴스 수집 → news.json. 1순위 세이브티커 '오늘 주요 뉴스'(공개 목록), 막히면 RSS로 대체.
제목·요약·출처·시각만 저장. 어떤 출처를 썼는지 sources에 남긴다."""
import json, re, html, datetime as dt, urllib.request, urllib.parse, xml.etree.ElementTree as ET, email.utils
KST = dt.timezone(dt.timedelta(hours=9))
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"}
def get(url, extra=None):
    h = dict(UA); h.update(extra or {})
    return urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=20).read().decode("utf-8", "replace")
def kst_iso(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(KST).isoformat(timespec="minutes")
def clean(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()

def saveticker():
    d = json.loads(get("https://saveticker.com/api/news/top-stories", {"Accept": "application/json", "Referer": "https://saveticker.com/news"}))
    return [{"title": x["title"], "summary": (x.get("content") or "")[:300], "source": x.get("source") or "세이브티커",
             "at": kst_iso(x["created_at"]), "label": (x.get("content_labels") or [{}])[0].get("name"),
             "tickers": [t["symbol"] for t in x.get("tickers", []) if not t["symbol"].endswith(".KR")]} for x in d.get("news_list", [])]

def rss(url, name, n=10):
    root = ET.fromstring(get(url)); out = []
    for it in root.iter("item"):
        t = clean(it.findtext("title")); 
        if not t: continue
        try: at = email.utils.parsedate_to_datetime(it.findtext("pubDate")).astimezone(KST).isoformat(timespec="minutes")
        except Exception: at = None
        out.append({"title": t, "summary": clean(it.findtext("description"))[:200], "source": name, "at": at, "label": None, "tickers": []})
        if len(out) >= n: break
    return out

FEEDS = [("https://www.cnbc.com/id/100003114/device/rss/rss.html", "CNBC Top News"),
         ("https://feeds.marketwatch.com/marketwatch/topstories", "MarketWatch"),
         ("https://news.google.com/rss/search?q=" + urllib.parse.quote("미국 증시 OR 나스닥 OR 연준 when:1d") + "&hl=ko&gl=KR&ceid=KR:ko", "Google뉴스(미국 증시)")]
items, used, errs = [], [], {}
for name, fn in [("세이브티커", saveticker)] + [(n, (lambda u=u, n=n: rss(u, n))) for u, n in FEEDS]:
    try:
        r = fn()
        if r: items += r; used.append(name)
        if name == "세이브티커" and r: break          # 세이브티커가 되면 그것만 사용
    except Exception as e:
        errs[name] = str(e)[:80]
out = {"fetchedAt": dt.datetime.now(KST).isoformat(timespec="seconds"), "primary": "세이브티커", "used": used, "errors": errs, "items": items}
json.dump(out, open("news.json", "w"), ensure_ascii=False, indent=1)
print(used, errs, len(items))
