use indexmap::IndexMap;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::{Place, Values};
use crate::Refusal;
use crate::checks::Check;

/// What a dataset holds.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
pub enum Holds {
    // Snapshots from before datasets had this name call a table `dataset`.
    #[default]
    #[serde(alias = "dataset")]
    Table,
    Model,
    Evaluation,
}

impl Holds {
    pub const fn name(self) -> &'static str {
        match self {
            Self::Table => "table",
            Self::Model => "model",
            Self::Evaluation => "evaluation",
        }
    }

    /// `a table` or `an evaluation`.
    pub const fn article(self) -> &'static str {
        match self {
            Self::Table => "a table",
            Self::Model => "a model",
            Self::Evaluation => "an evaluation",
        }
    }
}

/// One dataset. Without a connection it is a snapshot in the store.
#[derive(Clone, Debug, Default, Serialize, Deserialize, JsonSchema)]
#[serde(default)]
#[schemars(extend("additionalProperties" = false))]
pub struct Dataset {
    #[serde(flatten)]
    pub place: Place,
    /// Markdown, shown on the canvas and in search.
    pub description: String,
    /// Descriptions of columns.
    pub columns: IndexMap<String, String>,
    /// Draws a frame around the nodes that share it.
    pub group: Option<String>,
    /// Assertions on a new snapshot.
    pub checks: Vec<Check>,
    /// The rows themselves, for a small table that is typed in.
    pub values: Option<Values>,
    /// `false` keeps no snapshot: what reads it reads through it.
    pub stored: Option<bool>,
}

impl Dataset {
    pub const fn external(&self) -> bool {
        self.place.connection.is_some()
    }

    pub fn problem(&self) -> Option<Refusal> {
        if self.external() && self.values.is_some() {
            return Some(Refusal::new("Give either a connection or values").at("values"));
        }

        self.place.problem()
    }
}
