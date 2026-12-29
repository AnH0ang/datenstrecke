use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::pick::Chosen;
use super::{Kit, Step};
use crate::Refusal;
use crate::trace::Rows;

/// Columns to test. Empty means all columns.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
pub struct DropNulls(Chosen);

impl Step for DropNulls {
    fn build(&self, rows: Rows, _: &Kit<'_>) -> Result<Rows, Refusal> {
        if matches!(&self.0, Chosen::Names(names) if names.is_empty()) {
            return Ok(rows.call("drop_nulls", "", |frame| frame.drop_nulls(None)));
        }

        let (columns, code) = self.0.selector();

        Ok(rows.call("drop_nulls", &code, |frame| frame.drop_nulls(Some(columns))))
    }
}
