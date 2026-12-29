use polars::prelude::*;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use serde_json::Value;

use super::fields::Fixed;
use super::pick::Chosen;
use super::round::changed;
use super::{Kit, Step};
use crate::Refusal;
use crate::trace::{Rows, text, truth};

/// Replaces nulls by a value or a strategy.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct FillNull {
    columns: Chosen,
    #[serde(default, skip_serializing_if = "String::is_empty")]
    suffix: String,
    #[serde(default)]
    #[schemars(with = "Fixed")]
    value: Option<Value>,
    strategy: Option<Strategy>,
}

#[derive(Clone, Copy, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
enum Strategy {
    Forward,
    Backward,
    Min,
    Max,
    Mean,
    Zero,
    One,
}

impl Step for FillNull {
    fn build(&self, rows: Rows, _: &Kit<'_>) -> Result<Rows, Refusal> {
        let column = self.columns.each();
        let filled = match (&self.value, self.strategy) {
            (Some(value), None) => {
                let (value, code) = fixed(value)?;
                column.call("fill_null", &code, |column| column.fill_null(value))
            }
            (None, Some(strategy)) => {
                let (strategy, word) = strategy.polars();
                column.call("fill_null", &format!("strategy='{word}'"), |column| {
                    column.fill_null_with_strategy(strategy)
                })
            }
            _ => return Err(Refusal::new("Give either value or strategy")),
        };

        Ok(changed(rows, filled, &self.suffix))
    }
}

impl Strategy {
    const fn polars(self) -> (FillNullStrategy, &'static str) {
        match self {
            Self::Forward => (FillNullStrategy::Forward(None), "forward"),
            Self::Backward => (FillNullStrategy::Backward(None), "backward"),
            Self::Min => (FillNullStrategy::Min, "min"),
            Self::Max => (FillNullStrategy::Max, "max"),
            Self::Mean => (FillNullStrategy::Mean, "mean"),
            Self::Zero => (FillNullStrategy::Zero, "zero"),
            Self::One => (FillNullStrategy::One, "one"),
        }
    }
}

/// The same without its Python.
pub fn literal(value: &Value) -> Expr {
    fixed(value).map_or_else(|_| lit(NULL), |(expr, _)| expr)
}

/// A value from YAML as a literal, which takes the type of the column where it can.
pub fn fixed(value: &Value) -> Result<(Expr, String), Refusal> {
    Ok(match value {
        Value::Null => (lit(NULL), "None".to_owned()),
        Value::Bool(value) => (lit(*value), truth(*value).to_owned()),
        Value::String(value) => (lit(value.as_str()), text(value)),
        Value::Number(number) => {
            if let Some(whole) = number.as_i64() {
                // A small number takes the type of the column, and only a large one brings its own.
                (i32::try_from(whole).map_or_else(|_| lit(whole), lit), whole.to_string())
            } else {
                let number = number.as_f64().unwrap_or(f64::NAN);
                (lit(number), format!("{number:?}"))
            }
        }
        Value::Array(_) | Value::Object(_) => return Err(Refusal::new("Give a single value")),
    })
}
