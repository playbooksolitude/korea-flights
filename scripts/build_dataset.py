"""archive/flights 의 일별 표를 nycflights13 과 같은 다섯 표 구조의 데이터셋으로 만든다.

  dataset/flights.csv.gz   한국 15개 공항을 오간 모든 항공편, 한 편에 한 줄 (nycflights13::flights 대응)
  dataset/airlines.csv     항공사 코드와 이름
  dataset/airports.csv     공항 코드·이름·위경도 (OurAirports, 퍼블릭 도메인)
  dataset/planes.csv       인천 기록에서 본 항공기 등록기호별 기종
  dataset/weather.csv      (예정) 공항 기상 관측

R 패키지용 .rda 는 data-raw/build_rda.R 이 이 CSV 들을 읽어 만든다.

  python scripts/build_dataset.py          # 월간 데이터셋 (dataset/), OurAirports 를 새로 받음
  python scripts/build_dataset.py --site   # 대시보드 다운로드용 (site/data/downloads/), 매일 실행
      flights_YYYY-MM.csv  월별 항공편 (UTF-8 BOM, 엑셀에서 한글이 안 깨짐). 지난달 파일은 안 바뀌어서 git 이 안 불어난다
      flights_ko_YYYY-MM.csv  같은 내용의 '읽기용' 한글판 (한글 컬럼명, 공항·항공사 한글 이름, 시각 HH:MM). 조인 없이 바로 보는 입문용
      airlines/airports/planes.csv, manifest.json (기간·행 수·갱신 시각)
"""
from __future__ import annotations

import csv
import datetime as dt
import gzip
import io
import json
import math
import sys
import urllib.request
from collections import Counter, defaultdict

from common import AIRPORTS, ARCHIVE, DATASET, FLIGHTS, RAW, SITE_DATA
from linking import Linker, geo_line, korean_airports

OURAIRPORTS_URL = "https://raw.githubusercontent.com/davidmegginson/ourairports-data/main/airports.csv"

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
               "line", "scope", "cancelled", "status", "aircraft_type"]


# 읽기용 한글판 컬럼 (분석용 flights 한 줄에서 만든다)
KO_COLS = ["날짜", "구분", "항공사", "편명", "출발공항", "도착공항",
           "예정출발", "실제출발", "출발지연(분)", "예정도착", "실제도착", "도착지연(분)",
           "결항", "운항상태", "거리(km)", "기종", "등록기호",
           "항공사코드", "출발공항코드", "도착공항코드"]
SCOPE_KO = {"domestic": "국내선", "outbound": "국제선 출국", "inbound": "국제선 입국"}


def korean_airport_names():
    """원본 API 기록에서 공항 코드 → 한글 이름을 모은다. 한 코드에 이름이 여럿이면 가장 많이 쓴 것을 고른다."""
    seen = defaultdict(Counter)
    for path in RAW.glob("*/*/*.json.gz"):
        try:
            with gzip.open(path, "rt", encoding="utf-8") as f:
                items = json.load(f)
        except Exception:
            continue
        if not isinstance(items, list):
            continue
        for it in items:
            if not isinstance(it, dict):
                continue
            pairs = [(it.get("airportCode"), it.get("airport")),          # 인천: 상대 공항
                     (it.get("depAirportCode"), it.get("depAirport")),    # 한국공항공사
                     (it.get("arrAirportCode"), it.get("arrAirport"))]
            for code, name in pairs:
                if code and name and len(code) == 3:
                    seen[code][name.strip()] += 1
    names = {code: c.most_common(1)[0][0] for code, c in seen.items()}
    names.update(AIRPORTS)   # 국내 15개 공항은 정해 둔 이름으로
    return names


def hm(t: str) -> str:
    """'905' → '09:05'"""
    return f"{int(t) // 100:02d}:{int(t) % 100:02d}" if t != "" else ""


def to_korean(f, airport_ko, airline_ko):
    return {
        "날짜": f"{f['year']:04d}-{f['month']:02d}-{f['day']:02d}",
        "구분": SCOPE_KO.get(f["scope"], f["scope"]),
        "항공사": airline_ko.get(f["carrier"], f["carrier"]),
        "편명": f"{f['carrier']}{f['flight']}",
        "출발공항": airport_ko.get(f["origin"], f["origin"]),
        "도착공항": airport_ko.get(f["dest"], f["dest"]),
        "예정출발": hm(f["sched_dep_time"]), "실제출발": hm(f["dep_time"]), "출발지연(분)": f["dep_delay"],
        "예정도착": hm(f["sched_arr_time"]), "실제도착": hm(f["arr_time"]), "도착지연(분)": f["arr_delay"],
        "결항": "결항" if f["cancelled"] else "",
        "운항상태": f["status"], "거리(km)": f["distance"],
        "기종": f["aircraft_type"], "등록기호": f["tailnum"],
        "항공사코드": f["carrier"], "출발공항코드": f["origin"], "도착공항코드": f["dest"],
    }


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


def load_ourairports(cache, refresh=True):
    """refresh=False 면 보관본만 읽는다 (매일 도는 --site 모드가 3.8MB 파일을 다시 커밋하지 않게)."""
    text = None
    if refresh or not cache.exists():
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
    if text is None:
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


def write_monthly(out, flights, airport_ko, airline_ko):
    """flights 를 월별 CSV(분석용·읽기용 한글판)로 나눠 쓰고 manifest.json 을 만든다. 행 순서는 time_hour 순이라 지난달 파일은 그대로다."""
    by_month = defaultdict(list)
    for f in flights:
        by_month[f"{f['year']:04d}-{f['month']:02d}"].append(f)
    for old in out.glob("flights_*.csv"):          # 지난 실행에서 남은 월 파일 정리
        if old.stem.split("_")[-1] not in by_month:
            old.unlink()
    files = []
    for ym in sorted(by_month):
        rows = by_month[ym]
        path = out / f"flights_{ym}.csv"
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=FLIGHT_COLS, lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
        path_ko = out / f"flights_ko_{ym}.csv"
        with open(path_ko, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=KO_COLS, lineterminator="\n")
            w.writeheader()
            w.writerows(to_korean(r, airport_ko, airline_ko) for r in rows)
        days = sorted({f"{r['year']:04d}-{r['month']:02d}-{r['day']:02d}" for r in rows})
        files.append({"name": path.name, "month": ym, "rows": len(rows), "bytes": path.stat().st_size,
                      "name_ko": path_ko.name, "bytes_ko": path_ko.stat().st_size,
                      "from": days[0], "to": days[-1]})
    kst = dt.timezone(dt.timedelta(hours=9))
    manifest = {
        "updated": dt.datetime.now(kst).strftime("%Y-%m-%d %H:%M"),
        "rows": len(flights),
        "from": files[0]["from"], "to": files[-1]["to"],
        "columns": FLIGHT_COLS,
        "columns_ko": KO_COLS,
        "files": files,
    }
    with open(out / "manifest.json", "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)


def build(site=False):
    archive = [r for r in load_archive() if r["is_master"] == "1"]
    if not archive:
        sys.exit("archive/flights 에 데이터가 없어요.")
    out = SITE_DATA / "downloads" if site else DATASET
    enc = "utf-8-sig" if site else "utf-8"   # 사이트에서 받는 파일은 BOM 을 붙여 엑셀에서 바로 열리게
    out.mkdir(parents=True, exist_ok=True)

    kr = korean_airports()
    for r in archive:
        r["line"] = geo_line(r["origin"], r["dest"], kr)
    linker = Linker(archive)

    airports_db = load_ourairports(ARCHIVE / "ourairports.csv.gz", refresh=not site)
    coords = {}
    for code, a in airports_db.items():
        try:
            coords[code] = (float(a["latitude_deg"]), float(a["longitude_deg"]))
        except ValueError:
            pass

    # 한 줄 = 항공편 하나.
    #   국내선(domestic): 출발 공항의 출발 기록 + 도착 공항의 도착 기록을 이은 한 줄
    #   국제선 출국(outbound): 한국 출발 기록만 (해외 도착 기록은 없음)
    #   국제선 입국(inbound): 한국 도착 기록만 (해외 출발 기록은 없음)
    legs, used_dep = [], set()
    for r in sorted(archive, key=lambda r: (r["sched_time"], r["airport"], r["flight_id"])):
        if r["direction"] == "dep":
            arr = linker.partner(r)
            if arr is not None:
                used_dep.add(id(arr))
            legs.append((r, arr))
    for r in archive:
        if r["direction"] == "arr" and id(r) not in used_dep:
            legs.append((linker.partner(r), r))   # 국내선인데 출발 기록이 없으면 dep 은 None

    flights, carriers, used_airports, plane_seen = [], {}, set(), defaultdict(list)
    for dep, arr in legs:
        base = dep or arr
        sd = to_dt(dep["sched_time"]) if dep else None
        ad = to_dt(dep["actual_time"]) if dep and dep["cancelled"] != "1" else None
        sa = to_dt(arr["sched_time"]) if arr else None
        aa = to_dt(arr["actual_time"]) if arr and arr["cancelled"] != "1" else None
        key_t = sd or sa
        if not key_t:
            continue
        cancelled = (dep is not None and dep["cancelled"] == "1") or (arr is not None and arr["cancelled"] == "1")
        scope = "domestic" if base["line"] == "D" else ("outbound" if dep is not None else "inbound")
        dist = ""
        if base["origin"] in coords and base["dest"] in coords:
            dist = round(haversine_km(coords[base["origin"]], coords[base["dest"]]))
        flights.append({
            "year": key_t.year, "month": key_t.month, "day": key_t.day,
            "dep_time": hhmm(ad), "sched_dep_time": hhmm(sd),
            "dep_delay": dep["delay"] if dep and dep["cancelled"] != "1" else "",
            "arr_time": hhmm(aa), "sched_arr_time": hhmm(sa),
            "arr_delay": arr["delay"] if arr and arr["cancelled"] != "1" else "",
            "carrier": base["carrier"], "flight": base["flight"],
            "tailnum": (dep or {}).get("tailnum") or (arr or {}).get("tailnum", ""),
            "origin": base["origin"], "dest": base["dest"], "distance": dist,
            "hour": key_t.hour, "minute": key_t.minute, "time_hour": key_t.strftime("%Y-%m-%d %H:00:00"),
            "line": base["line"], "scope": scope, "cancelled": int(cancelled), "status": base["status"],
            "aircraft_type": (dep or {}).get("aircraft_type") or (arr or {}).get("aircraft_type", ""),
        })
        if base["carrier"]:
            carriers.setdefault(base["carrier"], Counter())[base["airline"]] += 1
        used_airports.update([base["origin"], base["dest"]])
        for r in (dep, arr):
            if r is not None and r["tailnum"]:
                plane_seen[r["tailnum"]].append(r)
    flights.sort(key=lambda f: (f["time_hour"], f["origin"], f["carrier"], f["flight"]))

    airport_ko = korean_airport_names()
    airline_ko = {c: n.most_common(1)[0][0] for c, n in carriers.items()}

    if site:
        write_monthly(out, flights, airport_ko, airline_ko)
    else:
        with gzip.open(out / "flights.csv.gz", "wt", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=FLIGHT_COLS)
            w.writeheader()
            w.writerows(flights)

    with open(out / "airlines.csv", "w", newline="", encoding=enc) as f:
        w = csv.writer(f)
        w.writerow(["carrier", "name"])
        for c in sorted(carriers):
            w.writerow([c, carriers[c].most_common(1)[0][0]])

    with open(out / "airports.csv", "w", newline="", encoding=enc) as f:
        w = csv.writer(f)
        w.writerow(["faa", "name", "name_ko", "lat", "lon", "alt", "city", "country", "icao"])
        for code in sorted(c for c in used_airports if c):
            a = airports_db.get(code)
            w.writerow([code, a["name"] if a else "", airport_ko.get(code, ""),
                        a["latitude_deg"] if a else "", a["longitude_deg"] if a else "",
                        a["elevation_ft"] if a else "", a["municipality"] if a else "",
                        a["iso_country"] if a else "", (a.get("icao_code") or a.get("gps_code")) if a else ""])

    with open(out / "planes.csv", "w", newline="", encoding=enc) as f:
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

    sc = Counter(r["scope"] for r in flights)
    n_both = sum(1 for r in flights if r["sched_dep_time"] and r["sched_arr_time"])
    print(f"flights {len(flights)}편 (국내 {sc['domestic']}, 출국 {sc['outbound']}, 입국 {sc['inbound']}; "
          f"출발·도착 둘 다 있는 편 {n_both}) · airlines {len(carriers)} · "
          f"airports {len(used_airports)} · planes {len(plane_seen)}")
    print(f"기간: {flights[0]['time_hour'][:10]} ~ {flights[-1]['time_hour'][:10]}")


if __name__ == "__main__":
    build(site="--site" in sys.argv[1:])
