"""archive/flights 의 일별 CSV 를 읽어 대시보드용 JSON 을 만든다.

  site/data/summary.json      날짜 × 공항 × 출도착 × 국내/국제 × 항공사 집계 (추이·순위용)
  site/data/days/<날짜>.json  그날의 항공편 목록 (표·시간대 차트용)
"""
from __future__ import annotations

import csv
import datetime as dt
import json
from collections import defaultdict

from common import AIRPORTS, FLIGHTS, SITE_DATA

DELAY_MIN = 15  # nycflights13·미국 교통부와 같은 기준: 15분 이상 늦으면 지연

DAY_FIELDS = ["direction", "airport", "origin", "dest", "carrier", "flight_id", "airline",
              "line", "service", "sched_time", "actual_time", "hour", "delay", "status",
              "cancelled", "is_master", "tailnum", "aircraft_type"]


def read_day(path):
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def main():
    files = sorted(FLIGHTS.glob("*/*.csv"))
    (SITE_DATA / "days").mkdir(parents=True, exist_ok=True)

    agg = defaultdict(lambda: [0, 0, 0, 0, 0])  # flights, cancelled, delay_known, delayed, delay_sum
    carriers = {}
    dates = []
    for path in files:
        date = path.stem
        rows = read_day(path)
        dates.append({"date": date, "rows": len(rows)})
        for r in rows:
            if r["is_master"] != "1":
                continue  # 코드쉐어 판매편은 한 번만 세기 위해 뺀다
            if r["carrier"]:
                carriers.setdefault(r["carrier"], r["airline"])
            key = (date, r["airport"], r["direction"], r["line"], r["service"], r["carrier"])
            a = agg[key]
            a[0] += 1
            if r["cancelled"] == "1":
                a[1] += 1
            elif r["delay"] not in ("", None):
                d = int(r["delay"])
                a[2] += 1
                a[3] += d >= DELAY_MIN
                a[4] += max(d, 0)
        day_rows = [[r[k] for k in DAY_FIELDS] for r in rows]
        with open(SITE_DATA / "days" / f"{date}.json", "w", encoding="utf-8") as f:
            json.dump({"date": date, "fields": DAY_FIELDS, "rows": day_rows},
                      f, ensure_ascii=False, separators=(",", ":"))

    summary = {
        "generated_at": dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).strftime("%Y-%m-%d %H:%M"),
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
    print(f"대시보드 데이터: {len(dates)}일, 집계 {len(agg)}줄")


if __name__ == "__main__":
    main()
