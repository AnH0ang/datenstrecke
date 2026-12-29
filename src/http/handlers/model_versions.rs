use laravel::prelude::*;
use serde_json::{Map, Value, json};

use crate::http::middleware::Environment;
use crate::models::Project;
use crate::services::engine::{self, Question};
use crate::support::Problem;

/// Asks a version of a model. The project's own Python answers.
async fn asked(
    project: &Project,
    environment: &str,
    (node, fingerprint): (String, String),
    question: Value,
) -> laravel::Result<Json<Value>> {
    project.model_version(&node, &fingerprint).await?.or_abort(404)?;
    let situation = project.situation(environment).await?;
    let question = Question::Model {
        node,
        fingerprint,
        question,
    };

    Ok(Json(engine::answer(situation, question).await?.value))
}

#[laravel::input]
#[validate(authenticated)]
pub struct Typed {
    /// A value for each feature. A missing one is empty.
    row: Map<String, Value>,
    #[validate(between(0.001, 0.999))]
    threshold: Option<f64>,
}

/// What a version of a model says about a row that somebody typed, and why.
pub async fn score(
    project: Project,
    Params((_, node, fingerprint)): Params<(String, String, String)>,
    Environment(environment): Environment,
    Valid(input): Valid<Typed>,
) -> laravel::Result<Json<Value>> {
    let question = json!({ "type": "score", "row": input.row, "threshold": input.threshold });

    asked(&project, &environment, (node, fingerprint), question).await
}

#[laravel::input]
#[validate(authenticated)]
pub struct Wish {
    row: Map<String, Value>,
    #[validate(between(0.001, 0.999))]
    threshold: Option<f64>,
    /// The class that is wanted.
    outcome: Option<String>,
    /// Of a regression: the smallest value.
    min: Option<f64>,
    /// Of a regression: the largest value.
    max: Option<f64>,
    /// Features that cannot be changed.
    #[serde(default)]
    fixed: Vec<String>,
}

/// The smallest changes of a row after which a version says something else.
///
/// The values come from rows of the training data, so this takes the scope for seeing rows.
pub async fn counterfactuals(
    project: Project,
    Params((_, node, fingerprint)): Params<(String, String, String)>,
    Environment(environment): Environment,
    Valid(input): Valid<Wish>,
) -> laravel::Result<Json<Value>> {
    if input.outcome.is_none() && input.min.is_none() && input.max.is_none() {
        return Err(Problem::new("no_wish", "Say what is wanted: an outcome, or min or max").into());
    }

    let question = json!({
        "type": "counterfactual",
        "row": input.row,
        "threshold": input.threshold,
        "outcome": input.outcome,
        "min": input.min,
        "max": input.max,
        "fixed": input.fixed,
    });

    asked(&project, &environment, (node, fingerprint), question).await
}

#[laravel::query]
pub struct Wanted {
    /// Counted from 0.
    #[default]
    number: u32,
    #[default = 4]
    #[validate(between(1, 8))]
    depth: u32,
}

/// One of the trees of a version. A model that is not made of trees has none.
pub async fn tree(
    project: Project,
    Params((_, node, fingerprint)): Params<(String, String, String)>,
    Environment(environment): Environment,
    Query(Wanted { number, depth }): Query<Wanted>,
) -> laravel::Result<Json<Value>> {
    let question = json!({ "type": "tree", "number": number, "depth": depth });

    asked(&project, &environment, (node, fingerprint), question).await
}
