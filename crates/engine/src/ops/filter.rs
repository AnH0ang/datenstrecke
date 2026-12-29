use indexmap::IndexMap;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::Step;
use super::fields::{Condition, OutputPort};
use super::kit::{Kit, filtered};
use crate::Refusal;
use crate::trace::Rows;

/// Keeps the rows for which this is true.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(untagged)]
pub enum Filter {
    Condition(String),
    Divided(Filtering),
}

#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Filtering {
    /// A condition for one row.
    #[serde(rename = "where")]
    #[schemars(with = "Condition")]
    condition: String,
    /// An output of the transform, which gets the other rows.
    #[schemars(with = "OutputPort")]
    rest: String,
}

impl Filter {
    fn condition(&self) -> &str {
        match self {
            Self::Condition(condition) | Self::Divided(Filtering { condition, .. }) => condition,
        }
    }
}

impl Step for Filter {
    fn writes(&self) -> Vec<&str> {
        match self {
            Self::Condition(_) => Vec::new(),
            Self::Divided(Filtering { rest, .. }) => vec![rest],
        }
    }

    fn build(&self, rows: Rows, kit: &Kit<'_>) -> Result<Rows, Refusal> {
        filtered(rows, &kit.context.render(self.condition())?, kit)
    }

    fn aside(&self, rows: &Rows, kit: &Kit<'_>) -> Result<IndexMap<String, Rows>, Refusal> {
        let Self::Divided(Filtering { condition, rest }) = self else {
            return Ok(IndexMap::new());
        };
        // Also the rows for which nobody can tell, because a value is missing...
        let others = format!("({}) IS NOT TRUE", kit.context.render(condition)?);

        Ok(IndexMap::from([(rest.clone(), filtered(rows.clone(), &others, kit)?)]))
    }
}
