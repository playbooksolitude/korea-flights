---
name: data-go-kr-daily-dashboard
description: 공공데이터포털(data.go.kr) API로 데이터를 매일 수집·누적하고 대시보드(Vercel)와 R 데이터셋까지 만들 때 사용. 'API로 매일 쌓아줘', 'nycflights13 같은 데이터셋', '공공데이터 대시보드' 요청에 적용.
---

# 공공데이터포털 API → 매일 수집 → 대시보드 + 데이터셋

2026-12 한국판 nycflights13(`playbooksolitude/korea-flights`)을 만들며 정리한 방법이다. 선장님(요한)의 다른 공공데이터 프로젝트에 그대로 쓴다.

## 전체 구조 (GitHub Actions + Vercel, 맥미니 불필요)

| 위치 | 역할 |
|---|---|
| `scripts/collect.py` | API 호출 → `archive/raw/날짜/*.json.gz`(원본) + `archive/<표>/YYYY/날짜.csv`(정리본) |
| `scripts/build_site.py` | 대시보드용 집계 JSON → `site/data/` |
| `scripts/build_dataset.py` | 누적 CSV → `dataset/*.csv` (월 1회) |
| `data-raw/build_rda.R` | `dataset/*.csv` → R 패키지 `data/*.rda` (기본 R만) |
| `.github/workflows/collect.yml` | 매일 수집 + 대시보드 데이터 커밋 |
| `.github/workflows/dataset.yml` | 매월 데이터셋 + 패키지 버전(YYYY.M.n) |
| `site/index.html` | 정적 대시보드, `vercel.json`의 `outputDirectory: site` |

- 원본 응답은 꼭 보관한다. 정리 규칙을 바꿔도 다시 만들 수 있다.
- 매일 커지는 데이터셋 파일(.rda, 합본 CSV)은 매일 커밋하지 않는다. 저장소가 금방 무거워진다. 일별 CSV만 매일, 합본은 월 1회.
- `data/`는 R 패키지 자리라서, 매일 쌓는 데이터는 `archive/`에 둔다.

## 순서

1. **API 명세는 Swagger에서 직접 읽는다.** 공공데이터포털 API 상세 페이지를 내장 브라우저로 열고 `window.ui.specSelectors.specJson().toJS()`를 evaluate 하면 상세기능 경로, 요청변수, 응답 필드가 다 나온다. 활용가이드 docx보다 빠르고 정확하다.
2. **작업 공간에서는 apis.data.go.kr에 접속이 안 된다.** 실제 호출 시험은 GitHub Actions에서 한다. 인증키를 URL에 넣어 브라우저로 호출하지 않는다.
3. 사용자에게 받을 것: 빈 GitHub 저장소(직접 만들 권한 없음), 저장소 시크릿 `DATA_GO_KR_KEY`(사용자가 직접 등록), Vercel Import.
4. 수집기에 `--check` 진단 모드를 처음부터 넣는다. 페이지 크기·선택 인자별로 HTTP 상태, `resultCode`, `totalCount`, 받은 건수, 걸린 시간을 한 줄씩 출력하고 커밋 없이 끝낸다. 워크플로 입력 `check`로 돌린다.
5. 첫 실제 수집 결과를 열어 건수·상태값·시간 형식·이상치(지연 ±300분 등)를 확인하고 고친다.
6. 대시보드는 실제 데이터로 Playwright 스크린샷을 찍어 확인한다.

## 공공데이터포털 API 함정

- 인증키: 화면의 "일반 인증키"는 Encoding 형식(`%2F`, `%3D`). 코드에서 `%`가 있으면 `unquote` 해서 받으면 두 형식 다 된다. 계정당 키 하나를 모든 API가 같이 쓴다.
- **페이지 크기 상한이 API마다 다르다.** 한국공항공사 flight-status는 `numOfRows` 300 이상이면 header 없는 빈 응답(HTTP 200)을 준다. 100으로 받는다.
- **header 없는 응답, `resultCode` 없는 응답은 실패로 처리한다.** 기본값을 "00"으로 두면 빈 목록이 성공처럼 저장된다.
- 오류 응답은 `type=json`이어도 XML(`<returnAuthMsg>`)이나 JSON `{"returnAuthMsg": "서비스 연결실패 에러"}`로 온다. 둘 다 잡는다.
- 인천국제공항공사 API: 시간 범위(`searchFrom/To`) 없이 부르면 504. 큰 페이지에서도 504가 잦다 → 페이지 100, 재시도 5회(5·10·20·40초).
- 기관 하나가 0건이면 실패로 보고, 실패한 기관은 기존 기록을 유지한 채 성공한 기관만 새로 저장한다.
- 조회 가능 기간이 짧은 API(예: D-3~D+6)는 하루 두 번 돌리고 매번 창 전체를 다시 받아 빈 날을 메운다. 창보다 오래 멈추면 복구 불가라고 사용자에게 알린다.
- 개발계정 트래픽 한도(예: 500/일)를 실행당 호출 수 × 하루 실행 횟수로 계산해 둔다.

## GitHub Actions 함정

- `python -u`로 돌려야 로그가 바로 보인다. 로그는 job이 끝나야 API로 읽힌다.
- 커밋 단계에 `if: always()`를 쓰면 **취소한 실행도 커밋한다.** `if: ${{ !cancelled() && github.event.inputs.check != 'true' }}`.
- 봇이 커밋하므로 내가 푸시하기 전에는 항상 `git pull --rebase`.
- cron은 정각을 피한다 (`17 21 * * *` = 06:17 KST). 수집과 데이터셋 워크플로는 같은 `concurrency` 그룹.
- 실행·로그 확인: `gh api repos/<o>/<r>/actions/workflows/<id>/dispatches -f ref=main`, `.../actions/jobs/<id>/logs` (GraphQL은 막혀 있고 REST는 된다).

## 대시보드 규칙

- SKB 디자인(`skb-boxoffice` CLAUDE.md): `--skb-red #EA002C` 주강조, `--skb-orange #F47725` 보조, Pretendard, 상태는 색+글자.
- 그리기 전에 dataviz 스킬을 읽고 팔레트 검증기를 돌린다. 이중 축 금지, 지표마다 차트 하나.
- 필터는 차트 위 한 줄, 모든 카드·표가 같은 필터를 따른다. 막대마다 툴팁, 표로도 같은 값을 볼 수 있게.
- 데이터는 `summary.json`(날짜×차원 집계)과 `days/<날짜>.json`(그날 상세)으로 나눠 클라이언트에서 집계한다.
- 확인하지 않은 수치를 만들지 않는다. 미리보기를 가짜 데이터로 그렸으면 그렇다고 명시한다.

## nycflights13식 데이터셋 규칙

- 표 구성과 컬럼 이름을 원본 패키지에 맞추고, 다른 점(단위 km, 시간대 Asia/Seoul, 없는 컬럼, NA가 생기는 이유)은 README와 Rd에 적는다.
- 보조 표(공항 등)의 좌표·이름은 퍼블릭 도메인 출처(OurAirports)를 쓰고, 받은 사본을 `archive/`에 캐시해 다운로드 실패에 대비한다.
- R 패키지: DESCRIPTION(`Encoding: UTF-8`, `LazyDataCompression: xz`), 빈 NAMESPACE, 손으로 쓴 `man/*.Rd`, `.Rbuildignore`로 archive·site·scripts 제외. CSV는 `encoding = "UTF-8"`로 읽어 로캘과 무관하게.
- 워크플로에서 `R CMD build` + `R CMD INSTALL` + `library()`로 설치 시험을 한 뒤 커밋한다.

## 끝낼 때

대시보드 주소, 쌓인 기간과 빠진 날, 확인하지 못한 점(예: API의 '실제시간'이 무엇을 뜻하는지), 사용자가 할 일을 짧게 알린다.
