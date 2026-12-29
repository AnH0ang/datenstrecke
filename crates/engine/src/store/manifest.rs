use indexmap::IndexMap;
use jiff::Timestamp;
use serde::{Deserialize, Serialize};
use serde_json::Value;

use super::ColumnStats;
use crate::flow::Holds;
use crate::learning::ModelManifest;

/// The rows of a snapshot.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct Output {
    pub file: String,
    pub rows: u64,
    pub size: u64,
    pub columns: Vec<ColumnStats>,
}

/// What a fingerprint is made of, kept so that a stale step can say what changed. Inputs are datasets.
#[derive(Clone, Debug, Default, PartialEq, Eq, Serialize, Deserialize)]
#[serde(default)]
pub struct Parts {
    pub definition: String,
    pub variables: IndexMap<String, String>,
    pub inputs: IndexMap<String, String>,
    pub source: String,
    pub code: String,
    pub lock: String,
}

/// One snapshot of a dataset.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct Manifest {
    pub node: String,
    #[serde(default)]
    pub kind: Holds,
    /// What wrote it. Empty for a dataset that was read from its connection.
    #[serde(default)]
    pub transform: String,
    /// The type of the transform, or `input`.
    #[serde(rename = "type")]
    pub made_by: String,
    pub fingerprint: String,
    pub parts: Parts,
    pub created_at: Timestamp,
    #[serde(default)]
    pub duration: f64,
    #[serde(default)]
    pub peak_memory: Option<u64>,
    #[serde(default)]
    pub commit: String,
    #[serde(default)]
    pub run_date: String,
    /// The rows. A model has none.
    #[serde(default)]
    pub output: Option<Output>,
    #[serde(default)]
    pub model: Option<ModelManifest>,
    #[serde(default)]
    pub metrics: IndexMap<String, f64>,
    #[serde(default)]
    pub report: Option<Value>,
}

impl Manifest {
    pub fn folder(&self) -> String {
        format!("{}/{}", self.node, self.fingerprint)
    }

    pub fn rows(&self) -> Option<u64> {
        self.output.as_ref().map(|output| output.rows)
    }

    /// Where the file with the rows is in the store.
    pub fn rows_path(&self) -> Option<String> {
        self.output
            .as_ref()
            .map(|output| format!("{}/{}", self.folder(), output.file))
    }
}
