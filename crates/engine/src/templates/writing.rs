//! What the generators of demo data share: days, moments and files.

use std::fs::File;
use std::path::Path;

use jiff::civil::Date;
use polars::prelude::*;

use super::unwritable;
use crate::Refusal;

const EPOCH: Date = Date::constant(1970, 1, 1);

pub fn days_between(one: Date, other: Date) -> i64 {
    one.duration_until(other).as_hours() / 24
}

pub fn dates(days: &[Date]) -> PolarsResult<Series> {
    let numbers: Vec<_> = days.iter().map(|day| days_between(EPOCH, *day)).collect();

    Series::new("".into(), numbers)
        .cast(&DataType::Int32)?
        .cast(&DataType::Date)
}

/// Moments, as the seconds after a day began.
pub fn moments(first: Date, seconds: &[i64]) -> PolarsResult<Series> {
    let start = days_between(EPOCH, first) * 86_400;
    let numbers: Vec<_> = seconds.iter().map(|second| (start + second) * 1_000_000).collect();

    Series::new("".into(), numbers).cast(&DataType::Datetime(TimeUnit::Microseconds, None))
}

pub fn parquet_write(mut frame: DataFrame, path: &Path) -> Result<(), Refusal> {
    ParquetWriter::new(file_create(path)?).finish(&mut frame)?;

    Ok(())
}

/// Creates a file, with the folders above it.
pub fn file_create(path: &Path) -> Result<File, Refusal> {
    path.parent()
        .map_or(Ok(()), std::fs::create_dir_all)
        .and_then(|()| File::create(path))
        .map_err(|error| unwritable(path, error))
}
