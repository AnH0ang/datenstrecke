//! What every way of training a model shares: the columns, the metrics, the search and the versions.

use indexmap::IndexMap;
use polars::prelude::{DataType, Schema};
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use serde_json::Value;

use super::ports::{DATA, Port, Signature};
use super::{Known, Outcome, Reads, Trial, Wiring};
use crate::flow::Holds;
use crate::learning::{Calibration, ModelManifest, ModelSpec, OPTIONS, TaskKind, Tune, Validation, features};
use crate::names::suggest;
use crate::python::{Errand, Kind};
use crate::{Refusal, types};

pub const MODEL: &str = "model";
pub const VALIDATION: &str = "validation";

/// Fits a model on the input `data`. A table on the input `validation` measures it.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
pub struct Training {
    /// The label column.
    pub target: String,
    /// Feature columns. Empty means every column but the target.
    #[serde(default)]
    pub features: Vec<String>,
    /// Columns to leave out.
    #[serde(default)]
    pub exclude: Vec<String>,
    /// How metrics are measured. Without it, a fifth of the rows is held out.
    #[serde(default)]
    pub validation: Option<Validation>,
    /// Tries sets of parameters and keeps the best one.
    #[serde(default)]
    pub tune: Option<Tune>,
    /// The metric to optimize and to compare versions by. A function of the project is one, too.
    #[serde(default)]
    #[schemars(transform = offer_metrics)]
    pub metric: Option<String>,
    /// Corrects probabilities, so that 30% happens in 30% of the cases.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub calibrate: Option<Calibration>,
    /// Adds the range that holds the truth in this share of the cases, such as 0.9.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    #[schemars(extend("exclusiveMinimum" = 0, "exclusiveMaximum" = 1))]
    pub interval: Option<f64>,
    /// Also learn from smaller parts of the rows, to see whether more would help.
    #[serde(default, skip_serializing_if = "std::ops::Not::not")]
    pub learning_curve: bool,
    #[serde(default)]
    pub seed: i64,
}

fn offer_metrics(schema: &mut schemars::Schema) {
    schema.insert("options".to_owned(), OPTIONS.metrics.clone().into());
}

/// Which columns have a task of their own, besides the ones that every training knows.
#[derive(Default)]
pub struct Reserved<'a>(pub Option<&'a String>);

impl Training {
    pub fn signature() -> Signature {
        Signature::takes(&[(DATA, Port::TABLE), (VALIDATION, Port::SPARE)]).gives([(MODEL, Holds::Model)])
    }

    /// The functions of the project that measure the model.
    pub fn measures(&self) -> Option<&str> {
        self.metric.as_deref().filter(|metric| metric.contains(':'))
    }

    pub fn problems(&self, wiring: &Wiring) -> Vec<Refusal> {
        let mut found = Vec::new();

        if !self.features.is_empty() && !self.exclude.is_empty() {
            found.push(Refusal::new("Give features or exclude, not both").at("features"));
        }

        if self.validation.is_some() && wiring.inputs.contains_key(VALIDATION) {
            let message = "The input `validation` already measures the model. Remove one of the two";
            found.push(Refusal::new(message).at("validation"));
        }

        found.extend(
            self.validation
                .as_ref()
                .and_then(Validation::problem)
                .map(|error| error.at("validation")),
        );
        found.extend(self.tune.as_ref().and_then(Tune::problem).map(|error| {
            let field = format!("tune.{}", error.field);
            error.at(field)
        }));

        found
    }

    /// The features, without the columns that only say how rows are divided or how much they count.
    pub fn features_of(&self, schema: &Schema, reserved: &Reserved<'_>) -> Result<Vec<String>, Refusal> {
        let dividing: Vec<_> = self.validation.iter().flat_map(Validation::columns).collect();
        features::known(schema, dividing.iter().copied(), "validation")?;

        let mut exclude = self.exclude.clone();

        if self.features.is_empty() {
            let own = dividing.into_iter().chain(reserved.0);
            exclude.extend(own.filter(|name| **name != self.target).cloned());
        }

        features::choose(schema, &self.target, &self.features, &exclude)
    }

    /// Whether the label fits the kind of model.
    pub fn task_check(&self, schema: &Schema, task: TaskKind) -> Result<(), Refusal> {
        let label = schema.try_get(&self.target)?;
        let wrong = match task {
            TaskKind::Classification => label.is_float(),
            TaskKind::Regression => !features::is_number(label),
        };

        if wrong {
            let message = format!(
                "{} is {}. Set `task: {}`, or change the type of the column",
                self.target,
                types::name(label),
                task.other().name()
            );

            return Err(Refusal::new(message).at("task"));
        }

        Ok(())
    }

    /// What the model will need and add, from the schema of the rows alone.
    pub fn check(
        &self,
        trial: &Trial<'_>,
        task: Option<TaskKind>,
        reserved: &Reserved<'_>,
    ) -> Result<ModelSpec, Refusal> {
        let schema = schema_of(trial, DATA)?;
        let features = self.features_of(&schema, reserved)?;

        if trial.frames.contains_key(VALIDATION) {
            features::choose(&*schema_of(trial, VALIDATION)?, &self.target, &features, &[])?;
        }

        if task == Some(TaskKind::Regression) && self.calibrate.is_some() {
            return Err(Refusal::new("Only a classifier has probabilities to calibrate").at("calibrate"));
        }

        if task == Some(TaskKind::Classification) && self.interval.is_some() {
            return Err(Refusal::new("Only a regression has an interval around its predictions").at("interval"));
        }

        if let Some(metric) = self
            .metric
            .as_ref()
            .filter(|metric| !metric.contains(':') && !OPTIONS.metrics.contains(metric))
        {
            let message = format!("There is no metric {metric}{}", suggest(metric, &OPTIONS.metrics, ""));

            return Err(Refusal::new(message).at("metric"));
        }

        let number = "Float64".to_owned();
        let added = match task {
            Some(TaskKind::Regression) => {
                let ends: &[&str] = if self.interval.is_some() {
                    &["prediction_low", "prediction_high"]
                } else {
                    &[]
                };

                std::iter::once(&"prediction")
                    .chain(ends)
                    .map(|name| ((*name).to_owned(), number.clone()))
                    .collect()
            }
            _ if schema.try_get(&self.target)? == &DataType::Boolean => IndexMap::from([
                ("prediction".to_owned(), "Boolean".to_owned()),
                ("probability".to_owned(), number),
            ]),
            _ => IndexMap::new(),
        };

        Ok(ModelSpec {
            target: self.target.clone(),
            features,
            added,
            classes: Vec::new(),
        })
    }

    /// Asks Python whether what fits the model takes these settings.
    pub fn settings_check(kind: &str, settings: Value, trial: &Trial<'_>) -> Result<(), Refusal> {
        let Some(python) = trial.python else { return Ok(()) };

        python.run(errand(
            Kind::Settings,
            kind,
            settings,
            trial.frames.clone(),
            trial.context,
            IndexMap::new(),
        ))?;

        Ok(())
    }

    pub fn run(
        kind: &str,
        settings: Value,
        wiring: &Wiring,
        reads: &Reads<'_>,
    ) -> Result<IndexMap<String, Outcome>, Refusal> {
        #[derive(Deserialize)]
        struct Fitted {
            model: ModelManifest,
            metrics: IndexMap<String, f64>,
            #[serde(default)]
            report: Option<Value>,
        }

        let mut settings = reads.context.resolve(&settings)?;
        settings["outputs"] = serde_json::to_value(&wiring.outputs).unwrap_or_default();
        let mut answer = reads.python.run(errand(
            Kind::Train,
            kind,
            settings,
            reads.frames.clone(),
            reads.context,
            reads.tags.clone(),
        ))?;
        let fitted: Fitted = serde_json::from_value(answer.value.take())
            .map_err(|error| Refusal::new(format!("Python gave no model: {error}")))?;
        let sample = answer
            .tables
            .shift_remove("sample")
            .map(polars::prelude::LazyFrame::collect)
            .transpose()?;

        Ok(IndexMap::from([(
            MODEL.to_owned(),
            Outcome {
                model: Some(fitted.model),
                metrics: fitted.metrics,
                report: fitted.report,
                sample,
                ..Outcome::default()
            },
        )]))
    }
}

pub fn known(spec: ModelSpec) -> IndexMap<String, Known> {
    IndexMap::from([(MODEL.to_owned(), Known::Model(spec))])
}

pub fn schema_of(trial: &Trial<'_>, port: &str) -> Result<std::sync::Arc<Schema>, Refusal> {
    let mut frame = trial
        .frames
        .get(port)
        .cloned()
        .ok_or_else(|| Refusal::new(format!("The input {port} is missing")).at("inputs"))?;

    Ok(frame.collect_schema()?)
}

fn errand<'a>(
    kind: Kind,
    transform: &str,
    mut settings: Value,
    tables: super::Frames,
    context: &'a crate::expression::Context,
    tags: IndexMap<String, String>,
) -> Errand<'a> {
    settings["type"] = transform.into();

    Errand {
        kind,
        settings,
        tables,
        models: IndexMap::new(),
        context,
        tags,
    }
}
