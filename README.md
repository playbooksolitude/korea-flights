# 한국판 nycflights13 — 전국 15개 공항 운항 실적

공공데이터포털 API로 전국 15개 공항(인천 + 한국공항공사 14개)의 **전날 운항 실적**을 매일 모아 쌓고, 대시보드로 보여주는 저장소예요.

- 수집: GitHub Actions가 매일 06:17(한국 시간)에 어제~3일 전 실적을 받아 `data/`에 커밋해요.
- 대시보드: `site/` 폴더를 Vercel이 배포해요. 수집 커밋이 올라오면 자동으로 다시 배포돼요.

## 데이터

| 위치 | 내용 |
|---|---|
| `data/flights/YYYY/YYYY-MM-DD.csv` | 정리된 하루치 표. nycflights13의 `flights`를 본뜬 구조 |
| `data/raw/YYYY/YYYY-MM-DD/*.json.gz` | API 원본 응답. 정리 규칙을 바꿔도 다시 만들 수 있게 보관해요 |
| `site/data/` | 대시보드용 집계 (자동 생성) |

한 줄은 **기준 공항에서 본 항공편 하나**예요. 국내선은 출발 공항에서 `direction = dep`, 도착 공항에서 `direction = arr`로 두 번 나와요. nycflights13처럼 쓰려면 `direction == "dep"`만 고르면 돼요.

| 컬럼 | 설명 |
|---|---|
| `date`, `year`, `month`, `day` | 운항일 (예정 기준) |
| `direction`, `airport` | dep/arr, 기준 공항 |
| `origin`, `dest` | 출발·도착 공항 IATA 코드 |
| `carrier`, `flight`, `flight_id`, `airline` | 항공사 코드, 편명 번호, 편명 전체, 항공사 국문명 |
| `line`, `service` | D 국내/I 국제, P 여객/C 화물(인천만) |
| `sched_time`, `actual_time`, `hour` | 예정·실제(변경) 시각, 예정 시 |
| `delay` | 실제 − 예정 (분). 결항이면 빈칸 |
| `status`, `cancelled` | 운항상태 원문, 결항 여부 |
| `is_master`, `master_flight_id` | 1이면 실제 운항편 (0은 코드쉐어 판매편) |
| `tailnum`, `aircraft_type` | 항공기 등록기호·기종 (인천만 제공) |

### R에서 읽기

```r
library(tidyverse)

flights <- list.files("data/flights", pattern = "\\.csv$", recursive = TRUE, full.names = TRUE) |>
  map(read_csv, col_types = cols(.default = "c")) |>
  list_rbind() |>
  type_convert() |>
  filter(direction == "dep", is_master == 1)

flights |>
  group_by(origin) |>
  summarise(n = n(), cancel_rate = mean(cancelled), mean_delay = mean(delay, na.rm = TRUE))
```

## 처음 설정 (한 번만)

1. 저장소 **Settings → Secrets and variables → Actions → New repository secret**  
   이름 `DATA_GO_KR_KEY`, 값은 공공데이터포털 인증키 (Decoding 키 권장, Encoding 키도 동작)
2. **Actions → 매일 운항 실적 수집 → Run workflow**로 첫 수집을 바로 돌려 보기
3. Vercel에서 **Add New → Project → 이 저장소 Import**. 설정은 `vercel.json`에 있어서 그대로 Deploy

## 알아둘 점

- 두 API 모두 조회일 기준 **D-3 ~ D+6**만 제공해요. 하루 이틀 수집이 실패해도 다음 실행이 3일 전까지 다시 받지만, 그보다 오래 멈추면 그 기간은 비어요.
- 지연은 **15분 이상**을 기준으로 해요 (nycflights13·미국 교통부 기준과 같음).
- 인천은 실제 시각 대신 `변경 시각`을 줘요. 운항이 끝난 뒤에는 실제 시각과 같다고 보고 썼어요.
- 개발계정 하루 호출 한도: 인천 500회, 한국공항공사 5,000회. 이 수집은 하루 약 100회를 써요.

## 손으로 돌리기

```bash
pip install -r requirements.txt
export DATA_GO_KR_KEY=...      # 공개 저장소·대화창에 키를 남기지 않기
python scripts/collect.py      # 또는 --date 20261206
python scripts/build_site.py
```
