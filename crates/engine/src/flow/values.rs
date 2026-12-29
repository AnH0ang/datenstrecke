use indexmap::IndexMap;
use jiff::civil;
use polars::prelude::*;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use serde_json::Value;

use crate::Refusal;
use crate::ops::fields::Fixed;

/// The columns and the rows of a table that somebody typed in or pasted.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Values {
    /// Column to type, in the order of the columns.
    #[schemars(extend("minProperties" = 1))]
    pub types: IndexMap<String, Kind>,
    /// A list for each row, with one value or null per column.
    #[serde(default)]
    #[schemars(with = "Vec<Vec<Fixed>>", length(max = 1000))]
    pub rows: Vec<Vec<Value>>,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
#[schemars(inline)]
pub enum Kind {
    String,
    Int64,
    Float64,
    Boolean,
    Date,
    Datetime,
}

impl Kind {
    const fn polars(self) -> DataType {
        match self {
            Self::String => DataType::String,
            Self::Int64 => DataType::Int64,
            Self::Float64 => DataType::Float64,
            Self::Boolean => DataType::Boolean,
            Self::Date => DataType::Date,
            Self::Datetime => DataType::Datetime(TimeUnit::Microseconds, None),
        }
    }

    /// A value of the file as the type of its column.
    fn read(self, value: &Value) -> Option<AnyValue<'static>> {
        let text = || value.as_str().map(str::trim);

        Some(match (self, value) {
            (_, Value::Null) => AnyValue::Null,
            (Self::String, Value::String(text)) => AnyValue::StringOwned(text.as_str().into()),
            (Self::String, other) => AnyValue::StringOwned(other.to_string().into()),
            (Self::Int64, Value::Number(number)) => {
                AnyValue::Int64(number.as_i64().or_else(|| whole(number.as_f64().unwrap_or(f64::NAN)))?)
            }
            (Self::Int64, _) => AnyValue::Int64(text()?.parse().ok()?),
            (Self::Float64, Value::Number(number)) => AnyValue::Float64(number.as_f64()?),
            (Self::Float64, _) => AnyValue::Float64(text()?.parse().ok()?),
            (Self::Boolean, Value::Bool(value)) => AnyValue::Boolean(*value),
            (Self::Boolean, Value::Number(number)) => AnyValue::Boolean(match number.as_i64() {
                Some(0) => false,
                Some(1) => true,
                _ => return None,
            }),
            (Self::Boolean, _) => AnyValue::Boolean(match text()?.to_lowercase().as_str() {
                "true" | "yes" | "on" | "1" => true,
                "false" | "no" | "off" | "0" => false,
                _ => return None,
            }),
            (Self::Date, _) => {
                let day: civil::Date = text()?.parse().ok()?;

                AnyValue::Date(day.since(civil::date(1970, 1, 1)).ok()?.get_days())
            }
            (Self::Datetime, _) => {
                let time: civil::DateTime = text()?.parse().ok()?;
                let since = time
                    .to_zoned_datetime(jiff::tz::TimeZone::UTC)
                    .ok()?
                    .timestamp()
                    .as_microsecond();

                AnyValue::Datetime(since, TimeUnit::Microseconds, None)
            }
        })
    }
}

#[expect(clippy::cast_possible_truncation, reason = "only whole numbers that fit get here")]
fn whole(number: f64) -> Option<i64> {
    (number.fract() == 0.0 && number.abs() < 9e15).then_some(number as i64)
}

impl Values {
    /// Every row that does not fit the columns.
    pub fn problems(&self) -> Vec<Refusal> {
        let mut found = Vec::new();

        for (index, row) in self.rows.iter().enumerate() {
            let refused =
                |message: String| Refusal::new(format!("Row {} {message}", index + 1)).at(format!("rows.{index}"));

            if row.len() == self.types.len() {
                let broken = row
                    .iter()
                    .zip(&self.types)
                    .filter(|(value, (_, kind))| kind.read(value).is_none());
                found.extend(
                    broken.map(|(value, (name, kind))| refused(format!("has {value} in {name}, which is no {kind:?}"))),
                );
            } else {
                found.push(refused(format!(
                    "has the wrong number of values: {} for {} columns",
                    row.len(),
                    self.types.len()
                )));
            }
        }

        found
    }

    pub fn frame(&self) -> PolarsResult<LazyFrame> {
        let columns = self.types.iter().enumerate().map(|(index, (name, kind))| {
            let cells: Vec<_> = self
                .rows
                .iter()
                .map(|row| {
                    row.get(index)
                        .and_then(|value| kind.read(value))
                        .unwrap_or(AnyValue::Null)
                })
                .collect();

            Ok(Series::from_any_values_and_dtype(name.as_str().into(), &cells, &kind.polars(), true)?.into_column())
        });

        Ok(DataFrame::new_infer_height(columns.collect::<PolarsResult<_>>()?)?.lazy())
    }
}

#[cfg(test)]
mod tests {
    use serde_json::json;

    use super::*;

    fn values(types: Value, rows: Value) -> Values {
        crate::shape::read(&json!({ "types": types, "rows": rows })).unwrap()
    }

    #[test]
    fn a_table_that_was_typed_in_has_its_types() {
        let table = values(
            json!({ "name": "String", "count": "Int64", "day": "Date", "at": "Datetime", "open": "Boolean" }),
            json!([
                ["a", 1, "2026-01-31", "2026-01-31T08:00:00", true],
                [5, 2.0, null, null, "no"]
            ]),
        );
        let found = table.frame().unwrap().collect().unwrap();

        assert_eq!(table.problems(), []);
        assert_eq!(
            found,
            df!(
                "name" => ["a", "5"],
                "count" => [1i64, 2],
                "day" => Series::new("".into(), [Some(20_484), None]).cast(&DataType::Date).unwrap(),
                "at" => Series::new("".into(), [Some(1_769_846_400_000_000i64), None]).cast(&Kind::Datetime.polars()).unwrap(),
                "open" => [true, false],
            )
            .unwrap()
        );
    }

    #[test]
    fn a_row_that_does_not_fit_is_named() {
        let table = values(json!({ "a": "Int64", "b": "Date" }), json!([[1], ["x", "2026-02-30"]]));
        let found: Vec<_> = table
            .problems()
            .into_iter()
            .map(|problem| (problem.field, problem.message))
            .collect();

        assert_eq!(
            found[0],
            (
                "rows.0".into(),
                "Row 1 has the wrong number of values: 1 for 2 columns".into()
            )
        );
        assert_eq!(
            found[1],
            ("rows.1".into(), "Row 2 has \"x\" in a, which is no Int64".into())
        );
        assert_eq!(found.len(), 3);
    }
}
