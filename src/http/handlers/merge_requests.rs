use laravel::prelude::*;
use serde::Serialize;

use crate::actions::branches;
use crate::http::middleware::Caller;
use crate::models::Project;

#[laravel::input]
#[validate(authenticated)]
pub struct UpdateMergeRequest {
    #[validate(required)]
    branch: String,
    #[validate(required, max_length(200))]
    title: String,
    #[serde(default)]
    description: String,
}

#[derive(Serialize)]
pub struct Shown {
    title: String,
    description: String,
}

/// Opens a merge request for a branch, or changes the open one. Its text becomes the message of the merge.
pub async fn update(
    project: Project,
    caller: Caller,
    Valid(input): Valid<UpdateMergeRequest>,
) -> laravel::Result<Json<Shown>> {
    let request = branches::request(&project, &input.branch, &input.title, &input.description, &caller.user).await?;

    Ok(Json(Shown {
        title: request.title,
        description: request.description,
    }))
}
