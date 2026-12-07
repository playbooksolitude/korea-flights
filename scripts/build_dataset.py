"""archive/flights 의 일별 표를 nycflights13 과 같은 다섯 표 구조의 데이터셋으로 만든다.

  dataset/flights.csv.gz   한국 15개 공항에서 출발한 모든 항공편 (nycflights13::flights 대응)
  dataset/airlines.csv     항공사 코드와 이름
  dataset/airports.csv     공항 코드·이름·위경도 (OurAirports, 퍼블릭 도메인)
  dataset/planes.csv       인천 기록에서 본 항공기 등록기호별 기종
  dataset/weather.csv      (예정) 공항 기상 관측

R 패키지용 .rda 는 data-raw/build_rda.R 이 이 CSV 들을 읽어 만든다.
"""
from __future__ import annotations

import bisect
import csv
import datetime as dt
import gzip
import io
import math
import sys
import urllib.request
from collections import Counter, defaultdict

from common import AIRPORTS, ARCHIVE, DATASET, FLIGHTS

OURAIRPORTS_URL = "https://raw.githubusercontent.com/davidmegginson/ourairports-data/main/airports.csv"
MAX_BLOCK_HOURS = 16  # 출발 예정과 도착 예정이 이보다 멀면 같은 편으로 보지 않는다

# 기종 코드 → (제조사, 모델). 인천 API 의 aircraftSubtype 은 IATA 3자리 코드이고, ICAO 4자리가 올 때도 대비한다.
AIRCRAFT = {
    "319": ("Airbus", "A319"), "A319": ("Airbus", "A319"),
    "320": ("Airbus", "A320"), "32A": ("Airbus", "A320"), "A320": ("Airbus", "A320"),
    "32N": ("Airbus", "A320neo"), "A20N": ("Airbus", "A320neo"),
    "321": ("Airbus", "A321"), "32B": ("Airbus", "A321"), "A321": ("Airbus", "A321"),
    "32Q": ("Airbus", "A321neo"), "A21N": ("Airbus", "A321neo"),
    "223": ("Airbus", "A220-300"), "BCS3": ("Airbus", "A220-300"),
    "332": ("Airbus", "A330-200"), "A332": ("Airbus", "A330-200"),
    "333": ("Airbus", "A330-300"), "A333": ("Airbus", "A330-300"),
    "339": ("Airbus", "A330-900neo"), "A339": ("Airbus", "A330-900neo"),
    "33X": ("Airbus", "A330-200F"),
    "359": ("Airbus", "A350-900"), "A359": ("Airbus", "A350-900"),
    "351": ("Airbus", "A350-1000"), "A35K": ("Airbus", "A350-1000"),
    "388": ("Airbus", "A380-800"), "A388": ("Airbus", "A380-800"),
    "738": ("Boeing", "737-800"), "73H": ("Boeing", "737-800"), "B738": ("Boeing", "737-800"),
    "739": ("Boeing", "737-900"), "73J": ("Boeing", "737-900"), "B739": ("Boeing", "737-900"),
    "7M8": ("Boeing", "737 MAX 8"), "B38M": ("Boeing", "737 MAX 8"),
    "7M9": ("Boeing", "737 MAX 9"), "B39M": ("Boeing", "737 MAX 9"),
    "744": ("Boeing", "747-400"), "B744": ("Boeing", "747-400"),
    "74Y": ("Boeing", "747-400F"), "74F": ("Boeing", "747F"),
    "74H": ("Boeing", "747-8"), "B748": ("Boeing", "747-8"), "74N": ("Boeing", "747-8F"),
    "763": ("Boeing", "767-300"), "76W": ("Boeing", "767-300ER"), "B763": ("Boeing", "767-300"),
    "76X": ("Boeing", "767-300F"), "76F": ("Boeing", "767F"),
    "748": ("Boeing", "747-8"), "752": ("Boeing", "757-200"), "B752": ("Boeing", "757-200"),
    "75F": ("Boeing", "757F"),
    "772": ("Boeing", "777-200"), "B772": ("Boeing", "777-200"),
    "77L": ("Boeing", "777-200LR"), "B77L": ("Boeing", "777-200LR"),
    "773": ("Boeing", "777-300"), "B773": ("Boeing", "777-300"),
    "77W": ("Boeing", "777-300ER"), "B77W": ("Boeing", "777-300ER"),
    "77X": ("Boeing", "777F"), "77F": ("Boeing", "777F"),
    "788": ("Boeing", "787-8"), "B788": ("Boeing", "787-8"),
    "789": ("Boeing", "787-9"), "B789": ("Boeing", "787-9"),
    "781": ("Boeing", "787-10"), "B78X": ("Boeing", "787-10"),
    "E90": ("Embraer", "E190"), "E190": ("Embraer", "E190"),
    "E95": ("Embraer", "E195"), "E195": ("Embraer", "E195"),
    "AT7": ("ATR", "ATR 72"), "AT76": ("ATR", "ATR 72"),
    "DH4": ("De Havilland Canada", "Dash 8-400"), "DH8D": ("De Havilland Canada", "Dash 8-400"),
    "CR9": ("Bombardier", "CRJ900"), "CRJ9": ("Bombardier", "CRJ900"),
}

FLIGHT_COLS = ["year", "month", "day", "dep_time", "sched_dep_time", "dep_delay",
               "arr_time", "sched_arr_time", "arr_delay", "carrier", "flight", "tailnum",
               "origin", "dest", "distance", "hour", "minute", "time_hour",
               "line", "cancelled", "status", "aircraft_type"]


def to_dt(s: str) -> dt.datetime | None:
    return dt.datetime.strptime(s, "%Y-%m-%d %H:%M") if s else None


def hhmm(t: dt.datetime | None) -> str:
    return str(t.hour * 100 + t.minute) if t else ""


def load_archive():
    rows = []
    for path in sorted(FLIGHTS.glob("*/*.csv")):
        with open(path, encoding="utf-8") as f:
            rows.extend(csv.DictReader(f))
    return rows


def load_ourairports(cache):
    try:
        with urllib.request.urlopen(OURAIRPORTS_URL, timeout=60) as r:
            text = r.read().decode("utf-8")
        cache.parent.mkdir(parents=True, exist_ok=True)
        with gzip.open(cache, "wt", encoding="utf-8") as f:
            f.write(text)
    except Exception as e:  # 받지 못하면 지난번에 받아 둔 사본을 쓴다
        print(f"OurAirports 를 받지 못해 보관본을 씀: {e}")
        if not cache.exists():
            return {}
        with gzip.open(cache, "rt", encoding="utf-8") as f:
            text = f.read()
    out = {}
    for r in csv.DictReader(io.StringIO(text)):
        code = (r.get("iata_code") or "").strip()
        if len(code) != 3:
            continue
        # 같은 IATA 코드가 여럿이면 정기편이 있는 큰 공항을 고른다
        rank = (r["scheduled_service"] == "yes", r["type"] == "large_airport", r["type"] == "medium_airport")
        if code in out and out[code][0] >= rank:
            continue
        out[code] = (rank, r)
    return {k: v[1] for k, v in out.items()}


def haversine_km(a, b):
    lat1, lon1, lat2, lon2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * 6371.0088 * math.asin(math.sqrt(h))


def build():
    archive = [r for r in load_archive() if r["is_master"] == "1"]
    if not archive:
        sys.exit("archive/flights 에 데이터가 없어요.")
    DATASET.mkdir(exist_ok=True)

    # 도착 기록: (도착 공항, 편명) → 예정 도착 시각 목록
    arrivals = defaultdict(list)
    for r in archive:
        if r["direction"] == "arr" and r["sched_time"]:
            arrivals[(r["airport"], r["flight_id"])].append((to_dt(r["sched_time"]), r))
    for v in arrivals.values():
        v.sort(key=lambda x: x[0])

    def find_arrival(dep):
        lst = arrivals.get((dep["dest"], dep["flight_id"]))
        sd = to_dt(dep["sched_time"])
        if not lst or not sd:
            return None
        i = bisect.bisect_right([t for t, _ in lst], sd)
        if i < len(lst) and (lst[i][0] - sd) <= dt.timedelta(hours=MAX_BLOCK_HOURS):
            return lst[i][1]
        return None

    airports_db = load_ourairports(ARCHIVE / "ourairports.csv.gz")
    coords = {}
    for code, a in airports_db.items():
        try:
            coords[code] = (float(a["latitude_deg"]), float(a["longitude_deg"]))
        except ValueError:
            pass

    flights, carriers, used_airports, plane_seen = [], {}, set(), defaultdict(list)
    deps = sorted((r for r in archive if r["direction"] == "dep"),
                  key=lambda r: (r["sched_time"], r["origin"], r["flight_id"]))
    for d in deps:
        sd, ad = to_dt(d["sched_time"]), to_dt(d["actual_time"])
        if not sd:
            continue
        cancelled = d["cancelled"] == "1"
        arr = find_arrival(d) if d["dest"] in AIRPORTS else None
        sa = to_dt(arr["sched_time"]) if arr else None
        aa = to_dt(arr["actual_time"]) if arr and arr["cancelled"] != "1" else None
        dist = ""
        if d["origin"] in coords and d["dest"] in coords:
            dist = round(haversine_km(coords[d["origin"]], coords[d["dest"]]))
        flights.append({
            "year": sd.year, "month": sd.month, "day": sd.day,
            "dep_time": "" if cancelled else hhmm(ad),
            "sched_dep_time": hhmm(sd),
            "dep_delay": "" if cancelled else d["delay"],
            "arr_time": hhmm(aa), "sched_arr_time": hhmm(sa),
            "arr_delay": int((aa - sa).total_seconds() // 60) if aa and sa else "",
            "carrier": d["carrier"], "flight": d["flight"], "tailnum": d["tailnum"],
            "origin": d["origin"], "dest": d["dest"], "distance": dist,
            "hour": sd.hour, "minute": sd.minute, "time_hour": sd.strftime("%Y-%m-%d %H:00:00"),
            "line": d["line"], "cancelled": int(cancelled), "status": d["status"],
            "aircraft_type": d["aircraft_type"],
        })
        if d["carrier"]:
            carriers.setdefault(d["carrier"], Counter())[d["airline"]] += 1
        used_airports.update([d["origin"], d["dest"]])
        if d["tailnum"]:
            plane_seen[d["tailnum"]].append(d)

    # 인천 도착편에도 등록기호가 있으니 planes 에는 함께 넣는다
    for r in archive:
        if r["direction"] == "arr" and r["tailnum"]:
            plane_seen[r["tailnum"]].append(r)
            used_airports.add(r["origin"])

    with gzip.open(DATASET / "flights.csv.gz", "wt", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FLIGHT_COLS)
        w.writeheader()
        w.writerows(flights)

    with open(DATASET / "airlines.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["carrier", "name"])
        for c in sorted(carriers):
            w.writerow([c, carriers[c].most_common(1)[0][0]])

    with open(DATASET / "airports.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["faa", "name", "name_ko", "lat", "lon", "alt", "city", "country", "icao"])
        for code in sorted(c for c in used_airports if c):
            a = airports_db.get(code)
            w.writerow([code, a["name"] if a else "", AIRPORTS.get(code, ""),
                        a["latitude_deg"] if a else "", a["longitude_deg"] if a else "",
                        a["elevation_ft"] if a else "", a["municipality"] if a else "",
                        a["iso_country"] if a else "", (a.get("icao_code") or a.get("gps_code")) if a else ""])

    with open(DATASET / "planes.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["tailnum", "type", "manufacturer", "model", "carrier", "first_seen", "last_seen", "n_flights"])
        for tail in sorted(plane_seen):
            seen = plane_seen[tail]
            typ = Counter(r["aircraft_type"] for r in seen if r["aircraft_type"]).most_common(1)
            typ = typ[0][0] if typ else ""
            man, model = AIRCRAFT.get(typ.upper(), ("", ""))
            car = Counter(r["carrier"] for r in seen if r["carrier"]).most_common(1)
            dates = sorted(r["date"] for r in seen)
            w.writerow([tail, typ, man, model, car[0][0] if car else "", dates[0], dates[-1], len(seen)])

    n_arr = sum(1 for r in flights if r["arr_time"])
    print(f"flights {len(flights)}편 (도착 시각 연결 {n_arr}편) · airlines {len(carriers)} · "
          f"airports {len(used_airports)} · planes {len(plane_seen)}")
    print(f"기간: {flights[0]['time_hour'][:10]} ~ {flights[-1]['time_hour'][:10]}")


if __name__ == "__main__":
    build()
