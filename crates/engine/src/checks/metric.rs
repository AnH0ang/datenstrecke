use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use super::{Found, Rule, Subject, Verdict};
use crate::Refusal;
use crate::names::listed;
use crate::numbers::general;

/// A model metric meets a bound.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Metric {
    /// Such as `roc_auc`.
    name: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    min: Option<f64>,
    #[serde(skip_serializing_if = "Option::is_none")]
    max: Option<f64>,
    /// Smallest change against the current version.
    #[serde(skip_serializing_if = "Option::is_none")]
    min_delta: Option<f64>,
}

impl Rule for Metric {
    fn reference(&self) -> Option<&str> {
        self.min_delta.map(|_| "previous")
    }

    fn verdict(&self, _: &Found, subject: &Subject<'_>) -> Result<Verdict, Refusal> {
        let Some(value) = subject.metrics.get(&self.name).copied() else {
            let known: Vec<_> = subject.metrics.keys().collect();
            let known = if known.is_empty() {
                "none".to_owned()
            } else {
                listed(&known)
            };

            return Ok(Verdict::failed(format!("No metric {}. Available: {known}", self.name)));
        };
        let shown = format!("{} is {}", self.name, general(value, 4));

        if let Some(min) = self.min.filter(|min| value < *min) {
            return Ok(Verdict::failed(format!("{shown}, expected at least {}", general(min, 6))).with(value));
        }

        if let Some(max) = self.max.filter(|max| value > *max) {
            return Ok(Verdict::failed(format!("{shown}, expected at most {}", general(max, 6))).with(value));
        }

        if let (Some(delta), Some(current)) = (self.min_delta, subject.current_metrics.get(&self.name))
            && value - current < delta
        {
            return Ok(
                Verdict::failed(format!("{shown}, the current version has {}", general(*current, 4))).with(value),
            );
        }

        Ok(Verdict::passed(shown).with(value))
    }

    fn problem(&self) -> Option<Refusal> {
        [self.min, self.max, self.min_delta]
            .iter()
            .all(Option::is_none)
            .then(|| Refusal::new("Give min, max or min_delta"))
    }
}
