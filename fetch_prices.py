"""시세 수집: 국내(네이버) · 미국/지수(야후) · 환율 · CNN 공포탐욕 → prices.json
가격과 종목코드만 저장한다(보유 수량·금액 없음). 실패한 항목은 이전 값을 유지하고 errors에 남긴다."""
import json, time, datetime as dt, urllib.request, urllib.parse

KST = dt.timezone(dt.timedelta(hours=9))
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36",
      "Accept": "application/json,text/plain,*/*"}

def get(url, tries=2):
    last = None
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=15) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as e:
            last = e; time.sleep(1.5 * (k + 1))
    raise last

def num(x):
    return float(str(x).replace(",", "")) if x not in (None, "", "-") else None

def iso(ts):
    return dt.datetime.fromtimestamp(ts, KST).isoformat(timespec="seconds")

def naver_kr(code):
    d = json.loads(get(f"https://m.stock.naver.com/api/stock/{code}/basic"))
    price = num(d.get("closePrice"))
    ch = num(d.get("compareToPreviousClosePrice")); rt = num(d.get("fluctuationsRatio"))
    nm = str((d.get("compareToPreviousPrice") or {}).get("name") or "").upper()
    down = nm in ("FALLING", "LOWER_LIMIT")
    if ch is not None and rt is not None:                      # 부호가 빠져 오는 경우를 대비해 방향으로 보정
        ch = -abs(ch) if down else abs(ch) if nm in ("RISING", "UPPER_LIMIT") else ch
        rt = -abs(rt) if down else abs(rt) if nm in ("RISING", "UPPER_LIMIT") else rt
    prev = round(price - ch, 4) if (price is not None and ch is not None) else None
    return {"price": price, "prevClose": prev, "chg": round(rt, 2) if rt is not None else None,
            "at": d.get("localTradedAt"), "status": d.get("marketStatus"), "src": "naver"}

def yahoo(sym):
    q = urllib.parse.quote(sym)
    last = None
    for host in ("query1", "query2"):
        try:
            d = json.loads(get(f"https://{host}.finance.yahoo.com/v8/finance/chart/{q}?range=1d&interval=5m&includePrePost=true"))
            res = d["chart"]["result"][0]; m = res["meta"]
            out = {"price": m.get("regularMarketPrice"), "at": iso(m["regularMarketTime"]) if m.get("regularMarketTime") else None,
                   "prevClose": m.get("chartPreviousClose") or m.get("previousClose"), "src": "yahoo"}
            # 정규장 밖(프리·애프터·야간) 마지막 체결가
            ts = res.get("timestamp") or []; cl = (res.get("indicators", {}).get("quote") or [{}])[0].get("close") or []
            for t, c in sorted(zip(ts, cl), reverse=True):
                if c is not None:
                    if m.get("regularMarketTime") and t > m["regularMarketTime"]:
                        out["ext"] = {"price": round(c, 4), "at": iso(t)}
                    break
            cur = (out.get("ext") or {}).get("price") or out["price"]
            if cur and out.get("prevClose"): out["chg"] = round((cur / out["prevClose"] - 1) * 100, 2)
            return out
        except Exception as e:
            last = e
    raise last

def stooq_us(sym):
    t = get(f"https://stooq.com/q/l/?s={sym.lower()}.us&f=sd2t2c&h&e=csv").strip().splitlines()
    row = dict(zip(t[0].split(","), t[1].split(",")))
    return {"price": num(row.get("Close")), "at": f"{row.get('Date')}T{row.get('Time')} (US)", "src": "stooq"}

def fear_greed():
    d = json.loads(get("https://production.dataviz.cnn.io/index/fearandgreed/graphdata"))
    fg = d["fear_and_greed"]
    return {"value": round(fg["score"]), "prev": round(fg["previous_close"]) if fg.get("previous_close") is not None else None,
            "at": fg.get("timestamp"), "rating": fg.get("rating"), "src": "cnn"}

def main():
    cfg = json.load(open("tickers.json"))
    try: old = json.load(open("prices.json"))
    except Exception: old = {}
    out = {"fetchedAt": dt.datetime.now(KST).isoformat(timespec="seconds"), "kr": {}, "us": {}, "index": {}, "fx": None, "fearGreed": None, "errors": []}
    for c in cfg["kr"]:
        try:
            r = naver_kr(c)
            if not r["price"]: raise ValueError("가격 없음")
            out["kr"][c] = r
        except Exception as e:
            out["errors"].append(f"kr {c}: {e}")
            if c in old.get("kr", {}): out["kr"][c] = {**old["kr"][c], "stale": True}
        time.sleep(0.3)
    for s in cfg["us"]:
        r = None
        for fn in (yahoo, stooq_us):
            try:
                r = fn(s)
                if r.get("price"): break
            except Exception as e:
                out["errors"].append(f"us {s} {fn.__name__}: {e}")
        if r and r.get("price"): out["us"][s] = r
        elif s in old.get("us", {}): out["us"][s] = {**old["us"][s], "stale": True}
        time.sleep(0.3)
    for s in cfg.get("index", []):
        try: out["index"][s] = yahoo(s)
        except Exception as e:
            out["errors"].append(f"index {s}: {e}")
            if s in old.get("index", {}): out["index"][s] = {**old["index"][s], "stale": True}
    try:
        r = yahoo("KRW=X"); out["fx"] = {"value": round(r["price"], 2), "at": r["at"], "src": "yahoo"}
    except Exception as e:
        out["errors"].append(f"fx: {e}"); out["fx"] = {**old["fx"], "stale": True} if old.get("fx") else None
    try: out["fearGreed"] = fear_greed()
    except Exception as e:
        out["errors"].append(f"fearGreed: {e}"); out["fearGreed"] = {**old["fearGreed"], "stale": True} if old.get("fearGreed") else None
    json.dump(out, open("prices.json", "w"), ensure_ascii=False, indent=1)
    print(f"kr {len(out['kr'])}/{len(cfg['kr'])} · us {len(out['us'])}/{len(cfg['us'])} · errors {len(out['errors'])}")
    for e in out["errors"]: print(" -", e)

if __name__ == "__main__":
    main()
