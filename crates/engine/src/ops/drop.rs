use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::pick::Chosen;
use super::{Kit, Step};
use crate::Refusal;
use crate::trace::Rows;

/// Columns to remove.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
pub struct Drop(Chosen);

impl Step for Drop {
    fn build(&self, rows: Rows, _: &Kit<'_>) -> Result<Rows, Refusal> {
        let (columns, code) = self.0.selector();

        Ok(rows.call("drop", &code, |frame| frame.drop(columns)))
    }
}
