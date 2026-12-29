use polars::prelude::*;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::pick::Chosen;
use super::round::changed;
use super::{Kit, Step};
use crate::Refusal;
use crate::trace::{Rows, Term};

/// Brings numbers to a common scale.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Scale {
    columns: Chosen,
    #[serde(default, skip_serializing_if = "String::is_empty")]
    suffix: String,
    /// `standard` gives mean 0 and deviation 1, `min_max` the range 0 to 1, `robust` uses median and quartiles.
    #[serde(default)]
    method: Method,
}

#[derive(Clone, Copy, Debug, Default, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
enum Method {
    #[default]
    Standard,
    MinMax,
    Robust,
}

impl Step for Scale {
    fn build(&self, rows: Rows, _: &Kit<'_>) -> Result<Rows, Refusal> {
        let column = || self.columns.each();
        let (middle, width) = match self.method {
            Method::Standard => (
                column().call("mean", "", Expr::mean),
                column().call("std", "", |column| column.std(1)),
            ),
            Method::MinMax => {
                let (low, high) = (column().call("min", "", Expr::min), column().call("max", "", Expr::max));
                (low.clone(), high.combine("-", low, |high, low| high - low))
            }
            Method::Robust => {
                let width = quartile(column(), 0.75).combine("-", quartile(column(), 0.25), |high, low| high - low);
                (column().call("median", "", Expr::median), width)
            }
        };
        let scaled =
            column()
                .combine("-", middle, |column, middle| column - middle)
                .combine("/", width, Expr::true_div);

        Ok(changed(rows, scaled, &self.suffix))
    }
}

pub fn quartile(column: Term, share: f64) -> Term {
    column.call("quantile", &format!("{share}, 'linear'"), |column| {
        column.quantile(lit(share), QuantileMethod::Linear)
    })
}
