use polars::prelude::*;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::{Found, Rule, Subject, Verdict, count, number};
use crate::expression::Context;
use crate::numbers::grouped;
use crate::ops::fields::Condition;
use crate::{Refusal, sql};

/// An expression is true for a share of the rows of a segment. Such as: at least 90% of the customers on the free plan
/// are predicted to leave.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Share {
    /// What is expected of a row, such as `prediction = 'urgent'`.
    #[schemars(with = "Condition")]
    expr: String,
    /// The rows that it is expected of. Empty is every row.
    #[serde(default, rename = "where", skip_serializing_if = "String::is_empty")]
    #[schemars(with = "Condition")]
    segment: String,
    /// The smallest share of rows, such as 0.9.
    #[schemars(range(min = 0, max = 1))]
    #[serde(skip_serializing_if = "Option::is_none")]
    min: Option<f64>,
    #[schemars(range(min = 0, max = 1))]
    #[serde(skip_serializing_if = "Option::is_none")]
    max: Option<f64>,
}

fn percent(share: f64) -> String {
    format!("{:.1}%", share * 100.0)
}

impl Rule for Share {
    /// A row outside the segment is null, and counts neither way.
    fn rule(&self, context: &Context) -> Result<Option<String>, Refusal> {
        let segment = if self.segment.is_empty() {
            "TRUE".to_owned()
        } else {
            context.render(&self.segment)?
        };
        let wanted = context.render(&self.expr)?;

        Ok(Some(format!(
            "CASE WHEN ({segment}) THEN COALESCE(({wanted}), FALSE) END"
        )))
    }

    fn aggregate(&self, computed: &str) -> Vec<(String, Expr)> {
        vec![
            ("rows".to_owned(), col(computed).count()),
            ("share".to_owned(), col(computed).mean()),
        ]
    }

    fn verdict(&self, found: &Found, _: &Subject<'_>) -> Result<Verdict, Refusal> {
        let (rows, Some(share)) = (count(found, "rows"), number(found, "share")) else {
            return Ok(Verdict::failed("No row is in the segment"));
        };
        let shown = format!("{} of {} rows", percent(share), grouped(rows));
        let verdict = match (self.min, self.max) {
            (Some(min), _) if share < min => Verdict::failed(format!("{shown}, expected at least {}", percent(min))),
            (_, Some(max)) if share > max => Verdict::failed(format!("{shown}, expected at most {}", percent(max))),
            _ => Verdict::passed(shown),
        };

        Ok(verdict.with(share))
    }

    /// The rows of the segment that are not as expected, or with only an upper bound, the ones that are.
    fn violations(&self, frame: LazyFrame, context: &Context) -> Result<Option<LazyFrame>, Refusal> {
        let rule = self.rule(context)?.unwrap_or_default();
        let wanted = if self.min.is_some() { "FALSE" } else { "TRUE" };

        Ok(Some(sql::query(
            [("self", frame)],
            &format!("SELECT * FROM self WHERE ({rule}) = {wanted}"),
        )?))
    }

    fn problem(&self) -> Option<Refusal> {
        (self.min.is_none() && self.max.is_none()).then(|| Refusal::new("Give min, max or both"))
    }
}
