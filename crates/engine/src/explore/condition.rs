use jiff::civil;
use polars::prelude::*;
use serde::{Deserialize, Serialize};

use crate::learning::features::is_number;
use crate::names::column_missing;
use crate::{Refusal, types};

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Comparison {
    Eq,
    Ne,
    Lt,
    Le,
    Gt,
    Ge,
    Contains,
    StartsWith,
    Null,
    NotNull,
}

/// Keeps the rows for which it is true. The value is text, and the type of the column says how to read it.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Condition {
    pub column: String,
    pub op: Comparison,
    #[serde(default)]
    pub value: String,
}

impl Condition {
    pub fn apply(&self, mut frame: LazyFrame) -> Result<LazyFrame, Refusal> {
        let schema = frame.collect_schema()?;
        let kind = schema.get(&self.column).ok_or_else(|| {
            let columns: Vec<_> = schema.iter_names().map(polars::prelude::PlSmallStr::as_str).collect();
            Refusal::new(column_missing(&self.column, &columns))
        })?;

        Ok(frame.filter(self.expression(kind)?))
    }

    fn expression(&self, kind: &DataType) -> Result<Expr, Refusal> {
        let column = col(self.column.as_str());
        let text = || column.clone().cast(DataType::String);
        let small = || text().str().to_lowercase();
        let wanted = || lit(self.value.to_lowercase());
        // Categories compare by their text.
        let own = is_number(kind) || kind.is_temporal() || *kind == DataType::Boolean;
        let compared = || if own { column.clone() } else { text() };

        Ok(match self.op {
            Comparison::Null => column.is_null(),
            Comparison::NotNull => column.is_not_null(),
            Comparison::Contains => small().str().contains_literal(wanted()),
            Comparison::StartsWith => small().str().starts_with(wanted()),
            Comparison::Eq => compared().eq(self.read(kind)?),
            // What is missing is not equal to anything, so it stays when a value is left out.
            Comparison::Ne => compared().neq_missing(self.read(kind)?),
            Comparison::Lt => compared().lt(self.read(kind)?),
            Comparison::Le => compared().lt_eq(self.read(kind)?),
            Comparison::Gt => compared().gt(self.read(kind)?),
            Comparison::Ge => compared().gt_eq(self.read(kind)?),
        })
    }

    fn read(&self, kind: &DataType) -> Result<Expr, Refusal> {
        let text = self.value.trim();
        let found = match kind {
            kind if is_number(kind) => text
                .parse::<i64>()
                .map(lit)
                .ok()
                .or_else(|| text.parse::<f64>().map(lit).ok()),
            DataType::Boolean => text.to_lowercase().parse::<bool>().map(lit).ok(),
            DataType::Date => text.parse::<civil::Date>().ok().map(|day| {
                let days = day.duration_since(civil::date(1970, 1, 1)).as_hours() / 24;
                lit(days).cast(DataType::Int32).cast(DataType::Date)
            }),
            // The Studio shows every time in UTC.
            DataType::Datetime(_, zone) => text.parse::<civil::DateTime>().ok().map(|time| {
                let since = time.duration_since(civil::date(1970, 1, 1).at(0, 0, 0, 0)).as_micros();
                let since = i64::try_from(since).unwrap_or(i64::MAX);
                lit(since).cast(DataType::Datetime(TimeUnit::Microseconds, zone.clone()))
            }),
            _ => Some(lit(self.value.as_str())),
        };

        found.ok_or_else(|| {
            let kind = types::name(kind);
            Refusal::new(format!(
                "'{}' does not fit {}, which is of the type {kind}",
                self.value, self.column
            ))
        })
    }
}
