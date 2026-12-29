use indexmap::IndexMap;
use polars::prelude::*;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use serde_json::Value;

use super::case::Given;
use super::fields::{ColumnName, Fixed, NewColumn};
use super::{Kit, Step};
use crate::Refusal;
use crate::trace::{Rows, Term, text, texts, truth};

/// Replaces the values of a column by a list of new ones.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct MapValues {
    #[schemars(with = "ColumnName")]
    column: String,
    /// Old value to new value.
    #[schemars(with = "IndexMap<String, Fixed>", extend("minProperties" = 1))]
    to: IndexMap<String, Value>,
    /// The new value of all others. Without it they stay.
    #[serde(default)]
    otherwise: Given,
    /// A new column in the place of the old.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    #[schemars(with = "Option<NewColumn>")]
    into: Option<String>,
}

impl Step for MapValues {
    fn build(&self, rows: Rows, kit: &Kit<'_>) -> Result<Rows, Refusal> {
        let column = Term::column(&self.column);
        let others = if self.otherwise.is_nothing() {
            column.clone()
        } else {
            Term::sql(&self.otherwise.sql(kit.context)?)?
        };
        let old: Vec<_> = self.to.keys().map(String::as_str).collect();
        let new = series(self.to.values())?;
        let shown = self.to.values().map(python).collect::<Vec<_>>().join(", ");
        let code = format!("{}, [{shown}], default={}", texts(&old), others.code);
        let mapped = column
            .call("cast", "pl.String", |column| column.cast(DataType::String))
            .call("replace_strict", &code, |column| {
                let old = Series::new("old".into(), &old);
                column.replace_strict(
                    lit(old).implode(true),
                    lit(new).implode(true),
                    Some(others.expr),
                    None::<DataType>,
                )
            });

        Ok(rows.with_columns(&[mapped.alias(self.into.as_deref().unwrap_or(&self.column))]))
    }
}

/// The new values with the one type that fits them all.
fn series<'a>(values: impl Iterator<Item = &'a Value>) -> Result<Series, Refusal> {
    let values: Vec<_> = values
        .map(|value| match value {
            Value::Bool(value) => AnyValue::Boolean(*value),
            Value::String(value) => AnyValue::StringOwned(value.as_str().into()),
            Value::Number(number) => number.as_i64().map_or_else(
                || AnyValue::Float64(number.as_f64().unwrap_or(f64::NAN)),
                AnyValue::Int64,
            ),
            _ => AnyValue::Null,
        })
        .collect();

    Ok(Series::from_any_values("new".into(), &values, false)?)
}

fn python(value: &Value) -> String {
    match value {
        Value::Bool(value) => truth(*value).to_owned(),
        Value::String(value) => text(value),
        Value::Null => "None".to_owned(),
        other => other.to_string(),
    }
}
