use indexmap::IndexMap;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::Step;
use super::kit::{Kit, computed};
use crate::Refusal;
use crate::trace::Rows;

/// Name to expression. Adds or replaces columns.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
pub struct WithColumns(#[schemars(extend("minProperties" = 1))] IndexMap<String, String>);

impl Step for WithColumns {
    fn build(&self, rows: Rows, kit: &Kit<'_>) -> Result<Rows, Refusal> {
        let columns = self
            .0
            .iter()
            .map(|(name, sql)| Ok((name.clone(), kit.context.render(sql)?)));

        computed(rows, &columns.collect::<Result<Vec<_>, Refusal>>()?, kit)
    }

    fn expressions(&self) -> Vec<(String, String)> {
        self.0.clone().into_iter().collect()
    }
}
