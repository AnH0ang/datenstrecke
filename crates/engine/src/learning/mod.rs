//! What the engine knows about models. They learn and predict in Python, and here is what they need and leave.

pub mod features;
pub mod metrics;
mod options;
mod settings;

use indexmap::IndexMap;
use serde::{Deserialize, Serialize};
use serde_json::{Map, Value};

pub use options::OPTIONS;
pub use settings::{Balance, Calibration, Direction, Fairness, Profit, Space, TaskKind, Threshold, Tune, Validation};

/// What scoring needs to know about a model before it is loaded.
#[derive(Clone, Debug, Default, PartialEq, Serialize, Deserialize)]
pub struct ModelSpec {
    pub target: String,
    pub features: Vec<String>,
    /// The columns that a prediction adds, with their types. Empty as long as only a fitted model can tell.
    #[serde(default)]
    pub added: IndexMap<String, String>,
    /// What a classifier can say. Empty as long as only a fitted model can tell.
    #[serde(default)]
    pub classes: Vec<Value>,
}

/// What a form needs to know about a feature.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct ModelInput {
    pub name: String,
    #[serde(rename = "type")]
    pub kind: String,
    /// The median, or the most frequent value.
    #[serde(default)]
    pub typical: Value,
    #[serde(default)]
    pub min: Option<f64>,
    #[serde(default)]
    pub max: Option<f64>,
    /// The most frequent values of a text.
    #[serde(default)]
    pub choices: Vec<String>,
}

/// What a snapshot of a model records. The model itself lives in `MLflow`.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct ModelManifest {
    #[serde(flatten)]
    pub spec: ModelSpec,
    pub uri: String,
    pub version: String,
    pub run_id: String,
    pub task: String,
    #[serde(default, rename = "schema_")]
    pub schema: IndexMap<String, String>,
    #[serde(default)]
    pub inputs: Vec<ModelInput>,
    #[serde(default)]
    pub params: Map<String, Value>,
    /// Dataset and fingerprint of the training data, as `dataset@fingerprint`.
    #[serde(default)]
    pub trained_on: String,
    /// The metric that versions are compared by.
    #[serde(default)]
    pub metric: String,
    /// Whether less of a metric of the project is better. The usual metrics are known.
    #[serde(default)]
    pub minimize: bool,
    /// Hash of the lockfile that the model was trained with.
    #[serde(default)]
    pub lock: String,
    #[serde(default)]
    pub interval: Value,
    /// How it was fitted. None for a model that a Python step returned.
    #[serde(default)]
    pub recipe: Value,
}
