use indexmap::IndexMap;
use laravel::prelude::*;
use laravel::time::Timestamp;
use serde::Serialize;
use serde_json::{Value, json};

use crate::http::middleware::Environment;
use crate::models::Project;
use crate::services::engine::{self, Question};

#[derive(Serialize)]
pub struct Evaluation {
    node: String,
    fingerprint: String,
    built_at: Timestamp,
    metrics: IndexMap<String, f64>,
    report: Value,
}

/// The curves, tables and explanations of one evaluation.
pub async fn show(
    project: Project,
    Params((_, node, fingerprint)): Params<(String, String, String)>,
) -> laravel::Result<Json<Evaluation>> {
    let evaluation = project.evaluation(&node, &fingerprint).await?.or_abort(404)?;
    let mut manifest = evaluation.manifest().first_or_fail().await?.manifest;

    Ok(Json(Evaluation {
        node,
        fingerprint,
        built_at: evaluation.built_at,
        metrics: evaluation.metrics.0,
        report: manifest["report"].take(),
    }))
}

#[laravel::input]
#[validate(authenticated)]
pub struct Cell {
    /// The true class. Empty is any.
    actual: Option<String>,
    /// The predicted class. Empty is any.
    predicted: Option<String>,
    #[validate(between(0.001, 0.999))]
    threshold: Option<f64>,
    #[serde(default = "fifty")]
    #[validate(between(1, 200))]
    limit: u32,
}

fn fifty() -> u32 {
    50
}

/// The rows behind a cell of the confusion matrix, or those that are predicted the worst.
pub async fn rows(
    project: Project,
    Params((_, node, fingerprint)): Params<(String, String, String)>,
    Environment(environment): Environment,
    Valid(input): Valid<Cell>,
) -> laravel::Result<Json<Value>> {
    project.evaluation(&node, &fingerprint).await?.or_abort(404)?;
    let situation = project.situation(&environment).await?;
    let question = Question::Model {
        node,
        fingerprint,
        question: json!({
            "type": "rows",
            "actual": input.actual,
            "predicted": input.predicted,
            "threshold": input.threshold,
            "limit": input.limit,
        }),
    };

    Ok(Json(engine::answer(situation, question).await?.value))
}
