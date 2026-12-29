use indexmap::IndexMap;
use polars::prelude::*;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};

use super::ports::{DATA, Port, Signature};
use super::train::{MODEL, schema_of};
use super::{Frames, Known, Reads, Trial, Wiring, Work};
use crate::expression::Context;
use crate::flow::Holds;
use crate::learning::Threshold;
use crate::names::listed;
use crate::ops::fields::{Condition, Fixed};
use crate::ops::literal;
use crate::python::{Errand, Functions, Kind};
use crate::{Refusal, sql, types};

/// The type of the column `reasons`.
const REASONS: &str = "List(Struct({'feature': String, 'value': String, 'effect': Float64}))";

/// A class as it is written in a flow.
fn plain(class: &Value) -> String {
    class.as_str().map_or_else(|| class.to_string(), ToOwned::to_owned)
}

/// A rule of the business that counts more than the model.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
struct Override {
    /// The rows it is for. It can use `prediction` and `probability`.
    #[schemars(with = "Condition")]
    when: String,
    /// What is said for these rows instead.
    #[schemars(with = "Fixed")]
    prediction: Value,
    /// What the column `override` says. Empty is the expression.
    #[serde(default)]
    name: String,
}

/// Scores rows with a model. Keeps the input columns and adds the prediction.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
pub struct Predict {
    /// From this probability on, the second of two classes is predicted. A number or `${params.name}`.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    threshold: Option<Threshold>,
    /// Adds the column `reasons`: this many features that moved the prediction the most.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    #[schemars(range(min = 1, max = 20))]
    reasons: Option<u32>,
    /// Rules that replace a prediction. The first one that is true for a row counts.
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    overrides: Vec<Override>,
}

impl Predict {
    /// The rules after the model, with a column that says which one was used.
    fn ruled(&self, mut scored: LazyFrame, context: &Context) -> Result<LazyFrame, Refusal> {
        if self.overrides.is_empty() {
            return Ok(scored);
        }

        let kind = scored.collect_schema()?.try_get("prediction")?.clone();
        let mut cases = String::new();

        for (index, rule) in self.overrides.iter().enumerate() {
            let when = context
                .render(&rule.when)
                .map_err(|error| error.at(format!("overrides.{index}.when")))?;
            cases.push_str(&format!(" WHEN ({when}) THEN {index}"));
        }

        let rule = col("__rule");
        let (mut said, mut names) = (col("prediction"), lit(NULL).cast(DataType::String));

        for (index, given) in self.overrides.iter().enumerate().rev() {
            let used = rule.clone().eq(lit(i32::try_from(index).unwrap_or(i32::MAX)));
            let name = if given.name.is_empty() {
                &given.when
            } else {
                &given.name
            };
            said = when(used.clone())
                .then(literal(&given.prediction).cast(kind.clone()))
                .otherwise(said);
            names = when(used).then(lit(name.as_str())).otherwise(names);
        }

        let statement = format!("SELECT *, CASE{cases} END AS __rule FROM self");

        Ok(sql::query([("self", scored)], &statement)?
            .with_columns([said.alias("prediction"), names.alias("override")])
            .drop(crate::ops::kit::named(&["__rule"], true)))
    }
}

impl Work for Predict {
    fn signature(&self, _: &Wiring, _: &Functions) -> Signature {
        Signature::takes(&[(MODEL, Port::MODEL), (DATA, Port::TABLE)]).gives([(DATA, Holds::Table)])
    }

    fn compile(&self, _: &Wiring, reads: &Reads<'_>) -> Result<Frames, Refusal> {
        let threshold = self
            .threshold
            .as_ref()
            .map(|threshold| threshold.resolve(reads.context))
            .transpose()?;
        let mut answer = reads.python.run(Errand {
            kind: Kind::Score,
            settings: json!({ "threshold": threshold, "reasons": self.reasons }),
            tables: reads.frames.clone(),
            models: reads.models.clone(),
            context: reads.context,
            tags: IndexMap::new(),
        })?;
        let scored = answer
            .tables
            .shift_remove(DATA)
            .ok_or_else(|| Refusal::new("The model gave no predictions"))?;

        Ok(Frames::from([(DATA.to_owned(), self.ruled(scored, reads.context)?)]))
    }

    fn check(&self, _: &Wiring, trial: &mut Trial<'_>) -> Result<IndexMap<String, Known>, Refusal> {
        let Some(model) = trial.models.get(MODEL) else {
            return Ok(IndexMap::new());
        };
        let schema = schema_of(trial, DATA)?;
        let missing: Vec<_> = model
            .features
            .iter()
            .filter(|name| !schema.contains(name.as_str()))
            .collect();

        if !missing.is_empty() {
            let message = format!("The model needs the columns {}", listed(&missing));

            return Err(Refusal::new(message).at(format!("inputs.{DATA}")));
        }

        if let Some(threshold) = &self.threshold {
            threshold.resolve(trial.context)?;
        }

        if model.added.is_empty() {
            return Ok(IndexMap::new());
        }

        if self.threshold.is_some() && !model.added.contains_key("probability") {
            let message = "A threshold needs a model with two classes that gives probabilities";

            return Err(Refusal::new(message).at("threshold"));
        }

        let mut added = Vec::new();

        for (name, kind) in model
            .added
            .iter()
            .map(|(name, kind)| (name.as_str(), kind.as_str()))
            .chain(self.reasons.map(|_| ("reasons", REASONS)))
        {
            added.push(lit(NULL).cast(types::parse(kind)?).alias(name));
        }

        let scored = trial.frames[DATA].clone().with_columns(added);

        for (index, rule) in self.overrides.iter().enumerate() {
            let place = |error: Refusal| error.at(format!("overrides.{index}.when"));
            let statement = format!(
                "SELECT * FROM self WHERE {}",
                trial.context.render(&rule.when).map_err(place)?
            );
            sql::query([("self", scored.clone())], &statement)
                .and_then(LazyFrame::collect)
                .map_err(|error| place(error.into()))?;

            if !model.classes.is_empty() && !model.classes.contains(&rule.prediction) {
                let known: Vec<_> = model.classes.iter().map(plain).collect();
                let message = format!(
                    "The model never predicts {}. Its classes: {}",
                    plain(&rule.prediction),
                    known.join(", ")
                );

                return Err(Refusal::new(message).at(format!("overrides.{index}.prediction")));
            }
        }

        Ok(IndexMap::from([(
            DATA.to_owned(),
            Known::Table(self.ruled(scored, trial.context)?),
        )]))
    }
}
