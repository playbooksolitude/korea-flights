"""archive/flights 의 일별 CSV 를 읽어 대시보드용 JSON 을 만든다.

  site/data/summary.json      날짜 × 공항 × 출도착 × 국내/국제 × 항공사 집계, 날짜별 수집 상태
  site/data/days/<날짜>.json  그날의 실제 운항편 목록 (반대쪽 공항 기록을 이어 붙임)
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import statistics
from collections import Counter, defaultdict

from common import AIRPORTS, FLIGHTS, SITE_DATA
from linking import Linker, geo_line, korean_airports

DELAY_MIN = 15          # nycflights13·미국 교통부와 같은 기준: 15분 이상 늦으면 지연
COMPLETE_RATIO = 0.8    # 기관별 편수가 평소(중앙값)의 80% 미만이면 불완전으로 본다
PROVISIONAL_DAYS = 3    # API 가 D-3 까지 다시 주므로, 최근 3일은 아직 바뀔 수 있다
KST = dt.timezone(dt.timedelta(hours=9))

DAY_FIELDS = ["direction", "airport", "origin", "dest", "carrier", "flight_id", "airline",
              "line", "service", "sched_time", "actual_time", "hour", "delay", "status",
              "cancelled", "tailnum", "aircraft_type",
              # 반대쪽 공항 기록: 출발편이면 도착 공항의 도착, 도착편이면 출발 공항의 출발
              "p_sched", "p_actual", "p_delay", "p_cancelled"]


def read_day(path):
    with open(path, encoding="utf-8") as f:
        return [r for r in csv.DictReader(f) if r["is_master"] == "1"]  # 코드쉐어 판매편 제외


def main():
    files = sorted(FLIGHTS.glob("*/*.csv"))
    (SITE_DATA / "days").mkdir(parents=True, exist_ok=True)
    kr = korean_airports()

    by_date = {}
    for path in files:
        rows = read_day(path)
        for r in rows:
            r["line"] = geo_line(r["origin"], r["dest"], kr)
        by_date[path.stem] = rows
    linker = Linker([r for rows in by_date.values() for r in rows])

    # ── 날짜별 수집 상태 ──
    counts = {d: Counter(r["source"] for r in rows) for d, rows in by_date.items()}
    typical = {s: statistics.median([c[s] for c in counts.values()]) if counts else 0 for s in ("icn", "kac")}
    today = dt.datetime.now(KST).date()
    dates = []
    if by_date:
        first, last = dt.date.fromisoformat(min(by_date)), dt.date.fromisoformat(max(by_date))
        d = first
        while d <= last:
            key = d.isoformat()
            c = counts.get(key)
            if c is None:
                status, missing = "missing", ["icn", "kac"]
            else:
                missing = [s for s in ("icn", "kac") if c[s] == 0 or c[s] < COMPLETE_RATIO * typical[s]]
                status = "partial" if missing else "complete"
            dates.append({
                "date": key, "status": status, "missing": missing,
                "icn": c["icn"] if c else 0, "kac": c["kac"] if c else 0,
                "provisional": (today - d).days <= PROVISIONAL_DAYS,
                "weekend": d.weekday() >= 5,
            })
            d += dt.timedelta(days=1)

    # ── 집계 + 하루치 파일 ──
    agg = defaultdict(lambda: [0, 0, 0, 0, 0])  # flights, cancelled, delay_known, delayed, delay_sum
    carriers = {}
    linked = 0
    for date, rows in by_date.items():
        out = []
        for r in rows:
            if r["carrier"]:
                carriers.setdefault(r["carrier"], r["airline"])
            a = agg[(date, r["airport"], r["direction"], r["line"], r["service"], r["carrier"])]
            a[0] += 1
            if r["cancelled"] == "1":
                a[1] += 1
            elif r["delay"] not in ("", None):
                dl = int(r["delay"])
                a[2] += 1
                a[3] += dl >= DELAY_MIN
                a[4] += max(dl, 0)
            p = linker.partner(r)
            linked += p is not None
            r["p_sched"] = p["sched_time"] if p else ""
            r["p_actual"] = p["actual_time"] if p else ""
            r["p_delay"] = p["delay"] if p else ""
            r["p_cancelled"] = p["cancelled"] if p else ""
            out.append([r[k] for k in DAY_FIELDS])
        with open(SITE_DATA / "days" / f"{date}.json", "w", encoding="utf-8") as f:
            json.dump({"date": date, "fields": DAY_FIELDS, "rows": out},
                      f, ensure_ascii=False, separators=(",", ":"))

    summary = {
        "generated_at": dt.datetime.now(KST).strftime("%Y-%m-%d %H:%M"),
        "delay_threshold": DELAY_MIN,
        "airports": AIRPORTS,
        "carriers": carriers,
        "dates": dates,
        "fields": ["date", "airport", "direction", "line", "service", "carrier",
                   "flights", "cancelled", "delay_known", "delayed", "delay_sum"],
        "rows": [list(k) + v for k, v in sorted(agg.items())],
    }
    with open(SITE_DATA / "summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, separators=(",", ":"))
    bad = [d["date"] for d in dates if d["status"] != "complete"]
    print(f"대시보드 데이터: {len(by_date)}일, 집계 {len(agg)}줄, 반대쪽 기록 연결 {linked}건"
          + (f", 불완전한 날 {bad}" if bad else ""))


if __name__ == "__main__":
    main()
