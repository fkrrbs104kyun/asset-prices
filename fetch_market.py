"""시장 상태 지표 → market.json: 지수 종가 대비 200일/50일 이동평균, 1년 고점 대비 낙폭 (야후 일봉)."""
import json, urllib.request, datetime as dt
KST = dt.timezone(dt.timedelta(hours=9))
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36"}
out = {"at": dt.datetime.now(KST).isoformat(timespec="seconds"), "idx": {}, "errors": {}}
for sym, name in [("^NDX", "나스닥100"), ("^GSPC", "S&P500")]:
    try:
        u = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym.replace('^','%5E')}?range=1y&interval=1d"
        d = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=20).read())
        c = [x for x in d["chart"]["result"][0]["indicators"]["quote"][0]["close"] if x]
        last = c[-1]; ma200 = sum(c[-200:]) / len(c[-200:]); ma50 = sum(c[-50:]) / len(c[-50:]); hi = max(c)
        out["idx"][sym] = {"name": name, "last": round(last, 2), "ma200": round(ma200, 2), "ma50": round(ma50, 2),
                           "vs200": round((last / ma200 - 1) * 100, 1), "vs50": round((last / ma50 - 1) * 100, 1),
                           "fromHigh": round((last / hi - 1) * 100, 1), "n": len(c)}
    except Exception as e:
        out["errors"][sym] = str(e)[:80]
json.dump(out, open("market.json", "w"), ensure_ascii=False, indent=1); print(out)
