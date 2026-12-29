use polars::prelude::*;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::pick::{Chosen, named};
use super::{Kit, Step};
use crate::Refusal;
use crate::trace::{Rows, text, texts};

/// Turns columns into rows.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Unpivot {
    /// Columns that become rows.
    on: Chosen,
    #[serde(default)]
    index: Vec<String>,
    #[serde(default = "variable")]
    variable_name: String,
    #[serde(default = "value")]
    value_name: String,
}

fn variable() -> String {
    "variable".to_owned()
}

fn value() -> String {
    "value".to_owned()
}

impl Step for Unpivot {
    fn build(&self, rows: Rows, _: &Kit<'_>) -> Result<Rows, Refusal> {
        let (on, code) = self.on.selector();
        let arguments = format!(
            "on={code}, index={}, variable_name={}, value_name={}",
            texts(&self.index),
            text(&self.variable_name),
            text(&self.value_name)
        );

        Ok(rows.call("unpivot", &arguments, |frame| {
            frame.unpivot(UnpivotArgsDSL {
                on: Some(on),
                index: named(&self.index, true),
                variable_name: Some(self.variable_name.as_str().into()),
                value_name: Some(self.value_name.as_str().into()),
            })
        }))
    }
}
