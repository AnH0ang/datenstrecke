use polars::prelude::RoundMode;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::pick::Chosen;
use super::{Kit, Step};
use crate::Refusal;
use crate::trace::{Rows, Term, text};

/// Rounds numbers.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Round {
    columns: Chosen,
    #[serde(default, skip_serializing_if = "String::is_empty")]
    suffix: String,
    /// Digits after the point.
    #[serde(default)]
    decimals: u32,
}

impl Step for Round {
    fn build(&self, rows: Rows, _: &Kit<'_>) -> Result<Rows, Refusal> {
        let arguments = format!("{}, mode='half_away_from_zero'", self.decimals);
        let rounded = self.columns.each().call("round", &arguments, |column| {
            column.round(self.decimals, RoundMode::HalfAwayFromZero)
        });

        Ok(changed(rows, rounded, &self.suffix))
    }
}

/// Several columns with a new value, in their place or beside them under a longer name.
pub fn changed(rows: Rows, column: Term, suffix: &str) -> Rows {
    if suffix.is_empty() {
        return rows.with_columns(&[column]);
    }

    rows.with_columns(&[column.call("name.suffix", &text(suffix), |column| column.name().suffix(suffix))])
}
