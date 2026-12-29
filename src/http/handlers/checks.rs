use std::collections::BTreeMap;

use laravel::prelude::*;
use serde::Serialize;
use serde_json::Value;

use super::previews::tried;
use crate::http::middleware::{Caller, Environment};
use crate::http::resources::CheckResource;
use crate::models::Project;
use crate::services::engine::{self, Question};

#[laravel::query]
pub struct Days {
    /// How far back the history goes.
    #[default = 30]
    #[validate(between(1, 365))]
    days: i64,
}

#[derive(Serialize)]
pub struct Checks {
    current: Vec<CheckResource>,
    history: Vec<CheckResource>,
}

/// The current result of every check, and the results of the last days.
pub async fn index(
    project: Project,
    Environment(environment): Environment,
    Query(Days { days }): Query<Days>,
) -> laravel::Result<Json<Checks>> {
    let definition = project.definition(&environment).await?;
    let mut latest = project.latest_checks(&environment, None).await?;
    let history = project.check_history(&environment, None, days).await?;
    // In the order of the flow, and only of what is still in it.
    let current = definition
        .datasets()
        .keys()
        .filter_map(|dataset| latest.remove(dataset))
        .flatten();

    Ok(Json(Checks {
        current: current.map(Into::into).collect(),
        history: history.into_iter().map(Into::into).collect(),
    }))
}

#[laravel::input]
#[validate(authenticated)]
pub struct Unsaved {
    /// Unsaved text of flows and of the manifest, by path.
    #[serde(default)]
    overrides: BTreeMap<String, String>,
}

/// Diagnostics, derived schemas and the state of every step, for the files as they are being edited.
pub async fn store(
    project: Project,
    caller: Caller,
    Environment(environment): Environment,
    Valid(input): Valid<Unsaved>,
) -> laravel::Result<Json<Value>> {
    let situation = tried(input.overrides, &project, &caller, &environment).await?;

    Ok(Json(engine::answer(situation, Question::Inspect).await?.value))
}
