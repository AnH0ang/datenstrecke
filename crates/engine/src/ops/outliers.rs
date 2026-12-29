use polars::prelude::*;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::fields::ColumnName;
use super::pick::Chosen;
use super::scale::quartile;
use super::{Kit, Step};
use crate::Refusal;
use crate::trace::{Rows, Term, texts};

/// Finds values far away from the others.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Outliers {
    /// The columns of numbers to look at.
    columns: Chosen,
    /// How far is too far: from the quartiles, or from the mean in standard deviations.
    #[serde(default)]
    method: Method,
    /// How many quartile distances or deviations are allowed. For deviations, 3 is usual.
    #[serde(default = "usual")]
    #[schemars(extend("exclusiveMinimum" = 0))]
    factor: f64,
    /// `mark` adds a column `NAME_outlier`, `clip` takes the bound, `null` clears the value.
    #[serde(default)]
    action: Action,
    /// Compares each value with its own group only.
    #[serde(default)]
    #[schemars(with = "Vec<ColumnName>")]
    by: Vec<String>,
}

#[derive(Clone, Copy, Debug, Default, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
enum Method {
    #[default]
    Iqr,
    Deviation,
}

#[derive(Clone, Copy, Debug, Default, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
enum Action {
    #[default]
    Mark,
    Drop,
    Clip,
    Null,
}

const fn usual() -> f64 {
    1.5
}

impl Step for Outliers {
    fn build(&self, rows: Rows, _: &Kit<'_>) -> Result<Rows, Refusal> {
        let column = || self.columns.each();
        let factor = || Term::new(lit(self.factor), format!("{:?}", self.factor));
        let (low, high, width) = match self.method {
            Method::Iqr => {
                let (low, high) = (quartile(column(), 0.25), quartile(column(), 0.75));
                let width = high.clone().combine("-", low.clone(), |high, low| high - low);
                (low, high, width)
            }
            Method::Deviation => {
                let middle = column().call("mean", "", Expr::mean);
                (middle.clone(), middle, column().call("std", "", |column| column.std(1)))
            }
        };
        let width = width.combine("*", factor(), |width, factor| width * factor);
        let low = self.grouped(low.combine("-", width.clone(), |low, width| low - width))?;
        let high = self.grouped(high.combine("+", width, |high, width| high + width))?;
        let bounds = format!("{}, {}", low.code, high.code);
        let inside = column().call("is_between", &bounds, |column| {
            column.is_between(low.expr.clone(), high.expr.clone(), ClosedInterval::Both)
        });

        Ok(match self.action {
            Action::Mark => {
                let outside = Term::new(inside.expr.not(), format!("(~{})", inside.code));
                rows.with_columns(&[
                    outside.call("name.suffix", "'_outlier'", |outside| outside.name().suffix("_outlier"))
                ])
            }
            Action::Drop => {
                let known = inside.call("fill_null", "True", |inside| inside.fill_null(lit(true)));
                let all = all_horizontal([known.expr])?;
                rows.filter(Term::new(all, format!("pl.all_horizontal({})", known.code)))
            }
            Action::Clip => {
                rows.with_columns(&[column().call("clip", &bounds, |column| column.clip(low.expr, high.expr))])
            }
            Action::Null => {
                let kept = when(inside.expr).then(column().expr).otherwise(lit(NULL));
                rows.with_columns(&[Term::new(
                    kept,
                    format!("pl.when({}).then({})", inside.code, column().code),
                )])
            }
        })
    }
}

impl Outliers {
    fn grouped(&self, bound: Term) -> Result<Term, Refusal> {
        over(bound, &self.by)
    }
}

/// The value of each group. No group is all rows.
pub fn over(term: Term, by: &[String]) -> Result<Term, Refusal> {
    if by.is_empty() {
        return Ok(term);
    }

    let keys: Vec<_> = by.iter().map(|name| col(name.as_str())).collect();

    Ok(Term {
        expr: term.expr.over(keys)?,
        code: format!("{}.over({})", term.code, texts(by)),
    })
}
