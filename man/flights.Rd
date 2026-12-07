\name{flights}
\alias{flights}
\docType{data}
\title{Flights data / 한국 15개 공항 출발 항공편}
\description{
한국 15개 공항(인천, 김포, 김해, 제주, 대구, 청주, 광주, 무안, 울산, 여수, 포항경주, 양양, 사천, 군산, 원주)에서
출발한 모든 항공편의 운항 실적. 코드쉐어 판매편은 빼고 실제 운항편만 담았다.
nycflights13::flights 와 같은 구조다.
}
\usage{flights}
\format{
A data frame with columns:
\describe{
  \item{year, month, day}{운항일 (출발 예정 기준).}
  \item{dep_time, arr_time}{실제 출발·도착 시각 (HHMM, 한국 시간). 결항이면 NA.}
  \item{sched_dep_time, sched_arr_time}{예정 출발·도착 시각 (HHMM).}
  \item{dep_delay, arr_delay}{출발·도착 지연 (분). 음수는 일찍 출발·도착.}
  \item{carrier}{항공사 코드 (편명 앞 2자리). \code{\link{airlines}} 참고.}
  \item{flight}{편명 번호.}
  \item{tailnum}{항공기 등록기호 (인천 출발편만). \code{\link{planes}} 참고.}
  \item{origin, dest}{출발·도착 공항 IATA 코드. \code{\link{airports}} 참고.}
  \item{distance}{두 공항 사이 대권거리 (km). nycflights13 은 마일이다.}
  \item{hour, minute}{예정 출발 시각의 시와 분.}
  \item{time_hour}{예정 출발 시각 (시 단위, POSIXct, Asia/Seoul).}
  \item{line}{D 국내선, I 국제선.}
  \item{cancelled}{1 = 결항.}
  \item{status}{운항상태 원문 (출발, 지연, 결항 등).}
  \item{aircraft_type}{기종 코드 (인천 출발편만).}
}
}
\details{
도착 시각(\code{arr_time}, \code{arr_delay})은 도착 공항도 15개 공항 중 하나일 때(국내선)만 채워진다.
국제선은 해외 공항 도착 기록이 없어서 NA 다.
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
    group_by(origin) |>
    summarise(n = n(), cancel_rate = mean(cancelled), mean_delay = mean(dep_delay, na.rm = TRUE))
}
}
\keyword{datasets}
