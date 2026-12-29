use indexmap::IndexMap;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::{Kit, Step};
use crate::Refusal;
use crate::trace::{Rows, text};

/// Old name to new name.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
pub struct Rename(#[schemars(extend("minProperties" = 1))] IndexMap<String, String>);

impl Step for Rename {
    fn build(&self, rows: Rows, _: &Kit<'_>) -> Result<Rows, Refusal> {
        let code = self
            .0
            .iter()
            .map(|(old, new)| format!("{}: {}", text(old), text(new)))
            .collect::<Vec<_>>();

        Ok(rows.call("rename", &format!("{{{}}}", code.join(", ")), |frame| {
            frame.rename(self.0.keys(), self.0.values(), true)
        }))
    }
}
