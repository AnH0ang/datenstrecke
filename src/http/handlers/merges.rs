use laravel::prelude::*;
use laravel::str::Uuid;
use serde::Serialize;

use crate::access::{PROD, Scope};
use crate::actions::branches;
use crate::http::middleware::Caller;
use crate::models::Project;

#[laravel::input]
#[validate(authenticated)]
pub struct StoreMerge {
    #[validate(required)]
    branch: String,
    /// Builds `prod` afterwards.
    #[serde(default)]
    build: bool,
}

#[derive(Serialize)]
pub struct Published {
    commit: String,
    run: Option<Uuid>,
}

/// Merges a branch into `main`, after its flow tests and its check with the connections of `prod` pass.
pub async fn store(
    mut project: Project,
    caller: Caller,
    Valid(input): Valid<StoreMerge>,
) -> laravel::Result<Json<Published>> {
    if input.build {
        caller.require(Scope::FlowRun, &project.slug, PROD)?;
        caller.require(Scope::ConnectionUse, &project.slug, PROD)?;
    }

    let (commit, run) = branches::publish(&mut project, &input.branch, input.build, &caller.user).await?;

    Ok(Json(Published {
        commit,
        run: run.map(|run| run.id),
    }))
}
