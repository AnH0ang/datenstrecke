use polars::prelude::*;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::{Found, Rule, Subject, Verdict, count, float};
use crate::Refusal;
use crate::numbers::grouped;

/// The row count is within bounds.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct RowCount {
    #[schemars(range(min = 0))]
    #[serde(skip_serializing_if = "Option::is_none")]
    min: Option<i64>,
    #[schemars(range(min = 0))]
    #[serde(skip_serializing_if = "Option::is_none")]
    max: Option<i64>,
}

impl Rule for RowCount {
    fn aggregate(&self, _: &str) -> Vec<(String, Expr)> {
        vec![("rows".to_owned(), len())]
    }

    fn verdict(&self, found: &Found, _: &Subject<'_>) -> Result<Verdict, Refusal> {
        let rows = count(found, "rows");
        let shown = format!("{} rows", grouped(rows));
        let verdict = match (self.min, self.max) {
            (Some(min), _) if rows < min => Verdict::failed(format!("{shown}, expected at least {}", grouped(min))),
            (_, Some(max)) if rows > max => Verdict::failed(format!("{shown}, expected at most {}", grouped(max))),
            _ => Verdict::passed(shown),
        };

        Ok(verdict.with(float(rows)))
    }

    fn problem(&self) -> Option<Refusal> {
        (self.min.is_none() && self.max.is_none()).then(|| Refusal::new("Give min, max or both"))
    }
}
