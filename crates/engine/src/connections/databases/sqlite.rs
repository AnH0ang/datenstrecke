//! SQLite, whose values have a type of their own and whose columns only have a wish.

use polars::prelude::*;
use rusqlite::types::Value;
use rusqlite::{Connection, OpenFlags, params_from_iter};

use super::{failed, homeless};
use crate::Refusal;

pub const TABLES: &str = "SELECT name AS name FROM sqlite_master WHERE type IN ('table', 'view')";

/// `sqlite:///relative.db`, `sqlite:////absolute.db` or a path.
fn path_of(url: &str) -> &str {
    let rest = url.split_once(':').map_or(url, |(_, rest)| rest);

    rest.strip_prefix("///")
        .unwrap_or_else(|| rest.trim_start_matches("//"))
}

pub fn read(url: &str, statement: &str) -> Result<DataFrame, Refusal> {
    let client = Connection::open_with_flags(path_of(url), OpenFlags::SQLITE_OPEN_READ_ONLY).map_err(failed)?;
    let mut prepared = client.prepare(statement).map_err(|error| failed(error).at("query"))?;
    let columns: Vec<(PlSmallStr, Option<String>)> = prepared
        .columns()
        .map(|column| (column.name().into(), column.decl_type().map(str::to_uppercase)))
        .collect();
    let mut values: Vec<Vec<Value>> = vec![Vec::new(); columns.len()];
    let mut rows = prepared.query([]).map_err(|error| failed(error).at("query"))?;

    while let Some(row) = rows.next().map_err(failed)? {
        for (place, values) in values.iter_mut().enumerate() {
            values.push(row.get(place).map_err(failed)?);
        }
    }

    let columns = columns.into_iter().zip(values).map(|((name, declared), values)| {
        let kind = kind_of(&values, declared.as_deref());
        let cells: Vec<_> = values.into_iter().map(|value| cell(value, &kind)).collect();

        Ok(Series::from_any_values_and_dtype(name, &cells, &kind, true)?.into_column())
    });

    Ok(DataFrame::new_infer_height(columns.collect::<PolarsResult<_>>()?)?)
}

/// The one type that holds all values of a column.
fn kind_of(values: &[Value], declared: Option<&str>) -> DataType {
    let has = |wanted: fn(&Value) -> bool| values.iter().any(wanted);

    if has(|value| matches!(value, Value::Text(_))) {
        DataType::String
    } else if has(|value| matches!(value, Value::Blob(_))) {
        DataType::Binary
    } else if has(|value| matches!(value, Value::Real(_))) {
        DataType::Float64
    } else if has(|value| matches!(value, Value::Integer(_))) {
        DataType::Int64
    } else {
        // Without a value, only the table says what it would be.
        match declared {
            Some(name) if name.contains("INT") => DataType::Int64,
            Some(name) if ["REAL", "FLOA", "DOUB"].iter().any(|kind| name.contains(kind)) => DataType::Float64,
            Some(name) if name.contains("BLOB") => DataType::Binary,
            _ => DataType::String,
        }
    }
}

fn cell(value: Value, kind: &DataType) -> AnyValue<'static> {
    match (value, kind) {
        (Value::Null, _) => AnyValue::Null,
        (Value::Text(text), DataType::Binary) => AnyValue::BinaryOwned(text.into_bytes()),
        (Value::Text(text), _) => AnyValue::StringOwned(text.into()),
        (Value::Blob(bytes), DataType::String) => {
            AnyValue::StringOwned(String::from_utf8_lossy(&bytes).as_ref().into())
        }
        (Value::Blob(bytes), _) => AnyValue::BinaryOwned(bytes),
        (Value::Integer(number), DataType::String) => AnyValue::StringOwned(number.to_string().into()),
        #[expect(clippy::cast_precision_loss, reason = "the column holds floats")]
        (Value::Integer(number), DataType::Float64) => AnyValue::Float64(number as f64),
        (Value::Integer(number), _) => AnyValue::Int64(number),
        (Value::Real(number), DataType::String) => AnyValue::StringOwned(number.to_string().into()),
        (Value::Real(number), _) => AnyValue::Float64(number),
    }
}

pub fn named(table: &str) -> String {
    super::quoted(table, '"')
}

pub fn write(url: &str, frame: &DataFrame, table: &str, replace: bool) -> Result<(), Refusal> {
    let quoted = |name: &str| format!("\"{}\"", name.replace('"', "\"\""));
    let columns: Vec<_> = frame
        .schema()
        .iter()
        .map(|(name, kind)| {
            let wish = match kind {
                DataType::Boolean => "INTEGER",
                kind if kind.is_integer() => "INTEGER",
                kind if kind.is_float() || kind.is_decimal() => "REAL",
                DataType::Binary => "BLOB",
                DataType::String | DataType::Date | DataType::Time | DataType::Datetime(..) => "TEXT",
                kind => return Err(homeless(name, kind)),
            };

            Ok(format!("{} {wish}", quoted(name)))
        })
        .collect::<Result<_, Refusal>>()?;
    let mut client = Connection::open(path_of(url)).map_err(failed)?;
    let work = client.transaction().map_err(failed)?;

    if replace {
        work.execute_batch(&format!("DROP TABLE IF EXISTS {}", named(table)))
            .map_err(failed)?;
    }

    work.execute_batch(&format!(
        "CREATE TABLE IF NOT EXISTS {} ({})",
        named(table),
        columns.join(", ")
    ))
    .map_err(failed)?;

    {
        let names: Vec<_> = frame.get_column_names().into_iter().map(|name| quoted(name)).collect();
        let places = vec!["?"; names.len()].join(", ");
        let statement = format!("INSERT INTO {} ({}) VALUES ({places})", named(table), names.join(", "));
        let mut prepared = work.prepare(&statement).map_err(failed)?;

        for row in 0..frame.height() {
            let values = frame.columns().iter().map(|column| Ok(value(&column.get(row)?)));
            let values = values.collect::<PolarsResult<Vec<_>>>()?;
            prepared.execute(params_from_iter(values)).map_err(failed)?;
        }
    }

    work.commit().map_err(failed)
}

fn value(cell: &AnyValue<'_>) -> Value {
    // The cells of a column with only one value are owned.
    match cell.as_borrowed() {
        AnyValue::Null => Value::Null,
        AnyValue::Boolean(value) => Value::Integer(value.into()),
        AnyValue::String(text) => Value::Text(text.to_owned()),
        AnyValue::Binary(bytes) => Value::Blob(bytes.to_vec()),
        cell if cell.is_integer() => cell.extract().map_or(Value::Null, Value::Integer),
        cell if cell.is_float() || matches!(cell, AnyValue::Decimal(..)) => {
            cell.extract().map_or(Value::Null, Value::Real)
        }
        // Dates and times in the way that the functions of SQLite read them.
        cell => Value::Text(cell.to_string()),
    }
}
