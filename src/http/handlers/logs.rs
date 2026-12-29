use laravel::prelude::*;
use laravel::str::Uuid;
use serde::Serialize;

use super::runs::find;
use crate::http::middleware::Environment;
use crate::models::{Project, RunStep};
use crate::services::blocking;
use crate::services::engine::{Logs, Shelf};

#[laravel::query]
pub struct After {
    #[validate(required)]
    node: String,
    #[default]
    after: u32,
}

#[derive(Serialize)]
pub struct Log {
    text: String,
    cursor: u32,
}

/// The log of one step after a cursor.
pub async fn index(
    project: Project,
    Params((_, run)): Params<(String, Uuid)>,
    Environment(environment): Environment,
    Query(from): Query<After>,
) -> laravel::Result<Json<Log>> {
    let run = find(&project, &environment, run).await?;
    let step = run.steps().filter(RunStep::node.eq(&from.node)).first_or_fail().await?;
    let (text, cursor) =
        blocking(move || Logs::read(&Shelf::from(&project), &run.id.to_string(), &step.node, from.after)).await?;

    Ok(Json(Log { text, cursor }))
}
