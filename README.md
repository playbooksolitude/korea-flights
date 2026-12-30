# koreaflights — 한국판 nycflights13

한국 15개 공항(인천 + 한국공항공사 14개)을 오간 **모든 항공편의 운항 실적** 데이터셋이에요.
`nycflights13`, `nycflights23`과 같은 구조로 만들었고, R 패키지·CSV·대시보드 세 가지로 쓸 수 있어요.

- 2026년 12월부터 **매일** 전날 실적을 모아요 (GitHub Actions, 06:17·13:47 한국 시간 두 번).
- 데이터셋(R 패키지·CSV)은 **매월 2일**에 지난달까지 모인 데이터로 새로 만들어요. 버전은 `연도.월.번호`예요.
- 대시보드는 `site/` 폴더를 Vercel이 배포해요.

## 설치와 사용 (R)

```r
# install.packages("remotes")
remotes::install_github("playbooksolitude/korea-flights")   # 비공개 저장소면 GITHUB_PAT 필요

library(koreaflights)
library(dplyr)

flights
#> year month day dep_time sched_dep_time dep_delay arr_time sched_arr_time arr_delay carrier flight ...

flights |>
  filter(scope != "inbound") |>          # nycflights13 처럼 한국 출발편만
  group_by(origin) |>
  summarise(n = n(), cancel_rate = mean(cancelled), mean_delay = mean(dep_delay, na.rm = TRUE)) |>
  left_join(airports, by = c("origin" = "faa"))
```

## 들어 있는 표

| 표 | nycflights13 | 내용 |
|---|---|---|
| `flights` | `flights` | 15개 공항을 오간 항공편, **한 편에 한 줄**. 코드쉐어 판매편은 빼고 실제 운항편만 |
| `airlines` | `airlines` | 항공사 코드 → 국문 이름 |
| `airports` | `airports` | 공항 코드·영문/국문 이름·위경도·고도 (OurAirports) |
| `planes` | `planes` | 등록기호 → 기종·제조사·모델 (인천을 오간 항공기) |
| `weather` | `weather` | **아직 없음.** 기상청 공항기상관측(AMOS)으로 추가 예정 |

### `flights` 컬럼

`year, month, day, dep_time, sched_dep_time, dep_delay, arr_time, sched_arr_time, arr_delay, carrier, flight, tailnum, origin, dest, distance, hour, minute, time_hour`는 nycflights13과 이름·뜻이 같아요. 추가로 `line`(D 국내/I 국제), `scope`(domestic·outbound·inbound), `cancelled`(결항 1), `status`(운항상태 원문), `aircraft_type`(기종)이 있어요.

**출발과 도착을 한 줄로**: API는 공항마다 출발 기록과 도착 기록을 따로 줘요. 국내선은 출발 공항의 출발 기록과 도착 공항의 도착 기록을 편명과 예정 시각(16시간 이내)으로 이어서 한 줄로 만들어요. 국제선은 한국 쪽 기록 하나뿐이라 출국편(`outbound`)은 도착 쪽이, 입국편(`inbound`)은 출발 쪽이 `NA`예요.

**국내선/국제선 구분**: 출발·도착 공항이 **둘 다 한국이면 국내선(D)**으로 정해요. API의 국내/국제 표시는 인천↔김해처럼 국제선 환승객만 타는 국내 구간(내항기)을 국제선으로 주는 등 기준이 섞여 있어서 쓰지 않아요.

nycflights13과 다른 점:

- **시간대**: 모든 시각은 한국 시간, `time_hour`는 `Asia/Seoul`.
- **거리 단위**: `distance`는 **km** (nycflights13은 마일).
- **`air_time` 없음**: API가 이륙·착륙 시각을 주지 않아요.
- **입국편 포함**: nycflights13은 출발편만 있지만, 여기는 한국에 도착한 국제선도 들어 있어요. `filter(scope != "inbound")`면 nycflights13과 같은 범위예요.
- **입국편의 날짜·시각**: `year/month/day`, `hour`, `time_hour`가 출발 예정이 아니라 **도착 예정** 기준이에요.
- **`tailnum`·`aircraft_type`**: 인천 API만 제공해요. 김포·제주 등 출발편은 `NA`예요.
- **`flight`**: 영문자가 섞인 편명이 있어서 문자형이에요.
- **결항**: nycflights13은 결항을 `dep_time = NA`로만 알 수 있지만, 여기는 `cancelled` 컬럼이 따로 있어요.

## R 말고 쓰기

- `dataset/flights.csv.gz`, `airlines.csv`, `airports.csv`, `planes.csv`: 매월 만드는 데이터셋 CSV
- `site/data/downloads/flights_YYYY-MM.csv`: 대시보드 하단 "데이터셋 다운로드"에서 받는 월별 항공편 CSV (UTF-8 BOM, 매일 갱신). `build_dataset.py --site`가 만들어요
- `archive/flights/YYYY/YYYY-MM-DD.csv`: 매일 쌓는 하루치 표 (출발·도착 기록 모두, 코드쉐어 포함)
- `archive/raw/`: API 원본 응답. 정리 규칙을 바꿔도 다시 만들 수 있게 보관해요

## 저장소 구조

| 위치 | 역할 |
|---|---|
| `scripts/collect.py` | 매일 API에서 D-1~D-3 실적을 받아 `archive/`에 저장 |
| `scripts/build_site.py` | 대시보드용 집계를 `site/data/`에 만들기 |
| `scripts/build_dataset.py` | `archive/`로 `dataset/*.csv` 만들기 |
| `data-raw/build_rda.R` | `dataset/*.csv`로 R 패키지 데이터 `data/*.rda` 만들기 |
| `.github/workflows/collect.yml` | 매일 수집 + 대시보드 갱신 |
| `.github/workflows/dataset.yml` | 매월 데이터셋 + R 패키지 갱신 |
| `site/` | 대시보드 (Vercel 배포) |

## 처음 설정 (한 번만)

1. **Settings → Secrets and variables → Actions → New repository secret**  
   이름 `DATA_GO_KR_KEY`, 값은 공공데이터포털 인증키 (Decoding 키 권장, Encoding 키도 동작)
2. **Actions → 매일 운항 실적 수집 → Run workflow**로 첫 수집
3. **Actions → 월간 데이터셋 만들기 → Run workflow**로 첫 데이터셋 (언제든 손으로 다시 만들 수 있어요)
4. Vercel에서 **Add New → Project → 이 저장소 Import** → Deploy (`vercel.json`에 설정이 있어요)

## 알아둘 점

- 두 API 모두 조회일 기준 **D-3 ~ D+6**만 제공해요. 수집이 사흘 넘게 멈추면 그 기간은 다시 채울 수 없어요.
- 대시보드의 지연 기준은 **15분 이상**이에요 (미국 교통부 기준과 같음).
- 대시보드는 기간을 골라 볼 수 있어요. 기간 안에 수집이 불완전한 날이나 빠진 날이 있으면 경고가 떠요. 항공편 목록과 시간대별 차트는 7일 이하 기간에서만 보여요 (하루치 파일이 약 430KB라서).
- 인천 API는 실제 시각 대신 변경 시각을 줘요. 운항이 끝난 뒤의 변경 시각을 실제 시각으로 썼어요.
- 인천 API는 '서비스 연결실패'(504)를 자주 줘요. 하루 두 번, 매번 3일 전까지 다시 받아서 빈 날을 메워요.
- GitHub 서버 중 일부는 공공데이터포털에 접속이 안 돼요. 그럴 땐 새 서버에서 자동으로 다시 시도하고(최대 6번), 수집에 실패한 실행은 대시보드의 갱신 시각을 바꾸지 않아요.
- 한국공항공사 API는 한 번에 300건 이상 요청하면 빈 응답을 줘서 100건씩 받아요.
- 개발계정 하루 호출 한도: 인천 500회, 한국공항공사 5,000회. 인천은 한 번 실행에 약 90회를 써요.

## 출처와 라이선스

- 운항 실적: 공공데이터포털 — 인천국제공항공사_항공기 운항 현황 상세 조회, 한국공항공사_실시간 항공기 운항정보 조회_GW (이용허락범위 제한 없음)
- 공항 정보: [OurAirports](https://ourairports.com/data/) (퍼블릭 도메인)
- 이 데이터셋: CC0
