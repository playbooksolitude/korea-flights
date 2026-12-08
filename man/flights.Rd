\name{flights}
\alias{flights}
\docType{data}
\title{Flights data / 한국 15개 공항을 오간 항공편}
\description{
한국 15개 공항(인천, 김포, 김해, 제주, 대구, 청주, 광주, 무안, 울산, 여수, 포항경주, 양양, 사천, 군산, 원주)을
오간 모든 항공편의 운항 실적. 한 편에 한 줄이고, 코드쉐어 판매편은 빼고 실제 운항편만 담았다.
nycflights13::flights 와 같은 컬럼 구조다. nycflights13 처럼 출발편만 쓰려면 \code{scope != "inbound"} 로 거른다.
}
\usage{flights}
\format{
A data frame with columns:
\describe{
  \item{year, month, day}{운항일. 출발 예정 기준이고, 입국편은 도착 예정 기준.}
  \item{dep_time, arr_time}{실제 출발·도착 시각 (HHMM, 한국 시간). 결항이거나 해외 쪽 기록이면 NA.}
  \item{sched_dep_time, sched_arr_time}{예정 출발·도착 시각 (HHMM).}
  \item{dep_delay, arr_delay}{출발·도착 지연 (분). 음수는 일찍 출발·도착.}
  \item{carrier}{항공사 코드 (편명 앞 2자리). \code{\link{airlines}} 참고.}
  \item{flight}{편명 번호.}
  \item{tailnum}{항공기 등록기호 (인천 출발편만). \code{\link{planes}} 참고.}
  \item{origin, dest}{출발·도착 공항 IATA 코드. \code{\link{airports}} 참고.}
  \item{distance}{두 공항 사이 대권거리 (km). nycflights13 은 마일이다.}
  \item{hour, minute}{예정 출발 시각의 시와 분 (입국편은 예정 도착 시각).}
  \item{time_hour}{예정 출발 시각 (시 단위, POSIXct, Asia/Seoul). 입국편은 예정 도착 시각.}
  \item{line}{D 국내선, I 국제선. 출발·도착 공항이 모두 한국이면 D (API 의 구분은 쓰지 않음).}
  \item{scope}{domestic 국내선(출발·도착 모두 있음), outbound 국제선 출국(출발 쪽만), inbound 국제선 입국(도착 쪽만).}
  \item{cancelled}{1 = 결항.}
  \item{status}{운항상태 원문 (출발, 지연, 결항 등).}
  \item{aircraft_type}{기종 코드 (인천 출발편만).}
}
}
\details{
국내선은 출발 공항의 출발 기록과 도착 공항의 도착 기록을 편명과 예정 시각(16시간 이내)으로 이어 한 줄로 만들었다.
국제선은 한국 쪽 기록만 있어서, 출국편은 도착 쪽이, 입국편은 출발 쪽이 NA 다.
인천↔김해처럼 국제선 환승객만 타는 국내 구간을 API 는 국제선으로 표시하지만, 여기서는 지리 기준으로 국내선(D)이다.
인천 API 는 실제 시각 대신 변경 시각을 주므로, 운항이 끝난 뒤의 변경 시각을 실제 시각으로 썼다.
}
\source{
공공데이터포털 (data.go.kr): 인천국제공항공사_항공기 운항 현황 상세 조회,
한국공항공사_실시간 항공기 운항정보 조회_GW. 공공누리 이용허락범위 제한 없음.
}
\examples{
if (requireNamespace("dplyr", quietly = TRUE)) {
  library(dplyr)
  flights |>
    filter(scope != "inbound") |>
    group_by(origin) |>
    summarise(n = n(), cancel_rate = mean(cancelled), mean_delay = mean(dep_delay, na.rm = TRUE))
}
}
\keyword{datasets}
