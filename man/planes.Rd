\name{planes}
\alias{planes}
\docType{data}
\title{Plane metadata / 항공기 정보}
\description{인천공항 운항 기록에 나온 항공기 등록기호별 기종.}
\usage{planes}
\format{
A data frame with columns:
\describe{
  \item{tailnum}{항공기 등록기호.}
  \item{type}{기종 코드 (인천 API 의 항공기 서브 타입).}
  \item{manufacturer, model}{제조사와 모델 (기종 코드로 찾음, 모르는 코드는 NA).}
  \item{carrier}{가장 많이 운항한 항공사 코드.}
  \item{first_seen, last_seen}{처음·마지막으로 기록된 날짜.}
  \item{n_flights}{기록된 운항 수 (인천 출발과 도착 합계).}
}
}
\details{
한국공항공사 API 는 등록기호를 주지 않아 인천을 오간 항공기만 담겨 있다.
nycflights13::planes 의 제작연도·좌석 수 같은 정보는 아직 없다.
}
\source{공공데이터포털: 인천국제공항공사_항공기 운항 현황 상세 조회.}
\keyword{datasets}
