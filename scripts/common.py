"""공통 설정: 공항 목록, 컬럼 순서, 경로."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ARCHIVE = ROOT / "archive"          # 매일 쌓는 원본·일별 표 (R 패키지에는 안 들어감)
RAW = ARCHIVE / "raw"
FLIGHTS = ARCHIVE / "flights"
DATASET = ROOT / "dataset"          # 데이터셋 CSV (flights, airlines, airports, planes)
PKG_DATA = ROOT / "data"            # R 패키지 데이터 (.rda)
SITE_DATA = ROOT / "site" / "data"

# 전국 15개 공항 (IATA 코드, 국문명). 인천은 인천국제공항공사, 나머지는 한국공항공사 API.
AIRPORTS = {
    "ICN": "인천",
    "GMP": "김포",
    "PUS": "김해",
    "CJU": "제주",
    "TAE": "대구",
    "CJJ": "청주",
    "KWJ": "광주",
    "MWX": "무안",
    "USN": "울산",
    "RSU": "여수",
    "KPO": "포항경주",
    "YNY": "양양",
    "HIN": "사천",
    "KUV": "군산",
    "WJU": "원주",
}
KAC_AIRPORTS = [code for code in AIRPORTS if code != "ICN"]

# nycflights13 의 flights 표를 본뜬 컬럼. 한 줄 = 기준 공항에서 본 항공편 하나.
COLUMNS = [
    "date",            # 운항일 (예정 기준, YYYY-MM-DD)
    "year", "month", "day",
    "direction",       # dep(출발) / arr(도착)
    "airport",         # 기준 공항 (출발이면 origin, 도착이면 dest)
    "origin", "dest",
    "carrier",         # 항공사 코드 (편명 앞 2자리)
    "flight",          # 편명 번호
    "flight_id",       # 편명 전체 (예: KE1234)
    "airline",         # 항공사 국문명
    "line",            # D(국내) / I(국제)
    "service",         # P(여객) / C(화물)
    "sched_time",      # 예정 시각 (YYYY-MM-DD HH:MM)
    "actual_time",     # 실제(변경) 시각
    "hour",            # 예정 시각의 시
    "delay",           # 실제 - 예정 (분). 결항이면 빈칸
    "status",          # 운항상태 원문 (출발, 도착, 지연, 결항 ...)
    "cancelled",       # 1 = 결항
    "is_master",       # 1 = 실제 운항편(코드쉐어 판매편이 아님)
    "master_flight_id",
    "tailnum",         # 항공기 등록기호 (인천만 제공)
    "aircraft_type",   # 기종 IATA 코드 (인천만 제공)
    "terminal",
    "gate",
    "source",          # icn / kac
]
