use calamine::{Data, Reader, open_workbook_auto_from_rs};
use polars::prelude::*;
use rust_xlsxwriter::{Format as Style, Workbook, XlsxError};
use serde::Deserialize;

use super::{Native, Options, content, settings};
use crate::Refusal;
use crate::storage::Storage;

/// Excel, and the spreadsheets of `LibreOffice`.
pub struct Spreadsheet;

#[derive(Default, Deserialize)]
#[serde(default, deny_unknown_fields)]
struct Reading {
    sheet_name: Option<String>,
    /// Counted from 1.
    sheet_id: Option<usize>,
    has_header: Option<bool>,
}

impl Native for Spreadsheet {
    fn scan(&self, storage: &Storage, path: &str, options: &Options) -> Result<LazyFrame, Refusal> {
        let reading: Reading = settings(options)?;
        let failed = |error: calamine::Error| Refusal::new(error.to_string()).at("path");
        let mut book = open_workbook_auto_from_rs(content(storage, path)?).map_err(failed)?;
        let sheets = book.sheet_names();
        let place = reading.sheet_id.unwrap_or(1).saturating_sub(1);
        let sheet = match reading.sheet_name {
            Some(name) => name,
            None => sheets
                .get(place)
                .cloned()
                .ok_or_else(|| Refusal::new("There is no such sheet").at("options"))?,
        };
        let cells = book.worksheet_range(&sheet).map_err(failed)?;
        let mut rows = cells.rows();
        let names: Vec<String> = if reading.has_header.unwrap_or(true) {
            rows.next()
                .into_iter()
                .flatten()
                .enumerate()
                .map(|(place, cell)| header(place, cell))
                .collect()
        } else {
            (1..=cells.width()).map(|place| format!("column_{place}")).collect()
        };
        let rows: Vec<_> = rows.collect();
        let columns = names.into_iter().enumerate().map(|(place, name)| {
            let cells: Vec<_> = rows.iter().map(|row| row.get(place).unwrap_or(&Data::Empty)).collect();
            let kind = kind_of(&cells);
            let values: Vec<_> = cells.iter().map(|cell| value(cell, &kind)).collect();

            Ok(Series::from_any_values_and_dtype(name.into(), &values, &kind, false)?.into_column())
        });

        Ok(DataFrame::new_infer_height(columns.collect::<PolarsResult<_>>()?)?.lazy())
    }

    fn sink(&self, frame: LazyFrame, storage: &Storage, path: &str, _: &Options) -> Result<(), Refusal> {
        if !path.to_lowercase().ends_with(".xlsx") {
            return Err(Refusal::new("Only .xlsx files can be written").at("format"));
        }

        storage.write(path, workbook(&frame.collect()?)?)
    }
}

fn header(place: usize, cell: &Data) -> String {
    let text = cell.to_string();

    if text.trim().is_empty() {
        format!("column_{}", place + 1)
    } else {
        text
    }
}

/// The one type that holds all cells of a column.
fn kind_of(cells: &[&Data]) -> DataType {
    let mut found = cells
        .iter()
        .filter(|cell| !matches!(cell, Data::Empty | Data::Error(_)))
        .peekable();

    if found.peek().is_none() {
        return DataType::String;
    }

    let all = |wanted: fn(&Data) -> bool| found.clone().all(|cell| wanted(cell));

    if all(|cell| matches!(cell, Data::Bool(_))) {
        DataType::Boolean
    } else if all(|cell| matches!(cell, Data::DateTime(_) | Data::DateTimeIso(_))) {
        let days = found.all(|cell| time_of(cell).is_some_and(|time| time % 86_400_000 == 0));
        if days {
            DataType::Date
        } else {
            DataType::Datetime(TimeUnit::Milliseconds, None)
        }
    } else if all(|cell| matches!(cell, Data::Int(_)) || matches!(cell, Data::Float(number) if number.fract() == 0.0)) {
        DataType::Int64
    } else if all(|cell| matches!(cell, Data::Int(_) | Data::Float(_))) {
        DataType::Float64
    } else {
        DataType::String
    }
}

/// Milliseconds from 1970.
fn time_of(cell: &Data) -> Option<i64> {
    match cell {
        #[expect(clippy::cast_possible_truncation, reason = "a time of day has fewer digits")]
        Data::DateTime(time) => Some(((time.as_f64() - 25_569.0) * 86_400_000.0).round() as i64),
        Data::DateTimeIso(text) => {
            let time: jiff::civil::DateTime = text.parse().ok()?;

            Some(
                time.duration_since(jiff::civil::date(1970, 1, 1).at(0, 0, 0, 0))
                    .as_millis()
                    .try_into()
                    .ok()?,
            )
        }
        _ => None,
    }
}

fn value(cell: &Data, kind: &DataType) -> AnyValue<'static> {
    match (cell, kind) {
        (Data::Empty | Data::Error(_), _) => AnyValue::Null,
        (Data::Bool(value), DataType::Boolean) => AnyValue::Boolean(*value),
        (_, DataType::Date) => time_of(cell)
            .and_then(|time| i32::try_from(time / 86_400_000).ok())
            .map_or(AnyValue::Null, AnyValue::Date),
        (_, DataType::Datetime(..)) => time_of(cell).map_or(AnyValue::Null, |time| {
            AnyValue::Datetime(time, TimeUnit::Milliseconds, None)
        }),
        (Data::Int(number), DataType::Int64) => AnyValue::Int64(*number),
        #[expect(clippy::cast_possible_truncation, reason = "only whole numbers get here")]
        (Data::Float(number), DataType::Int64) => AnyValue::Int64(*number as i64),
        #[expect(clippy::cast_precision_loss, reason = "the column holds floats")]
        (Data::Int(number), DataType::Float64) => AnyValue::Float64(*number as f64),
        (Data::Float(number), DataType::Float64) => AnyValue::Float64(*number),
        (cell, _) => AnyValue::StringOwned(cell.to_string().into()),
    }
}

/// A frame as an Excel file, with its columns as a table.
pub fn workbook(frame: &DataFrame) -> Result<Vec<u8>, Refusal> {
    let failed = |error: XlsxError| Refusal::new(error.to_string());
    let mut book = Workbook::new();
    let sheet = book.add_worksheet();
    let (bold, day, time) = (
        Style::new().set_bold(),
        Style::new().set_num_format("yyyy-mm-dd"),
        Style::new().set_num_format("yyyy-mm-dd hh:mm:ss"),
    );

    for (place, column) in frame.columns().iter().enumerate() {
        let place = u16::try_from(place).map_err(|_| Refusal::new("Excel takes 16,384 columns at most"))?;
        sheet
            .write_string_with_format(0, place, column.name().as_str(), &bold)
            .map_err(failed)?;

        for row in 0..column.len() {
            let at = u32::try_from(row + 1).map_err(|_| Refusal::new("Excel takes 1,048,576 rows at most"))?;
            let cell = column.get(row)?;
            // Also a category, which is a text to whoever reads the sheet.
            if let Some(text) = cell.get_str() {
                sheet.write_string(at, place, text).map_err(failed)?;
                continue;
            }

            #[expect(clippy::cast_precision_loss, reason = "Excel counts times as floats")]
            let written = match cell.as_borrowed() {
                AnyValue::Null => continue,
                AnyValue::Boolean(value) => sheet.write_boolean(at, place, value),
                AnyValue::Date(days) => sheet.write_number_with_format(at, place, f64::from(days) + 25_569.0, &day),
                AnyValue::Datetime(since, unit, _) => {
                    let ticks = match unit {
                        TimeUnit::Nanoseconds => 86_400e9,
                        TimeUnit::Microseconds => 86_400e6,
                        TimeUnit::Milliseconds => 86_400e3,
                    };

                    sheet.write_number_with_format(at, place, since as f64 / ticks + 25_569.0, &time)
                }
                cell if cell.is_primitive_numeric() || matches!(cell, AnyValue::Decimal(..)) => {
                    match cell.extract::<f64>().filter(|number| number.is_finite()) {
                        Some(number) => sheet.write_number(at, place, number),
                        None => continue,
                    }
                }
                cell => sheet.write_string(at, place, cell.to_string()),
            };
            written.map_err(failed)?;
        }
    }

    sheet.autofit();
    book.save_to_buffer().map_err(failed)
}
