"""시세 수집 이어달리기.
GitHub 예약(cron)은 늦어지거나 건너뛰기 때문에, 한 번 시작되면 오래 켜져 있으면서
Claude 갱신 시각 5분 전마다 한 번씩 수집하고, 끝나기 전에 스스로 다음 실행을 시작시킨다(겹쳐 달리기).
사용법: python chain.py once            -> 한 번만 수집하고 끝
        python chain.py chain [분] [남은 후속 횟수]  -> 이어달리기 (분 기본 340, 후속 횟수 기본 -1=무한)
"""
import datetime as dt, json, os, subprocess, sys, time

UTC = dt.timezone.utc
KST = dt.timezone(dt.timedelta(hours=9))


def day_targets(d):
    """해당 UTC 날짜의 수집 목표 시각. 월~금(UTC)만.
    한국장: Claude 갱신 KST 매시 10분·40분 5분 전 = UTC 00:05~07:05 의 :05, :35 (07:35 제외)
    미국장: KST 00:10·00:40·03:10·03:40·06:10·06:40 5분 전 = UTC 15:05·15:35·18:05·18:35·21:05·21:35"""
    if d.weekday() > 4:
        return []
    out = []
    for h in range(0, 8):
        for m in (5, 35):
            if (h, m) <= (7, 10):
                out.append(dt.datetime(d.year, d.month, d.day, h, m, tzinfo=UTC))
    for h, m in ((15, 5), (15, 35), (18, 5), (18, 35), (21, 5), (21, 35)):
        out.append(dt.datetime(d.year, d.month, d.day, h, m, tzinfo=UTC))
    return out


def targets_between(a, b):
    res = []
    d = a.date() - dt.timedelta(days=1)
    while d <= b.date():
        res += [t for t in day_targets(d) if a < t <= b]
        d += dt.timedelta(days=1)
    return sorted(res)


def sh(cmd, check=False):
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if r.stdout.strip():
        print(r.stdout.strip(), flush=True)
    if r.returncode and r.stderr.strip():
        print(r.stderr.strip(), flush=True)
    if check and r.returncode:
        raise SystemExit(r.returncode)
    return r.returncode


def fetched_at():
    try:
        return dt.datetime.fromisoformat(json.load(open("prices.json"))["fetchedAt"])
    except Exception:
        return None


def fetch_commit(force=False):
    sh("git pull -q --rebase origin main")
    fa = fetched_at()
    now = dt.datetime.now(UTC)
    if not force and fa and (now - fa).total_seconds() < 240:
        print("방금(4분 안에) 다른 실행이 수집해서 건너뜀", flush=True)
        return
    print("수집 시작", now.isoformat(timespec="seconds"), flush=True)
    sh("python fetch_prices.py")
    sh("git add prices.json")
    if sh("git diff --cached --quiet") != 0:
        sh('git commit -q -m "prices %s"' % dt.datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"))
        for _ in range(4):
            if sh("git pull -q --rebase origin main && git push -q origin HEAD:main") == 0:
                break
            time.sleep(5)


def dispatch_next(minutes, remaining):
    nxt = remaining - 1 if remaining > 0 else remaining
    cmd = "gh workflow run prices.yml -f mode=chain -f minutes=%d -f followups=%d" % (minutes, nxt)
    rc = sh(cmd)
    print("다음 실행 시작 요청", "성공" if rc == 0 else "실패(%d)" % rc, flush=True)
    return rc == 0


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "once"
    sh('git config user.name "price-bot"; git config user.email "price-bot@users.noreply.github.com"')
    if mode != "chain":
        fetch_commit(force=True)
        return
    minutes = int(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2].isdigit() else 340
    remaining = int(sys.argv[3]) if len(sys.argv) > 3 else -1
    start = dt.datetime.now(UTC)
    end = start + dt.timedelta(minutes=minutes)
    dispatch_at = start + dt.timedelta(minutes=minutes * 0.85)   # 끝나기 한참 전에 다음 실행을 먼저 띄워 겹쳐 달리기
    dispatched = remaining == 0
    print("이어달리기 시작", start.isoformat(timespec="seconds"), "종료 예정", end.isoformat(timespec="seconds"),
          "후속 남은 횟수", remaining, flush=True)
    # 이 실행이 늦게 시작해서 놓친 수집이 있으면(최근 25분 안의 목표 시각 이후 수집이 없으면) 먼저 보충한다
    missed = targets_between(start - dt.timedelta(minutes=25), start)
    fa = fetched_at()
    if missed and (not fa or fa < missed[-1]):
        fetch_commit()
    fails = 0
    while True:
        now = dt.datetime.now(UTC)
        if now >= end:
            break
        if not dispatched and now >= dispatch_at:
            if dispatch_next(minutes, remaining):
                dispatched = True
            else:
                fails += 1
                if fails >= 10:
                    dispatched = True   # 계속 실패하면 포기(안전망 예약과 감시 작업이 이어받음)
        nxts = targets_between(now, end)
        wake = nxts[0] if nxts else end
        if not dispatched:
            wake = min(wake, dispatch_at if dispatch_at > now else now + dt.timedelta(seconds=60))
        sleep = max(1, min(60, (wake - now).total_seconds()))
        time.sleep(sleep)
        now2 = dt.datetime.now(UTC)
        due = [t for t in nxts if t <= now2]
        if due:
            fetch_commit()
    print("이어달리기 종료", dt.datetime.now(UTC).isoformat(timespec="seconds"), flush=True)


main()
