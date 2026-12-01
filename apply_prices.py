import json, sys, datetime as dt
from zoneinfo import ZoneInfo
# 사용: python3 apply_prices.py doc.json prices.json market.json SNAP(0|1) NOW_KST_ISO [V|I]
doc = json.load(open(sys.argv[1])); px = json.load(open(sys.argv[2])); mk = json.load(open(sys.argv[3]))
SNAP = sys.argv[4] == "1"; now = sys.argv[5]; MODE = sys.argv[6] if len(sys.argv) > 6 else ""
nowdt = dt.datetime.fromisoformat(now); today = now[:10]
age = (nowdt - dt.datetime.fromisoformat(px["fetchedAt"])).total_seconds() / 60
if age > 90:
    print("ABORT: 시세 파일이 %d분 전 것이라 오래됐어요. 아무것도 바꾸지 않아요." % age); sys.exit(2)
fx = (px.get("fx") or {}).get("value")
kr = px.get("kr", {}); us = px.get("us", {}); idx = px.get("index", {})
upd, skip = [], []
def usprice(t):
    r = us.get(t)
    if not r or r.get("stale") or not r.get("price"): return None
    e = r.get("ext")
    return e["price"] if e and e.get("price") and (not r.get("at") or e["at"] > r["at"]) else r["price"]
for i in doc["items"]:
    t = i.get("ticker") or {"1Q 미국S&P500미국채혼합50액티브": "0052S0"}.get(i["name"]); q = i.get("qty")
    if t and not i.get("ticker"): i["ticker"] = t
    if i["category"] == "usd" and fx and q:
        i["value"] = round(q * fx); continue
    if i["category"] not in ("kr", "us"): continue
    if i.get("asOf") and i["asOf"] >= now:
        skip.append(i["name"] + "(캡처가 더 최신)"); continue
    if i["category"] == "kr":
        r = kr.get(t); p = r["price"] if r and not r.get("stale") and r.get("price") else None
        c = r.get("chg") if p else None
    else:
        p = usprice(t); c = (us.get(t) or {}).get("chg") if p else None
    if not p or (i["category"] == "us" and not fx):
        skip.append(i["name"] + "(시세 없음)"); continue
    krw = p if i["category"] == "kr" else p * fx
    if not q:
        if i.get("value"):
            i["qty"] = round(i["value"] / krw, 6); i["qtyEst"] = True; i["price"] = p; i["priceAt"] = now; i["chg"] = c; i["chgAt"] = now
            skip.append(i["name"] + "(수량 추정)")
        continue
    i["price"] = p; i["value"] = round(q * krw); i["priceAt"] = now; i["chg"] = c; i["chgAt"] = now; upd.append(i["name"])
items = doc["items"]; flows = doc.get("flows") or []
INV = ("kr", "us", "crypto")
sf = [f for f in flows if f.get("kind") in (None, "stock")]
accts = {i["account"] for i in items if i["category"] in INV} | {f["account"] for f in sf}
def sumby(k):
    o = {}
    for i in items: o[i.get(k) or "other"] = o.get(i.get(k) or "other", 0) + (i.get("value") or 0)
    return o
byName = {}
for i in items: byName[i["name"]] = byName.get(i["name"], 0) + (i.get("value") or 0)
V = lambda xs: sum(x.get("value") or 0 for x in xs)
inv = [i for i in items if i["category"] in INV]
hist = doc.get("history") or []
if SNAP:
    snap = {"date": today, "total": V(items), "byType": sumby("category"), "byGroup": sumby("group"), "byName": byName,
      "fin": V([i for i in items if i["category"] != "realestate"]), "inv": V(inv),
      "invCost": sum((i["cost"] if i.get("cost") else (i.get("value") or 0)) for i in inv),
      "acct": V([i for i in items if i["account"] in accts]),
      "netIn": (sum(-f["amount"] if f["type"] == "out" else f["amount"] for f in sf) if sf else None),
      "cashSave": V([i for i in items if i["category"] == "cash" and i["account"] not in accts]),
      "usdQty": round(sum(i.get("qty") or 0 for i in items if i["category"] == "usd"), 2),
      "usdCost": sum(i["cost"] for i in items if i["category"] == "usd" and i.get("cost")), "auto": True}
    hist = [h for h in hist if h["date"] != today] + [snap]; hist.sort(key=lambda h: h["date"])
json.dump({"items": items, "history": hist[-800:], "pricesAt": now}, open("out.json", "w"), ensure_ascii=False)
# market/latest 갱신분
m = dict(mk)
if fx:
    old = m.get("fx") or {}
    prev = old.get("value") if old.get("date") != today else old.get("prev")
    m["fx"] = {"value": fx, "prev": prev, "date": today, "source": "야후(GitHub 시세)"}
def usd_of(k):
    return dt.datetime.fromisoformat(idx[k]["at"]).astimezone(ZoneInfo("America/New_York")).date().isoformat()
def good(k): return idx.get(k, {}).get("price") and not idx[k].get("stale")
def merge_row(date, row):
    h = [x for x in (m.get("history") or []) if x["date"] != date]
    old_row = next((x for x in (m.get("history") or []) if x["date"] == date), {})
    h.append({**old_row, **row, "date": date}); h.sort(key=lambda x: x["date"]); m["history"] = h[-400:]
if MODE == "V" and good("^VIX"):
    v = idx["^VIX"]; vold = m.get("vix") or {}; d = usd_of("^VIX")
    m["vix"] = {"value": round(v["price"], 2), "prev": round(v["prevClose"], 2) if v.get("prevClose") else vold.get("prev"), "date": d}
    merge_row(d, {"vix": round(v["price"], 2), "fx": fx})
if MODE == "I":
    for k, n in (("^GSPC", "spx"), ("^NDX", "ndx")):
        if good(k): merge_row(usd_of(k), {n: round(idx[k]["price"], 2)})
m["updatedAt"] = now
json.dump(m, open("mk_out.json", "w"), ensure_ascii=False)
print("갱신 %d종목 / 건너뜀: %s" % (len(upd), ", ".join(skip) or "없음"))
print("환율", fx, "금융자산", V([i for i in items if i["category"] != "realestate"]), "추이기록", "예" if SNAP else "아니오")
