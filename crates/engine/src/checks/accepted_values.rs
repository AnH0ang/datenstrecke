use indexmap::IndexMap;
use polars::prelude::*;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use serde_json::Value;

use super::{Found, Rule, Subject, Verdict, count, float};
use crate::Refusal;
use crate::expression::Context;
use crate::numbers::counted;
use crate::ops::fields::Fixed;
use crate::ops::literal;

/// A column holds only listed values.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
pub struct AcceptedValues(
    #[schemars(with = "IndexMap<String, Vec<Fixed>>", extend("minProperties" = 1))] IndexMap<String, Vec<Value>>,
);

impl AcceptedValues {
    /// Whether a value is another one. A null is none.
    fn outside(&self) -> Vec<(String, Expr)> {
        self.0
            .iter()
            .map(|(column, values)| {
                let found = col(column.as_str());
                let listed = values.iter().map(|value| found.clone().eq(literal(value)));
                let listed = listed.reduce(Expr::or).unwrap_or_else(|| lit(false));

                (column.clone(), found.is_not_null().and(listed.not()))
            })
            .collect()
    }
}

impl Rule for AcceptedValues {
    fn aggregate(&self, _: &str) -> Vec<(String, Expr)> {
        self.outside()
            .into_iter()
            .map(|(column, outside)| (column, outside.sum()))
            .collect()
    }

    fn verdict(&self, found: &Found, _: &Subject<'_>) -> Result<Verdict, Refusal> {
        let counts: Vec<_> = self
            .0
            .keys()
            .map(|column| (column, count(found, column)))
            .filter(|(_, count)| *count > 0)
            .collect();
        let shown: Vec<_> = counts
            .iter()
            .map(|(column, count)| format!("{column} has {}", counted(*count, "other value", "other values")))
            .collect();

        Ok(Verdict::of(counts.is_empty(), shown.join(", ")).with(float(counts.iter().map(|(_, count)| count).sum())))
    }

    fn violations(&self, frame: LazyFrame, _: &Context) -> Result<Option<LazyFrame>, Refusal> {
        let outside = self.outside().into_iter().map(|(_, outside)| outside).reduce(Expr::or);

        Ok(outside.map(|outside| frame.filter(outside)))
    }
}
