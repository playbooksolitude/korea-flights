"""공공데이터포털 항공 운항 API에서 하루치 운항 실적을 받아 저장한다.

  python scripts/collect.py                 # 어제~3일 전 (D-1 ~ D-3)
  python scripts/collect.py --date 20261206 # 특정 날짜 하나

환경변수 DATA_GO_KR_KEY 에 공공데이터포털 인증키가 있어야 한다 (Decoding/Encoding 둘 다 받음).
원본 응답은 archive/raw/YYYY/YYYY-MM-DD/*.json.gz 로, 정리된 표는 archive/flights/YYYY/YYYY-MM-DD.csv 로 저장한다.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import gzip
import json
import os
import re
import sys
import time
from urllib.parse import unquote

import requests

from common import AIRPORTS, COLUMNS, FLIGHTS, KAC_AIRPORTS, RAW

KST = dt.timezone(dt.timedelta(hours=9))
EXIT_UNREACHABLE = 75  # 이 서버에서 두 API 모두 접속 불가 → 워크플로가 새 서버에서 다시 시도한다
ICN_BASE = "https://apis.data.go.kr/B551177/statusOfAllFltDeOdp"
KAC_BASE = "https://apis.data.go.kr/B551178/flight-status"
PAGE_SIZE = {"icn": 100, "kac": 100}  # 한국공항공사는 300건 이상이면 빈 응답, 인천은 큰 페이지에서 504가 잦다


class ApiError(RuntimeError):
    pass


def service_key() -> str:
    key = os.environ.get("DATA_GO_KR_KEY", "").strip()
    if not key:
        sys.exit("DATA_GO_KR_KEY 환경변수가 비어 있어요.")
    # Encoding 키(%2F, %3D 포함)를 넣어도 requests 가 다시 인코딩하므로 한 번 풀어 둔다.
    return unquote(key) if "%" in key else key


def get_json(url: str, params: dict, retries: int = 5) -> dict:
    last = None
    for attempt in range(retries):
        try:
            r = requests.get(url, params=params, timeout=(10, 40))
            text = r.text.strip()
            if text.startswith("<"):
                # 인증 오류 등은 type=json 이어도 XML 로 온다.
                msg = re.findall(r"<(?:returnAuthMsg|resultMsg|errMsg)>([^<]+)<", text)
                raise ApiError(f"HTTP {r.status_code} XML 응답: {', '.join(msg) or text[:200]}")
            data = r.json()
            body = data.get("response", data)
            if "header" not in body:
                raise ApiError(f"HTTP {r.status_code} 형식이 다른 응답: {text[:200]}")
            code = str(body["header"].get("resultCode", ""))
            if code not in ("00", "0", "000"):
                raise ApiError(f"resultCode={code} {body.get('header', {}).get('resultMsg', '')}")
            return body
        except (requests.RequestException, ValueError, ApiError) as e:
            last = e
            if isinstance(e, ApiError) and "SERVICE_KEY" in str(e):
                break
            time.sleep(min(5 * 2 ** attempt, 40))  # 5, 10, 20, 40초
    raise ApiError(str(last))


def items_of(body: dict) -> list[dict]:
    items = (body.get("body") or {}).get("items")
    if not items:
        return []
    if isinstance(items, dict):
        items = items.get("item", [])
    if isinstance(items, dict):
        items = [items]
    return list(items or [])


def fetch_all(url: str, params: dict, size: int) -> list[dict]:
    out, page = [], 1
    while True:
        body = get_json(url, {**params, "pageNo": page, "numOfRows": size, "type": "json"})
        items = items_of(body)
        out.extend(items)
        total = int((body.get("body") or {}).get("totalCount") or 0)
        if not items or len(out) >= total or page >= 50:
            return out
        page += 1
        time.sleep(0.3)


# ── 시각 처리 ────────────────────────────────────────────────

def parse_time(value, day: dt.date) -> dt.datetime | None:
    """'202612061430', '20261206143000', '1430', '14:30' 을 모두 받는다."""
    if value in (None, ""):
        return None
    s = re.sub(r"\D", "", str(value))
    try:
        if len(s) >= 12:
            return dt.datetime.strptime(s[:12], "%Y%m%d%H%M")
        if len(s) == 4:
            hh, mm = int(s[:2]), int(s[2:])
            base = dt.datetime.combine(day, dt.time(0, 0))
            return base + dt.timedelta(hours=hh, minutes=mm)  # 2400 같은 값도 다음날로 넘어감
    except ValueError:
        return None
    return None


def fmt(t: dt.datetime | None) -> str:
    return t.strftime("%Y-%m-%d %H:%M") if t else ""


def split_flight(flight_id: str) -> tuple[str, str]:
    m = re.match(r"^([A-Z0-9]{2})([A-Z]?)(\d+[A-Z]?)$", (flight_id or "").strip().upper())
    if not m:
        return "", ""
    return m.group(1), m.group(2) + m.group(3)


def make_row(*, day, direction, airport, origin, dest, flight_id, airline, line, service,
             sched, actual, status, master, tailnum="", aircraft="", terminal="", gate="", source):
    sched_t, actual_t = parse_time(sched, day), parse_time(actual, day)
    if actual_t and sched_t and len(re.sub(r"\D", "", str(actual))) == 4:
        # HHMM 만 오는 경우: 예정보다 12시간 넘게 이르면 다음날로 본다.
        if (sched_t - actual_t) > dt.timedelta(hours=12):
            actual_t += dt.timedelta(days=1)
    status = (status or "").strip()
    cancelled = int("결항" in status or "CANCEL" in status.upper())
    delay = ""
    if sched_t and actual_t and not cancelled:
        delay = int((actual_t - sched_t).total_seconds() // 60)
    flight_id = (flight_id or "").strip().upper()
    master = (master or "").strip().upper()
    carrier, number = split_flight(flight_id)
    return {
        "date": day.isoformat(), "year": day.year, "month": day.month, "day": day.day,
        "direction": direction, "airport": airport,
        "origin": (origin or "").strip().upper(), "dest": (dest or "").strip().upper(),
        "carrier": carrier, "flight": number, "flight_id": flight_id,
        "airline": (airline or "").strip(), "line": line, "service": service,
        "sched_time": fmt(sched_t), "actual_time": fmt(actual_t),
        "hour": sched_t.hour if sched_t else "",
        "delay": delay, "status": status, "cancelled": cancelled,
        "is_master": int(master in ("", flight_id)), "master_flight_id": master,
        "tailnum": (tailnum or "").strip(), "aircraft_type": (aircraft or "").strip(),
        "terminal": (terminal or "").strip(), "gate": str(gate or "").strip(),
        "source": source,
    }


# ── 인천국제공항공사 ─────────────────────────────────────────

def collect_icn(day: dt.date, key: str, raw_dir) -> list[dict]:
    rows = []
    for direction, op in (("dep", "getFltDeparturesDeOdp"), ("arr", "getFltArrivalsDeOdp")):
        for service in ("P", "C"):
            items = fetch_all(f"{ICN_BASE}/{op}", {
                "serviceKey": key, "searchdtCode": "S", "searchDate": day.strftime("%Y%m%d"),
                "searchFrom": "0000", "searchTo": "2400", "passengerOrCargo": service,
            }, PAGE_SIZE["icn"])
            save_raw(raw_dir / f"icn_{direction}_{service}.json.gz", items)
            for it in items:
                other = it.get("airportCode")
                rows.append(make_row(
                    day=day, direction=direction, airport="ICN",
                    origin="ICN" if direction == "dep" else other,
                    dest=other if direction == "dep" else "ICN",
                    flight_id=it.get("flightId"), airline=it.get("airline"),
                    line=it.get("typeOfFlight") or "I", service=service,
                    sched=it.get("scheduleDatetime"), actual=it.get("estimatedDatetime"),
                    status=it.get("remark"), master=it.get("masterFlightId"),
                    tailnum=it.get("aircraftRegNo"), aircraft=it.get("aircraftSubtype"),
                    terminal=it.get("terminalId"), gate=it.get("gateNumber"), source="icn",
                ))
    return rows


# ── 한국공항공사 (김포·김해·제주 등 14개 공항) ────────────────

def kac_line(value: str) -> str:
    v = (value or "").strip()
    if v in ("D", "국내", "국내선"):
        return "D"
    if v in ("I", "국제", "국제선"):
        return "I"
    return v


def collect_kac(day: dt.date, key: str, raw_dir) -> list[dict]:
    rows = []
    for airport in KAC_AIRPORTS:
        for direction, op in (("dep", "depart"), ("arr", "arrival")):
            items = fetch_all(f"{KAC_BASE}/{op}", {
                "serviceKey": key, "searchday": day.strftime("%Y%m%d"),
                "from_time": "0000", "to_time": "2359", "airport_code": airport,
            }, PAGE_SIZE["kac"])
            save_raw(raw_dir / f"kac_{airport}_{direction}.json.gz", items)
            for it in items:
                dep_code = it.get("depAirportCode") or ""
                arr_code = it.get("arrvAirportCode") or it.get("arrAirportCode") or ""
                rows.append(make_row(
                    day=day, direction=direction, airport=airport,
                    origin=dep_code or (airport if direction == "dep" else ""),
                    dest=arr_code or (airport if direction == "arr" else ""),
                    flight_id=it.get("flightid") or it.get("flightId"),
                    airline=it.get("airline"), line=kac_line(it.get("line")), service="P",
                    sched=it.get("scheduledatetime"), actual=it.get("estimateddatetime"),
                    status=it.get("rmkKor"), master=it.get("masterflightid"), source="kac",
                ))
            time.sleep(0.2)
    return rows


# ── 저장 ────────────────────────────────────────────────────

def save_raw(path, items):
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False)


def dedupe(rows: list[dict]) -> list[dict]:
    seen, out = set(), []
    for r in rows:
        k = (r["direction"], r["airport"], r["flight_id"], r["sched_time"], r["origin"], r["dest"])
        if k in seen:
            continue
        seen.add(k)
        out.append(r)
    out.sort(key=lambda r: (r["airport"], r["direction"], r["sched_time"], r["flight_id"]))
    return out


def write_csv(day: dt.date, rows: list[dict]):
    path = FLIGHTS / str(day.year) / f"{day.isoformat()}.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(rows)
    tmp.replace(path)
    return path


def existing_rows(day: dt.date, source: str) -> list[dict]:
    path = FLIGHTS / str(day.year) / f"{day.isoformat()}.csv"
    if not path.exists():
        return []
    with open(path, encoding="utf-8") as f:
        return [r for r in csv.DictReader(f) if r.get("source") == source]


def collect_day(day: dt.date, key: str) -> bool:
    raw_dir = RAW / str(day.year) / day.isoformat()
    rows, errors = [], []
    for name, source, fn in (("인천", "icn", collect_icn), ("한국공항공사", "kac", collect_kac)):
        try:
            got = fn(day, key, raw_dir)
            if not got:
                raise ApiError("0건 — 응답이 비어 있음")
            rows.extend(got)
            print(f"  {name}: {len(got)}건")
        except ApiError as e:
            # 실패한 기관은 지난번에 받아 둔 기록을 그대로 둔다 (다음 실행 때 D-3 까지 다시 시도)
            old = existing_rows(day, source)
            rows.extend(old)
            errors.append(name)
            print(f"  {name}: 실패 — {str(e)[:160]} (기존 {len(old)}건 유지)")
    rows = dedupe(rows)
    if not rows:
        print(f"  ⚠ {day} 응답이 비어 저장하지 않음")
        return False
    if len(errors) == 2:
        print(f"  ⚠ {day} 두 기관 모두 실패 — 기존 기록 유지")
        return False
    if errors:
        print(f"  ⚠ {day} {', '.join(errors)} 실패 — 성공한 쪽만 새로 저장")
    path = write_csv(day, rows)
    by_airport = {}
    for r in rows:
        by_airport[r["airport"]] = by_airport.get(r["airport"], 0) + 1
    print(f"  저장: {path.relative_to(path.parents[3])} ({len(rows)}편) "
          + " ".join(f"{a}:{by_airport.get(a, 0)}" for a in AIRPORTS))
    return True


def preflight(key: str, day: dt.date, show: int = 300) -> None:
    """수집 전에 두 API 에 한 번씩 물어 연결·인증 상태를 바로 보여준다."""
    checks = [
        ("인천", f"{ICN_BASE}/getFltDeparturesDeOdp",
         {"searchdtCode": "S", "searchDate": day.strftime("%Y%m%d"), "passengerOrCargo": "P",
          "searchFrom": "0000", "searchTo": "2400"}),
        ("한국공항공사", f"{KAC_BASE}/depart",
         {"searchday": day.strftime("%Y%m%d"), "airport_code": "GMP"}),
    ]
    reachable = 0
    for name, url, params in checks:
        t0 = time.time()
        try:
            r = requests.get(url, params={**params, "serviceKey": key, "pageNo": 1, "numOfRows": 1, "type": "json"},
                             timeout=(10, 30))
            head = re.sub(r"\s+", " ", r.text[:show]) if show else ""
            print(f"  점검 {name}: HTTP {r.status_code} ({time.time() - t0:.1f}초) {head}")
            reachable += 1
        except requests.RequestException as e:
            print(f"  점검 {name}: 연결 실패 ({time.time() - t0:.1f}초) {type(e).__name__}: {e}")
    if not reachable:
        print("두 API 모두 연결되지 않아요. 이 서버에서 공공데이터포털에 접속이 막혔을 수 있어요.")
        sys.exit(EXIT_UNREACHABLE)


def diagnose(key: str, day: dt.date) -> None:
    """페이지 크기별로 응답 건수와 걸린 시간을 비교한다."""
    ymd = day.strftime("%Y%m%d")
    cases = []
    for n in (10, 100, 300, 1000):
        cases.append((f"KAC GMP depart n={n}", f"{KAC_BASE}/depart",
                      {"searchday": ymd, "airport_code": "GMP", "numOfRows": n}))
    cases.append(("KAC GMP depart n=100 +from/to", f"{KAC_BASE}/depart",
                  {"searchday": ymd, "airport_code": "GMP", "numOfRows": 100, "from_time": "0000", "to_time": "2359"}))
    for n in (100, 1000):
        cases.append((f"ICN dep P n={n}", f"{ICN_BASE}/getFltDeparturesDeOdp",
                      {"searchdtCode": "S", "searchDate": ymd, "passengerOrCargo": "P", "numOfRows": n}))
    cases.append(("ICN dep P n=100 +from/to", f"{ICN_BASE}/getFltDeparturesDeOdp",
                  {"searchdtCode": "S", "searchDate": ymd, "passengerOrCargo": "P", "numOfRows": 100,
                   "searchFrom": "0000", "searchTo": "2400"}))
    for name, url, params in cases:
        t0 = time.time()
        try:
            r = requests.get(url, params={**params, "serviceKey": key, "pageNo": 1, "type": "json"}, timeout=(10, 90))
            try:
                body = r.json().get("response", {})
                b = body.get("body") or {}
                items = items_of(body)
                print(f"  {name}: HTTP {r.status_code} {time.time() - t0:.1f}초 "
                      f"code={body.get('header', {}).get('resultCode')} total={b.get('totalCount')} items={len(items)}")
            except ValueError:
                print(f"  {name}: HTTP {r.status_code} {time.time() - t0:.1f}초 JSON 아님: {re.sub(r'\\s+', ' ', r.text[:200])}")
        except requests.RequestException as e:
            print(f"  {name}: 실패 {time.time() - t0:.1f}초 {type(e).__name__}")
        time.sleep(1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", action="append", help="YYYYMMDD (여러 번 지정 가능)")
    ap.add_argument("--days", type=int, default=3, help="어제부터 며칠 전까지 받을지 (최대 3)")
    ap.add_argument("--check", action="store_true", help="연결 점검만 하고 응답을 길게 보여준 뒤 끝낸다")
    args = ap.parse_args()

    key = service_key()
    today = dt.datetime.now(KST).date()
    if args.date:
        days = [dt.datetime.strptime(d, "%Y%m%d").date() for d in args.date]
    else:
        days = [today - dt.timedelta(days=i) for i in range(1, min(args.days, 3) + 1)]

    print("[연결 점검]")
    if args.check:
        diagnose(key, days[0])
        return
    preflight(key, days[0], show=0)

    ok = 0
    for day in days:
        print(f"[{day}]")
        ok += collect_day(day, key)
    print(f"완료: {ok}/{len(days)}일 저장")
    if ok == 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
