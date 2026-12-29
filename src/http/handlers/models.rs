use datenstrecke_engine::learning::metrics::{is_minimized, sorted};
use indexmap::IndexMap;
use laravel::http::Created;
use laravel::prelude::*;
use serde::{Deserialize, Serialize};
use serde_json::Value;

use crate::access::environment_of;
use crate::actions::notebooks;
use crate::http::middleware::{Caller, Environment};
use crate::http::resources::{CardResource, VersionResource};
use crate::models::Project;
use crate::services::engine::{self, Question};

#[derive(Serialize)]
pub struct Model {
    node: String,
    card: CardResource,
    versions: Vec<VersionResource>,
}

/// The versions of a model with their metrics, evaluations and the environments that use them.
pub async fn show(project: Project, Params((_, node)): Params<(String, String)>) -> laravel::Result<Json<Model>> {
    let (card, versions) = laravel::task::try_join!(project.model_card(&node), project.model_versions(&node, None))?;

    Ok(Json(Model {
        node,
        card: card.map(Into::into).unwrap_or_default(),
        versions: versions.into_iter().map(Into::into).collect(),
    }))
}

#[laravel::query]
pub struct OfVersion {
    /// Of the snapshot of the version.
    fingerprint: String,
}

type Metrics = IndexMap<String, f64>;

#[derive(Serialize)]
pub struct Training {
    /// The one that decided.
    metric: String,
    /// Whether less of it is better.
    minimize: bool,
    /// The metrics on each part that was held out.
    folds: Vec<Metrics>,
    /// The candidates, the best one first.
    leaderboard: Vec<Candidate>,
    /// What the search tried, in its order.
    trials: Vec<Value>,
    /// How well each class is found.
    classes: Vec<Value>,
}

#[derive(Serialize, Deserialize)]
struct Candidate {
    metrics: Metrics,
    #[serde(flatten)]
    rest: IndexMap<String, Value>,
}

/// What a version was chosen from, what the search tried, and how it did on each part of the rows.
pub async fn training(
    project: Project,
    Params((_, node)): Params<(String, String)>,
    Query(OfVersion { fingerprint }): Query<OfVersion>,
) -> laravel::Result<Json<Training>> {
    let version = project.model_version(&node, &fingerprint).await?.or_abort(404)?;
    let manifest = version.manifest().first_or_fail().await?.manifest;
    let metric = version.metrics.keys().next().cloned().unwrap_or_default();
    // A version from before a part of the report was recorded has none of it.
    let part = |name: &str| match &manifest["report"][name] {
        Value::Null => Value::Array(Vec::new()),
        part => part.clone(),
    };
    let folds: Vec<Metrics> = serde_json::from_value(part("folds"))?;
    let leaderboard: Vec<Candidate> = serde_json::from_value(part("leaderboard"))?;

    Ok(Json(Training {
        minimize: is_minimized(&metric) || manifest["model"]["minimize"] == true,
        folds: folds.iter().map(|fold| sorted(fold, &metric)).collect(),
        leaderboard: leaderboard
            .into_iter()
            .map(|candidate| Candidate {
                metrics: sorted(&candidate.metrics, &metric),
                ..candidate
            })
            .collect(),
        trials: serde_json::from_value(part("trials"))?,
        classes: serde_json::from_value(part("classes"))?,
        metric,
    }))
}

#[derive(Serialize)]
pub struct Code {
    code: String,
}

/// The training code of a version, as the text of a marimo notebook.
pub async fn code(
    project: Project,
    Params((_, node)): Params<(String, String)>,
    Environment(environment): Environment,
    Query(OfVersion { fingerprint }): Query<OfVersion>,
) -> laravel::Result<Json<Code>> {
    let code = written(&project, &environment, node, fingerprint).await?;

    Ok(Json(Code { code }))
}

async fn written(project: &Project, environment: &str, node: String, fingerprint: String) -> laravel::Result<String> {
    project.model_version(&node, &fingerprint).await?.or_abort(404)?;
    let situation = project.situation(environment).await?;
    let answer = engine::answer(situation, Question::Notebook { node, fingerprint }).await?;

    Ok(serde_json::from_value(answer.value)?)
}

#[laravel::input]
#[validate(authenticated)]
pub struct NewNotebook {
    #[validate(required)]
    branch: String,
    #[validate(required, max_length(64), regex(r"\A[a-z][a-z0-9_]*\z"))]
    name: String,
    #[validate(required)]
    fingerprint: String,
}

#[derive(Serialize)]
pub struct Added {
    path: String,
}

/// Commits the training code of a version to a branch, as a notebook.
pub async fn notebook(
    project: Project,
    Params((_, node)): Params<(String, String)>,
    caller: Caller,
    Valid(input): Valid<NewNotebook>,
) -> laravel::Result<Created<Added>> {
    let environment = environment_of(&input.branch);
    let message = format!("Add the training code of {node}");
    let text = written(&project, environment, node, input.fingerprint).await?;
    let path = notebooks::add(&project, &input.branch, &input.name, text, &message, &caller.user).await?;

    Ok(Created(Added { path }))
}
