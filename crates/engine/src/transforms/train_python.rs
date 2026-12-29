use indexmap::IndexMap;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use serde_json::{Map, Value};

use super::ports::{DATA, Signature};
use super::train::{Reserved, Training, known, schema_of};
use super::{Known, Outcome, Reads, Trial, Wiring, Work};
use crate::Refusal;
use crate::learning::TaskKind;
use crate::python::Functions;

/// Fits a model with a Python function of the project, which gets the features and the labels.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
pub struct TrainPython {
    #[serde(flatten)]
    training: Training,
    /// Such as `steps.models:fit_churn`.
    #[schemars(regex(pattern = r"^[A-Za-z_][\w.]*:[A-Za-z_]\w*$"))]
    function: String,
    /// Arguments for the function.
    #[serde(default)]
    params: Map<String, Value>,
    /// What the function fits. It decides the metrics and how rows are held out.
    #[serde(default)]
    task: TaskKind,
}

impl TrainPython {
    fn settings(&self) -> Value {
        serde_json::to_value(self).unwrap_or_default()
    }
}

impl Work for TrainPython {
    fn signature(&self, _: &Wiring, _: &Functions) -> Signature {
        Training::signature()
    }

    fn target(&self) -> Option<&str> {
        Some(&self.training.target)
    }

    fn problems(&self, wiring: &Wiring) -> Vec<Refusal> {
        self.training.problems(wiring)
    }

    fn patient(&self) -> bool {
        true
    }

    fn functions(&self) -> Vec<&str> {
        std::iter::once(self.function.as_str())
            .chain(self.training.measures())
            .collect()
    }

    fn is_plan(&self) -> bool {
        false
    }

    fn check(&self, _: &Wiring, trial: &mut Trial<'_>) -> Result<IndexMap<String, Known>, Refusal> {
        let spec = self.training.check(trial, Some(self.task), &Reserved::default())?;
        self.training.task_check(&*schema_of(trial, DATA)?, self.task)?;

        if self.training.tune.as_ref().is_some_and(|tune| tune.space.is_empty()) {
            return Err(Refusal::new("Say in `space` which arguments of the function to try").at("tune"));
        }

        Training::settings_check("train_python", self.settings(), trial)?;

        Ok(known(spec))
    }

    fn run(&self, wiring: &Wiring, reads: &Reads<'_>) -> Result<IndexMap<String, Outcome>, Refusal> {
        Training::run("train_python", self.settings(), wiring, reads)
    }
}
