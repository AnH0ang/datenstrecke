use laravel::prelude::*;
use serde::Serialize;

use crate::actions::models;
use crate::http::middleware::{Caller, Environment};
use crate::models::Project;

#[laravel::input]
#[validate(authenticated)]
pub struct Move {
    #[validate(required)]
    fingerprint: String,
}

#[derive(Serialize)]
pub struct Moved {
    environment: String,
    fingerprint: String,
}

/// Makes a version the current one in an environment, forward or back.
pub async fn update(
    project: Project,
    Params((_, node)): Params<(String, String)>,
    caller: Caller,
    Environment(environment): Environment,
    Valid(input): Valid<Move>,
) -> laravel::Result<Json<Moved>> {
    let version = project.model_version(&node, &input.fingerprint).await?.or_abort(404)?;
    models::promote(&project, &environment, &version, &caller.user).await?;

    Ok(Json(Moved {
        environment,
        fingerprint: version.fingerprint,
    }))
}
