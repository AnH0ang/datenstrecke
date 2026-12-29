use polars::prelude::*;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::{Found, Rule, Subject, Verdict, count, float};
use crate::Refusal;
use crate::expression::Context;
use crate::numbers::counted;
use crate::ops::fields::ColumnName;

/// No listed column contains a null.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
pub struct NotNull(#[schemars(with = "Vec<ColumnName>", length(min = 1))] Vec<String>);

impl Rule for NotNull {
    fn aggregate(&self, _: &str) -> Vec<(String, Expr)> {
        self.0
            .iter()
            .map(|column| (column.clone(), col(column.as_str()).null_count()))
            .collect()
    }

    fn verdict(&self, found: &Found, _: &Subject<'_>) -> Result<Verdict, Refusal> {
        let counts: Vec<_> = self
            .0
            .iter()
            .map(|column| (column, count(found, column)))
            .filter(|(_, count)| *count > 0)
            .collect();
        let shown: Vec<_> = counts
            .iter()
            .map(|(column, count)| format!("{column} has {}", counted(*count, "null", "nulls")))
            .collect();

        Ok(Verdict::of(counts.is_empty(), shown.join(", ")).with(float(counts.iter().map(|(_, count)| count).sum())))
    }

    fn violations(&self, frame: LazyFrame, _: &Context) -> Result<Option<LazyFrame>, Refusal> {
        let broken = self
            .0
            .iter()
            .map(|column| col(column.as_str()).is_null())
            .reduce(Expr::or);

        Ok(broken.map(|broken| frame.filter(broken)))
    }
}
