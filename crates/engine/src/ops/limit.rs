use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::{Kit, Step};
use crate::Refusal;
use crate::trace::Rows;

/// Number of rows to keep from the top.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
pub struct Limit(u32);

impl Step for Limit {
    fn build(&self, rows: Rows, _: &Kit<'_>) -> Result<Rows, Refusal> {
        Ok(rows.call("limit", &self.0.to_string(), |frame| frame.limit(self.0)))
    }
}
