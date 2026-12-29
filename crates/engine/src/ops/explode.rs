use polars::prelude::ExplodeOptions;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::fields::ColumnName;
use super::pick::named;
use super::{Kit, Step};
use crate::Refusal;
use crate::trace::{Rows, texts};

/// List columns to turn into rows.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
pub struct Explode(#[schemars(with = "Vec<ColumnName>", length(min = 1))] Vec<String>);

impl Step for Explode {
    fn build(&self, rows: Rows, _: &Kit<'_>) -> Result<Rows, Refusal> {
        let options = ExplodeOptions {
            empty_as_null: false,
            keep_nulls: true,
        };

        Ok(rows.call("explode", &texts(&self.0), |frame| {
            frame.explode(named(&self.0, true), options)
        }))
    }
}
