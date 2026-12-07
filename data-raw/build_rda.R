# dataset/*.csv 를 읽어 R 패키지 데이터(data/*.rda)로 저장한다. 기본 R 만 쓴다.
#   Rscript data-raw/build_rda.R

read <- function(name, ...) {
  path <- file.path("dataset", name)
  con <- if (grepl("\\.gz$", path)) gzfile(path) else file(path)
  # 로캘과 상관없이 UTF-8 로 읽는다 (encoding 은 다시 인코딩하지 않고 표시만 붙임)
  utils::read.csv(con, na.strings = "", stringsAsFactors = FALSE, encoding = "UTF-8", ...)
}
as_tbl <- function(df) {
  rownames(df) <- NULL
  class(df) <- c("tbl_df", "tbl", "data.frame")
  df
}
int_cols <- function(df, cols) { for (c in cols) df[[c]] <- as.integer(df[[c]]); df }

flights <- read("flights.csv.gz", colClasses = c(flight = "character", tailnum = "character"))
flights <- int_cols(flights, c("year", "month", "day", "dep_time", "sched_dep_time", "dep_delay",
                               "arr_time", "sched_arr_time", "arr_delay", "distance", "hour",
                               "minute", "cancelled"))
flights$time_hour <- as.POSIXct(flights$time_hour, tz = "Asia/Seoul", format = "%Y-%m-%d %H:%M:%S")
flights <- as_tbl(flights)

airlines <- as_tbl(read("airlines.csv"))

airports <- read("airports.csv", colClasses = c(faa = "character"))
airports$lat <- as.numeric(airports$lat)
airports$lon <- as.numeric(airports$lon)
airports$alt <- as.integer(airports$alt)
airports <- as_tbl(airports)

planes <- read("planes.csv", colClasses = c(type = "character"))
planes$first_seen <- as.Date(planes$first_seen)
planes$last_seen <- as.Date(planes$last_seen)
planes$n_flights <- as.integer(planes$n_flights)
planes <- as_tbl(planes)

dir.create("data", showWarnings = FALSE)
for (nm in c("flights", "airlines", "airports", "planes")) {
  save(list = nm, file = file.path("data", paste0(nm, ".rda")), compress = "xz")
}
cat(sprintf("flights %d, airlines %d, airports %d, planes %d\n",
            nrow(flights), nrow(airlines), nrow(airports), nrow(planes)))
cat(sprintf("기간: %s ~ %s\n", min(flights$time_hour, na.rm = TRUE), max(flights$time_hour, na.rm = TRUE)))
