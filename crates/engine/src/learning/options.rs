use std::sync::LazyLock;

use serde::Deserialize;
use serde_json::Value;

/// What the forms offer: estimators, algorithms and presets with their usual settings. The Python package has the same
/// list in code, and a test there compares the two.
#[derive(Deserialize)]
pub struct Options {
    pub estimators: Vec<Value>,
    pub algorithms: Vec<Value>,
    pub presets: Vec<Value>,
    /// The metrics that a version can be chosen by.
    pub metrics: Vec<String>,
}

pub static OPTIONS: LazyLock<Options> =
    LazyLock::new(|| serde_json::from_str(include_str!("options.json")).expect("the file belongs to this code"));

impl Options {
    /// The usual values that a search tries for an estimator.
    pub fn space_of(&self, estimator: &str) -> Option<&Value> {
        self.estimators
            .iter()
            .find(|option| option["value"] == estimator)
            .map(|option| &option["space"])
            .filter(|space| space.as_object().is_some_and(|space| !space.is_empty()))
    }

    /// What an estimator learns, if it is one of the known ones.
    pub fn task_of(&self, estimator: &str) -> Option<&str> {
        self.estimators.iter().find(|option| option["value"] == estimator)?["task"].as_str()
    }
}
