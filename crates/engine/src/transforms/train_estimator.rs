use indexmap::IndexMap;
use polars::prelude::Schema;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use serde_json::{Map, Value};

use super::ports::{DATA, Signature};
use super::train::{Reserved, Training, known, schema_of};
use super::{Known, Outcome, Reads, Trial, Wiring, Work};
use crate::learning::features::{self, Treatment};
use crate::learning::{Balance, Direction, OPTIONS, TaskKind};
use crate::python::Functions;
use crate::{Refusal, types};

/// How rows reach an estimator, for every training that fits one by its import path.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
pub struct Weighing {
    /// A column that says how much each row counts. It is no feature.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub weight: Option<String>,
    /// Gives rare classes the weight of frequent ones, or more rows. Metrics stay as they are.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub balance: Option<Balance>,
    /// Features with which the prediction may only rise (`increasing`) or only fall (`decreasing`).
    #[serde(default, skip_serializing_if = "IndexMap::is_empty")]
    pub monotonic: IndexMap<String, Direction>,
}

impl Weighing {
    pub const fn reserved(&self) -> Reserved<'_> {
        Reserved(self.weight.as_ref())
    }

    pub fn check(&self, schema: &Schema, features: &[String], task: Option<TaskKind>) -> Result<(), Refusal> {
        if let Some(weight) = &self.weight {
            features::known(schema, [weight], "weight")?;
            let kind = schema.try_get(weight)?;

            if !features::is_number(kind) {
                return Err(Refusal::new(format!("{weight} is {} and no number", types::name(kind))).at("weight"));
            }
        }

        if self.balance.is_some() && task == Some(TaskKind::Regression) {
            return Err(Refusal::new("Only a classifier has classes to balance").at("balance"));
        }

        for name in self.monotonic.keys() {
            let refused = |message: String| Err(Refusal::new(message).at(format!("monotonic.{name}")));

            if !features.contains(name) {
                return refused(format!("{name} is no feature of the model"));
            }

            if features::treatment(name, schema.try_get(name)?)? == Treatment::Text {
                return refused(format!("{name} is text, which neither rises nor falls"));
            }
        }

        Ok(())
    }
}

/// Fits an estimator by its import path, and prepares each column for it.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
pub struct Train {
    #[serde(flatten)]
    training: Training,
    #[serde(flatten)]
    weighing: Weighing,
    /// Import path of a scikit-learn compatible class.
    #[schemars(transform = offer_estimators)]
    estimator: String,
    /// Arguments for the estimator.
    #[serde(default)]
    params: Map<String, Value>,
}

fn offer_estimators(schema: &mut schemars::Schema) {
    schema.insert("options".to_owned(), OPTIONS.estimators.clone().into());
    let examples: Vec<_> = OPTIONS
        .estimators
        .iter()
        .map(|option| option["value"].clone())
        .collect();
    schema.insert("examples".to_owned(), examples.into());
}

impl Train {
    /// What the estimator learns, if it is one of the known ones. Of any other, only Python can tell.
    fn task(&self) -> Option<TaskKind> {
        match OPTIONS.task_of(&self.estimator)? {
            "regression" => Some(TaskKind::Regression),
            _ => Some(TaskKind::Classification),
        }
    }

    fn settings(&self) -> Value {
        serde_json::to_value(self).unwrap_or_default()
    }
}

impl Work for Train {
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
        self.training.measures().into_iter().collect()
    }

    fn is_plan(&self) -> bool {
        false
    }

    fn check(&self, _: &Wiring, trial: &mut Trial<'_>) -> Result<IndexMap<String, Known>, Refusal> {
        let spec = self.training.check(trial, self.task(), &self.weighing.reserved())?;
        self.weighing
            .check(&*schema_of(trial, DATA)?, &spec.features, self.task())?;

        if self.training.tune.as_ref().is_some_and(|tune| tune.space.is_empty())
            && self.task().is_some()
            && OPTIONS.space_of(&self.estimator).is_none()
        {
            let name = self.estimator.rsplit('.').next().unwrap_or_default();

            return Err(Refusal::new(format!(
                "There are no usual values for {name}. Say in `space` what to try"
            ))
            .at("tune"));
        }

        Training::settings_check("train", self.settings(), trial)?;

        Ok(known(spec))
    }

    fn run(&self, wiring: &Wiring, reads: &Reads<'_>) -> Result<IndexMap<String, Outcome>, Refusal> {
        Training::run("train", self.settings(), wiring, reads)
    }
}
