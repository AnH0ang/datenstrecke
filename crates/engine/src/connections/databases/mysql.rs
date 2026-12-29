//! MySQL, MariaDB, or a service that speaks their protocol.

use mysql_async::consts::{ColumnFlags, ColumnType};
use mysql_async::prelude::Queryable;
use mysql_async::{Column as Described, Conn, DriverError, Error, Opts, Value};
use polars::prelude::*;

use super::{failed, homeless, quoted};
use crate::Refusal;
use crate::blocking::wait;

/// The most values that one statement takes.
const PLACES: usize = 60_000;
const DAY: i64 = 86_400_000_000;

/// Connects in the first way that the server knows.
async fn connect(ways: Vec<Opts>) -> Result<Conn, Refusal> {
    let mut refused = Refusal::new("There is no way to connect");

    for options in ways {
        match Conn::new(options).await {
            Ok(client) => return Ok(client),
            Err(Error::Driver(DriverError::NoClientSslFlagFromServer)) => {
                refused = Refusal::new("The server has no encryption").at("encryption");
            }
            Err(error) => return Err(failed(error)),
        }
    }

    Err(refused)
}

pub fn read(ways: Vec<Opts>, statement: &str) -> Result<DataFrame, Refusal> {
    wait(async {
        let mut client = connect(ways).await?;
        let mut result = client
            .exec_iter(statement, ())
            .await
            .map_err(|error| failed(error).at("query"))?;
        let columns: Vec<_> = result
            .columns_ref()
            .iter()
            .map(|column| (column.name_str().into_owned(), kind_of(column)))
            .collect();
        let mut cells: Vec<Vec<AnyValue<'static>>> = vec![Vec::new(); columns.len()];

        while let Some(row) = result.next().await.map_err(failed)? {
            for ((value, cells), (_, kind)) in row.unwrap().into_iter().zip(&mut cells).zip(&columns) {
                cells.push(cell(value, kind));
            }
        }

        drop(result);
        client.disconnect().await.map_err(failed)?;
        let columns = columns.into_iter().zip(cells).map(|((name, kind), cells)| {
            // A decimal comes as text, and is read once all of them are there.
            let read = if kind.is_decimal() { &DataType::String } else { &kind };

            Series::from_any_values_and_dtype(name.into(), &cells, read, true)?
                .strict_cast(&kind)
                .map(IntoColumn::into_column)
        });

        Ok(DataFrame::new_infer_height(columns.collect::<PolarsResult<_>>()?)?)
    })
}

fn kind_of(column: &Described) -> DataType {
    let unsigned = column.flags().contains(ColumnFlags::UNSIGNED_FLAG);
    let binary = column.character_set() == 63;

    match column.column_type() {
        ColumnType::MYSQL_TYPE_TINY if column.column_length() == 1 => DataType::Boolean,
        ColumnType::MYSQL_TYPE_TINY | ColumnType::MYSQL_TYPE_SHORT | ColumnType::MYSQL_TYPE_YEAR => DataType::Int32,
        ColumnType::MYSQL_TYPE_LONG | ColumnType::MYSQL_TYPE_INT24 if !unsigned => DataType::Int32,
        ColumnType::MYSQL_TYPE_LONG | ColumnType::MYSQL_TYPE_INT24 => DataType::Int64,
        ColumnType::MYSQL_TYPE_LONGLONG => {
            if unsigned {
                DataType::UInt64
            } else {
                DataType::Int64
            }
        }
        ColumnType::MYSQL_TYPE_FLOAT => DataType::Float32,
        ColumnType::MYSQL_TYPE_DOUBLE => DataType::Float64,
        ColumnType::MYSQL_TYPE_DECIMAL | ColumnType::MYSQL_TYPE_NEWDECIMAL => {
            DataType::Decimal(38, usize::from(column.decimals()).min(38))
        }
        ColumnType::MYSQL_TYPE_DATE | ColumnType::MYSQL_TYPE_NEWDATE => DataType::Date,
        ColumnType::MYSQL_TYPE_DATETIME | ColumnType::MYSQL_TYPE_TIMESTAMP => {
            DataType::Datetime(TimeUnit::Microseconds, None)
        }
        ColumnType::MYSQL_TYPE_TIME => DataType::Duration(TimeUnit::Microseconds),
        ColumnType::MYSQL_TYPE_BLOB
        | ColumnType::MYSQL_TYPE_LONG_BLOB
        | ColumnType::MYSQL_TYPE_MEDIUM_BLOB
        | ColumnType::MYSQL_TYPE_TINY_BLOB
        | ColumnType::MYSQL_TYPE_STRING
        | ColumnType::MYSQL_TYPE_VAR_STRING
            if binary =>
        {
            DataType::Binary
        }
        _ => DataType::String,
    }
}

fn cell(value: Value, kind: &DataType) -> AnyValue<'static> {
    let day = |year: u16, month: u8, day: u8| {
        let day = jiff::civil::Date::new(year.cast_signed(), month.cast_signed(), day.cast_signed()).ok()?;

        Some(day.duration_since(jiff::civil::date(1970, 1, 1)).as_hours() / 24)
    };

    match value {
        Value::NULL => AnyValue::Null,
        Value::Bytes(bytes) if *kind == DataType::Binary => AnyValue::BinaryOwned(bytes),
        Value::Bytes(bytes) => AnyValue::StringOwned(String::from_utf8_lossy(&bytes).as_ref().into()),
        Value::Int(number) if *kind == DataType::Boolean => AnyValue::Boolean(number != 0),
        Value::Int(number) => AnyValue::Int64(number),
        Value::UInt(number) => AnyValue::UInt64(number),
        Value::Float(number) => AnyValue::Float32(number),
        Value::Double(number) => AnyValue::Float64(number),
        Value::Date(year, month, at, hour, minute, second, micros) => match (day(year, month, at), kind) {
            // A date such as 0000-00-00 is none.
            (None, _) => AnyValue::Null,
            (Some(days), DataType::Date) => i32::try_from(days).map_or(AnyValue::Null, AnyValue::Date),
            (Some(days), _) => {
                let seconds = i64::from(hour) * 3_600 + i64::from(minute) * 60 + i64::from(second);

                AnyValue::Datetime(
                    days * DAY + seconds * 1_000_000 + i64::from(micros),
                    TimeUnit::Microseconds,
                    None,
                )
            }
        },
        Value::Time(negative, days, hours, minutes, seconds, micros) => {
            let seconds =
                (i64::from(days) * 24 + i64::from(hours)) * 3_600 + i64::from(minutes) * 60 + i64::from(seconds);
            let length = seconds * 1_000_000 + i64::from(micros);

            AnyValue::Duration(if negative { -length } else { length }, TimeUnit::Microseconds)
        }
    }
}

fn type_of(name: &str, kind: &DataType) -> Result<String, Refusal> {
    Ok(match kind {
        DataType::Boolean => "BOOLEAN".to_owned(),
        DataType::Int8 | DataType::Int16 | DataType::Int32 | DataType::UInt8 | DataType::UInt16 => "INTEGER".to_owned(),
        DataType::Int64 | DataType::UInt32 => "BIGINT".to_owned(),
        DataType::Float32 | DataType::Float64 => "DOUBLE".to_owned(),
        DataType::Decimal(precision, scale) => format!("DECIMAL({precision}, {scale})"),
        DataType::String => "LONGTEXT".to_owned(),
        DataType::Binary => "LONGBLOB".to_owned(),
        DataType::Date => "DATE".to_owned(),
        DataType::Time => "TIME(6)".to_owned(),
        DataType::Datetime(..) => "DATETIME(6)".to_owned(),
        kind => return Err(homeless(name, kind)),
    })
}

pub fn named(table: &str) -> String {
    quoted(table, '`')
}

/// Replaces a table, or appends to it. A table that is missing is created.
pub fn write(ways: Vec<Opts>, frame: &DataFrame, table: &str, replace: bool) -> Result<(), Refusal> {
    let quoted = |name: &str| format!("`{}`", name.replace('`', "``"));
    let (place, frame) = (named(table), without_zones(frame)?);
    let columns: Vec<_> = frame
        .schema()
        .iter()
        .map(|(name, kind)| Ok(format!("{} {}", quoted(name), type_of(name, kind)?)))
        .collect::<Result<_, Refusal>>()?;
    let names: Vec<_> = frame.get_column_names().into_iter().map(|name| quoted(name)).collect();

    wait(async {
        let mut client = connect(ways).await?;

        if replace {
            client
                .query_drop(format!("DROP TABLE IF EXISTS {place}"))
                .await
                .map_err(failed)?;
        }

        client
            .query_drop(format!("CREATE TABLE IF NOT EXISTS {place} ({})", columns.join(", ")))
            .await
            .map_err(failed)?;
        let mut work = client
            .start_transaction(mysql_async::TxOpts::default())
            .await
            .map_err(failed)?;
        let row = format!("({})", vec!["?"; names.len()].join(", "));
        let size = (PLACES / names.len().max(1)).clamp(1, 5_000);

        for start in (0..frame.height()).step_by(size) {
            let end = (start + size).min(frame.height());
            let mut values = Vec::with_capacity((end - start) * names.len());

            for row in start..end {
                for column in frame.columns() {
                    values.push(value(&column.get(row)?));
                }
            }

            let rows = vec![row.as_str(); end - start].join(", ");
            let statement = format!("INSERT INTO {place} ({}) VALUES {rows}", names.join(", "));
            work.exec_drop(statement, values).await.map_err(failed)?;
        }

        work.commit().await.map_err(failed)?;

        client.disconnect().await.map_err(failed)
    })
}

/// Times in UTC stay what they are, but no column of MySQL can say so.
fn without_zones(frame: &DataFrame) -> PolarsResult<DataFrame> {
    let naive = DataType::Datetime(TimeUnit::Microseconds, None);
    let schema = frame.schema();
    let zoned = schema
        .iter()
        .filter(|(_, kind)| matches!(kind, DataType::Datetime(_, Some(_))))
        .map(|(name, _)| col(name.clone()).cast(naive.clone()));

    frame.clone().lazy().with_columns(zoned.collect::<Vec<_>>()).collect()
}

fn value(cell: &AnyValue<'_>) -> Value {
    // The cells of a column with only one value are owned.
    match cell.as_borrowed() {
        AnyValue::Null => Value::NULL,
        AnyValue::Boolean(value) => Value::Int(value.into()),
        AnyValue::Binary(bytes) => Value::Bytes(bytes.to_vec()),
        AnyValue::String(text) => Value::Bytes(text.as_bytes().to_vec()),
        cell if cell.is_integer() => cell.extract().map_or(Value::NULL, Value::Int),
        cell if cell.is_float() => cell.extract().map_or(Value::NULL, Value::Double),
        // Decimals, dates and times are written as text, which the server reads as the type of the column.
        cell => Value::Bytes(cell.to_string().into_bytes()),
    }
}

pub const TABLES: &str = "SELECT table_name AS name FROM information_schema.tables WHERE table_schema = DATABASE()";
