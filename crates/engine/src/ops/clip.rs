use polars::prelude::*;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::pick::Chosen;
use super::round::changed;
use super::{Kit, Step};
use crate::Refusal;
use crate::trace::Rows;

/// Keeps numbers within bounds.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Clip {
    columns: Chosen,
    #[serde(default, skip_serializing_if = "String::is_empty")]
    suffix: String,
    /// Smaller values become this one.
    min: Option<f64>,
    /// Larger values become this one.
    max: Option<f64>,
}

impl Step for Clip {
    fn build(&self, rows: Rows, _: &Kit<'_>) -> Result<Rows, Refusal> {
        let shown = |bound: Option<f64>| bound.map_or_else(|| "None".to_owned(), |bound| format!("{bound:?}"));
        let arguments = format!("{}, {}", shown(self.min), shown(self.max));
        let clipped = self.columns.each();
        let clipped = match (self.min, self.max) {
            (Some(min), Some(max)) => clipped.call("clip", &arguments, |column| column.clip(lit(min), lit(max))),
            (Some(min), None) => clipped.call("clip", &arguments, |column| column.clip_min(lit(min))),
            (None, Some(max)) => clipped.call("clip", &arguments, |column| column.clip_max(lit(max))),
            (None, None) => return Err(Refusal::new("Give min, max or both")),
        };

        Ok(changed(rows, clipped, &self.suffix))
    }
}
