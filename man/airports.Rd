\name{airports}
\alias{airports}
\docType{data}
\title{Airport metadata / 공항 정보}
\description{\code{\link{flights}} 에 나오는 공항의 코드, 이름, 위치.}
\usage{airports}
\format{
A data frame with columns:
\describe{
  \item{faa}{IATA 공항 코드 (nycflights13 과 이름을 맞췄다).}
  \item{name}{영문 공항명.}
  \item{name_ko}{국문 공항명 (국내 15개 공항만).}
  \item{lat, lon}{위도, 경도.}
  \item{alt}{고도 (피트).}
  \item{city}{도시.}
  \item{country}{ISO 국가 코드.}
  \item{icao}{ICAO 공항 코드.}
}
}
\source{OurAirports (\url{https://ourairports.com/data/}), public domain.}
\keyword{datasets}
