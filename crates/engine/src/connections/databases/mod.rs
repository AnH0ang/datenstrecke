//! What the databases that are spoken to directly have in common.

pub mod mysql;
pub mod postgres;
pub mod sqlite;

use polars::prelude::*;

use super::{Entry, EntryKind};
use crate::flow::Place;
use crate::flow::place::Mode;
use crate::{Refusal, types};

/// A name such as `sales.orders`. Nothing else gets into a statement.
pub fn table(place: &Place) -> Result<&str, Refusal> {
    let name = place.table.as_deref().unwrap_or_default();
    let valid = |part: &str| {
        part.starts_with(|first: char| first.is_ascii_alphabetic() || first == '_')
            && part
                .chars()
                .all(|part| part.is_ascii_alphanumeric() || matches!(part, '_' | '$'))
    };

    if name.split('.').count() <= 3 && name.split('.').all(valid) {
        Ok(name)
    } else {
        Err(Refusal::new(format!("'{name}' is not a table name")).at("table"))
    }
}

/// Each part of a name in quotes, so that it can also be a word of SQL, such as `order`.
pub fn quoted(table: &str, quote: char) -> String {
    let parts: Vec<_> = table.split('.').map(|part| format!("{quote}{part}{quote}")).collect();

    parts.join(".")
}

/// The statement that gives the rows of a place. `named` writes the name of a table as the database wants it.
pub fn statement(place: &Place, named: fn(&str) -> String) -> Result<String, Refusal> {
    match &place.query {
        Some(query) => Ok(query.trim().trim_end_matches(';').to_owned()),
        None => Ok(format!("SELECT * FROM {}", named(table(place)?))),
    }
}

/// Whether a table is replaced. It can only be replaced or appended to.
pub fn replaces(place: &Place) -> Result<bool, Refusal> {
    match place.mode {
        Mode::Replace => Ok(true),
        Mode::Append => Ok(false),
        Mode::Merge => Err(Refusal::new("A database table can be replaced or appended to, not merged").at("mode")),
    }
}

/// Values that every database takes. They have no NaN, and not all of them have time zones or large numbers.
pub fn storable(frame: LazyFrame) -> PolarsResult<DataFrame> {
    let mut frame = frame;
    let schema = frame.collect_schema()?;
    let columns = schema.iter().filter_map(|(name, kind)| {
        let column = col(name.clone());

        match kind {
            DataType::Float32 | DataType::Float64 => Some(column.fill_nan(lit(NULL))),
            DataType::UInt64 | DataType::Int128 => Some(column.cast(DataType::Decimal(38, 0))),
            DataType::Datetime(_, zone) => {
                let column = match zone {
                    Some(_) => column.dt().convert_time_zone(TimeZone::UTC),
                    None => column,
                };

                Some(column.dt().cast_time_unit(TimeUnit::Microseconds))
            }
            DataType::Categorical(..) | DataType::Enum(..) | DataType::Null => Some(column.cast(DataType::String)),
            _ => None,
        }
    });

    frame.with_columns(columns.collect::<Vec<_>>()).collect()
}

/// The type of a column that no table can hold.
pub fn homeless(name: &str, kind: &DataType) -> Refusal {
    Refusal::new(format!(
        "No column of a database holds {name}, which is {}. Convert it first",
        types::name(kind)
    ))
}

pub fn entries(mut tables: Vec<String>, prefix: &str) -> Vec<Entry> {
    tables.sort_unstable();
    tables
        .into_iter()
        .filter(|name| name.starts_with(prefix))
        .map(|name| Entry {
            path: name.clone(),
            name,
            kind: EntryKind::Table,
            size: None,
        })
        .collect()
}

pub fn failed(error: impl std::error::Error) -> Refusal {
    // The first cause says more than the word in front of it.
    let cause = error.source().map(|cause| format!(": {cause}")).unwrap_or_default();

    Refusal::new(format!("{error}{cause}"))
        .at("connection")
        .with_code("connection")
}
