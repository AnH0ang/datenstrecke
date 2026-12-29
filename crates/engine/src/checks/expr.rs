use polars::prelude::*;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::{Found, Rule, Subject, Verdict, count, float};
use crate::expression::Context;
use crate::numbers::counted;
use crate::{Refusal, sql};

/// The expression is true for every row.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
pub struct Expression(#[schemars(with = "crate::ops::fields::Condition")] String);

impl Rule for Expression {
    fn rule(&self, context: &Context) -> Result<Option<String>, Refusal> {
        context.render(&self.0).map(Some)
    }

    fn aggregate(&self, computed: &str) -> Vec<(String, Expr)> {
        vec![("broken".to_owned(), col(computed).fill_null(lit(false)).not().sum())]
    }

    fn verdict(&self, found: &Found, _: &Subject<'_>) -> Result<Verdict, Refusal> {
        let broken = count(found, "broken");
        let detail = if broken > 0 {
            format!("{} the rule", counted(broken, "row breaks", "rows break"))
        } else {
            String::new()
        };

        Ok(Verdict::of(broken == 0, detail).with(float(broken)))
    }

    fn violations(&self, frame: LazyFrame, context: &Context) -> Result<Option<LazyFrame>, Refusal> {
        let statement = format!(
            "SELECT * FROM self WHERE NOT COALESCE(({}), FALSE)",
            context.render(&self.0)?
        );

        Ok(Some(sql::query([("self", frame)], &statement)?))
    }
}
