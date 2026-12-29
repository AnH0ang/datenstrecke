use polars::prelude::*;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::fields::{ColumnName, Order};
use super::outliers::over;
use super::{Kit, Step, order};
use crate::Refusal;
use crate::trace::{Rows, Term};

/// Keeps the first rows of each group.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Top {
    /// How many rows of each group to keep.
    #[schemars(range(min = 1))]
    rows: u32,
    /// Columns that form a group. Empty takes all rows as one.
    #[serde(default)]
    #[schemars(with = "Vec<ColumnName>")]
    by: Vec<String>,
    /// What comes first.
    #[serde(deserialize_with = "order::terms")]
    #[schemars(with = "Order")]
    order: Vec<String>,
}

impl Step for Top {
    fn build(&self, rows: Rows, _: &Kit<'_>) -> Result<Rows, Refusal> {
        let order = order::read(&self.by.iter().chain(&self.order).cloned().collect::<Vec<_>>());
        let rows = rows.call("sort", &order.code, |frame| frame.sort(order.columns, order.options));

        if self.by.is_empty() {
            return Ok(rows.call("head", &self.rows.to_string(), |frame| frame.limit(self.rows)));
        }

        let place = over(numbered(), &self.by)?;

        Ok(rows.filter(Term::new(
            place.expr.lt(lit(self.rows)),
            format!("{} < {}", place.code, self.rows),
        )))
    }
}

/// The number of each row, from 0.
pub fn numbered() -> Term {
    Term::new(int_range(lit(0), len(), 1, DataType::Int64), "pl.int_range(pl.len())")
}
