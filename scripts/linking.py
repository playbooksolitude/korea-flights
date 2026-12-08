"""출발 기록과 도착 기록을 같은 항공편으로 잇고, 국내선/국제선을 지리로 판정한다.

국내선은 출발 공항의 출발 기록과 도착 공항의 도착 기록이 둘 다 있어서 한 편으로 이을 수 있다.
국제선은 한국 쪽 기록 하나뿐이다 (출국편은 출발, 입국편은 도착).
"""
from __future__ import annotations

import bisect
import csv
import datetime as dt
import gzip
from collections import defaultdict

from common import AIRPORTS, ARCHIVE

MAX_BLOCK = dt.timedelta(hours=16)  # 출발 예정과 도착 예정이 이보다 멀면 같은 편으로 보지 않는다


def korean_airports() -> set[str]:
    """한국 공항 IATA 코드. OurAirports 보관본이 있으면 그걸 쓰고, 없으면 15개 공항만."""
    codes = set(AIRPORTS)
    path = ARCHIVE / "ourairports.csv.gz"
    if path.exists():
        with gzip.open(path, "rt", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                code = (r.get("iata_code") or "").strip()
                if r.get("iso_country") == "KR" and len(code) == 3:
                    codes.add(code)
    return codes


def geo_line(origin: str, dest: str, kr: set[str]) -> str:
    """두 공항이 모두 한국이면 D. API 의 국내/국제 표시는 인천↔김해 같은
    국제선 환승 전용 국내 구간을 I 로 주는 등 기준이 섞여 있어 지리로 다시 판정한다."""
    return "D" if origin in kr and dest in kr else "I"


def to_dt(s: str):
    return dt.datetime.strptime(s, "%Y-%m-%d %H:%M") if s else None


class Linker:
    """마스터(실제 운항) 기록 전체를 받아, 반대쪽 기록을 찾아 준다."""

    def __init__(self, rows):
        self.idx = {"dep": defaultdict(list), "arr": defaultdict(list)}
        for r in rows:
            t = to_dt(r["sched_time"])
            if t:
                self.idx[r["direction"]][(r["airport"], r["flight_id"])].append((t, r))
        for d in self.idx.values():
            for v in d.values():
                v.sort(key=lambda x: x[0])
        self.keys = {d: {k: [t for t, _ in v] for k, v in self.idx[d].items()} for d in self.idx}

    def partner(self, r):
        """출발 기록이면 도착 공항의 도착 기록을, 도착 기록이면 출발 공항의 출발 기록을 돌려준다."""
        t = to_dt(r["sched_time"])
        if not t:
            return None
        if r["direction"] == "dep":
            key = (r["dest"], r["flight_id"])
            lst, ts = self.idx["arr"].get(key), self.keys["arr"].get(key)
            if not lst:
                return None
            i = bisect.bisect_right(ts, t)
            if i < len(lst) and lst[i][0] - t <= MAX_BLOCK:
                return lst[i][1]
        else:
            key = (r["origin"], r["flight_id"])
            lst, ts = self.idx["dep"].get(key), self.keys["dep"].get(key)
            if not lst:
                return None
            i = bisect.bisect_left(ts, t) - 1
            if i >= 0 and t - lst[i][0] <= MAX_BLOCK:
                return lst[i][1]
        return None
