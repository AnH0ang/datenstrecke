use std::path::Path;

use jiff::civil::date;

use super::example::example;
use super::{Bindings, Example, Template, churn_data, separate, shared};
use crate::Refusal;

/// Customer churn: features, a model, an evaluation and scores.
pub struct Churn;

static EXAMPLE: Example = example!("churn":
    ".gitignore"
    "connections.yaml"
    "datenstrecke.yaml"
    "flows/features.yaml"
    "flows/model.yaml"
    "notebooks/explore_features.py"
    "pyproject.toml"
    "steps/__init__.py"
    "steps/features.py"
    "tests/features.yaml"
    "tests/fixtures/activity.csv"
    "tests/fixtures/churn_by_plan.csv"
    "tests/fixtures/events.csv"
    "tests/fixtures/features.csv"
    "uv.lock"
);

impl Template for Churn {
    fn name(&self) -> &'static str {
        "churn"
    }

    fn example(&self) -> &'static Example {
        &EXAMPLE
    }

    fn seed(&self, folder: &Path, _uploads: &Path) -> Result<(), Refusal> {
        churn_data::seed(&folder.join("lake"), 5_000, date(2025, 1, 1), date(2026, 12, 25))
    }

    fn connections(&self, _folder: &Path) -> Vec<(&'static str, Bindings)> {
        vec![("lake", shared("lake")), ("warehouse", separate("warehouse"))]
    }
}
