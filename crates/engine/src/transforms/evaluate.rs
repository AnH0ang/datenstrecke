use indexmap::IndexMap;
use polars::prelude::*;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use serde_json::Value;

use super::ports::{DATA, Port, Signature};
use super::train::{MODEL, schema_of};
use super::{Known, Outcome, Reads, Trial, Wiring, Work};
use crate::Refusal;
use crate::flow::Holds;
use crate::learning::{Fairness, Profit, Threshold, features};
use crate::python::{Errand, Functions, Kind};

const EVALUATION: &str = "evaluation";

/// Measures a model on labelled rows, and explains what it does there.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
pub struct Evaluate {
    /// Functions of the project that measure the model as well, such as `steps.metrics:profit`.
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    metrics: Vec<String>,
    /// From this probability on, the second of two classes is predicted. A number or `${params.name}`.
    #[serde(default)]
    threshold: Option<Threshold>,
    /// What right and wrong predictions are worth. Gives the metric `profit`, per row.
    #[serde(default)]
    profit: Option<Profit>,
    /// Columns whose values get metrics of their own, such as country.
    #[serde(default)]
    groups: Vec<String>,
    /// Compares how groups of rows are treated.
    #[serde(default)]
    fairness: Option<Fairness>,
    /// Importance, effects and dependence. They take thousands of predictions.
    #[serde(default = "yes")]
    explain: bool,
}

const fn yes() -> bool {
    true
}

impl Work for Evaluate {
    fn signature(&self, _: &Wiring, _: &Functions) -> Signature {
        Signature::takes(&[(MODEL, Port::MODEL), (DATA, Port::TABLE)]).gives([(EVALUATION, Holds::Evaluation)])
    }

    fn functions(&self) -> Vec<&str> {
        self.metrics.iter().map(String::as_str).collect()
    }

    fn is_plan(&self) -> bool {
        false
    }

    fn check(&self, _: &Wiring, trial: &mut Trial<'_>) -> Result<IndexMap<String, Known>, Refusal> {
        let schema = schema_of(trial, DATA)?;
        let model = trial.models.get(MODEL);

        if let Some(model) = model.filter(|model| !schema.contains(&model.target)) {
            let message = format!("The input has no column {}, which the model predicts", model.target);

            return Err(Refusal::new(message).at(format!("inputs.{DATA}")));
        }

        features::known(&schema, &self.groups, "groups")?;
        features::known(
            &schema,
            self.fairness.iter().flat_map(|fairness| &fairness.columns),
            "fairness.columns",
        )?;

        if let Some(threshold) = &self.threshold {
            threshold.resolve(trial.context)?;
        }

        if self.profit.is_some() && self.metrics.iter().any(|reference| reference.ends_with(":profit")) {
            let message = "The field `profit` gives a metric with the same name as this function. Rename the function";

            return Err(Refusal::new(message).at("metrics"));
        }

        let sure = model.is_some_and(|model| !model.added.is_empty() && !model.added.contains_key("probability"));

        for (name, given) in [
            ("threshold", self.threshold.is_some()),
            ("profit", self.profit.is_some()),
        ] {
            if sure && given {
                let message = format!("A {name} needs a model with two classes that gives probabilities");

                return Err(Refusal::new(message).at(name));
            }
        }

        let schema = Schema::from_iter([
            Field::new("metric".into(), DataType::String),
            Field::new("value".into(), DataType::Float64),
        ]);

        Ok(IndexMap::from([(
            EVALUATION.to_owned(),
            Known::Table(DataFrame::empty_with_schema(&schema).lazy()),
        )]))
    }

    fn run(&self, wiring: &Wiring, reads: &Reads<'_>) -> Result<IndexMap<String, Outcome>, Refusal> {
        #[derive(Deserialize)]
        struct Measured {
            metrics: IndexMap<String, f64>,
            report: Value,
        }

        let mut settings = serde_json::to_value(self).unwrap_or_default();
        settings["type"] = "evaluate".into();
        settings["outputs"] = serde_json::to_value(&wiring.outputs).unwrap_or_default();
        settings["threshold"] = self
            .threshold
            .as_ref()
            .map(|threshold| threshold.resolve(reads.context))
            .transpose()?
            .into();
        let answer = reads.python.run(Errand {
            kind: Kind::Evaluate,
            settings,
            tables: reads.frames.clone(),
            models: reads.models.clone(),
            context: reads.context,
            tags: reads.tags.clone(),
        })?;
        let Measured { metrics, report } = serde_json::from_value(answer.value)
            .map_err(|error| Refusal::new(format!("Python gave no evaluation: {error}")))?;
        let names: Vec<_> = metrics.keys().map(String::as_str).collect();
        let values: Vec<_> = metrics.values().copied().collect();
        let table = df!("metric" => names, "value" => values)?.lazy();

        Ok(IndexMap::from([(
            EVALUATION.to_owned(),
            Outcome {
                frame: Some(table),
                metrics,
                report: Some(report),
                ..Outcome::default()
            },
        )]))
    }
}
