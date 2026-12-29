use polars::prelude::Expr;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::pick::Chosen;
use super::{Kit, Step};
use crate::Refusal;
use crate::trace::Rows;

/// Columns to keep, in order.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
pub struct Select(Chosen);

impl Step for Select {
    fn build(&self, rows: Rows, _: &Kit<'_>) -> Result<Rows, Refusal> {
        let (columns, code) = self.0.selector();

        Ok(rows.call("select", &code, |frame| frame.select([Expr::Selector(columns)])))
    }
}
