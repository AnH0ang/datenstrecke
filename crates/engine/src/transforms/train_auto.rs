use indexmap::IndexMap;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use serde_json::Value;

use super::ports::{DATA, Signature};
use super::train::{Training, known, schema_of};
use super::train_estimator::Weighing;
use super::{Known, Outcome, Reads, Trial, Wiring, Work};
use crate::Refusal;
use crate::learning::{OPTIONS, TaskKind};
use crate::names::suggest;
use crate::ops::fields::Named;
use crate::python::Functions;

/// Compares several algorithms on the same rows, and fits the best one.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
pub struct TrainAuto {
    #[serde(flatten)]
    training: Training,
    #[serde(flatten)]
    weighing: Weighing,
    /// What the model learns. It decides which algorithms fit.
    #[serde(default)]
    task: TaskKind,
    /// What is compared, how long it is searched, and whether the best compete together.
    #[serde(default)]
    #[schemars(transform = offer_presets)]
    preset: Preset,
    /// Compare these instead of the ones of the preset.
    #[serde(default)]
    #[schemars(with = "Vec<Named>", transform = offer_algorithms)]
    algorithms: Vec<String>,
    /// Whether the best three also compete together: as their average (`blend`), or with a small model on top
    /// (`stack`). Empty follows the preset.
    #[serde(default)]
    ensemble: Option<Ensemble>,
}

#[derive(Clone, Copy, Debug, Default, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
#[schemars(inline)]
enum Preset {
    #[default]
    Quick,
    Interpretable,
    Best,
}

#[derive(Clone, Copy, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
#[schemars(inline)]
enum Ensemble {
    None,
    Blend,
    Stack,
}

fn offer_presets(schema: &mut schemars::Schema) {
    schema.insert("options".to_owned(), OPTIONS.presets.clone().into());
}

fn offer_algorithms(schema: &mut schemars::Schema) {
    schema.insert("options".to_owned(), OPTIONS.algorithms.clone().into());
}

impl TrainAuto {
    fn settings(&self) -> Value {
        serde_json::to_value(self).unwrap_or_default()
    }
}

impl Work for TrainAuto {
    fn signature(&self, _: &Wiring, _: &Functions) -> Signature {
        Training::signature()
    }

    fn target(&self) -> Option<&str> {
        Some(&self.training.target)
    }

    fn problems(&self, wiring: &Wiring) -> Vec<Refusal> {
        let mut found = self.training.problems(wiring);

        if self.training.tune.as_ref().is_some_and(|tune| !tune.space.is_empty()) {
            let message = "Each algorithm has a space of its own here. Use a train transform to search in another one";
            found.push(Refusal::new(message).at("tune.space"));
        }

        found
    }

    fn patient(&self) -> bool {
        true
    }

    fn functions(&self) -> Vec<&str> {
        self.training.measures().into_iter().collect()
    }

    fn is_plan(&self) -> bool {
        false
    }

    fn check(&self, _: &Wiring, trial: &mut Trial<'_>) -> Result<IndexMap<String, Known>, Refusal> {
        let schema = schema_of(trial, DATA)?;
        let spec = self.training.check(trial, Some(self.task), &self.weighing.reserved())?;
        self.weighing.check(&schema, &spec.features, Some(self.task))?;
        self.training.task_check(&schema, self.task)?;

        let fits: Vec<_> = OPTIONS
            .algorithms
            .iter()
            .filter(|option| option["task"] == self.task.name())
            .filter_map(|option| option["value"].as_str())
            .collect();

        if let Some(unknown) = self.algorithms.iter().find(|name| !fits.contains(&name.as_str())) {
            let message = format!(
                "There is no algorithm {unknown} for {}{}",
                self.task.name(),
                suggest(unknown, &fits, "")
            );

            return Err(Refusal::new(message).at("algorithms"));
        }

        Training::settings_check("train_auto", self.settings(), trial)?;

        Ok(known(spec))
    }

    fn run(&self, wiring: &Wiring, reads: &Reads<'_>) -> Result<IndexMap<String, Outcome>, Refusal> {
        Training::run("train_auto", self.settings(), wiring, reads)
    }
}
