//! The settings that several transforms with a model share.

use indexmap::IndexMap;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use serde_json::Value;

use crate::Refusal;
use crate::expression::Context;
use crate::flow::Duration;

/// What a model learns.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
#[schemars(rename = "Task")]
pub enum TaskKind {
    #[default]
    Classification,
    Regression,
}

impl TaskKind {
    pub const fn name(self) -> &'static str {
        match self {
            Self::Classification => "classification",
            Self::Regression => "regression",
        }
    }

    #[must_use]
    pub const fn other(self) -> Self {
        match self {
            Self::Classification => Self::Regression,
            Self::Regression => Self::Classification,
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
pub enum Balance {
    Weights,
    Oversample,
    Smote,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
pub enum Calibration {
    Sigmoid,
    Isotonic,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
pub enum Direction {
    Increasing,
    Decreasing,
}

/// How the metrics of a version are measured, when no dataset is wired to the input `validation`.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Validation {
    #[schemars(extend("exclusiveMinimum" = 0, "exclusiveMaximum" = 1))]
    pub holdout: Option<f64>,
    #[schemars(range(min = 2, max = 20))]
    pub folds: Option<u32>,
    /// Rows with the same key are either learned from or measured on.
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub by: Vec<String>,
    /// A column with the time. The model is measured on later rows.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub order: Option<String>,
}

impl Validation {
    /// What says how rows are divided. It tells nothing about new rows, so it is no feature by itself.
    pub fn columns(&self) -> impl Iterator<Item = &String> {
        self.by.iter().chain(&self.order)
    }

    pub fn problem(&self) -> Option<Refusal> {
        if self.holdout.is_some() == self.folds.is_some() {
            return Some(Refusal::new("Give one of holdout or folds"));
        }

        (!self.by.is_empty() && self.order.is_some()).then(|| Refusal::new("Give one of by or order"))
    }
}

/// A search for good parameters.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Tune {
    #[serde(default = "twenty")]
    #[schemars(range(min = 1))]
    pub trials: u32,
    #[serde(default)]
    pub timeout: Option<Duration>,
    /// Empty means the usual values for the estimator.
    #[serde(default, skip_serializing_if = "IndexMap::is_empty")]
    pub space: IndexMap<String, Space>,
}

const fn twenty() -> u32 {
    20
}

/// The values that one parameter may take in a search.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Space {
    #[serde(rename = "int", default, skip_serializing_if = "Option::is_none")]
    pub whole: Option<(i64, i64)>,
    #[serde(rename = "float", default, skip_serializing_if = "Option::is_none")]
    pub real: Option<(f64, f64)>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub choice: Option<Vec<Value>>,
    #[serde(default)]
    pub log: bool,
}

impl Tune {
    pub fn problem(&self) -> Option<Refusal> {
        self.space.iter().find_map(|(name, space)| {
            let kinds = [space.whole.is_some(), space.real.is_some(), space.choice.is_some()];
            let wrong = kinds.into_iter().filter(|given| *given).count() != 1;

            wrong.then(|| Refusal::new("Give one of int, float or choice").at(format!("space.{name}")))
        })
    }
}

/// From this probability on, the second of two classes is predicted. A number or `${params.name}`.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize, JsonSchema)]
#[serde(untagged)]
pub enum Threshold {
    Fixed(#[schemars(extend("exclusiveMinimum" = 0, "exclusiveMaximum" = 1))] f64),
    Variable(#[schemars(regex(pattern = r"^\$\{[^}]+\}$"))] String),
}

impl Threshold {
    /// The threshold as a number. A variable can hold anything, so its value is looked at again.
    pub fn resolve(&self, context: &Context) -> Result<f64, Refusal> {
        let value = match self {
            Self::Fixed(number) => Value::from(*number),
            Self::Variable(name) => context
                .resolve(&Value::String(name.clone()))
                .map_err(|error| error.at("threshold"))?,
        };

        value
            .as_f64()
            .filter(|value| *value > 0.0 && *value < 1.0)
            .ok_or_else(|| {
                let name = if let Self::Variable(name) = self {
                    name.as_str()
                } else {
                    "threshold"
                };

                Refusal::new(format!("{name} is {value}. A threshold is between 0 and 1")).at("threshold")
            })
    }
}

/// What one row of each kind brings in. A cost is a negative number. Positive is the second of two classes.
#[derive(Clone, Copy, Debug, Default, PartialEq, Serialize, Deserialize, JsonSchema)]
#[serde(default, deny_unknown_fields)]
pub struct Profit {
    /// Found, such as a customer who is called and stays.
    pub true_positive: f64,
    /// A false alarm, such as a call that was not needed.
    pub false_positive: f64,
    /// Missed, such as a customer who leaves without a call.
    pub false_negative: f64,
    /// Rightly left alone.
    pub true_negative: f64,
}

/// Which groups are compared, and by what.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Fairness {
    /// Such as gender. They need not be features.
    #[schemars(length(min = 1))]
    pub columns: Vec<String>,
    /// The class that is good to get, such as a loan. Empty is the second of two classes.
    #[serde(default)]
    #[schemars(with = "crate::ops::fields::Fixed")]
    pub outcome: Value,
}
