use indexmap::IndexMap;
use polars::prelude::*;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::{Kit, Step};
use crate::trace::{Rows, text};
use crate::{Refusal, types};

/// Column to Polars type.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
pub struct Cast(#[schemars(extend("minProperties" = 1))] IndexMap<String, String>);

impl Step for Cast {
    fn build(&self, rows: Rows, _: &Kit<'_>) -> Result<Rows, Refusal> {
        let mut wanted = PlHashMap::new();

        for (column, name) in &self.0 {
            wanted.insert(column.as_str(), types::parse(name).map_err(|error| error.at(column))?);
        }

        let code = self
            .0
            .iter()
            .map(|(column, name)| format!("{}: pl.{name}", text(column)))
            .collect::<Vec<_>>();

        Ok(rows.call("cast", &format!("{{{}}}", code.join(", ")), |frame| {
            frame.cast(wanted, true)
        }))
    }
}
