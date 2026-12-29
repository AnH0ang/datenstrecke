use laravel::prelude::*;
use laravel::str::Uuid;
use serde::Serialize;

use super::runs::find;
use crate::actions::runs;
use crate::http::middleware::{Caller, Environment};
use crate::models::{ApprovalStatus, Project};

#[laravel::input]
#[validate(authenticated)]
pub struct Decision {
    approve: bool,
    #[serde(default)]
    #[validate(max_length(2000))]
    comment: String,
}

#[derive(Serialize)]
pub struct Decided {
    node: String,
    status: ApprovalStatus,
}

/// Approves or rejects the new snapshot of a dataset, which a run waits for. A rejection fails the step.
pub async fn update(
    project: Project,
    Params((_, run, node)): Params<(String, Uuid, String)>,
    caller: Caller,
    Environment(environment): Environment,
    Valid(input): Valid<Decision>,
) -> laravel::Result<Json<Decided>> {
    let run = find(&project, &environment, run).await?;
    let approval = runs::decide(&run, &node, input.approve, &input.comment, &caller.user).await?;

    Ok(Json(Decided {
        node: approval.node,
        status: approval.status,
    }))
}
